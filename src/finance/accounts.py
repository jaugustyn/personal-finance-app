"""Accounts: where the operations take place. Each has one currency."""
import re
import sqlite3

from finance.db import FinanceError


def add_account(db: sqlite3.Connection, name: str, currency: str) -> None:
    name, currency = name.strip(), currency.upper()
    if not name:
        raise FinanceError("The account name cannot be empty.")
    if not re.fullmatch("[A-Z]{3}", currency):
        raise FinanceError("The currency must be a three-letter code, such as PLN.")
    try:
        db.execute("INSERT INTO accounts (name, currency) VALUES (?, ?)", (name, currency))
    except sqlite3.IntegrityError:
        raise FinanceError(f"The account '{name}' already exists.") from None


def list_accounts(db: sqlite3.Connection) -> list[tuple[str, str]]:
    return db.execute("SELECT name, currency FROM accounts ORDER BY name").fetchall()


def find_account(db: sqlite3.Connection, name: str) -> tuple[int, str]:
    """Return the account's ID and currency."""
    row = db.execute("SELECT id, currency FROM accounts WHERE name = ?", (name.strip(),))
    if (account := row.fetchone()) is None:
        raise FinanceError(f"There is no account named '{name}'.")
    return account
