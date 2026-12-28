import contextlib
import csv
import hashlib
import io
import json
import os
import pathlib
import re
import sqlite3
import sys
from datetime import datetime, timezone

from stockroom.report import align, money, one_line, printable

COLUMNS = ("sku", "counted")
LARGEST = 2**63 - 1
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS stocktakes (digest TEXT PRIMARY KEY, approved_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS stocktake_corrections ("
    "id INTEGER PRIMARY KEY, digest TEXT NOT NULL, sku TEXT NOT NULL, "
    "old_quantity INTEGER NOT NULL, new_quantity INTEGER NOT NULL, corrected_at TEXT NOT NULL)",
)


class BadCount(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(f"line {line}: {message}" for line, message in errors))
        self.errors = errors


def read_rows(data):
    try:
        text = data.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as error:
        line = len(re.findall(rb"\r\n|\r|\n", data[: error.start])) + 1
        return [], [(line, "text is not UTF-8")]
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    line = 1
    try:
        for row in reader:
            cells = [cell.strip() for cell in row]
            while cells and not cells[-1]:
                cells.pop()
            if cells or line == 1:
                rows.append((line, cells))
            line = reader.line_num + 1
    except csv.Error as error:
        return rows, [(line, str(error))]
    return rows, []


def parse_counts(rows, errors, known):
    if errors and not rows:
        raise BadCount(errors)
    header = [cell.lower() for cell in rows[0][1]] if rows else []
    for column in COLUMNS:
        if header.count(column) != 1:
            problem = "repeated" if column in header else "missing"
            raise BadCount([(1, f"{problem} column: {column}")])
    indexes = [header.index(column) for column in COLUMNS]
    counts = {}
    lines = {}
    found = []
    for line, row in rows[1:]:
        try:
            if len(row) > len(header):
                raise ValueError("row has too many fields")
            sku, counted = (row[index] if index < len(row) else "" for index in indexes)
            if not sku:
                raise ValueError("sku is empty")
            if sku in lines:
                raise ValueError(f"item {sku!r} is already on line {lines[sku]}")
            lines[sku] = line
            if sku not in known:
                raise ValueError(f"unknown item: {sku!r}")
            counts[sku] = _whole(counted)
        except ValueError as error:
            found.append((line, str(error)))
    if found or errors:
        raise BadCount(found + errors)
    return counts


def _whole(counted):
    if re.fullmatch(r"-[0-9]*\.?[0-9]+", counted):
        raise ValueError(f"counted is negative: {counted!r}")
    if not re.fullmatch(r"[0-9]+", counted):
        raise ValueError(f"counted is not a whole number: {counted!r}")
    digits = counted.lstrip("0") or "0"
    if len(digits) > len(str(LARGEST)) or int(digits) > LARGEST:
        raise ValueError("counted is too large")
    return int(digits)


@contextlib.contextmanager
def _open(path, query_only):
    if not os.path.isfile(path):
        raise OSError(f"database not found: {path}")
    db = sqlite3.connect(f"{pathlib.Path(path).absolute().as_uri()}?mode=rw", uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute(f"PRAGMA query_only = {query_only}")
        yield db
    finally:
        db.close()


def _stock(db):
    return {row["sku"]: dict(row) for row in db.execute("SELECT * FROM items ORDER BY sku")}


def compare(database, data):
    with _open(database, query_only=True) as db:
        stock = _stock(db)
    counts = parse_counts(*read_rows(data), stock)
    differences = [
        {**item, "counted": counts[sku], "difference": counts[sku] - item["quantity"]}
        for sku, item in stock.items()
        if sku in counts and counts[sku] != item["quantity"]
    ]
    return differences, [item for sku, item in stock.items() if sku not in counts]


def approve(database, data):
    rows, errors = read_rows(data)
    digest = hashlib.sha256(json.dumps([row for _, row in rows]).encode()).hexdigest()
    with _open(database, query_only=False) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for statement in SCHEMA:
            db.execute(statement)
        earlier = db.execute("SELECT approved_at FROM stocktakes WHERE digest = ?", (digest,)).fetchone()
        if earlier and not errors:
            return earlier["approved_at"], 0, 0
        stock = _stock(db)
        counts = parse_counts(rows, errors, stock)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        changes = [(sku, stock[sku]["quantity"], new) for sku, new in counts.items() if new != stock[sku]["quantity"]]
        db.execute("INSERT INTO stocktakes VALUES (?, ?)", (digest, now))
        db.executemany("UPDATE items SET quantity = ? WHERE sku = ?", [(new, sku) for sku, _, new in changes])
        db.executemany(
            "INSERT INTO stocktake_corrections (digest, sku, old_quantity, new_quantity, corrected_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [(digest, *change, now) for change in changes],
        )
    return None, len(counts), len(changes)


def history(database, sku):
    with _open(database, query_only=True) as db:
        rows = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'stocktake_corrections'").fetchone():
            rows = db.execute(
                "SELECT corrected_at, old_quantity, new_quantity FROM stocktake_corrections WHERE sku = ? ORDER BY id",
                (sku,),
            ).fetchall()
        if not rows and not db.execute("SELECT 1 FROM items WHERE sku = ?", (sku,)).fetchone():
            raise ValueError(f"unknown item: {sku!r}")
    return [dict(row) for row in rows]


def signed_money(cents):
    return ("-" if cents < 0 else "") + money(abs(cents))


def render_compare(differences, uncounted):
    lines = ["No counted item differs from the stock."]
    if differences:
        rows = [("SKU", "NAME", "STOCK", "COUNTED", "DIFFERENCE", "WORTH")]
        for item in differences:
            rows.append((
                printable(item["sku"]),
                printable(item["name"]),
                str(item["quantity"]),
                str(item["counted"]),
                f"{item['difference']:+d}",
                signed_money(item["difference"] * item["price_cents"]),
            ))
        lines = align(rows, 2)
    total = sum(item["difference"] * item["price_cents"] for item in differences)
    lines += [f"TOTAL WORTH {signed_money(total)}", ""]
    if uncounted:
        lines.append("NOT COUNTED")
        rows = [("SKU", "NAME", "STOCK")]
        rows += [(printable(item["sku"]), printable(item["name"]), str(item["quantity"])) for item in uncounted]
        lines += align(rows, 2)
    else:
        lines.append("Every item was counted.")
    return lines


def run_compare(args):
    return render_compare(*compare(args.database, pathlib.Path(args.file).read_bytes()))


def run_approve(args):
    earlier, counted, corrected = approve(args.database, pathlib.Path(args.file).read_bytes())
    if earlier:
        return [
            f"This file was already approved at {earlier}. Nothing was changed.",
            "If it is a new count, add a column with the date to the file and approve it again.",
        ]
    return [f"Approved. Items counted: {counted}. Items corrected: {corrected}."]


def run_history(args):
    sku = os.fsencode(args.sku).decode("utf-8")
    corrections = history(args.database, sku)
    if not corrections:
        return [f"No corrections for {printable(sku)}."]
    rows = [("TIME", "OLD", "NEW")]
    rows += [(row["corrected_at"], str(row["old_quantity"]), str(row["new_quantity"])) for row in corrections]
    return align(rows, 1)


def add_command(commands):
    stocktake = commands.add_parser("stocktake", allow_abbrev=False)
    actions = stocktake.add_subparsers(dest="action", required=True)
    for name, action, last in (
        ("compare", run_compare, "file"),
        ("approve", run_approve, "file"),
        ("history", run_history, "sku"),
    ):
        parser = actions.add_parser(name, allow_abbrev=False)
        parser.add_argument("database")
        parser.add_argument(last)
        parser.set_defaults(run=run, action=action)


def run(args):
    try:
        lines = args.action(args)
    except (OSError, sqlite3.Error, ValueError, TypeError) as error:
        print(f"stockroom: error: {one_line(error)}", file=sys.stderr)
        return 2
    try:
        sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except OSError as error:
        with open(os.devnull, "wb") as devnull:
            os.dup2(devnull.fileno(), sys.stdout.fileno())
        print(f"stockroom: finished, but could not show the result: {one_line(error)}", file=sys.stderr)
        return 1
    return 0
