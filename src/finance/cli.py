"""Command-line interface."""
import argparse
import sqlite3
import sys

from finance.accounts import add_account, list_accounts
from finance.db import FinanceError, database_path, transaction


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="finance")
    commands = parser.add_subparsers(dest="command", required=True)
    account = commands.add_parser("account", help="manage accounts")
    actions = account.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="add an account")
    add.add_argument("name")
    add.add_argument("--currency", required=True, help="three-letter code, such as PLN")
    actions.add_parser("list", help="list accounts")
    args = parser.parse_args(argv)

    try:
        with transaction() as db:
            if args.action == "add":
                add_account(db, args.name, args.currency)
            accounts = list_accounts(db)
    except FinanceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (sqlite3.Error, OSError):
        print(f"Error: cannot use the database {database_path()}", file=sys.stderr)
        return 1

    for name, currency in accounts:
        print(f"{currency}  {name}")
    return 0
