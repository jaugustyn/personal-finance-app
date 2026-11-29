"""Revolut CSV (English). One file can contain many currencies and products."""
from finance.statement import Operation, Row, SkipRow, parse_amount, parse_date

NAME = "revolut"
HEADERS = (
    "Type", "Product", "Completed Date", "Description", "Amount", "Fee", "Currency", "State",
)


def parse(row: Row) -> list[Operation]:
    if row["State"].upper() != "COMPLETED":
        raise SkipRow("not completed")

    def operation(amount: int, description: str) -> Operation:
        return Operation(
            date=parse_date(row["Completed Date"]),
            amount=amount,
            currency=row["Currency"].upper(),
            counterparty=row["Description"],
            description=description,
            product=row["Product"],
        )

    # "Amount" does not include the fee, which is charged separately.
    return [
        operation(parse_amount(row["Amount"]), row["Type"]),
        operation(-parse_amount(row["Fee"]), f"Fee: {row['Type']}"),
    ]
