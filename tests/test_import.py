"""All data in these tests is made up."""
import pytest

from finance.accounts import list_accounts
from finance.cli import main
from finance.db import transaction

REVOLUT = (
    "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
)
COFFEE = (
    "Card Payment,Current,2026-04-01 10:00:00,2026-04-02 09:00:00,Kawa,-12.50,0.00,PLN,"
    "COMPLETED,87.50\n"
)
# As in real files, "Kwota" is repeated and "Data operacji" can be empty.
CA = (
    "Na rachunek;Kategoria transakcji;Numer rachunku;Nadawca;Odbiorca;Tytuł;Numer referencyjny;"
    "Data operacji;Data księgowania;Kwota;Kurs;Kwota;Prowizja;Saldo po operacji;Opis\n"
)
# The spaces between thousands are non-breaking, as in real files.
CA_SHOP = (
    "11112222;K;77776666;;Sklep;Zakupy;A1;02.04.2026;03.04.2026 12:30:00;99,99 EUR;4,2;"
    "-1\xa0041,00 PLN;0,00 PLN;1\xa0500,00 PLN;Opis\n"
)
CA_SALARY = (
    "11112222;K;55554444;Żółta;;Pensja;A2;;04.04.2026 08:00:00;;;"
    "5\xa0000,00 PLN;;6\xa0500,00 PLN;Opis\n"
)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Import text as a file. Return the exit code and the output."""
    monkeypatch.setenv("FINANCE_DB", str(tmp_path / "finance.db"))

    def run(text, encoding="utf-8"):
        path = tmp_path / "statement.csv"
        path.write_bytes(text.encode(encoding))
        capsys.readouterr()
        code = main(["import", str(path)])
        output = capsys.readouterr()
        return code, output.out + output.err

    return run


def saved(account="revolut-current-pln"):
    with transaction() as db:
        return db.execute(
            "SELECT date, amount, counterparty, description, reference FROM operations"
            " JOIN accounts ON accounts.id = account_id WHERE code = ? ORDER BY operations.id",
            (account,),
        ).fetchall()


def test_revolut_keeps_fees_and_reports_skipped_rows(run):
    code, output = run(
        REVOLUT
        + "Transfer,Current,x,2026-04-01 08:00:00,Anna,-100.00,1.50,PLN,COMPLETED,0\n"
        + "Card Payment,Current,x,,Hotel,-50.00,0.00,PLN,PENDING,\n"
        + "Exchange,Current,x,2026-04-01 08:00:00,Exchange,10.00,0.00,EUR,COMPLETED,10\n"
    )
    assert code == 0
    assert "revolut-current-pln: 2 added, 0 already saved  (new account)" in output
    assert "revolut-current-eur: 1 added" in output
    assert "skipped 1: not completed" in output
    assert saved() == [
        ("2026-04-01", -10000, "Anna", "Transfer", ""),
        ("2026-04-01", -150, "Anna", "Fee: Transfer", ""),
    ]


def test_each_product_has_its_own_account(run):
    text = REVOLUT + COFFEE + COFFEE.replace("Current", "Savings")
    run(text)
    assert len(saved("revolut-current-pln")) == len(saved("revolut-savings-pln")) == 1

    _, output = run(text)
    assert output.count("0 added, 1 already saved") == 2
    assert "new account" not in output


def test_credit_agricole_file_can_have_many_accounts(run):
    text = CA + CA_SALARY + CA_SHOP.replace("11112222", "99998888")
    code, output = run(text)
    assert code == 0
    assert "ca-2222-pln: 1 added" in output
    assert "ca-8888-pln: 1 added" in output

    _, output = run(text)
    assert output.count("0 added, 1 already saved") == 2
    assert "new account" not in output


def test_one_bad_file_does_not_affect_the_others(tmp_path, run, capsys):
    bad, good = tmp_path / "bad.csv", tmp_path / "good.csv"
    bad.write_text("a;b\n1;2\n")
    good.write_text(REVOLUT + COFFEE)
    assert main(["import", str(bad), str(tmp_path / "missing.csv"), str(good)]) == 1
    output = capsys.readouterr()
    assert "bad.csv: Unknown file format" in output.err
    assert "missing.csv: Cannot read the file" in output.err
    assert len(saved()) == 1


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1250"])
def test_credit_agricole_saves_operations_and_balances(run, capsys, encoding):
    # Real files start with the newest operation.
    code, _ = run(CA + CA_SALARY + CA_SHOP, encoding=encoding)
    assert code == 0
    assert sorted(saved("ca-2222-pln")) == [
        ("2026-04-03", -104100, "Sklep", "Zakupy", "A1"),
        ("2026-04-04", 500000, "Żółta", "Pensja", "A2"),
    ]
    assert balance_lines(capsys, "ca-2222-pln") == ["2541.00", "3959.00", "6500.00", "6500.00", "0.00"]


@pytest.mark.parametrize(
    "bad_row",
    [
        CA_SHOP.replace("1\xa0500,00 PLN", ""),
        CA_SHOP.replace("1\xa0500,00 PLN", "1\xa0500,00 EUR"),
        CA_SHOP.replace("03.04.2026 12:30:00", ""),
    ],
    ids=["no balance", "another currency", "no booking date"],
)
def test_credit_agricole_rejects_incomplete_rows(run, bad_row):
    code, output = run(CA + CA_SALARY + bad_row)
    assert code == 1
    assert "Line 3" in output
    assert saved("ca-2222-pln") == []


def test_file_with_damaged_characters_is_rejected(run):
    # An editor can cause this by opening a cp1250 file as UTF-8 and saving it.
    damaged = (CA + CA_SALARY).encode("cp1250").decode("utf-8", errors="replace")
    code, output = run(damaged)
    assert code == 1
    assert "damaged characters" in output
    assert saved() == []


def test_repeated_and_overlapping_files_do_not_create_duplicates(run):
    tea = COFFEE.replace("Kawa", "Herbata")
    run(REVOLUT + COFFEE)
    _, output = run(REVOLUT + COFFEE)
    assert "0 added, 1 already saved" in output
    _, output = run(REVOLUT + COFFEE + tea)
    assert "1 added, 1 already saved" in output
    assert [row[2] for row in saved()] == ["Kawa", "Herbata"]


def test_identical_operations_are_all_kept(run):
    run(REVOLUT + COFFEE)
    run(REVOLUT + COFFEE + COFFEE)
    run(REVOLUT + COFFEE + COFFEE)
    assert len(saved()) == 2


@pytest.mark.parametrize(
    "bad_row",
    [
        COFFEE.replace("-12.50", "12.345"),
        COFFEE.replace("-12.50", '"1.234,56"'),
        COFFEE.replace("2026-04-02", "2026-02-31"),
        COFFEE.replace(",87.50", ""),
        COFFEE.replace("Kawa", '"Kawa'),
    ],
    ids=["rounding", "two separators", "date", "missing column", "unclosed quote"],
)
def test_one_bad_row_cancels_the_whole_import(run, bad_row):
    code, output = run(REVOLUT + COFFEE + bad_row)
    assert code == 1
    assert "Nothing was imported" in output
    assert saved() == []


def test_rows_without_an_account_or_currency_are_rejected(run):
    assert "account is missing" in run(REVOLUT + COFFEE.replace("Current", ""))[1]
    assert "invalid currency" in run(REVOLUT + COFFEE.replace("PLN", ""))[1]


def test_operations_are_listed_safely_and_linked_to_the_file(run, capsys):
    run(REVOLUT + COFFEE.replace("Kawa", "Ka\x1bwa").replace("-12.50", "-0.05"))
    assert main(["operations", "revolut-current-pln"]) == 0
    assert capsys.readouterr().out == "2026-04-02         -0.05  Ka?wa | Card Payment\n"

    with transaction() as db:
        query = "SELECT file_name, line FROM imports JOIN operations ON import_id = imports.id"
        assert db.execute(query).fetchall() == [("statement.csv", 2)]


def revolut_row(when, amount, fee, balance):
    return f"Transfer,Current,x,{when},Anna,{amount},{fee},PLN,COMPLETED,{balance}\n"


# As in real files, the rows may not be in the order in which they were completed.
FIRST = revolut_row("2026-04-01 08:00:00", "-20.00", "1.50", "78.50")
SECOND = revolut_row("2026-04-01 09:00:00", "50.00", "0.00", "128.50")
THIRD = revolut_row("2026-04-01 10:00:00", "-8.50", "0.00", "120.00")


def balance_lines(capsys, account="revolut-current-pln"):
    capsys.readouterr()
    assert main(["balance", account]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith(account)
    return [line.split()[-1] for line in lines[1:]]


def test_balance_starts_from_the_balance_in_the_file(run, capsys):
    run(REVOLUT + THIRD + FIRST + SECOND)
    # Starting balance, operations, calculated, bank and difference.
    assert balance_lines(capsys) == ["100.00", "20.00", "120.00", "120.00", "0.00"]


def test_balance_shows_a_missing_operation_until_it_is_imported(run, capsys):
    run(REVOLUT + FIRST + THIRD)
    assert balance_lines(capsys)[:5] == ["100.00", "-30.00", "70.00", "120.00", "-50.00"]

    run(REVOLUT + SECOND)
    assert balance_lines(capsys)[-1] == "0.00"


def test_start_of_a_code_is_enough_if_it_matches_one_account(run, capsys):
    run(REVOLUT + COFFEE + COFFEE.replace("Current", "Savings"))
    assert main(["operations", "REVOLUT-S"]) == 0
    assert "Kawa" in capsys.readouterr().out

    assert main(["balance", "revolut"]) == 1
    assert "revolut-current-pln, revolut-savings-pln" in capsys.readouterr().err
    assert main(["balance", "x"]) == 1
    assert "There is no account 'x'" in capsys.readouterr().err


def test_balance_without_an_account_shows_all_accounts(run, capsys):
    run(CA + CA_SALARY)
    run(REVOLUT + FIRST + THIRD)
    capsys.readouterr()
    assert main(["balance"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "ca-2222-pln               6500.00 PLN  2026-04-04",
        "revolut-current-pln         70.00 PLN  2026-04-01  Warning: difference -50.00",
    ]


def test_renamed_account_still_receives_its_files(run, capsys):
    run(REVOLUT + COFFEE)
    assert main(["rename", "revolut-current-pln", "rev"]) == 0
    _, output = run(REVOLUT + COFFEE + COFFEE.replace("Kawa", "Herbata"))
    assert "rev: 1 added, 1 already saved\n" in output
    assert len(saved("rev")) == 2


def test_wrong_renames_are_rejected(run):
    run(REVOLUT + COFFEE + COFFEE.replace("Current", "Savings"))
    for old, new in [
        ("revolut-c", "new"),  # Only the start of the code.
        ("revolut-current-pln", "revolut-savings-pln"),
        ("revolut-current-pln", "Has Spaces"),
    ]:
        assert main(["rename", old, new]) == 1
    with transaction() as db:
        assert list_accounts(db) == ["revolut-current-pln", "revolut-savings-pln"]
