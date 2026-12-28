import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from stockroom.store import Store
from stockroom.webhook import MAX_INT, Receiver, Rejected

SECRET = b"test-secret"
NOW = 1_000_000


def sign(body, t=NOW, secret=SECRET):
    return hmac.new(secret, str(t).encode() + b"." + body, hashlib.sha256).hexdigest()


def headers(body, t=NOW):
    return {"X-Signature": f"t={t},v1={sign(body, t)}"}


def event(**changes):
    data = {"id": "e1", "type": "stock.adjusted", "sku": "A1", "delta": -2}
    data.update(changes)
    return json.dumps({k: v for k, v in data.items() if v is not None}).encode()


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.addCleanup(self.store.db.close)
        self.store.put("A1", "Crate", 5, 500)
        self.receiver = Receiver(self.store, SECRET, lambda: NOW)

    def send(self, body, t=NOW):
        return self.receiver.receive(headers(body, t), body)

    def assert_rejected(self, body, head=None):
        with self.assertRaises(Rejected):
            self.receiver.receive(headers(body) if head is None else head, body)
        self.assertEqual(self.store.get("A1")["quantity"], 5)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM webhook_events").fetchone()[0], 0)

    def test_applies_delta(self):
        self.assertEqual(self.send(event()), "applied")
        self.assertEqual(self.store.get("A1")["quantity"], 3)

    def test_header_name_ignores_case(self):
        body = event()
        head = {"x-SIGNATURE": headers(body)["X-Signature"]}
        self.assertEqual(self.receiver.receive(head, body), "applied")

    def test_any_matching_v1_is_enough(self):
        body = event()
        for index, values in enumerate((["0" * 64, sign(body)], [sign(body), "0" * 64])):
            head = {"X-Signature": f"t={NOW}," + ",".join(f"v1={v}" for v in values)}
            self.assertEqual(self.receiver.receive(head, body), ["applied", "duplicate"][index])

    def test_compares_in_constant_time(self):
        with mock.patch("stockroom.webhook.hmac.compare_digest", wraps=hmac.compare_digest) as compare:
            self.send(event())
        compare.assert_called()

    def test_rejects_missing_or_bad_signature(self):
        body = event()
        good = sign(body)
        bad = [
            "",
            f"t={NOW}",
            f"v1={good}",
            f"t=abc,v1={good}",
            f"t=\u00b2,v1={good}",
            f"t={'9' * 5000},v1={good}",
            f"t={NOW},t={NOW},v1={good}",
            f"t={NOW},v1=\u00e9",
            f"t={NOW},v1={sign(body, secret=b'other')}",
            f"t={NOW + 1},v1={good}",
        ]
        self.assert_rejected(body, {})
        for value in bad:
            with self.subTest(value=value[:40]):
                self.assert_rejected(body, {"X-Signature": value})
        self.assert_rejected(event(delta=-3), headers(body))

    def test_tolerance_in_both_directions(self):
        for offset in (-301, 301):
            with self.subTest(offset=offset):
                self.assert_rejected(event(), headers(event(), NOW + offset))
        self.assertEqual(self.send(event(), NOW - 300), "applied")
        self.assertEqual(self.send(event(id="e2"), NOW + 300), "applied")

    def test_custom_tolerance(self):
        receiver = Receiver(self.store, SECRET, lambda: NOW, tolerance=10)
        with self.assertRaises(Rejected):
            receiver.receive(headers(event(), NOW - 11), event())

    def test_duplicate_is_applied_once(self):
        self.assertEqual(self.send(event()), "applied")
        self.assertEqual(self.send(event()), "duplicate")
        self.assertEqual(self.store.get("A1")["quantity"], 3)

    def test_duplicate_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "stock.db")
            first = Store(path)
            first.put("A1", "Crate", 5, 500)
            Receiver(first, SECRET, lambda: NOW).receive(headers(event()), event())
            first.db.close()
            second = Store(path)
            result = Receiver(second, SECRET, lambda: NOW).receive(headers(event()), event())
            self.assertEqual(result, "duplicate")
            self.assertEqual(second.get("A1")["quantity"], 3)
            second.db.close()

    def test_other_type_is_ignored(self):
        self.assertEqual(self.send(event(type="stock.counted", sku=None, delta=None)), "ignored")
        self.assertEqual(self.store.get("A1")["quantity"], 5)

    def test_rejected_event_can_be_delivered_again(self):
        for changes in ({"sku": "B2"}, {"delta": -6}):
            with self.subTest(changes=changes):
                self.assert_rejected(event(**changes))
        with self.assertRaises(Rejected):
            self.send(event(sku="B2"))
        self.store.put("B2", "Box", 2, 100)
        self.assertEqual(self.send(event(sku="B2")), "applied")

    def test_quantity_may_reach_zero(self):
        self.assertEqual(self.send(event(delta=-5)), "applied")
        self.assertEqual(self.store.get("A1")["quantity"], 0)

    def test_quantity_cannot_overflow(self):
        self.assert_rejected(event(delta=MAX_INT))

    def test_change_and_record_are_saved_together(self):
        self.store.db.execute(
            "CREATE TRIGGER fail BEFORE UPDATE ON items BEGIN SELECT RAISE(ABORT, 'boom'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.send(event())
        self.store.db.execute("DROP TRIGGER fail")
        self.assertEqual(self.send(event()), "applied")

    def test_bad_json_or_fields_raise_rejected(self):
        bodies = [
            b"",
            b"{",
            b"\xff",
            b"[]",
            b"null",
            b"[" * 100_000,
            b'{"delta": ' + b"9" * 5000 + b"}",
            event(id=None),
            event(type=None),
            event(sku=None),
            event(delta=None),
            event(id=1),
            event(id="\ud800"),
            event(sku=["A1"]),
            event(sku="\ud800"),
            event(delta="-2"),
            event(delta=1.5),
            event(delta=True),
            event(delta=2**70),
            event(delta=-(2**63)),
        ]
        for body in bodies:
            with self.subTest(body=body[:60]):
                self.assert_rejected(body)


if __name__ == "__main__":
    unittest.main()
