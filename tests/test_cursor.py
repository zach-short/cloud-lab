import base64
import hashlib
import hmac
import string
import unittest
from unittest import mock

from stockroom.cursor import BadCursor, page
from stockroom.store import Store

SECRET = b"secret"
URL_SAFE = set(string.ascii_letters + string.digits + "-._~")


def make_store(quantities):
    store = Store()
    for sku, quantity in quantities.items():
        store.put(sku, f"Item {sku}", quantity, 100)
    return store


def walk(store, limit, sort):
    pages, after = [], None
    while True:
        items, after = page(store, SECRET, limit, after, sort)
        pages.append([item["sku"] for item in items])
        if after is None:
            return pages


class CursorTest(unittest.TestCase):
    def setUp(self):
        self.store = make_store({"C": 5, "A": 1, "E": 5, "B": 9, "D": 5})

    def test_pages_by_sku_by_default(self):
        items, after = page(self.store, SECRET, 2)
        self.assertEqual(items[0], {"sku": "A", "name": "Item A", "quantity": 1, "price_cents": 100})
        self.assertEqual([item["sku"] for item in items], ["A", "B"])
        self.assertIsNotNone(after)
        self.assertEqual(walk(self.store, 2, "sku"), [["A", "B"], ["C", "D"], ["E"]])

    def test_pages_by_quantity_descending_then_sku(self):
        self.assertEqual(walk(self.store, 2, "quantity"), [["B", "C"], ["D", "E"], ["A"]])
        self.assertEqual(walk(self.store, 1, "quantity"), [["B"], ["C"], ["D"], ["E"], ["A"]])

    def test_full_last_page_has_no_next_cursor(self):
        for sort in ("sku", "quantity"):
            self.assertIsNone(page(self.store, SECRET, 5, sort=sort)[1])

    def test_empty_store(self):
        self.assertEqual(page(Store(), SECRET, 10), ([], None))

    def test_nothing_remains_after_items_were_deleted(self):
        _, after = page(self.store, SECRET, 3)
        with self.store.db:
            self.store.db.execute("DELETE FROM items WHERE sku IN ('D', 'E')")
        self.assertEqual(page(self.store, SECRET, 3, after), ([], None))

    def test_rejects_other_sorts(self):
        for sort in ("price", "SKU", "", None, ["sku"]):
            with self.subTest(sort=sort), self.assertRaises(ValueError):
                page(self.store, SECRET, 2, sort=sort)

    def test_limit_bounds(self):
        self.assertEqual(len(page(self.store, SECRET, 1)[0]), 1)
        self.assertEqual(len(page(self.store, SECRET, 100)[0]), 5)
        for limit in (0, 101, -1, 1.5, "2", None, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                page(self.store, SECRET, limit)

    def test_continues_after_the_last_item_was_deleted(self):
        for sort, expected in (("sku", ["C", "D"]), ("quantity", ["D", "E"])):
            with self.subTest(sort=sort):
                store = make_store({"C": 5, "A": 1, "E": 5, "B": 9, "D": 5})
                items, after = page(store, SECRET, 2, sort=sort)
                with store.db:
                    store.db.execute("DELETE FROM items WHERE sku = ?", (items[-1]["sku"],))
                self.assertEqual([item["sku"] for item in page(store, SECRET, 2, after, sort)[0]], expected)

    def test_change_of_the_last_item_does_not_move_the_position(self):
        _, after = page(self.store, SECRET, 2, sort="quantity")
        self.store.put("C", "Item C", 0, 100)
        items, _ = page(self.store, SECRET, 2, after, "quantity")
        self.assertEqual([item["sku"] for item in items], ["D", "E"])

    def test_cursor_is_url_safe(self):
        store = make_store({"a b/?&=#%": 1, "é€": 1, "z" * 50: 1})
        for sort in ("sku", "quantity"):
            after = None
            for _ in range(2):
                _, after = page(store, SECRET, 1, after, sort)
                self.assertLessEqual(set(after), URL_SAFE)
            self.assertEqual(len(walk(store, 1, sort)), 3)

    def test_signature_is_hmac_sha256(self):
        _, after = page(self.store, SECRET, 2)
        body, signature = after.split(".")
        digest = hmac.new(SECRET, body.encode(), hashlib.sha256).digest()
        self.assertEqual(base64.urlsafe_b64decode(signature + "="), digest)

    def test_every_changed_character_is_rejected(self):
        _, after = page(self.store, SECRET, 2)
        for index, old in enumerate(after):
            for new in URL_SAFE - {old}:
                with self.assertRaises(BadCursor):
                    page(self.store, SECRET, 2, after[:index] + new + after[index + 1:])

    def test_malformed_cursors_are_rejected(self):
        _, after = page(self.store, SECRET, 2)
        for bad in ("", ".", "abc", after[:-1], after + "A", after + "=", "é.é", "\ud800", 5, after.encode()):
            with self.subTest(bad=bad), self.assertRaises(BadCursor):
                page(self.store, SECRET, 2, bad)

    def test_other_secret_is_rejected(self):
        _, after = page(self.store, SECRET, 2)
        with self.assertRaises(BadCursor):
            page(self.store, b"other", 2, after)

    def test_other_sort_is_rejected(self):
        for made, used in (("sku", "quantity"), ("quantity", "sku")):
            _, after = page(self.store, SECRET, 2, sort=made)
            with self.assertRaises(BadCursor):
                page(self.store, SECRET, 2, after, used)

    def test_bad_cursor_is_a_value_error(self):
        self.assertTrue(issubclass(BadCursor, ValueError))

    def test_signatures_are_compared_in_constant_time(self):
        _, after = page(self.store, SECRET, 2)
        with mock.patch("stockroom.cursor.hmac.compare_digest", wraps=hmac.compare_digest) as compare:
            page(self.store, SECRET, 2, after)
        compare.assert_called_once()


if __name__ == "__main__":
    unittest.main()
