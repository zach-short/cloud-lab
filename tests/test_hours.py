import unittest

from stockroom.hours import is_open, merge


class HoursTest(unittest.TestCase):
    def test_merges_overlapping_windows(self):
        self.assertEqual(merge([(60, 120), (100, 200)]), [(60, 200)])

    def test_open_inside_a_window(self):
        self.assertTrue(is_open([(540, 1020)], 600))
