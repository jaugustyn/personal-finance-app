# Personal Finance App

A reliable, local register of financial operations from different sources.
It imports CSV files from Credit Agricole (in Polish) and Revolut (in English).

```bash
uv run finance account add "CA" --currency PLN
uv run finance account add "Revolut EUR" --currency EUR
uv run finance import ca.csv --account "CA"
uv run finance import revolut.csv --account "Revolut EUR"
uv run finance operations "CA"
uv run finance balance "Revolut EUR"
```

Each account has one currency and one bank as its source. An import adds only
operations in the account's currency, so import a Revolut file once for each
currency. If the file also has several products, choose one with `--product`.

You can import the same or overlapping files again without creating duplicates.
Export whole days. If two files each contain a different one of two identical
operations from the same day, only one is saved. An error in any row cancels the
whole import. Keep the original files, because their rows are not stored. Do not
open and save them in another program before importing: this can damage them.

`balance` works out the starting balance from the first bank balance, adds all
operations and compares the result with the last bank balance. A difference means that something is wrong. No difference does
not prove that everything is right: errors can cancel out, and operations before
the first or after the last one are not checked. With only one row from the bank
file, the difference is always zero.

To add a bank, write a module in `src/finance/banks` and add it to `PARSERS`.

The data is stored in `~/.finance/finance.db` and is not encrypted. Set
`FINANCE_DB` to use another file. To run the tests, use `uv run pytest`.
