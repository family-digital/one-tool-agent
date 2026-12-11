import unittest
from datetime import datetime

from shiftwise.errors import DataError
from shiftwise.models import Roster
from shiftwise.openboard import board_lines, open_board
from shiftwise.timeclock import Punch, check_punch, parse_punch, punch_exceptions, round_punch, worked_minutes

from .support import dataset, shift

EMPLOYEES = [
    {"id": "a1", "roles": ["cashier"], "rate": "20.00", "seniority": 2},
    {"id": "b2", "roles": ["cashier"], "rate": "21.00", "seniority": 5},
    {"id": "c3", "roles": ["stock"], "rate": "19.00"},
]
SHIFTS = [
    {"id": "s1", "date": "2025-06-10", "time": "09:00-17:00", "role": "cashier"},
    {"id": "s2", "date": "2025-06-10", "time": "12:00-20:00", "role": "cashier", "headcount": 2},
    {"id": "s3", "date": "2025-06-11", "time": "22:00-06:00", "role": "stock"},
]


def dt(text):
    return datetime.fromisoformat(text)


class RoundingTests(unittest.TestCase):
    def test_nearest_quarter(self):
        self.assertEqual(round_punch(dt("2025-06-10 08:52")), dt("2025-06-10 08:45"))
        self.assertEqual(round_punch(dt("2025-06-10 08:53")), dt("2025-06-10 09:00"))
        self.assertEqual(round_punch(dt("2025-06-10 09:07")), dt("2025-06-10 09:00"))
        self.assertEqual(round_punch(dt("2025-06-10 09:08")), dt("2025-06-10 09:15"))

    def test_seconds_count(self):
        self.assertEqual(round_punch(dt("2025-06-10 09:07:30")), dt("2025-06-10 09:15"))

    def test_past_midnight(self):
        self.assertEqual(round_punch(dt("2025-06-10 23:58")), dt("2025-06-11 00:00"))


class PunchTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset(EMPLOYEES, SHIFTS)
        self.roster = Roster({"s1": ["a1"], "s2": ["b2"], "s3": ["c3"]})

    def test_parse(self):
        p = parse_punch({"employee": "a1", "shift": "s1", "in": "2025-06-10T08:58", "out": "2025-06-10T17:02"})
        self.assertEqual(p.clock_in, dt("2025-06-10 08:58"))

    def test_parse_errors(self):
        with self.assertRaises(DataError):
            parse_punch({"employee": "a1", "shift": "s1", "in": "2025-06-10T08:58"})
        with self.assertRaises(DataError):
            parse_punch({"employee": "a1", "shift": "s1", "in": "2025-06-10T18:00", "out": "2025-06-10T17:00"})

    def test_on_time(self):
        p = Punch("a1", "s1", dt("2025-06-10 09:04"), dt("2025-06-10 16:56"))
        self.assertEqual(check_punch(self.ds, p), check_punch(self.ds, p).__class__(0, 0, 480))

    def test_late_and_early(self):
        p = Punch("a1", "s1", dt("2025-06-10 09:23"), dt("2025-06-10 16:37"))
        result = check_punch(self.ds, p)
        self.assertEqual((result.late, result.early, result.worked), (30, 30, 420))

    def test_overnight(self):
        p = Punch("c3", "s3", dt("2025-06-11 22:10"), dt("2025-06-12 06:01"))
        self.assertEqual(check_punch(self.ds, p).late, 15)

    def test_exceptions(self):
        punches = [
            Punch("a1", "s1", dt("2025-06-10 09:23"), dt("2025-06-10 17:00")),
            Punch("c3", "s1", dt("2025-06-10 09:00"), dt("2025-06-10 17:00")),
            Punch("c3", "s3", dt("2025-06-11 22:00"), dt("2025-06-12 05:30")),
        ]
        self.assertEqual(punch_exceptions(self.ds, self.roster, punches), [
            "a1 s1 late 30",
            "b2 s2 missing punch",
            "c3 s1 unrostered punch",
            "c3 s3 early 30",
        ])

    def test_worked(self):
        punches = [Punch("a1", "s1", dt("2025-06-10 09:23"), dt("2025-06-10 17:00")),
                   Punch("b2", "s2", dt("2025-06-10 11:55"), dt("2025-06-10 20:05"))]
        self.assertEqual(worked_minutes(self.ds, self.roster, punches), {"a1": 450, "b2": 480})


class OpenBoardTests(unittest.TestCase):
    def test_board(self):
        ds = dataset(EMPLOYEES, SHIFTS)
        roster = Roster({"s1": ["a1"], "s2": ["b2"]})
        board = open_board(ds, roster)
        self.assertEqual(board, {"s2": [], "s3": ["c3"]})
        self.assertEqual(board_lines(board), ["s2: (nobody)", "s3: c3"])

    def test_ranked(self):
        ds = dataset(EMPLOYEES, SHIFTS)
        board = open_board(ds, Roster())
        self.assertEqual(board["s1"], ["b2", "a1"])
