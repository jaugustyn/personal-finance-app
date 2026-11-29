"""Credit Agricole CSV. Each kind of operation fills in different columns."""
import re

from finance.statement import Operation, Row, parse_amount, parse_date

NAME = "credit_agricole"
HEADERS = (
    "Na rachunek", "Kategoria transakcji", "Rodzaj transakcji", "Data operacji", "Kwota",
    "Saldo po operacji", "Opis",
)


def parse(row: Row) -> list[Operation]:
    # Several columns are called "Kwota". The right one is just before the balance.
    amount_column, amount_text = row.before("Saldo po operacji")
    if not amount_column.startswith("kwota"):
        raise ValueError("unexpected column order")
    if not row["Saldo po operacji"]:
        raise ValueError("no balance after the operation, so it may not be booked yet")
    match = re.fullmatch(r"(.+?)\s*([A-Z]{3})", amount_text)
    if not match:
        raise ValueError("the amount has no currency")
    amount = parse_amount(match[1])

    return [
        Operation(
            # Unlike the booking date, this one is always present, so it cannot
            # change between files and create duplicates.
            date=parse_date(row["Data operacji"]),
            amount=amount,
            currency=match[2],
            counterparty=row.first(
                "Nadawca" if amount > 0 else "Odbiorca", "Miejsce transakcji", "Opis"
            ),
            description=row.first("Tytuł", "Opis szczegółowy", "Opis"),
            reference=row.first(
                "Numer referencyjny", "Numer transakcji", "Numer transakcji BLIK"
            ),
        )
    ]
