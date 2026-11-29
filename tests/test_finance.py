import sqlite3

import pytest

from finance.accounts import add_account, list_accounts
from finance.cli import main
from finance.db import MIGRATIONS, transaction


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "finance.db"
    monkeypatch.setenv("FINANCE_DB", str(path))
    return path


def test_accounts_are_saved(capsys):
    assert main(["account", "add", "mBank", "--currency", "pln"]) == 0
    assert main(["account", "add", "Revolut EUR", "--currency", "EUR"]) == 0
    capsys.readouterr()

    assert main(["account", "list"]) == 0
    assert capsys.readouterr().out == "PLN  mBank\nEUR  Revolut EUR\n"


def test_duplicate_account_is_rejected():
    assert main(["account", "add", "mBank", "--currency", "PLN"]) == 0
    assert main(["account", "add", "MBANK", "--currency", "EUR"]) == 1
    with transaction() as db:
        assert list_accounts(db) == [("mBank", "PLN")]


def test_error_rolls_back_all_changes():
    with pytest.raises(RuntimeError), transaction() as db:
        add_account(db, "mBank", "PLN")
        raise RuntimeError
    with transaction() as db:
        assert list_accounts(db) == []


def test_unknown_database_is_not_changed(database):
    other = sqlite3.connect(database)
    other.execute("CREATE TABLE other (id INTEGER)")
    other.close()
    before = database.read_bytes()

    assert main(["account", "list"]) == 1
    assert database.read_bytes() == before


def test_older_database_is_upgraded_without_losing_data(database):
    old = sqlite3.connect(database)
    old.execute(MIGRATIONS[0][0])
    old.execute("INSERT INTO accounts (name, currency) VALUES ('mBank', 'PLN')")
    old.execute("PRAGMA user_version = 1")
    old.commit()
    old.close()

    with transaction() as db:
        assert list_accounts(db) == [("mBank", "PLN")]
        assert db.execute("SELECT * FROM operations").fetchall() == []
