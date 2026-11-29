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


def find_account(db: sqlite3.Connection, text: str) -> str:
    """Return the only account code that is equal to the text or starts with it."""
    codes = list_accounts(db)
    text = text.lower()
    if text in codes:
        return text
    matching = [code for code in codes if code.startswith(text)]
    if len(matching) == 1:
        return matching[0]
    if matching:
        raise FinanceError(f"'{text}' matches several accounts: {', '.join(matching)}")
    raise FinanceError(f"There is no account '{text}'. Accounts: {', '.join(codes) or 'none'}")


def rename_account(db: sqlite3.Connection, old: str, new: str) -> None:
    """Change the code. Files are still imported into the same account."""
    codes = list_accounts(db)
    if old not in codes:
        # Do not accept only the start of a code when changing data.
        raise FinanceError(f"There is no account '{old}'. Use its full code.")
    if not re.fullmatch("[a-z0-9-]+", new):
        raise FinanceError("Use only lowercase letters a-z, digits and hyphens.")
    if new in codes and new != old:
        raise FinanceError(f"The account '{new}' already exists.")
    db.execute("UPDATE accounts SET code = ? WHERE code = ?", (new, old))
