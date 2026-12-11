import unittest
from datetime import datetime

from shiftwise.clock import (
    fmt_hhmm,
    minutes_between,
    night_overlap_minutes,
    overlap_minutes,
    parse_date,
    parse_hhmm,
    split_by_day,
    window,
)
from shiftwise.errors import DataError

from .support import d


class ClockTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_hhmm("07:30"), 450)

    def test_parse_2400_only_when_allowed(self):
        self.assertEqual(parse_hhmm("24:00", allow_2400=True), 1440)
        with self.assertRaises(DataError):
            parse_hhmm("24:00")

    def test_parse_rejects_garbage(self):
        for bad in ("7", "07:60", "25:00", "ab:cd"):
            with self.assertRaises(DataError):
                parse_hhmm(bad)

    def test_format(self):
        self.assertEqual(fmt_hhmm(1335), "22:15")

    def test_window_same_day(self):
        self.assertEqual(window(d("2025-06-10"), 540, 1020), (datetime(2025, 6, 10, 9), datetime(2025, 6, 10, 17)))

    def test_window_overnight(self):
        self.assertEqual(window(d("2025-06-10"), 1320, 360)[1], datetime(2025, 6, 11, 6))

    def test_window_end_equal_start_is_a_full_day(self):
        start, end = window(d("2025-06-10"), 480, 480)
        self.assertEqual(minutes_between(start, end), 1440)

    def test_overlap(self):
        a0, a1 = datetime(2025, 1, 1, 8), datetime(2025, 1, 1, 12)
        b0, b1 = datetime(2025, 1, 1, 11), datetime(2025, 1, 1, 15)
        self.assertEqual(overlap_minutes(a0, a1, b0, b1), 60)
        self.assertEqual(overlap_minutes(a0, a1, b1, b1), 0)

    def test_split_by_day(self):
        parts = split_by_day(datetime(2025, 1, 1, 20), datetime(2025, 1, 2, 4))
        self.assertEqual([(p[0].day, minutes_between(p[1], p[2])) for p in parts], [(1, 240), (2, 240)])

    def test_night_evening(self):
        self.assertEqual(night_overlap_minutes(datetime(2025, 1, 1, 20), datetime(2025, 1, 1, 23)), 60)

    def test_night_overnight(self):
        self.assertEqual(night_overlap_minutes(datetime(2025, 1, 1, 22), datetime(2025, 1, 2, 6)), 480)

    def test_night_day_shift(self):
        self.assertEqual(night_overlap_minutes(datetime(2025, 1, 1, 9), datetime(2025, 1, 1, 17)), 0)

    def test_night_two_nights(self):
        self.assertEqual(night_overlap_minutes(datetime(2025, 1, 1, 21), datetime(2025, 1, 2, 23)), 540)

    def test_parse_date(self):
        self.assertEqual(parse_date("2025-02-03"), d("2025-02-03"))
        with self.assertRaises(DataError):
            parse_date("03/02/2025")
