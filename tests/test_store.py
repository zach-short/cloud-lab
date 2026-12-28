import unittest

from stockroom.store import Store


class StoreTest(unittest.TestCase):
    def test_put_replaces_an_item(self):
        store = Store()
        store.put("A1", "Crate", 3, 500)
        store.put("A1", "Large crate", 4, 700)
        self.assertEqual(store.all(), [{"sku": "A1", "name": "Large crate", "quantity": 4, "price_cents": 700}])

    def test_get_returns_none_for_an_unknown_sku(self):
        self.assertIsNone(Store().get("missing"))
