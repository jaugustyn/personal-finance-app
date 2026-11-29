"""Revolut CSV (English). One file can contain many currencies and products."""
from finance.banks.base import Bank
from finance.statement import Operation, Row, SkipRow, parse_amount, parse_date, parse_time


class Revolut(Bank):
    name = "revolut"
    headers = (
        "Type", "Product", "Completed Date", "Description", "Amount", "Fee", "Currency", "State",
        "Balance",
    )

    def parse(self, row: Row) -> list[Operation]:
        if row["State"].upper() != "COMPLETED":
            raise SkipRow("not completed")

        amount = parse_amount(row["Amount"])
        fee = parse_amount(row["Fee"])
        balance = parse_amount(row["Balance"])

        def operation(amount: int, description: str, balance: int | None) -> Operation:
            return Operation(
                date=parse_date(row["Completed Date"]),
                time=parse_time(row["Completed Date"]),
                amount=amount,
                currency=row["Currency"].upper(),
                counterparty=row["Description"],
                description=description,
                account=row["Product"],
                balance=balance,
            )

        # "Amount" does not include the fee, which is charged separately.
        # "Balance" includes both, so it belongs to the last operation.
        return [
            operation(amount, row["Type"], None if fee else balance),
            operation(-fee, f"Fee: {row['Type']}", balance),
        ]
