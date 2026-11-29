"""Credit Agricole CSV. One file can contain many accounts.

Each kind of operation fills in different columns.
"""
import re

from finance.banks.base import Bank
from finance.statement import Operation, Row, parse_amount, parse_date, parse_time


class CreditAgricole(Bank):
    name = "ca"
    # Two columns are called "Kwota". The second one is the amount in the account's
    # currency, which changes the balance.
    headers = (
        "Na rachunek", "Kategoria transakcji", "Data księgowania", "Kwota", "Kwota 2",
        "Saldo po operacji", "Opis",
    )

    def parse(self, row: Row) -> list[Operation]:
        amount, currency = _parse_money(row["Kwota 2"])
        balance, balance_currency = _parse_money(row["Saldo po operacji"])
        if currency != balance_currency:
            raise ValueError("the amount and the balance have different currencies")

        return [
            Operation(
                # "Data operacji" is often empty.
                date=parse_date(row["Data księgowania"]),
                time=parse_time(row["Data księgowania"]),
                amount=amount,
                currency=currency,
                # This is the user's account. "Numer rachunku" can be another one.
                account=row["Na rachunek"].replace(" ", ""),
                counterparty=row.first(
                    "Nadawca" if amount > 0 else "Odbiorca", "Miejsce transakcji", "Opis"
                ),
                description=row.first("Tytuł", "Opis szczegółowy", "Opis"),
                reference=row.first(
                    "Numer referencyjny", "Numer transakcji", "Numer transakcji BLIK"
                ),
                balance=balance,
            )
        ]


def _parse_money(text: str) -> tuple[int, str]:
    """Convert '-1 234,50 PLN' to (-123450, 'PLN')."""
    match = re.fullmatch(r"(.+?)\s*([A-Z]{3})", text)
    if not match:
        raise ValueError("an amount or a balance is missing or has no currency")
    return parse_amount(match[1]), match[2]
