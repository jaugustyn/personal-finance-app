"""Command-line interface."""
import argparse
import sqlite3
import sys
from pathlib import Path

from finance.accounts import add_account, list_accounts
from finance.db import FinanceError, database_path, transaction
from finance.operations import get_balance, import_file, list_operations


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="finance")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    account = commands.add_parser("account", help="manage accounts")
    actions = account.add_subparsers(required=True, metavar="COMMAND")
    add = actions.add_parser("add", help="add an account")
    add.add_argument("name")
    add.add_argument("--currency", required=True, help="three-letter code, such as PLN")
    add.set_defaults(run=_add_account)
    actions.add_parser("list", help="list accounts").set_defaults(run=_list_accounts)

    import_ = commands.add_parser("import", help="import a bank file into an account")
    import_.add_argument("file", type=Path)
    import_.add_argument("--account", required=True)
    import_.add_argument("--product", help="needed if a Revolut file has several products")
    import_.set_defaults(run=_import)

    operations = commands.add_parser("operations", help="list an account's operations")
    operations.add_argument("account")
    operations.set_defaults(run=_list_operations)

    balance = commands.add_parser("balance", help="check an account's balance")
    balance.add_argument("account")
    balance.set_defaults(run=_balance)
    return parser


def _add_account(db: sqlite3.Connection, args: argparse.Namespace) -> list[str]:
    add_account(db, args.name, args.currency)
    return _list_accounts(db, args)


def _list_accounts(db: sqlite3.Connection, _: argparse.Namespace) -> list[str]:
    return [f"{currency}  {name}" for name, currency in list_accounts(db)]


def _import(db: sqlite3.Connection, args: argparse.Namespace) -> list[str]:
    result = import_file(db, args.file, args.account, args.product)
    return [
        f"{result.source}: {result.added} added, {result.existing} already in the register",
        *(f"Skipped {count}: {reason}" for reason, count in sorted(result.skipped.items())),
    ]


def _money(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}{abs(amount) // 100}.{abs(amount) % 100:02}"


def _list_operations(db: sqlite3.Connection, args: argparse.Namespace) -> list[str]:
    lines = []
    for date, amount, counterparty, description in list_operations(db, args.account):
        lines.append(f"{date}  {_money(amount):>12}  {counterparty} | {description}")
    return lines


def _balance(db: sqlite3.Connection, args: argparse.Namespace) -> list[str]:
    balance = get_balance(db, args.account)
    calculated = balance.start + balance.operations
    lines = [
        f"Starting balance:  {_money(balance.start):>12}",
        f"Operations:        {_money(balance.operations):>12}",
        f"Calculated:        {_money(calculated):>12}",
        f"Bank {balance.date}:   {_money(balance.bank):>12}",
        f"Difference:        {_money(calculated - balance.bank):>12}",
    ]
    if calculated != balance.bank:
        lines.append("Warning: operations may be missing, repeated or in the wrong order.")
    return lines


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        with transaction() as db:
            lines = args.run(db, args)
    except FinanceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (sqlite3.Error, OSError):
        print(f"Error: cannot use the database {database_path()}", file=sys.stderr)
        return 1

    for line in lines:
        # Text from a bank file must not be able to control the terminal.
        print("".join(char if char.isprintable() else "?" for char in line))
    return 0
