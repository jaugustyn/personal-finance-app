"""Command-line interface."""
import argparse
import sqlite3
import sys
from pathlib import Path

from finance.accounts import list_accounts
from finance.db import FinanceError, database_path, transaction
from finance.operations import get_balance, import_file, list_operations


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="finance")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    import_ = commands.add_parser("import", help="import bank files")
    import_.add_argument("files", type=Path, nargs="+", metavar="FILE")
    import_.set_defaults(run=_import)

    accounts = commands.add_parser("accounts", help="list accounts")
    accounts.set_defaults(run=_accounts)

    operations = commands.add_parser("operations", help="list an account's operations")
    operations.add_argument("account")
    operations.set_defaults(run=_list_operations)

    balance = commands.add_parser("balance", help="check an account's balance")
    balance.add_argument("account")
    balance.set_defaults(run=_balance)
    return parser


def _import(args: argparse.Namespace) -> int:
    """Import each file separately, so one bad file does not affect the others."""
    exit_code = 0
    for file in args.files:
        try:
            with transaction() as db:
                result = import_file(db, file)
        except FinanceError as error:
            _print_error(f"{file.name}: {error}")
            exit_code = 1
            continue
        _print(file.name)
        for code, account in result.accounts.items():
            new = "  (new account)" if account.is_new else ""
            _print(f"  {code}: {account.added} added, {account.existing} already saved{new}")
        for reason, count in sorted(result.skipped.items()):
            _print(f"  skipped {count}: {reason}")
    return exit_code


def _accounts(_: argparse.Namespace) -> int:
    with transaction() as db:
        accounts = list_accounts(db)
    for code in accounts:
        _print(code)
    return 0


def _money(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}{abs(amount) // 100}.{abs(amount) % 100:02}"


def _list_operations(args: argparse.Namespace) -> int:
    with transaction() as db:
        operations = list_operations(db, args.account)
    for date, amount, counterparty, description in operations:
        _print(f"{date}  {_money(amount):>12}  {counterparty} | {description}")
    return 0


def _balance(args: argparse.Namespace) -> int:
    with transaction() as db:
        balance = get_balance(db, args.account)
    calculated = balance.start + balance.operations
    _print(f"Starting balance:  {_money(balance.start):>12}")
    _print(f"Operations:        {_money(balance.operations):>12}")
    _print(f"Calculated:        {_money(calculated):>12}")
    _print(f"Bank {balance.date}:   {_money(balance.bank):>12}")
    _print(f"Difference:        {_money(calculated - balance.bank):>12}")
    if calculated != balance.bank:
        _print("Warning: operations may be missing, repeated or in the wrong order.")
    return 0


def _print(line: str) -> None:
    # Text from a bank file must not be able to control the terminal.
    print("".join(char if char.isprintable() else "?" for char in line))


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.run(args)
    except FinanceError as error:
        _print_error(str(error))
    except (sqlite3.Error, OSError):
        _print_error(f"cannot use the database {database_path()}")
    return 1
