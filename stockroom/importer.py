import csv
import io
import re

COLUMNS = ("sku", "name", "quantity", "price")
LARGEST = 2**63 - 1


class ImportFailed(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(f"line {line}: {message}" for line, message in errors))
        self.errors = errors


def import_csv(store, text):
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    items = {}
    errors = []
    line = 1
    try:
        header = [cell.strip().lower() for cell in next(reader, [])]
        for column in COLUMNS:
            if column not in header:
                raise ValueError(f"missing column: {column}")
        indexes = [header.index(column) for column in COLUMNS]
        line = reader.line_num + 1
        for row in reader:
            if row and (len(row) > 1 or row[0].strip()):
                try:
                    sku, name, quantity, price_cents = _parse(row, indexes)
                    if sku in items:
                        quantity += items[sku][1]
                    if quantity > LARGEST:
                        raise ValueError("quantity is too large")
                    items[sku] = (name, quantity, price_cents)
                except ValueError as error:
                    errors.append((line, str(error)))
            line = reader.line_num + 1
    except csv.Error as error:
        errors.append((line, str(error)))
    if errors:
        raise ImportFailed(errors)
    with store.db:
        store.db.executemany(
            "INSERT INTO items VALUES (?, ?, ?, ?) ON CONFLICT(sku) DO UPDATE SET "
            "name = excluded.name, quantity = excluded.quantity, price_cents = excluded.price_cents",
            [(sku, *values) for sku, values in items.items()],
        )
    return len(items)


def _parse(row, indexes):
    if len(row) <= max(indexes):
        raise ValueError("row has too few fields")
    sku, name, quantity, price = (row[index].strip() for index in indexes)
    if not sku:
        raise ValueError("sku is empty")
    if not re.fullmatch(r"[0-9]+", quantity):
        raise ValueError(f"quantity is not a whole number: {quantity!r}")
    match = re.fullmatch(r"(?=\.?[0-9])([0-9]*)(?:\.([0-9]{0,2}))?", price)
    if not match:
        raise ValueError(f"price is not an amount with at most two decimal places: {price!r}")
    quantity = int(quantity)
    price_cents = int(match[1] or 0) * 100 + int((match[2] or "").ljust(2, "0"))
    if quantity > LARGEST:
        raise ValueError("quantity is too large")
    if price_cents > LARGEST:
        raise ValueError("price is too large")
    return sku, name, quantity, price_cents
