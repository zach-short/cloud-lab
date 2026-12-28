import csv
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from stockroom import report
from stockroom.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ReportTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = pathlib.Path(directory.name)
        self.db = self.dir / "stock.db"
        store = Store(self.db)
        store.put("B2", "Crème brûlée 箱", 10, 5)
        store.put("A1", "Crate", 3, 1250)
        store.db.close()

    def run_cli(self, *args, env=None):
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING" and not k.startswith("LC_")}
        environment.update({"LANG": "C", "LC_ALL": "C", **(env or {})})
        return subprocess.run(
            [sys.executable, "-m", "stockroom", *map(str, args)], cwd=ROOT, env=environment, capture_output=True
        )

    def report(self, *args, **kwargs):
        result = self.run_cli("report", self.db, *args, **kwargs)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return result.stdout.decode("utf-8")

    def assert_error(self, result):
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(len(result.stderr.splitlines()), 1)

    def add(self, sku, name, quantity=1, price=1):
        store = Store(self.db)
        store.put(sku, name, quantity, price)
        store.db.close()

    def test_text_is_the_default_with_aligned_columns_and_total(self):
        output = self.report()
        self.assertEqual(output, self.report("--format", "text"))
        lines = output.splitlines()
        self.assertEqual(lines[0].split(), ["SKU", "NAME", "QUANTITY", "PRICE"])
        self.assertTrue(lines[1].startswith("A1 ") and lines[1].endswith("12.50"))
        self.assertTrue(lines[2].startswith("B2 ") and lines[2].endswith("0.05"))
        self.assertEqual(len({report.width(line) for line in lines[:3]}), 1)
        self.assertEqual(lines[3], "TOTAL VALUE 38.00")

    def test_text_keeps_one_line_per_item(self):
        self.add("C3", "two\nlines")
        self.assertEqual(len(self.report().splitlines()), 5)

    def test_json_has_store_fields_and_total(self):
        data = json.loads(self.report("--format", "json"))
        store = Store(self.db)
        self.addCleanup(store.db.close)
        self.assertEqual(data, {"items": store.all(), "total_value_cents": 3800})

    def test_csv_header_crlf_and_prices(self):
        result = self.run_cli("report", self.db, "--format", "csv")
        self.assertEqual(
            result.stdout,
            "sku,name,quantity,price\r\nA1,Crate,3,12.50\r\nB2,Crème brûlée 箱,10,0.05\r\n".encode(),
        )

    def test_csv_guards_formula_names(self):
        names = ["=1+1", "+1", "-1", "@x"]
        for index, name in enumerate(names):
            self.add(f"Z{index}", name)
        rows = list(csv.reader(io.StringIO(self.report("--format", "csv"), newline="")))
        self.assertEqual([row[1] for row in rows[3:]], ["'" + name for name in names])

    def test_below_is_strict_and_limits_the_total(self):
        data = json.loads(self.report("--format", "json", "--below", "10"))
        self.assertEqual([item["sku"] for item in data["items"]], ["A1"])
        self.assertEqual(data["total_value_cents"], 3750)
        self.assertEqual(self.report("--below", "3").splitlines()[-1], "TOTAL VALUE 0.00")

    def test_output_writes_the_file_and_prints_nothing(self):
        target = self.dir / "out.csv"
        target.write_text("old")
        target.chmod(0o640)
        self.assertEqual(self.report("--format", "csv", "--output", target), "")
        self.assertTrue(target.read_bytes().startswith(b"sku,name,quantity,price\r\n"))
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)

    def test_failed_replace_keeps_the_old_file(self):
        target = self.dir / "out.txt"
        target.write_text("old")
        with mock.patch("os.replace", side_effect=OSError("boom")), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(report.main(["report", str(self.db), "--output", str(target)]), 2)
        self.assertEqual(target.read_text(), "old")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["out.txt", "stock.db"])

    def test_output_never_overwrites_the_database(self):
        before = self.db.read_bytes()
        self.assert_error(self.run_cli("report", self.db, "--output", self.db))
        self.assertEqual(self.db.read_bytes(), before)

    def test_unwritable_output_is_an_error(self):
        self.assert_error(self.run_cli("report", self.db, "--output", self.dir / "no" / "out"))

    def test_missing_database_is_not_created(self):
        missing = self.dir / "missing.db"
        target = self.dir / "out.txt"
        target.write_text("old")
        self.assert_error(self.run_cli("report", missing, "--output", target))
        self.assertFalse(missing.exists())
        self.assertEqual(target.read_text(), "old")

    def test_invalid_database_is_an_error(self):
        bad = self.dir / "bad.db"
        bad.write_text("not a database" * 100)
        self.assert_error(self.run_cli("report", bad))

    def test_bad_arguments(self):
        for args in (
            [],
            ["report"],
            ["nothing"],
            ["report", self.db, "--format", "xml"],
            ["report", self.db, "--below", "x"],
            ["report", self.db, "--bogus"],
            ["report", self.db, "--output"],
        ):
            with self.subTest(args=args):
                self.assert_error(self.run_cli(*args))

    def test_non_ascii_names_without_utf8_mode(self):
        env = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        for name in ("text", "csv", "json"):
            with self.subTest(format=name):
                self.report("--format", name, env=env)
