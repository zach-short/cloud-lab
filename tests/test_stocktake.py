import contextlib
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

from stockroom import stocktake
from stockroom.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[1]


class StocktakeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = pathlib.Path(directory.name)
        self.db = self.dir / "stock ?#1.db"
        self.put("A1", "Crate", 3, 1250)
        self.put("B2", "Crème 箱", 10, 5)
        self.put("C3", "Rope", 7, 199)
        self.put("D4", "Tape", 1, 100)

    def put(self, *item):
        store = Store(self.db)
        store.put(*item)
        store.db.close()

    def quantities(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return dict(db.execute("SELECT sku, quantity FROM items"))

    def file(self, content, name="count.csv"):
        path = self.dir / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def run_cli(self, *args, env=None):
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING" and not k.startswith("LC_")}
        environment.update({"LANG": "C", "LC_ALL": "C", **(env or {})})
        return subprocess.run(
            [sys.executable, "-m", "stockroom", *map(str, args)], cwd=ROOT, env=environment, capture_output=True
        )

    def ok(self, action, last, **kwargs):
        result = self.run_cli("stocktake", action, self.db, last, **kwargs)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return result.stdout.decode()

    def refused(self, *args):
        result = self.run_cli("stocktake", *args)
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        self.assertEqual(len(result.stderr.splitlines()), 1)
        return result.stderr.decode()

    def test_compare_shows_differences_worth_total_and_uncounted(self):
        before = self.db.read_bytes()
        lines = self.ok("compare", self.file("sku,counted\nC3,7\nB2,12\nA1,2\n")).splitlines()
        self.assertEqual(lines[0].split(), ["SKU", "NAME", "STOCK", "COUNTED", "DIFFERENCE", "WORTH"])
        self.assertEqual(lines[1].split(), ["A1", "Crate", "3", "2", "-1", "-12.50"])
        self.assertEqual(lines[2].split(), ["B2", "Crème", "箱", "10", "12", "+2", "0.10"])
        self.assertEqual(lines[3:6], ["TOTAL WORTH -12.40", "", "NOT COUNTED"])
        self.assertEqual([line.split() for line in lines[6:]], [["SKU", "NAME", "STOCK"], ["D4", "Tape", "1"]])
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual({path.name for path in self.dir.iterdir()}, {self.db.name, "count.csv"})

    def test_compare_without_differences(self):
        output = self.ok("compare", self.file("sku,counted\nA1,3\nB2,10\nC3,7\nD4,1\n"))
        self.assertEqual(
            output, "No counted item differs from the stock.\nTOTAL WORTH 0.00\n\nEvery item was counted.\n"
        )

    def test_approve_sets_counts_and_keeps_uncounted(self):
        output = self.ok("approve", self.file("sku,counted\nA1,0\nB2,12\nC3,7\n"))
        self.assertEqual(output, "Approved. Items counted: 3. Items corrected: 2.\n")
        self.assertEqual(self.quantities(), {"A1": 0, "B2": 12, "C3": 7, "D4": 1})

    def test_second_approval_keeps_later_stock(self):
        content = "sku,counted\nA1,5\n"
        self.ok("approve", self.file(content))
        self.put("A1", "Crate", 4, 1250)
        before = self.db.read_bytes()
        for name in ("count.csv", "copy.csv"):
            output = self.ok("approve", self.file(content, name))
            self.assertIn("already approved", output)
            self.assertIn("Nothing was changed", output)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(len(self.ok("history", "A1").splitlines()), 2)

    def test_approval_without_corrections_is_also_remembered(self):
        path = self.file("sku,counted\nA1,3\n")
        self.ok("approve", path)
        self.put("A1", "Crate", 9, 1250)
        self.assertIn("already approved", self.ok("approve", path))
        self.assertEqual(self.quantities()["A1"], 9)

    def test_concurrent_approvals_apply_once(self):
        results = []
        data = b"sku,counted\nA1,5\n"
        threads = [
            threading.Thread(target=lambda: results.append(stocktake.approve(self.db, data))) for _ in range(6)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(corrected for _, _, corrected in results), [0, 0, 0, 0, 0, 1])
        self.assertEqual(len(stocktake.history(self.db, "A1")), 1)

    def test_file_errors_name_the_line_and_change_nothing(self):
        before = self.db.read_bytes()
        for content, line in (
            ("sku,counted\nA1,5\nXX,1\n", 3),
            ("sku,counted\nA1,5\nB2,1\nA1,5\n", 4),
            ("sku,counted\nA1,5\n\nB2,-1\n", 4),
            ("sku,counted\r\nA1,5\r\nB2,1.5\r\n", 3),
            ("sku,counted\nA1,5\nB2,1.0\n", 3),
            ("sku,counted\nA1,5\nB2,\n", 3),
            ("sku,counted\nA1,5\nB2\n", 3),
            ("sku,counted\nA1,5\n,4\n", 3),
            ("sku,counted\nA1,5\nB2,1,000\n", 3),
            ("sku,counted\nA1,5\nB2,٣\n", 3),
            ("sku,counted\nA1,5\nB2,9223372036854775808\n", 3),
            ("sku,counted\nA1,5\nB2," + "9" * 5000 + "\n", 3),
            ('sku,counted\nA1,5\nB2,"4\n', 3),
            ('sku,counted,note\nA1,5,"two\nlines"\nXX,1,\n', 4),
            (b"sku,counted\nA1,5\nB2\xff,1\n", 3),
            ("sku,amount\nA1,5\n", 1),
            ("sku,counted,counted\nA1,5,6\n", 1),
            ("", 1),
        ):
            for action in ("compare", "approve"):
                with self.subTest(content=content[:50], action=action):
                    self.assertIn(f"line {line}: ", self.refused(action, self.db, self.file(content)))
                    self.assertEqual(self.db.read_bytes(), before)

    def test_every_error_is_named(self):
        message = self.refused("approve", self.db, self.file("sku,counted\nXX,1\nA1,2\nB2,-4\n"))
        self.assertIn("line 2: unknown item: 'XX'; line 4: counted is negative: '-4'", message)

    def test_spreadsheet_files_are_read(self):
        self.ok("approve", self.file("\ufeffNote,Counted, SKU \r\nshelf 1, 05 , A1 \r\n,,\r\n"))
        self.assertEqual(self.quantities()["A1"], 5)
        self.ok("approve", self.file("\ufeffsku,counted\r\nA1,6\r\n"))
        self.assertEqual(self.quantities()["A1"], 6)

    def test_a_file_saved_again_by_a_spreadsheet_is_the_same_file(self):
        self.ok("approve", self.file("sku,counted\nA1,5\n"))
        self.put("A1", "Crate", 2, 1250)
        self.assertIn("already approved", self.ok("approve", self.file('\ufeff"sku",counted,\r\n"A1",5,\r\n,,\r\n')))
        self.assertEqual(self.quantities()["A1"], 2)

    def test_a_new_count_with_equal_numbers_can_be_dated(self):
        self.ok("approve", self.file("sku,counted\nA1,5\n"))
        self.put("A1", "Crate", 2, 1250)
        self.ok("approve", self.file("sku,counted,date\nA1,5,2026-12-28\n"))
        self.assertEqual(self.quantities()["A1"], 5)

    def test_an_approved_file_with_a_broken_addition_is_refused(self):
        self.ok("approve", self.file("sku,counted\nA1,5\n"))
        self.assertIn("line 3: ", self.refused("approve", self.db, self.file('sku,counted\nA1,5\n"B2,1\n')))

    @unittest.skipUnless(os.path.exists("/dev/full"), "needs /dev/full")
    def test_output_failure_after_approval_is_not_a_refusal(self):
        for count, unbuffered in ((5, ""), (6, "1")):
            path = self.file(f"sku,counted\nA1,{count}\n")
            with self.subTest(unbuffered=unbuffered), open("/dev/full", "wb") as full:
                result = subprocess.run(
                    [sys.executable, "-m", "stockroom", "stocktake", "approve", str(self.db), str(path)],
                    cwd=ROOT,
                    env={**os.environ, "PYTHONUNBUFFERED": unbuffered},
                    stdout=full,
                    stderr=subprocess.PIPE,
                )
                self.assertEqual(result.returncode, 1)
                self.assertEqual(len(result.stderr.splitlines()), 1)
                self.assertIn(b"finished", result.stderr)
                self.assertEqual(self.quantities()["A1"], count)

    def test_compare_recovers_an_interrupted_write(self):
        script = (
            "import os, sqlite3, sys\n"
            "db = sqlite3.connect(sys.argv[1], isolation_level=None)\n"
            "db.execute('PRAGMA cache_size = 5')\n"
            "db.execute('BEGIN')\n"
            "db.execute('UPDATE items SET quantity = 99')\n"
            "db.executemany('INSERT INTO items VALUES (?, ?, 1, 1)', ((f'X{i}', 'x' * 500) for i in range(2000)))\n"
            "os._exit(0)\n"
        )
        subprocess.run([sys.executable, "-c", script, str(self.db)], check=True)
        self.assertTrue(pathlib.Path(f"{self.db}-journal").exists())
        self.assertIn("-1", self.ok("compare", self.file("sku,counted\nA1,2\n")))
        self.assertEqual(self.quantities()["A1"], 3)

    def test_history_shows_each_correction_in_order(self):
        start = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.ok("approve", self.file("sku,counted\nA1,5\nB2,10\n"))
        self.ok("approve", self.file("sku,counted\nA1,0\n"))
        lines = [line.split() for line in self.ok("history", "A1").splitlines()]
        self.assertEqual(lines[0], ["TIME", "OLD", "NEW"])
        self.assertEqual([line[1:] for line in lines[1:]], [["3", "5"], ["5", "0"]])
        for line in lines[1:]:
            self.assertTrue(start <= datetime.fromisoformat(line[0]) <= datetime.now(timezone.utc))
        self.assertEqual(self.ok("history", "B2"), "No corrections for B2.\n")

    def test_history_on_an_old_database_changes_nothing(self):
        before = self.db.read_bytes()
        self.assertEqual(self.ok("history", "A1"), "No corrections for A1.\n")
        self.assertIn("unknown item", self.refused("history", self.db, "XX"))
        self.assertEqual(self.db.read_bytes(), before)

    def test_non_ascii_sku_without_utf8_mode(self):
        self.put("É1", "Lamp", 1, 1)
        env = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        self.ok("approve", self.file("sku,counted\nÉ1,2\n"), env=env)
        self.assertEqual(self.ok("history", "É1", env=env).split()[-2:], ["1", "2"])

    def test_report_works_after_approval(self):
        self.ok("approve", self.file("sku,counted\nA1,1\n"))
        result = self.run_cli("report", self.db)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.decode().splitlines()[-1], "TOTAL VALUE 27.93")

    def test_missing_files_and_bad_arguments(self):
        count = self.file("sku,counted\nA1,1\n")
        missing = self.dir / "missing"
        for args in (
            (),
            ("compare",),
            ("approve", self.db),
            ("compare", self.db, missing),
            ("approve", self.db, missing),
            ("compare", missing, count),
            ("approve", missing, count),
            ("history", missing, "A1"),
            ("compare", count, count),
            ("approve", count, count),
        ):
            with self.subTest(args=args):
                self.refused(*args)
        self.assertFalse(missing.exists())

    def test_a_failed_write_rolls_everything_back(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute(
                "CREATE TRIGGER fail BEFORE UPDATE ON items WHEN new.sku = 'B2' BEGIN SELECT RAISE(ABORT, 'no'); END"
            )
            db.commit()
        before = self.db.read_bytes()
        self.refused("approve", self.db, self.file("sku,counted\nA1,1\nB2,1\n"))
        self.assertEqual(self.db.read_bytes(), before)
