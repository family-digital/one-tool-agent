import unittest
from decimal import Decimal

from shiftwise.errors import DataError
from shiftwise.loader import employee_from_dict, load_dataset, parse_availability, shift_from_dict


class EmployeeLoadTests(unittest.TestCase):
    def test_basic(self):
        e = employee_from_dict({"id": "e1", "roles": ["stock"], "rate": "19.5", "seniority": 3})
        self.assertEqual((e.hourly_rate, e.seniority, e.max_hours_week), (Decimal("19.5"), 3, 48))

    def test_contract_hours(self):
        self.assertEqual(employee_from_dict({"id": "e", "contract": "casual"}).max_hours_week, 24)

    def test_explicit_hours_win(self):
        self.assertEqual(employee_from_dict({"id": "e", "contract": "part", "max_hours_week": 20}).max_hours_week, 20)

    def test_unknown_contract(self):
        with self.assertRaises(DataError):
            employee_from_dict({"id": "e", "contract": "zero-hours"})

    def test_missing_id(self):
        with self.assertRaises(DataError):
            employee_from_dict({"roles": []})

    def test_missing_availability_means_always(self):
        self.assertIsNone(employee_from_dict({"id": "e"}).availability)

    def test_availability_lists(self):
        avail = parse_availability({"Mon": ["06:00-12:00", "18:00-24:00"], "sat": "22:00-06:00"}, "x")
        self.assertEqual(avail[0], [(360, 720), (1080, 1440)])
        self.assertEqual(avail[5], [(1320, 360)])
        self.assertEqual(avail[2], [])

    def test_unknown_weekday(self):
        with self.assertRaises(DataError):
            parse_availability({"funday": "06:00-12:00"}, "x")

    def test_role_rates(self):
        e = employee_from_dict({"id": "e", "rate": "20", "rates": {"lead": "25.5"}})
        self.assertEqual((e.rate_for("lead"), e.rate_for("stock")), (Decimal("25.5"), Decimal("20")))

    def test_leave(self):
        e = employee_from_dict({"id": "e", "leave": ["2025-06-10"]})
        self.assertEqual(len(e.leave), 1)


class ShiftLoadTests(unittest.TestCase):
    def test_basic(self):
        s = shift_from_dict({"id": "s", "date": "2025-06-10", "time": "22:00-06:00", "role": "stock"})
        self.assertEqual((s.start_min, s.end_min, s.scheduled_minutes, s.site), (1320, 360, 480, "main"))

    def test_headcount(self):
        with self.assertRaises(DataError):
            shift_from_dict({"id": "s", "date": "2025-06-10", "time": "08:00-12:00", "role": "x", "headcount": 0})

    def test_bad_time(self):
        with self.assertRaises(DataError):
            shift_from_dict({"id": "s", "date": "2025-06-10", "time": "08:00", "role": "x"})

    def test_label(self):
        s = shift_from_dict({"id": "s", "date": "2025-06-10", "time": "08:00-12:30", "role": "x"})
        self.assertEqual(s.label, "2025-06-10 08:00-12:30")

    def test_duplicates(self):
        with self.assertRaises(DataError):
            load_dataset({"employees": [{"id": "a"}, {"id": "a"}]})
        with self.assertRaises(DataError):
            load_dataset({"shifts": [{"id": "s", "date": "2025-06-10", "time": "08:00-12:00", "role": "x"}] * 2})
