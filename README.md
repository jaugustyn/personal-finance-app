# Personal Finance App

A reliable, local register of financial operations from different sources.
It imports CSV files from Credit Agricole (in Polish) and Revolut (in English).

## Start

You need [uv](https://docs.astral.sh/uv/). Run these commands in the project folder:

```bash
uv tool install --editable .    # once, to use the "finance" command
finance import ca.csv revolut.csv
finance accounts
```

## Database

There is nothing to set up. The first `finance` command creates the SQLite
database `finance.db` in the project folder. It is always the same file, no
matter which folder you run the command in.

- **Back up:** when no `finance` command is running, use
  `cp -n finance.db finance-backup.db`. Then move the copy outside the project.
- **Start again:** rename `finance.db`, then import the original bank files.
  The next command creates a new database. Account codes changed with `rename`
  are not kept.
- **Use another file:** set its path, such as
  `export FINANCE_DB=~/finance-test.db`. To go back, run `unset FINANCE_DB`.

Git ignores the database, but `git clean -x` deletes it. It is not encrypted and
contains private data, including full account numbers, so do not share it.

## Use

```bash
finance rename revolut-current-pln rev-pln
finance operations rev-pln
finance balance                 # all accounts
finance balance ca              # one account
```

`operations` and `balance` also accept the beginning of an account code, if it
matches only one account. `rename` needs the full code.

Accounts are recognised from the files and created automatically. Each one has
one currency. Revolut accounts are identified by product, and Credit Agricole
accounts by the number in `Na rachunek`.

You can import the same or overlapping files again without creating duplicates.
Export whole days. If two files each contain a different one of two identical
operations from the same day, only one is saved. An error in any row cancels the
import of that file. Keep the original files, because their rows are not stored.
Do not open and save them in another program before importing: this can damage
them.

`balance` works out the starting balance from the first bank balance, adds all
operations and compares the result with the last bank balance. A difference
means that something is wrong. No difference does not prove that everything is
right: errors can cancel out, and operations before the first or after the last
one are not checked. With only one row from the bank file, the difference is
always zero.

## Development

Run `uv run pytest` and `uv run ruff check .`. The tests never use your database.
To add a bank, follow the steps in `src/finance/banks/base.py`.
