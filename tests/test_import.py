"""All data in these tests is made up."""
import pytest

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
    "Na rachunek;Kategoria transakcji;Nadawca;Odbiorca;Tytuł;Numer referencyjny;"
    "Data operacji;Data księgowania;Kwota;Kurs;Kwota;Prowizja;Saldo po operacji;Opis\n"
)
# The spaces between thousands are non-breaking, as in real files.
CA_SHOP = (
    "1;K;;Sklep;Zakupy;A1;02.04.2026;03.04.2026 12:30:00;99,99 EUR;4,2;"
    "-1\xa0041,00 PLN;0,00 PLN;1\xa0500,00 PLN;Opis\n"
)
CA_SALARY = (
    "1;K;Żółta;;Pensja;A2;;04.04.2026 08:00:00;;;"
    "5\xa0000,00 PLN;;6\xa0500,00 PLN;Opis\n"
)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Import text as a file. Return the exit code and the output."""
    monkeypatch.setenv("FINANCE_DB", str(tmp_path / "finance.db"))
    main(["account", "add", "PLN", "--currency", "PLN"])
    main(["account", "add", "EUR", "--currency", "EUR"])

    def run(text, account="PLN", *options, encoding="utf-8"):
        path = tmp_path / "statement.csv"
        path.write_bytes(text.encode(encoding))
        capsys.readouterr()
        code = main(["import", str(path), "--account", account, *options])
        output = capsys.readouterr()
        return code, output.out + output.err

    return run


def saved(account="PLN"):
    with transaction() as db:
        return db.execute(
            "SELECT date, amount, counterparty, description, reference FROM operations"
            " JOIN accounts ON accounts.id = account_id WHERE name = ? ORDER BY operations.id",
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
    assert "2 added" in output
    assert "Skipped 1: not completed" in output
    assert "Skipped 1: currency EUR" in output
    assert saved() == [
        ("2026-04-01", -10000, "Anna", "Transfer", ""),
        ("2026-04-01", -150, "Anna", "Fee: Transfer", ""),
    ]


def test_revolut_products_are_never_mixed(run):
    text = REVOLUT + COFFEE + COFFEE.replace("Current", "Savings")
    code, output = run(text)
    assert code == 1
    assert "Current, Savings" in output
    assert saved() == []

    code, output = run(text, "PLN", "--product", "Current")
    assert code == 0
    assert "Skipped 1: product Savings" in output
    assert len(saved()) == 1


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1250"])
def test_credit_agricole_saves_operations_and_balances(run, capsys, encoding):
    # Real files start with the newest operation.
    code, _ = run(CA + CA_SALARY + CA_SHOP, encoding=encoding)
    assert code == 0
    assert sorted(saved()) == [
        ("2026-04-03", -104100, "Sklep", "Zakupy", "A1"),
        ("2026-04-04", 500000, "Żółta", "Pensja", "A2"),
    ]
    assert balance_lines(capsys) == ["2541.00", "3959.00", "6500.00", "6500.00", "0.00"]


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
    assert saved() == []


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
    assert "0 added, 1 already in the register" in output
    _, output = run(REVOLUT + COFFEE + tea)
    assert "1 added, 1 already in the register" in output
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


def test_wrong_files_and_accounts_are_rejected(run):
    assert run("a;b\n1;2\n")[0] == 1
    assert run(REVOLUT + COFFEE, "EUR")[0] == 1
    assert run(REVOLUT + COFFEE, "Unknown")[0] == 1

    assert run(REVOLUT + COFFEE)[0] == 0
    code, output = run(CA + CA_SHOP)
    assert code == 1
    assert "the account uses revolut" in output
    assert len(saved()) == 1


def test_operations_are_listed_safely_and_linked_to_the_file(run, capsys):
    run(REVOLUT + COFFEE.replace("Kawa", "Ka\x1bwa").replace("-12.50", "-0.05"))
    assert main(["operations", "PLN"]) == 0
    assert capsys.readouterr().out == "2026-04-02         -0.05  Ka?wa | Card Payment\n"

    with transaction() as db:
        query = "SELECT source, file_name, line FROM imports JOIN operations ON import_id = imports.id"
        assert db.execute(query).fetchall() == [("revolut", "statement.csv", 2)]


def revolut_row(when, amount, fee, balance):
    return f"Transfer,Current,x,{when},Anna,{amount},{fee},PLN,COMPLETED,{balance}\n"


# As in real files, the rows may not be in the order in which they were completed.
FIRST = revolut_row("2026-04-01 08:00:00", "-20.00", "1.50", "78.50")
SECOND = revolut_row("2026-04-01 09:00:00", "50.00", "0.00", "128.50")
THIRD = revolut_row("2026-04-01 10:00:00", "-8.50", "0.00", "120.00")


def balance_lines(capsys):
    capsys.readouterr()
    assert main(["balance", "PLN"]) == 0
    return [line.split()[-1] for line in capsys.readouterr().out.splitlines()]


def test_balance_starts_from_the_balance_in_the_file(run, capsys):
    run(REVOLUT + THIRD + FIRST + SECOND)
    # Starting balance, operations, calculated, bank and difference.
    assert balance_lines(capsys) == ["100.00", "20.00", "120.00", "120.00", "0.00"]


def test_balance_shows_a_missing_operation_until_it_is_imported(run, capsys):
    run(REVOLUT + FIRST + THIRD)
    assert balance_lines(capsys)[:5] == ["100.00", "-30.00", "70.00", "120.00", "-50.00"]

    run(REVOLUT + SECOND)
    assert balance_lines(capsys)[-1] == "0.00"


def test_importing_again_completes_older_operations(run, capsys):
    run(REVOLUT + FIRST + SECOND)
    with transaction() as db:
        db.execute("UPDATE operations SET time = NULL, balance = NULL")
    assert main(["balance", "PLN"]) == 1

    _, output = run(REVOLUT + FIRST + SECOND)
    assert "0 added, 3 already in the register" in output
    assert balance_lines(capsys) == ["100.00", "28.50", "128.50", "128.50", "0.00"]


def test_balance_is_unknown_without_operations(run, capsys):
    assert main(["balance", "PLN"]) == 1
    assert "balance is unknown" in capsys.readouterr().err
