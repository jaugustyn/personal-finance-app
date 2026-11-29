"""Database rules."""
import sqlite3
from pathlib import Path

import pytest

from finance import db as finance_db
from finance.accounts import get_or_create_account, list_accounts
from finance.cli import main
from finance.db import database_path, transaction


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "finance.db"
    monkeypatch.setenv("FINANCE_DB", str(path))
    return path


def test_accounts_get_unique_codes_without_full_numbers():
    with transaction() as db:
        for account in ("111111111234", "999999991234", "111111111234"):
            get_or_create_account(db, "ca", account, "PLN")
        get_or_create_account(db, "revolut", "Current", "EUR")
        assert list_accounts(db) == ["ca-1234-pln", "ca-1234-pln-2", "revolut-current-eur"]


def test_error_rolls_back_all_changes():
    with pytest.raises(RuntimeError), transaction() as db:
        get_or_create_account(db, "revolut", "Current", "PLN")
        raise RuntimeError
    with transaction() as db:
        assert list_accounts(db) == []


@pytest.mark.parametrize("version", [0, 1, 3, 99])
def test_other_databases_are_rejected_unchanged(database, capsys, version):
    other = sqlite3.connect(database)
    other.execute("CREATE TABLE accounts (id INTEGER)")
    other.execute(f"PRAGMA user_version = {version}")
    other.commit()
    other.close()
    before = database.read_bytes()

    assert main(["accounts"]) == 1
    assert "set FINANCE_DB to a new file" in capsys.readouterr().err
    assert database.read_bytes() == before


def test_default_database_is_in_the_project_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("FINANCE_DB")
    monkeypatch.chdir(tmp_path)  # The current folder does not matter.
    assert database_path() == Path(__file__).resolve().parents[1] / "finance.db"


def test_default_database_is_never_in_an_installed_package(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("FINANCE_DB")
    monkeypatch.setattr(finance_db, "PROJECT", tmp_path)
    assert main(["accounts"]) == 1
    assert "--editable" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
