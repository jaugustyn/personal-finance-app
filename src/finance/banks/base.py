"""What every bank must provide."""
from abc import ABC, abstractmethod

from finance.statement import Operation, Row


class Bank(ABC):
    """Reads CSV files from one bank. It never uses the database.

    To add a bank:
    1. Write a subclass in its own module in this package.
    2. Add it to BANKS in __init__.py.
    3. Add a made-up file and the expected operations to tests/test_banks.py.
    4. Import a real file and check that the balance difference is zero.

    Never put real bank data in the code or tests.
    """

    name: str
    headers: tuple[str, ...]  # Columns that identify this bank's files.
    one_account_per_file: bool = False  # Reject files with more than one account.

    @abstractmethod
    def parse(self, row: Row) -> list[Operation]:
        """Convert one row to operations.

        Operation.account must always be the same for the same account.

        Raise SkipRow if the row is correct but is not a completed operation.
        Raise ValueError if anything is unexpected: never guess. Do not put
        values from the file in error messages.
        """
