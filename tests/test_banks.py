"""Rules that every bank must follow. All data is made up."""
import pytest

from finance.banks import BANKS
from finance.operations import parse_file
from finance.statement import Operation

CREDIT_AGRICOLE = (
    "Na rachunek;Kategoria transakcji;Odbiorca;Tytuł;Data księgowania;Kwota;Kwota;"
    "Saldo po operacji;Opis\n"
    "1;K;Sklep;Zakupy;03.04.2026 12:30:00;;-1\xa0041,00 PLN;1\xa0500,00 PLN;Opis\n"
)
REVOLUT = (
    "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
    "Transfer,Current,x,2026-04-01 08:00:00,Anna,-20.00,1.50,EUR,COMPLETED,78.50\n"
)

# Bank name -> a file and the operations expected from it.
SAMPLES = {
    "credit_agricole": (
        CREDIT_AGRICOLE,
        [
            Operation(
                date="2026-04-03",
                time="12:30:00",
                amount=-104100,
                currency="PLN",
                counterparty="Sklep",
                description="Zakupy",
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
                product="Current",
            ),
            Operation(
                date="2026-04-01",
                time="08:00:00",
                amount=-150,
                currency="EUR",
                counterparty="Anna",
                description="Fee: Transfer",
                product="Current",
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
