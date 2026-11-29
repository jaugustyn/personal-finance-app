"""The register of operations."""
import csv
import hashlib
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from finance.accounts import find_account
from finance.banks import PARSERS
from finance.db import FinanceError
from finance.statement import Operation, SkipRow, column_key, read_csv


@dataclass
class Balance:
    start: int  # Before the first operation.
    operations: int  # The sum of all operations.
    bank: int  # After the last operation, as reported by the bank.
    date: str  # The date of the last operation.


@dataclass
class ImportResult:
    source: str
    added: int
    existing: int
    skipped: Counter[str]  # Reason -> number of rows or operations.


def import_file(
    db: sqlite3.Connection, path: Path, account: str, product: str | None = None
) -> ImportResult:
    """Add the file's new operations to the account. Any error cancels everything."""
    account_id, currency = find_account(db, account)
    try:
        content = path.read_bytes()
    except OSError:
        raise FinanceError(f"Cannot read the file {path}") from None

    source, operations, skipped = _parse(content)
    operations, other = _select(operations, currency, product)
    skipped += other

    sources = db.execute(
        "SELECT DISTINCT source FROM imports JOIN operations ON import_id = imports.id"
        " WHERE account_id = ?",
        (account_id,),
    ).fetchall()
    if sources and sources != [(source,)]:
        # Banks describe operations differently, so duplicates would go unnoticed.
        raise FinanceError(f"This is a {source} file, but the account uses {sources[0][0]}.")

    import_id = db.execute(
        "INSERT INTO imports (source, file_name, file_sha256, imported_at) VALUES (?, ?, ?, ?)",
        (
            source,
            path.name,
            hashlib.sha256(content).hexdigest(),
            datetime.now(UTC).isoformat(timespec="seconds"),
        ),
    ).lastrowid

    # Identical operations in one file are separate operations, so number them.
    # In another file they get the same numbers, so they are not added again.
    occurrences: Counter[tuple] = Counter()
    added = 0
    for line, item in operations:
        identity = (item.date, item.amount, item.counterparty, item.description, item.reference)
        occurrences[identity] += 1
        key = (account_id, *identity, occurrences[identity])
        is_new = db.execute(
            "INSERT INTO operations (account_id, date, amount, counterparty, description,"
            " reference, occurrence, import_id, line, time, balance)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (account_id, date, amount, counterparty, description, reference,"
            " occurrence) DO NOTHING",
            (*key, import_id, line, item.time, item.balance),
        ).rowcount
        added += is_new
        if not is_new:
            # Complete operations imported before the time and balance were saved.
            db.execute(
                "UPDATE operations SET time = ?, balance = ?"
                " WHERE (account_id, date, amount, counterparty, description, reference,"
                " occurrence) = (?, ?, ?, ?, ?, ?, ?) AND time IS NULL AND balance IS NULL",
                (item.time, item.balance, *key),
            )
    if not added:
        db.execute("DELETE FROM imports WHERE id = ?", (import_id,))
    return ImportResult(source, added, len(operations) - added, skipped)


def _parse(content: bytes) -> tuple[str, list[tuple[int, Operation]], Counter[str]]:
    """Return the bank, its operations with their line numbers, and skipped rows."""
    try:
        columns, rows = read_csv(content)
    except (ValueError, csv.Error) as error:
        # A decoding error would include the file's contents, so do not show it.
        reason = "unknown encoding" if isinstance(error, UnicodeError) else error
        raise FinanceError(f"Cannot read the file: {reason}. Nothing was imported.") from None

    parsers = [p for p in PARSERS if columns.issuperset(map(column_key, p.HEADERS))]
    if len(parsers) != 1:
        names = ", ".join(parser.NAME for parser in PARSERS)
        raise FinanceError(f"Unknown file format. Supported: {names}")

    operations: list[tuple[int, Operation]] = []
    skipped: Counter[str] = Counter()
    for row in rows:
        try:
            found = [item for item in parsers[0].parse(row) if item.amount]
            if not found:
                raise SkipRow("zero amount")
        except SkipRow as reason:
            skipped[str(reason)] += 1
        except ValueError as error:
            raise FinanceError(f"Line {row.line}: {error}. Nothing was imported.") from None
        else:
            operations += [(row.line, item) for item in found]
    return parsers[0].NAME, operations, skipped


def _select(
    operations: list[tuple[int, Operation]], currency: str, product: str | None
) -> tuple[list[tuple[int, Operation]], Counter[str]]:
    """Keep only operations of one account. Return the number of others."""
    skipped: Counter[str] = Counter()
    selected = []
    for line, item in operations:
        if item.currency != currency:
            skipped[f"currency {item.currency}"] += 1
        elif product is not None and item.product != product:
            skipped[f"product {item.product}"] += 1
        else:
            selected.append((line, item))

    products = sorted({item.product for _, item in selected})
    if len(products) > 1:
        raise FinanceError(
            f"The file has several products: {', '.join(products)}. Import each one"
            " into its own account with --product."
        )
    if not selected:
        raise FinanceError("The file has no matching operations for this account.")
    return selected, skipped


def list_operations(db: sqlite3.Connection, account: str) -> list[tuple[str, int, str, str]]:
    """Return the date, amount, counterparty and description, oldest first."""
    account_id, _ = find_account(db, account)
    return db.execute(
        "SELECT date, amount, counterparty, description FROM operations"
        " WHERE account_id = ? ORDER BY date, time, id",
        (account_id,),
    ).fetchall()


def get_balance(db: sqlite3.Connection, account: str) -> Balance:
    """Compare the sum of all operations with the balances reported by the bank."""
    account_id, _ = find_account(db, account)
    rows = db.execute(
        "SELECT date, amount, balance FROM operations WHERE account_id = ?"
        " ORDER BY date, time, id",
        (account_id,),
    ).fetchall()
    if not rows or rows[-1][2] is None:
        raise FinanceError("The balance is unknown: the last operation has no bank balance.")

    # Subtract everything up to the first known balance to get the starting balance.
    total = 0
    for _, amount, balance in rows:
        total += amount
        if balance is not None:
            start = balance - total
            break
    last_date, _, bank = rows[-1]
    return Balance(start, sum(amount for _, amount, _ in rows), bank, last_date)
