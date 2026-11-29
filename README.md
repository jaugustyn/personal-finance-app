# Personal Finance App

A reliable, local register of financial operations from different sources.
It imports CSV files from Credit Agricole (in Polish) and Revolut (in English).

```bash
uv tool install --editable .          # once, to use "finance" without "uv run"

finance import ca.csv revolut.csv
finance accounts
finance rename revolut-current-pln rev-pln
finance operations rev-pln
finance balance                       # all accounts
finance balance ca                    # one account
```

`operations` and `balance` also accept the beginning of an account code, if it
matches only one account. `rename` needs the full code.

Accounts are recognised from the files and created automatically. Each one has
one currency. Revolut accounts are identified by product, and Credit Agricole
accounts by the number in `Na rachunek`, which is saved in the database.

You can import the same or overlapping files again without creating duplicates.
Export whole days. If two files each contain a different one of two identical
operations from the same day, only one is saved. An error in any row cancels the
import of that file. Keep the original files, because their rows are not stored. Do not
open and save them in another program before importing: this can damage them.

`balance` works out the starting balance from the first bank balance, adds all
operations and compares the result with the last bank balance. A difference means that something is wrong. No difference does
not prove that everything is right: errors can cancel out, and operations before
the first or after the last one are not checked. With only one row from the bank
file, the difference is always zero.

To add a bank, follow the steps in `src/finance/banks/base.py`.

The data is stored in `~/.finance/finance.db` and is not encrypted. Set
`FINANCE_DB` to use another file. To run the tests, use `uv run pytest`.
