import argparse
import csv
import io
import json
import os
import sqlite3
import stat
import sys
import tempfile
import unicodedata

from stockroom.store import Store


def one_line(message):
    return " ".join(str(message).splitlines())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"{self.prog}: error: {one_line(message)}\n")


def build_parser():
    parser = Parser(prog="stockroom", allow_abbrev=False)
    add_command(parser.add_subparsers(dest="command", required=True))
    return parser


def add_command(commands):
    report = commands.add_parser("report", allow_abbrev=False)
    report.add_argument("database")
    report.add_argument("--format", choices=("json", "csv", "text"), default="text")
    report.add_argument("--below", type=int, metavar="N")
    report.add_argument("--output", metavar="FILE")
    report.set_defaults(run=run)


def money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def total_cents(items):
    return sum(item["quantity"] * item["price_cents"] for item in items)


def render_json(items):
    return json.dumps({"items": items, "total_value_cents": total_cents(items)}) + "\n"


def render_csv(items):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(("sku", "name", "quantity", "price"))
    for item in items:
        name = item["name"]
        if name.startswith(("=", "+", "-", "@")):
            name = "'" + name
        writer.writerow((item["sku"], name, item["quantity"], money(item["price_cents"])))
    return buffer.getvalue()


def printable(value):
    return "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in value)


def width(value):
    total = 0
    for c in value:
        if unicodedata.category(c) not in ("Mn", "Me", "Cf"):
            total += 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
    return total


def align(rows, left):
    widths = [max(width(cell) for cell in column) for column in zip(*rows)]
    lines = []
    for row in rows:
        cells = []
        for i, cell in enumerate(row):
            padding = " " * (widths[i] - width(cell))
            cells.append(cell + padding if i < left else padding + cell)
        lines.append("  ".join(cells))
    return lines


def render_text(items):
    rows = [("SKU", "NAME", "QUANTITY", "PRICE")]
    for item in items:
        rows.append((
            printable(item["sku"]),
            printable(item["name"]),
            str(item["quantity"]),
            money(item["price_cents"]),
        ))
    lines = align(rows, 2)
    lines.append(f"TOTAL VALUE {money(total_cents(items))}")
    return "\n".join(lines) + "\n"


RENDERERS = {"json": render_json, "csv": render_csv, "text": render_text}


def read_items(path):
    if not os.path.isfile(path):
        raise OSError(f"database not found: {path}")
    store = Store(os.path.abspath(path))
    try:
        return store.all()
    finally:
        store.db.close()


def write_atomic(path, data):
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        mask = os.umask(0)
        os.umask(mask)
        mode = 0o666 & ~mask
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".report-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    return run(build_parser().parse_args(argv))


def run(args):
    try:
        items = read_items(args.database)
        if args.below is not None:
            items = [item for item in items if item["quantity"] < args.below]
        data = RENDERERS[args.format](items).encode("utf-8")
        if args.output is None:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
        else:
            if os.path.exists(args.output) and os.path.samefile(args.output, args.database):
                raise OSError("output file is the database")
            write_atomic(args.output, data)
    except (OSError, sqlite3.Error, ValueError, TypeError) as error:
        print(f"stockroom: error: {one_line(error)}", file=sys.stderr)
        return 2
    return 0
