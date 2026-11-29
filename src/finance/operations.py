"""The register of operations."""
import csv
import hashlib
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from finance.accounts import get_or_create_account
from finance.banks import BANKS
from finance.db import FinanceError
from finance.statement import Operation, SkipRow, column_key, read_csv


@dataclass
class Balance:
    currency: str
    start: int  # Before the first operation.
    operations: int  # The sum of all operations.
    bank: int  # After the last operation, as reported by the bank.
    date: str  # The date of the last operation.

    @property
    def calculated(self) -> int:
        return self.start + self.operations

    @property
    def difference(self) -> int:
        return self.calculated - self.bank


@dataclass
class AccountResult:
    is_new: bool
    added: int = 0
    existing: int = 0


@dataclass
class ImportResult:
    accounts: dict[str, AccountResult]  # Account code -> result.
    skipped: Counter[str]  # Reason -> number of rows.


def import_file(db: sqlite3.Connection, path: Path) -> ImportResult:
    """Add the file's new operations to their accounts. Any error cancels everything."""
    try:
        content = path.read_bytes()
    except OSError:
        raise FinanceError("Cannot read the file.") from None
    bank, operations, skipped = parse_file(content)

    import_id = db.execute(
        "INSERT INTO imports (file_name, file_sha256, imported_at) VALUES (?, ?, ?)",
        (
            path.name,
            hashlib.sha256(content).hexdigest(),
            datetime.now(UTC).isoformat(timespec="seconds"),
        ),
    ).lastrowid

    accounts: dict[tuple[str, str], tuple[int, AccountResult]] = {}
    results: dict[str, AccountResult] = {}
    # Identical operations in one file are separate operations, so number them.
    # In another file they get the same numbers, so they are not added again.
    occurrences: Counter[tuple] = Counter()
    for line, item in operations:
        bank_account = (item.account, item.currency)
        if bank_account not in accounts:
            account_id, code, is_new = get_or_create_account(db, bank, *bank_account)
            results[code] = AccountResult(is_new)
            accounts[bank_account] = account_id, results[code]
        account_id, result = accounts[bank_account]

        identity = (
            account_id, item.date, item.amount, item.counterparty, item.description,
            item.reference,
        )
        occurrences[identity] += 1
        is_added = db.execute(
            "INSERT INTO operations (account_id, date, amount, counterparty, description,"
            " reference, occurrence, import_id, line, time, balance)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (account_id, date, amount, counterparty, description, reference,"
            " occurrence) DO NOTHING",
            (*identity, occurrences[identity], import_id, line, item.time, item.balance),
        ).rowcount
        if is_added:
            result.added += 1
        else:
            result.existing += 1

    if not any(result.added for result in results.values()):
        db.execute("DELETE FROM imports WHERE id = ?", (import_id,))
    return ImportResult(results, skipped)


def parse_file(content: bytes) -> tuple[str, list[tuple[int, Operation]], Counter[str]]:
    """Return the bank, its operations with their line numbers, and skipped rows."""
    try:
        columns, rows = read_csv(content)
    except (ValueError, csv.Error) as error:
        # A decoding error would include the file's contents, so do not show it.
        reason = "unknown encoding" if isinstance(error, UnicodeError) else error
        raise FinanceError(f"Cannot read the file: {reason}. Nothing was imported.") from None

    banks = [bank for bank in BANKS if columns.issuperset(map(column_key, bank.headers))]
    if len(banks) != 1:
        names = ", ".join(bank.name for bank in BANKS)
        raise FinanceError(f"Unknown file format. Supported: {names}")

    operations: list[tuple[int, Operation]] = []
    skipped: Counter[str] = Counter()
    for row in rows:
        try:
            found = [item for item in banks[0].parse(row) if item.amount]
            if not found:
                raise SkipRow("zero amount")
            if not all(item.account for item in found):
                raise ValueError("the account is missing")
            if not all(re.fullmatch("[A-Z]{3}", item.currency) for item in found):
                raise ValueError("invalid currency")
        except SkipRow as reason:
            skipped[str(reason)] += 1
        except ValueError as error:
            raise FinanceError(f"Line {row.line}: {error}. Nothing was imported.") from None
        else:
            operations += [(row.line, item) for item in found]

    if not operations:
        raise FinanceError("The file has no completed operations.")
    accounts = {(item.account, item.currency) for _, item in operations}
    if banks[0].one_account_per_file and len(accounts) > 1:
        raise FinanceError(
            "The file should have one account but has more. Nothing was imported."
        )
    return banks[0].name, operations, skipped


def list_operations(db: sqlite3.Connection, code: str) -> list[tuple[str, int, str, str]]:
    """Return the date, amount, counterparty and description, oldest first."""
    return db.execute(
        "SELECT date, amount, counterparty, description FROM operations"
        " JOIN accounts ON accounts.id = account_id WHERE code = ?"
        " ORDER BY date, time, operations.id",
        (code,),
    ).fetchall()


def get_balance(db: sqlite3.Connection, code: str) -> Balance | None:
    """Compare the sum of all operations with the balances reported by the bank.

    Return None if the bank does not report the balance after the last operation.
    """
    rows = db.execute(
        "SELECT currency, date, amount, balance FROM operations"
        " JOIN accounts ON accounts.id = account_id WHERE code = ?"
        " ORDER BY date, time, operations.id",
        (code,),
    ).fetchall()
    if not rows or rows[-1][3] is None:
        return None

    # Subtract everything up to the first known balance to get the starting balance.
    total = 0
    for _, _, amount, balance in rows:
        total += amount
        if balance is not None:
            start = balance - total
            break
    currency, date, _, bank = rows[-1]
    return Balance(currency, start, sum(row[2] for row in rows), bank, date)
