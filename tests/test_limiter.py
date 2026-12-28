import sys
import threading
import unittest

from stockroom.limiter import Limiter


class Clock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def make(rate=1, burst=5, now=0.0):
    clock = Clock(now)
    return Limiter(rate, burst, clock), clock


class TokenTests(unittest.TestCase):
    def test_new_key_starts_with_burst(self):
        limiter, _ = make()
        self.assertEqual(limiter.allow("a", 5), (True, 0))
        self.assertEqual(limiter.allow("a"), (False, 1.0))

    def test_keys_are_independent(self):
        limiter, _ = make()
        limiter.allow("a", 5)
        self.assertEqual(limiter.allow("b", 5), (True, 0))

    def test_tokens_return_at_rate(self):
        limiter, clock = make(rate=2)
        limiter.allow("a", 5)
        clock.now = 1.5
        self.assertEqual(limiter.allow("a", 3), (True, 0))
        self.assertFalse(limiter.allow("a")[0])

    def test_tokens_stop_at_burst(self):
        limiter, clock = make()
        limiter.allow("a", 1)
        clock.now = 100.0
        self.assertEqual(limiter.allow("a", 5), (True, 0))
        self.assertFalse(limiter.allow("a")[0])

    def test_refused_call_removes_nothing(self):
        limiter, _ = make()
        limiter.allow("a", 3)
        self.assertFalse(limiter.allow("a", 3)[0])
        self.assertEqual(limiter.allow("a", 2), (True, 0))


class RetryTests(unittest.TestCase):
    def test_call_at_retry_after_succeeds(self):
        for rate in (0.1, 0.3, 3, 7, 1000.7):
            for start in (0.0, 0.1, 12345.678, 1e9 + 0.3, -50.3):
                for cost in (0.1, 1, 2.7):
                    with self.subTest(rate=rate, start=start, cost=cost):
                        limiter, clock = make(rate, 3, start)
                        limiter.allow("a", 3)
                        allowed, wait = limiter.allow("a", cost)
                        self.assertFalse(allowed)
                        self.assertGreater(wait, 0)
                        clock.now += wait
                        self.assertEqual(limiter.allow("a", cost), (True, 0))

    def test_retry_after_is_not_late(self):
        limiter, clock = make(rate=2)
        limiter.allow("a", 5)
        self.assertEqual(limiter.allow("a", 3), (False, 1.5))
        clock.now = 1.49
        self.assertFalse(limiter.allow("a", 3)[0])


class ArgumentTests(unittest.TestCase):
    def test_cost_above_burst_never_succeeds(self):
        limiter, _ = make()
        self.assertEqual(limiter.allow("a", 6), (False, None))
        self.assertEqual(len(limiter), 0)
        self.assertEqual(limiter.allow("a", 5), (True, 0))

    def test_cost_not_above_zero(self):
        limiter, _ = make()
        for cost in (0, -1, float("nan")):
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                limiter.allow("a", cost)

    def test_rate_or_burst_not_above_zero(self):
        for bad in (0, -1, float("nan"), float("inf")):
            for rate, burst in ((bad, 1), (1, bad)):
                with self.subTest(rate=rate, burst=burst), self.assertRaises(ValueError):
                    Limiter(rate, burst, Clock())


class BackwardsClockTests(unittest.TestCase):
    def test_no_tokens_added_or_removed(self):
        limiter, clock = make(now=100.0)
        limiter.allow("a", 3)
        clock.now = 50.0
        self.assertEqual(limiter.allow("a", 2), (True, 0))
        self.assertFalse(limiter.allow("a")[0])
        clock.now = 100.0
        self.assertFalse(limiter.allow("a")[0])
        clock.now = 101.0
        self.assertEqual(limiter.allow("a"), (True, 0))

    def test_retry_after_covers_the_step_back(self):
        limiter, clock = make(now=100.0)
        limiter.allow("a", 5)
        clock.now = 90.0
        self.assertEqual(limiter.allow("a"), (False, 11.0))
        clock.now = 101.0
        self.assertEqual(limiter.allow("a"), (True, 0))

    def test_tokens_seen_by_refused_call_are_kept(self):
        limiter, clock = make()
        limiter.allow("a", 5)
        clock.now = 2.0
        self.assertFalse(limiter.allow("a", 3)[0])
        clock.now = 0.0
        self.assertEqual(limiter.allow("a", 2), (True, 0))


class MemoryTests(unittest.TestCase):
    def test_key_removed_when_full(self):
        limiter, clock = make()
        limiter.allow("a", 2)
        clock.now = 1.9
        self.assertEqual(len(limiter), 1)
        clock.now = 2.0
        self.assertEqual(len(limiter), 0)

    def test_used_key_stays_until_full(self):
        limiter, clock = make()
        limiter.allow("a")
        limiter.allow("a", 4)
        clock.now = 4.0
        self.assertEqual(len(limiter), 1)
        clock.now = 5.0
        self.assertEqual(len(limiter), 0)

    def test_new_key_call_removes_old_full_buckets(self):
        limiter, clock = make()
        for key in range(1000):
            limiter.allow(key)
        clock.now = 1.0
        limiter.allow("new")
        self.assertEqual(list(limiter._buckets), ["new"])
        self.assertEqual(len(limiter._expiry), 1)

    def test_one_expiry_entry_per_key(self):
        limiter, clock = make(rate=1, burst=100)
        for step in range(500):
            clock.now = step / 10
            limiter.allow("a")
        self.assertEqual(len(limiter._expiry), 1)

    def test_keys_need_not_be_orderable(self):
        limiter, _ = make()
        limiter.allow(1)
        limiter.allow("1")
        self.assertEqual(len(limiter), 2)


class ThreadTests(unittest.TestCase):
    def test_threads_never_overspend(self):
        limiter, _ = make(burst=500)
        results = []

        def work():
            for _ in range(200):
                results.append(limiter.allow("a")[0])

        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            threads = [threading.Thread(target=work) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        finally:
            sys.setswitchinterval(interval)
        self.assertEqual(len(results), 1600)
        self.assertEqual(sum(results), 500)


if __name__ == "__main__":
    unittest.main()
