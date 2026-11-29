"""Rules that every bank must follow. All data is made up."""
import pytest

from finance.banks import BANKS
from finance.db import transaction
from finance.operations import get_balance, import_file, parse_file
from finance.statement import Operation

CREDIT_AGRICOLE = (
    "Na rachunek;Kategoria transakcji;Numer rachunku;Odbiorca;Tytuł;Data księgowania;Kwota;Kwota;"
    "Saldo po operacji;Opis\n"
    "11 2222 3333;K;99 8888 7777;Sklep;Zakupy;03.04.2026 12:30:00;;-1\xa0041,00 PLN;1\xa0500,00 PLN;Opis\n"
)
REVOLUT = (
    "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
    "Transfer,Current,x,2026-04-01 08:00:00,Anna,-20.00,1.50,EUR,COMPLETED,78.50\n"
)

# Bank name -> a file and the operations expected from it.
SAMPLES = {
    "ca": (
        CREDIT_AGRICOLE,
        [
            Operation(
                date="2026-04-03",
                time="12:30:00",
                amount=-104100,
                currency="PLN",
                counterparty="Sklep",
                description="Zakupy",
                account="1122223333",
                balance=150000,
            )
        ],
    ),
    "revolut": (
        REVOLUT,
        [
            Operation(
                date="2026-04-01",
                time="08:00:00",
                amount=-2000,
                currency="EUR",
                counterparty="Anna",
                description="Transfer",
                account="Current",
            ),
            Operation(
                date="2026-04-01",
                time="08:00:00",
                amount=-150,
                currency="EUR",
                counterparty="Anna",
                description="Fee: Transfer",
                account="Current",
                balance=7850,
            ),
        ],
    ),
}


def test_every_bank_has_a_unique_name_and_a_sample():
    assert sorted(bank.name for bank in BANKS) == sorted(SAMPLES)


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_is_recognised_and_read_correctly(name):
    text, expected = SAMPLES[name]
    # Fails if no bank, or more than one, recognises the file.
    bank, operations, skipped = parse_file(text.encode())
    assert bank == name
    assert [operation for _, operation in operations] == expected
    assert not skipped


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_can_be_imported_twice_and_matches_the_bank_balance(name, tmp_path, monkeypatch):
    monkeypatch.setenv("FINANCE_DB", str(tmp_path / "finance.db"))
    file = tmp_path / "sample.csv"
    file.write_text(SAMPLES[name][0], encoding="utf-8")

    with transaction() as db:
        first = import_file(db, file).accounts
        second = import_file(db, file).accounts
        assert sum(result.added for result in first.values()) == len(SAMPLES[name][1])
        assert sum(result.added for result in second.values()) == 0
        for code in first:
            balance = get_balance(db, code)
            assert balance is None or balance.difference == 0
