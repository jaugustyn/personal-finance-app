# Personal Finance App

A reliable, local register of financial operations from different sources.
So far you can only add and list accounts. Importing operations comes next.

```bash
uv run finance account add "mBank" --currency PLN
uv run finance account list
```

The data is stored in `~/.finance/finance.db` and is not encrypted. Set
`FINANCE_DB` to use another file. To run the tests, use `uv run pytest`.
