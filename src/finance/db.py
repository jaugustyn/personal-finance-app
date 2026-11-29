"""The SQLite database."""
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

# Each group upgrades the database by one version. Only add new groups at the
# end: never change existing ones, because databases already use them.
MIGRATIONS = (
    (
        """
        CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (name <> ''),
            currency TEXT NOT NULL CHECK (currency GLOB '[A-Z][A-Z][A-Z]')
        ) STRICT
        """,
    ),
    (
        """
        CREATE TABLE imports (
            id INTEGER PRIMARY KEY,
            source TEXT NOT NULL,
            file_name TEXT NOT NULL,
            file_sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL
        ) STRICT
        """,
        # import_id and line show where the operation was first found.
        # amount is in hundredths of the account's currency, such as grosze.
        """
        CREATE TABLE operations (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts (id),
            import_id INTEGER NOT NULL REFERENCES imports (id),
            line INTEGER NOT NULL,
            date TEXT NOT NULL,
            amount INTEGER NOT NULL CHECK (amount <> 0),
            counterparty TEXT NOT NULL,
            description TEXT NOT NULL,
            reference TEXT NOT NULL,
            occurrence INTEGER NOT NULL CHECK (occurrence > 0),
            UNIQUE (
                account_id, date, amount, counterparty, description, reference, occurrence
            )
        ) STRICT
        """,
    ),
    (
        "ALTER TABLE operations ADD COLUMN time TEXT",
        # The account balance after the operation, as reported by the bank.
        "ALTER TABLE operations ADD COLUMN balance INTEGER",
    ),
)


class FinanceError(Exception):
    """A problem the user can fix."""


def database_path() -> Path:
    return Path(os.environ.get("FINANCE_DB") or "~/.finance/finance.db").expanduser()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Save everything, or nothing if an error occurs."""
    path = database_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600)  # Only the owner can read a new database.
    # Closing the connection without COMMIT rolls back all changes.
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        _prepare_schema(db)
        yield db
        db.execute("COMMIT")


def _prepare_schema(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    is_empty = db.execute("SELECT 1 FROM sqlite_schema").fetchone() is None
    if version > len(MIGRATIONS) or (version == 0) != is_empty:
        raise FinanceError("This is not a database for this version of the application.")
    for statements in MIGRATIONS[version:]:
        for statement in statements:
            db.execute(statement)
    db.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")
