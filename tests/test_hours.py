import unittest

from stockroom.hours import is_open, merge


class HoursTest(unittest.TestCase):
    def test_merges_overlapping_windows(self):
        self.assertEqual(merge([(60, 120), (100, 200)]), [(60, 200)])

    def test_open_inside_a_window(self):
        self.assertTrue(is_open([(540, 1020)], 600))

    def test_returns_sorted_windows(self):
        self.assertEqual(merge([(300, 400), (60, 120)]), [(60, 120), (300, 400)])

    def test_merges_touching_windows(self):
        self.assertEqual(merge([(60, 120), (120, 200)]), [(60, 200)])

    def test_contained_window_does_not_shorten(self):
        self.assertEqual(merge([(60, 300), (100, 200)]), [(60, 300)])

    def test_end_is_exclusive(self):
        self.assertTrue(is_open([(540, 1020)], 540))
        self.assertFalse(is_open([(540, 1020)], 1020))

    def test_splits_window_crossing_midnight(self):
        self.assertEqual(merge([(1320, 120)]), [(0, 120), (1320, 1440)])

    def test_window_ending_at_minute_zero_has_no_empty_part(self):
        self.assertEqual(merge([(1320, 0)]), [(1320, 1440)])

    def test_open_across_midnight(self):
        self.assertTrue(is_open([(1320, 120)], 0))
        self.assertTrue(is_open([(1320, 120)], 1439))
        self.assertFalse(is_open([(1320, 120)], 120))

    def test_equal_start_and_end_is_open_all_day(self):
        for minute in (0, 600, 1439):
            self.assertEqual(merge([(minute, minute)]), [(0, 1440)])

    def test_any_integer_minute_uses_minute_of_day(self):
        self.assertTrue(is_open([(0, 60)], 1440))
        self.assertFalse(is_open([(0, 60)], 1500))
        self.assertTrue(is_open([(1380, 1440)], -1))

    def test_rejects_start_out_of_range(self):
        for start in (-1, 1440):
            with self.assertRaises(ValueError):
                merge([(start, 100)])
            with self.assertRaises(ValueError):
                is_open([(start, 100)], 0)

    def test_rejects_end_out_of_range(self):
        for end in (-1, 1441):
            with self.assertRaises(ValueError):
                merge([(100, end)])
            with self.assertRaises(ValueError):
                is_open([(100, end)], 0)

    def test_accepts_range_limits(self):
        self.assertEqual(merge([(1439, 1440)]), [(1439, 1440)])
        self.assertEqual(merge([(0, 1440)]), [(0, 1440)])

    def test_does_not_change_input(self):
        windows = [(1320, 120), (60, 200)]
        merge(windows)
        is_open(windows, 0)
        self.assertEqual(windows, [(1320, 120), (60, 200)])
