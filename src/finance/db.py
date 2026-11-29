"""The SQLite database."""
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]

# Databases with versions 1-3 had a different structure and are not supported.
BASE_VERSION = 3

# Each group upgrades the database by one version. Only add new groups at the
# end: never change existing ones, because databases already use them.
MIGRATIONS = (
    (
        # bank_account is the bank's own identifier, such as an account number.
        # code is a short name for the user, who can change it.
        """
        CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            code TEXT NOT NULL UNIQUE CHECK (code <> '' AND code NOT GLOB '*[^a-z0-9-]*'),
            bank TEXT NOT NULL,
            bank_account TEXT NOT NULL CHECK (bank_account <> ''),
            currency TEXT NOT NULL CHECK (currency GLOB '[A-Z][A-Z][A-Z]'),
            UNIQUE (bank, bank_account, currency)
        ) STRICT
        """,
        """
        CREATE TABLE imports (
            id INTEGER PRIMARY KEY,
            file_name TEXT NOT NULL,
            file_sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL
        ) STRICT
        """,
        # import_id and line show where the operation was first found.
        # amount and balance are in hundredths of the currency, such as grosze.
        # balance is reported by the bank and includes the operation.
        """
        CREATE TABLE operations (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts (id),
            import_id INTEGER NOT NULL REFERENCES imports (id),
            line INTEGER NOT NULL,
            date TEXT NOT NULL,
            time TEXT,
            amount INTEGER NOT NULL CHECK (amount <> 0),
            balance INTEGER,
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
)


class FinanceError(Exception):
    """A problem the user can fix."""


def database_path() -> Path:
    """Return FINANCE_DB or finance.db in the project folder."""
    if path := os.environ.get("FINANCE_DB"):
        return Path(path).expanduser()
    if not (PROJECT / "pyproject.toml").is_file():
        # Without --editable, the code is in a folder that reinstalling deletes.
        raise FinanceError("Install the application with --editable or set FINANCE_DB.")
    return PROJECT / "finance.db"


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
    latest = BASE_VERSION + len(MIGRATIONS)
    if version == 0 and is_empty:
        version = BASE_VERSION
    elif not BASE_VERSION < version <= latest:
        raise FinanceError(
            f"{database_path()} is from a different version or is not a finance database."
            " It was not changed. Keep it and set FINANCE_DB to a new file."
        )
    for statements in MIGRATIONS[version - BASE_VERSION :]:
        for statement in statements:
            db.execute(statement)
    db.execute(f"PRAGMA user_version = {latest}")
