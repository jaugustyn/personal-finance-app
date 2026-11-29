"""Command-line interface."""
import argparse
import sqlite3
import sys
from pathlib import Path

from finance.accounts import find_account, list_accounts, rename_account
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

    rename = commands.add_parser("rename", help="change an account's code")
    rename.add_argument("old", help="full current code")
    rename.add_argument("new", help="new code, such as rev-pln")
    rename.set_defaults(run=_rename)

    operations = commands.add_parser("operations", help="list an account's operations")
    operations.add_argument("account", help="account code or its unique beginning")
    operations.set_defaults(run=_list_operations)

    balance = commands.add_parser("balance", help="check balances")
    balance.add_argument(
        "account", nargs="?", help="account code or its unique beginning; omit for all"
    )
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


def _rename(args: argparse.Namespace) -> int:
    with transaction() as db:
        rename_account(db, args.old, args.new)
    _print(f"{args.old} is now {args.new}")
    return 0


def _money(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}{abs(amount) // 100}.{abs(amount) % 100:02}"


def _list_operations(args: argparse.Namespace) -> int:
    with transaction() as db:
        operations = list_operations(db, find_account(db, args.account))
    for date, amount, counterparty, description in operations:
        _print(f"{date}  {_money(amount):>12}  {counterparty} | {description}")
    return 0


def _balance(args: argparse.Namespace) -> int:
    with transaction() as db:
        codes = [find_account(db, args.account)] if args.account else list_accounts(db)
        balances = {code: get_balance(db, code) for code in codes}

    if not args.account:
        width = max(map(len, codes), default=0)
        for code, balance in balances.items():
            if balance is None:
                text = f"{'unknown':>12}"
            else:
                text = f"{_money(balance.calculated):>12} {balance.currency}  {balance.date}"
                if balance.difference:
                    text += f"  Warning: difference {_money(balance.difference)}"
            _print(f"{code:<{width}}  {text}")
        return 0

    code, balance = balances.popitem()
    if balance is None:
        raise FinanceError("The balance is unknown: the last operation has no bank balance.")
    _print(f"{code} ({balance.currency})")
    _print(f"Starting balance:  {_money(balance.start):>12}")
    _print(f"Operations:        {_money(balance.operations):>12}")
    _print(f"Calculated:        {_money(balance.calculated):>12}")
    _print(f"Bank {balance.date}:   {_money(balance.bank):>12}")
    _print(f"Difference:        {_money(balance.difference):>12}")
    if balance.difference:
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
