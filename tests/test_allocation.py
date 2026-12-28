import unittest
from fractions import Fraction

from stockroom.allocation import allocate


class AllocationTest(unittest.TestCase):
    def test_splits_in_proportion(self):
        self.assertEqual(allocate(600, [1, 2, 3]), [100, 200, 300])

    def test_largest_remainder_gets_the_spare_cent(self):
        self.assertEqual(allocate(100, [1, 2]), [33, 67])
        self.assertEqual(allocate(10, [3, 3, 1]), [4, 4, 2])

    def test_tie_goes_to_the_earlier_position(self):
        self.assertEqual(allocate(100, [1, 1, 1]), [34, 33, 33])
        self.assertEqual(allocate(2, [1, 1, 1]), [1, 1, 0])

    def test_zero_weight_gets_zero(self):
        self.assertEqual(allocate(1, [0, 1, 1]), [0, 1, 0])

    def test_all_zero_or_empty_with_zero_total(self):
        self.assertEqual(allocate(0, [0, 0]), [0, 0])
        self.assertEqual(allocate(0, []), [])

    def test_all_zero_or_empty_with_nonzero_total(self):
        for total in (5, -5):
            for weights in ([0, 0], []):
                with self.assertRaises(ValueError):
                    allocate(total, weights)

    def test_negative_weight(self):
        for total, weights in ((10, [2, -1]), (0, [-1]), (0, [0, Fraction(-1, 2)])):
            with self.assertRaises(ValueError):
                allocate(total, weights)

    def test_refund_is_the_negative_of_the_charge(self):
        self.assertEqual(allocate(-100, [1, 1, 1]), [-34, -33, -33])
        self.assertEqual(allocate(-100, [1, 0, 2]), [-33, 0, -67])

    def test_fraction_weights(self):
        self.assertEqual(allocate(100, [Fraction(1, 3), Fraction(2, 3)]), [33, 67])
        self.assertEqual(allocate(10, [Fraction(1, 2), 1]), [3, 7])

    def test_exact_for_very_large_values(self):
        big = 10**40
        self.assertEqual(allocate(3 * big + 1, [big, big, big]), [big + 1, big, big])
        self.assertEqual(allocate(2 * big + 1, [big, big + 1]), [big, big + 1])

    def test_float_is_rejected(self):
        for total, weights in ((10, [1.0]), (0, [0.0]), (10, [1, 2.5]), (10, [-1.0]), (10.0, [1])):
            with self.assertRaises(TypeError):
                allocate(total, weights)

    def test_result_is_integers(self):
        result = allocate(7, [Fraction(1, 7), Fraction(2, 7)])
        self.assertTrue(all(type(share) is int for share in result))


if __name__ == "__main__":
    unittest.main()
