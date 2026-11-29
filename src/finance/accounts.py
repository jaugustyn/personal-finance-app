"""Accounts. They are created from bank files, so nobody has to enter them."""
import re
import sqlite3

from finance.db import FinanceError


def get_or_create_account(
    db: sqlite3.Connection, bank: str, bank_account: str, currency: str
) -> tuple[int, str, bool]:
    """Return the account's ID and code, and whether it is new."""
    found = db.execute(
        "SELECT id, code FROM accounts WHERE (bank, bank_account, currency) = (?, ?, ?)",
        (bank, bank_account, currency),
    ).fetchone()
    if found:
        return *found, False

    # Show only the end of an account number.
    label = bank_account[-4:] if bank_account[-4:].isdecimal() else bank_account
    base = re.sub("[^a-z0-9]+", "-", f"{bank}-{label}-{currency}".lower())
    code, number = base, 2
    while code in list_accounts(db):
        code, number = f"{base}-{number}", number + 1
    cursor = db.execute(
        "INSERT INTO accounts (code, bank, bank_account, currency) VALUES (?, ?, ?, ?)",
        (code, bank, bank_account, currency),
    )
    return cursor.lastrowid, code, True


def list_accounts(db: sqlite3.Connection) -> list[str]:
    return [code for (code,) in db.execute("SELECT code FROM accounts ORDER BY code")]


def find_account(db: sqlite3.Connection, code: str) -> int:
    """Return the account's ID."""
    found = db.execute("SELECT id FROM accounts WHERE code = ?", (code,)).fetchone()
    if found is None:
        raise FinanceError(f"There is no account '{code}'.")
    return found[0]
