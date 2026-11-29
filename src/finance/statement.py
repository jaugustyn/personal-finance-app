"""Reading bank files. Nothing is guessed: unexpected data is an error."""
import csv
import io
import re
from dataclasses import dataclass
from datetime import date, time


@dataclass(frozen=True)
class Operation:
    date: str  # YYYY-MM-DD
    amount: int  # In hundredths, such as grosze. Negative means money out.
    currency: str
    counterparty: str
    description: str
    reference: str = ""
    product: str = ""  # Separates accounts that share one file.
    time: str | None = None  # HH:MM:SS
    balance: int | None = None  # After the operation, as reported by the bank.


class SkipRow(Exception):
    """The row is valid but is not an operation. The message says why."""


def column_key(name: str) -> str:
    """Ignore Polish letters, which some files contain in a broken form."""
    return re.sub("[^a-z0-9]", "", name.lower())


class Row:
    """A row whose values are found by column name."""

    def __init__(self, line: int, values: dict[str, str]) -> None:
        self.line = line
        self._values = values

    def __getitem__(self, column: str) -> str:
        return self._values[column_key(column)]

    def first(self, *columns: str) -> str:
        """Return the first non-empty value. The columns are optional."""
        values = (self._values.get(column_key(column), "") for column in columns)
        return next(filter(None, values), "")


def read_csv(content: bytes) -> tuple[set[str], list[Row]]:
    """Return the column keys and all non-empty rows."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1250")
    if "\ufffd" in text:
        # The original letters are lost. The damaged text would be saved, and
        # importing a correct file later would create duplicates.
        raise ValueError(
            "it has damaged characters. Download it again and import it without"
            " opening or saving it in another program"
        )
    header = text.partition("\n")[0]
    delimiter = max(";,\t", key=header.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)

    columns: list[str] = []
    for name in next(reader, []):
        # Number repeated columns: kwota, kwota2, kwota3...
        key, number = column_key(name), 2
        unique = key
        while unique in columns:
            unique, number = f"{key}{number}", number + 1
        columns.append(unique)

    rows = []
    for cells in reader:
        cells = [" ".join(cell.split()) for cell in cells]
        if not any(cells):
            continue
        if len(cells) < len(columns) or any(cells[len(columns):]):
            raise ValueError(f"line {reader.line_num}: wrong number of columns")
        rows.append(Row(reader.line_num, dict(zip(columns, cells, strict=False))))
    return set(columns), rows


def parse_date(text: str) -> str:
    day = text.partition(" ")[0]  # Ignore the time.
    for date_format in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return date.strptime(day, date_format).isoformat()
        except ValueError:
            pass
    raise ValueError("invalid date")


def parse_time(text: str) -> str:
    """Return the time from text such as '2026-04-01 12:30:00'."""
    try:
        return time.strptime(text.partition(" ")[2], "%H:%M:%S").isoformat()
    except ValueError:
        raise ValueError("invalid time") from None


def parse_amount(text: str) -> int:
    """Convert '-1 234,50' to -123450. Never round or use floats."""
    text = re.sub(r"\s", "", text).replace("−", "-").replace(",", ".")
    match = re.fullmatch(r"([+-]?)([0-9]+)(?:\.([0-9]{1,2}))?", text)
    if not match:
        raise ValueError("invalid amount")
    sign, whole, fraction = match.groups()
    amount = int(whole) * 100 + int((fraction or "").ljust(2, "0"))
    return -amount if sign == "-" else amount
