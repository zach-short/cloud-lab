import os
import tempfile
import threading
import unittest

from stockroom.reservations import Expired, OutOfStock, Reservations
from stockroom.store import Store


class ReservationsTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.store = Store()
        self.addCleanup(self.store.db.close)
        self.store.put("A1", "Crate", 5, 500)
        self.holds = Reservations(self.store, lambda: self.now)

    def quantity(self):
        return self.store.get("A1")["quantity"]

    def test_reserve_returns_an_id_and_holds_the_quantity(self):
        hold = self.holds.reserve("A1", 2, 10)
        self.assertIsInstance(hold, str)
        self.assertNotEqual(hold, self.holds.reserve("A1", 1, 10))
        self.assertEqual(self.holds.available("A1"), 2)
        self.assertEqual(self.quantity(), 5)

    def test_unknown_sku(self):
        with self.assertRaises(KeyError):
            self.holds.reserve("missing", 1, 10)
        with self.assertRaises(KeyError):
            self.holds.available("missing")

    def test_rejects_bad_quantity_and_ttl(self):
        for quantity, ttl in ((0, 10), (-1, 10), (1, 0), (1, -1)):
            with self.assertRaises(ValueError):
                self.holds.reserve("A1", quantity, ttl)
        self.assertEqual(self.holds.available("A1"), 5)

    def test_out_of_stock(self):
        self.holds.reserve("A1", 4, 10)
        with self.assertRaises(OutOfStock):
            self.holds.reserve("A1", 2, 10)
        self.holds.reserve("A1", 1, 10)
        self.assertEqual(self.holds.available("A1"), 0)

    def test_hold_ends_at_its_expiry_time(self):
        self.holds.reserve("A1", 5, 10)
        self.now = 109.9
        self.assertEqual(self.holds.available("A1"), 0)
        self.now = 110.0
        self.assertEqual(self.holds.available("A1"), 5)
        self.holds.reserve("A1", 5, 10)

    def test_confirm_reduces_stock_once(self):
        hold = self.holds.reserve("A1", 2, 10)
        self.holds.confirm(hold)
        self.holds.confirm(hold)
        self.now = 200.0
        self.holds.confirm(hold)
        self.assertEqual(self.quantity(), 3)
        self.assertEqual(self.holds.available("A1"), 3)

    def test_confirm_expired_hold(self):
        hold = self.holds.reserve("A1", 2, 10)
        self.now = 110.0
        with self.assertRaises(Expired):
            self.holds.confirm(hold)
        self.holds.release(hold)
        with self.assertRaises(Expired):
            self.holds.confirm(hold)
        self.assertEqual(self.quantity(), 5)

    def test_unknown_id(self):
        with self.assertRaises(KeyError):
            self.holds.confirm("missing")
        with self.assertRaises(KeyError):
            self.holds.release("missing")

    def test_release_ends_a_hold_and_can_repeat(self):
        hold = self.holds.reserve("A1", 2, 10)
        self.holds.release(hold)
        self.holds.release(hold)
        self.assertEqual(self.holds.available("A1"), 5)
        with self.assertRaises(ValueError):
            self.holds.confirm(hold)
        self.assertEqual(self.quantity(), 5)

    def test_release_confirmed_hold(self):
        hold = self.holds.reserve("A1", 2, 10)
        self.holds.confirm(hold)
        with self.assertRaises(ValueError):
            self.holds.release(hold)

    def test_confirm_when_stock_was_lowered(self):
        hold = self.holds.reserve("A1", 5, 10)
        self.store.put("A1", "Crate", 1, 500)
        with self.assertRaises(OutOfStock):
            self.holds.confirm(hold)
        self.assertEqual(self.quantity(), 1)

    def test_second_object_sees_holds(self):
        hold = self.holds.reserve("A1", 2, 10)
        other = Reservations(self.store, lambda: self.now)
        self.assertEqual(other.available("A1"), 3)
        other.release(hold)
        self.assertEqual(self.holds.available("A1"), 5)


class ConcurrencyTest(unittest.TestCase):
    def test_threads_never_reserve_more_than_the_stock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "stock.db")
            store = Store(path)
            store.put("A1", "Crate", 5, 500)
            store.db.close()
            barrier = threading.Barrier(8)
            results = []

            def work():
                own = Store(path)
                holds = Reservations(own, lambda: 100.0)
                barrier.wait()
                for _ in range(5):
                    try:
                        holds.reserve("A1", 1, 10)
                        results.append("held")
                    except OutOfStock:
                        results.append("out")
                own.db.close()

            threads = [threading.Thread(target=work) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual((results.count("held"), results.count("out")), (5, 35))
