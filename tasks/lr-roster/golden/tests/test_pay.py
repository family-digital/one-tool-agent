import unittest
from decimal import Decimal

from shiftwise.models import Roster
from shiftwise.pay.money import cents, per_minute
from shiftwise.pay.overtime import daily_overtime_minutes, weekly_overtime_minutes
from shiftwise.pay.payslip import pay_line, payroll, payroll_total, payslip
from shiftwise.pay.premiums import premium_minutes

from .support import calendar, dataset, emp, shift


class MoneyTests(unittest.TestCase):
    def test_cents_half_up(self):
        self.assertEqual(cents(Decimal("2.345")), Decimal("2.35"))

    def test_per_minute(self):
        self.assertEqual(per_minute(Decimal("18"), 90), Decimal("27"))


class PremiumTests(unittest.TestCase):
    def test_plain_day(self):
        self.assertEqual(premium_minutes(shift(), calendar()), {"holiday": 0, "sunday": 0, "night": 0})

    def test_weeknight(self):
        self.assertEqual(premium_minutes(shift(time="22:00-06:00"), calendar())["night"], 480)

    def test_sunday_day(self):
        self.assertEqual(premium_minutes(shift(day="2025-06-15"), calendar())["sunday"], 480)

    def test_holiday(self):
        self.assertEqual(premium_minutes(shift(day="2025-09-01"), calendar())["holiday"], 480)

    def test_sunday_night_not_stacked(self):
        mins = premium_minutes(shift(day="2025-06-15", time="20:00-23:30"), calendar())
        self.assertEqual(mins, {"holiday": 0, "sunday": 210, "night": 0})

    def test_saturday_into_sunday(self):
        mins = premium_minutes(shift(day="2025-06-14", time="20:00-02:00"), calendar())
        self.assertEqual(mins, {"holiday": 0, "sunday": 120, "night": 120})


class OvertimeTests(unittest.TestCase):
    def test_daily(self):
        self.assertEqual(daily_overtime_minutes(615), 15)
        self.assertEqual(daily_overtime_minutes(600), 0)

    def test_weekly(self):
        self.assertEqual(weekly_overtime_minutes([510] * 5, [0] * 5), 150)

    def test_weekly_under(self):
        self.assertEqual(weekly_overtime_minutes([450] * 5, [0] * 5), 0)


class PayslipTests(unittest.TestCase):
    def test_line(self):
        line = pay_line(emp(rate="20.00"), shift(), calendar())
        self.assertEqual((line.paid, line.amount), (450, Decimal("150.00")))

    def test_night_line(self):
        line = pay_line(emp(rate="20.00"), shift(time="22:00-06:00"), calendar())
        self.assertEqual(line.amount, Decimal("190.00"))

    def test_holiday_line(self):
        line = pay_line(emp(rate="20.00"), shift(day="2025-09-01"), calendar())
        self.assertEqual(line.amount, Decimal("310.00"))

    def test_role_rate(self):
        line = pay_line(emp(roles=("lead",), rate="20.00", rates={"lead": Decimal("30.00")}), shift(role="lead"), calendar())
        self.assertEqual(line.rate, Decimal("30.00"))

    def test_weekly_overtime(self):
        shifts = [shift(f"s{i}", day=f"2025-06-{9 + i:02d}", time="08:00-17:00") for i in range(5)]
        slip = payslip(emp(rate="20.00"), shifts, calendar(), (2025, 24))
        self.assertEqual((slip.weekly_ot_minutes, slip.weekly_ot, slip.total), (150, Decimal("25.00"), Decimal("875.00")))

    def test_only_that_week(self):
        shifts = [shift("a", day="2025-06-15"), shift("b", day="2025-06-16")]
        slip = payslip(emp(), shifts, calendar(), (2025, 24))
        self.assertEqual([l.shift_id for l in slip.lines], ["a"])

    def test_payroll(self):
        ds = dataset([{"id": "a", "roles": ["cashier"], "rate": "20"}, {"id": "b", "roles": ["cashier"], "rate": "10"}],
                     [{"id": "x", "date": "2025-06-10", "time": "09:00-17:00", "role": "cashier"}])
        slips = payroll(ds, Roster({"x": ["a"]}), (2025, 24))
        self.assertEqual(list(slips), ["a"])
        self.assertEqual(payroll_total(slips), Decimal("150.00"))

    def test_summary(self):
        slip = payslip(emp(rate="20.00"), [shift()], calendar(), (2025, 24))
        self.assertEqual(slip.summary(), "e1 2025-W24 shifts=1 paid=7.50h ot=0m total=150.00")
