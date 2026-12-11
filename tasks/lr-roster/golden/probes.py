"""Probes: fixed calls into shiftwise whose values are reported.

``run_probes()`` imports shiftwise afresh on every call (it drops any
``shiftwise`` modules already in ``sys.modules``), runs every probe and
returns ``{probe name: value}``.  A probe that raises is reported as
``"ERROR: <exception type>: <message>"``.  Running this file prints one
``name = value`` line per probe.
"""

import importlib
import os
import sys
from datetime import date, timedelta

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

METRO_HOLIDAYS = [
    {"name": "New Year's Day", "kind": "fixed", "month": 1, "day": 1},
    {"name": "Memorial Day", "kind": "weekday", "month": 5, "weekday": "mon", "n": -1},
    {"name": "Founders Day", "kind": "fixed", "month": 7, "day": 4},
    {"name": "Labour Day", "kind": "weekday", "month": 9, "weekday": "mon", "n": 1},
    {"name": "Remembrance Day", "kind": "fixed", "month": 11, "day": 11},
    {"name": "Thanksgiving", "kind": "weekday", "month": 11, "weekday": "thu", "n": 4},
    {"name": "Christmas Day", "kind": "fixed", "month": 12, "day": 25},
]

ALL_WEEK = {day: "00:00-24:00" for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}


def _emp(eid, roles, rate, seniority, **kw):
    raw = {"id": eid, "roles": roles, "rate": rate, "seniority": seniority, "availability": ALL_WEEK}
    raw.update(kw)
    return raw


def _shift(sid, day, time, role, site="north", headcount=1):
    return {"id": sid, "date": day, "time": time, "role": role, "site": site, "headcount": headcount}


def _days(first, count):
    start = date.fromisoformat(first)
    return [start + timedelta(days=i) for i in range(count)]


# ---------------------------------------------------------------- main data

MAIN_EMPLOYEES = [
    {"id": "E01", "name": "Ana Rivera", "roles": ["cashier", "supervisor"], "rate": "24.00", "seniority": 7},
    {"id": "E02", "name": "Ben Okafor", "roles": ["cashier", "stock"], "rate": "19.50", "seniority": 3,
     "contract": "part", "availability": {"mon": "06:00-24:00", "tue": "06:00-24:00", "wed": "06:00-24:00",
                                          "thu": "06:00-24:00", "fri": "06:00-24:00"}},
    {"id": "E03", "name": "Chloe Martin", "roles": ["stock", "forklift"], "rate": "22.00", "seniority": 5,
     "rates": {"forklift": "26.00"}},
    {"id": "E04", "name": "Dev Patel", "roles": ["forklift", "stock"], "rate": "23.00", "seniority": 2,
     "availability": {"mon": "20:00-08:00", "tue": "20:00-08:00", "wed": "20:00-08:00", "thu": "20:00-08:00",
                      "fri": "20:00-08:00", "sat": "20:00-08:00"}},
    {"id": "E05", "name": "Eva Novak", "roles": ["cashier"], "rate": "18.00", "seniority": 1, "contract": "casual",
     "birth_date": "2007-12-27"},
    {"id": "E06", "name": "Finn Doyle", "roles": ["cashier", "stock"], "rate": "16.50", "seniority": 0,
     "contract": "casual", "birth_date": "2008-03-01"},
    {"id": "E07", "name": "Gita Rao", "roles": ["supervisor", "cashier"], "rate": "25.00", "seniority": 7},
    {"id": "E08", "name": "Hugo Silva", "roles": ["stock"], "rate": "20.00", "seniority": 4, "contract": "part",
     "leave": ["2025-12-24", "2025-12-25", "2025-12-26"]},
    {"id": "E09", "name": "Ines Costa", "roles": ["forklift"], "rate": "24.50", "seniority": 6},
    {"id": "E10", "name": "Jon Berg", "roles": ["stock", "cashier"], "rate": "19.00", "seniority": 0},
    {"id": "E11", "name": "Kai Mori", "roles": ["cashier"], "rate": "18.50", "seniority": 2, "contract": "part",
     "availability": {"thu": "12:00-24:00", "fri": "12:00-24:00", "sat": "06:00-24:00", "sun": "06:00-24:00"}},
    {"id": "E12", "name": "Lena Fox", "roles": ["supervisor"], "rate": "27.00", "seniority": 9,
     "leave": ["2025-12-29", "2025-12-30", "2025-12-31", "2026-01-01", "2026-01-02"]},
    {"id": "E13", "name": "Mo Haddad", "roles": ["stock", "forklift"], "rate": "21.00", "seniority": 3,
     "contract": "casual", "availability": {"fri": "22:00-06:00", "sat": ["00:00-24:00"], "sun": "00:00-24:00"}},
    {"id": "E14", "name": "Nora Lind", "roles": ["cashier", "stock"], "rate": "20.50", "seniority": 5},
]


def _main_shifts():
    shifts = []
    for d in _days("2025-12-22", 14):
        tag = d.strftime("%m%d")
        wd = d.weekday()
        shifts.append(_shift(f"N{tag}-am", d.isoformat(), "07:00-15:00", "cashier", headcount=2))
        shifts.append(_shift(f"N{tag}-pm", d.isoformat(), "15:00-23:00", "cashier"))
        shifts.append(_shift(f"N{tag}-sup", d.isoformat(), "08:00-18:30", "supervisor"))
        if wd >= 4:
            shifts.append(_shift(f"N{tag}-mid", d.isoformat(), "16:00-22:00", "cashier"))
            shifts.append(_shift(f"N{tag}-late", d.isoformat(), "10:00-18:00", "cashier"))
        shifts.append(_shift(f"S{tag}-early", d.isoformat(), "05:00-13:30", "stock", site="south"))
        shifts.append(_shift(f"S{tag}-night", d.isoformat(), "22:00-06:00", "stock", site="south"))
        if wd < 5:
            shifts.append(_shift(f"S{tag}-fork", d.isoformat(), "06:00-17:00", "forklift", site="south"))
        if wd == 5:
            shifts.append(_shift(f"S{tag}-dawn", d.isoformat(), "00:00-08:00", "stock", site="south"))
    return shifts


MAIN = {"employees": MAIN_EMPLOYEES, "shifts": _main_shifts(), "holidays": METRO_HOLIDAYS}


def _fresh():
    for name in [m for m in sys.modules if m == "shiftwise" or m.startswith("shiftwise.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    return importlib.import_module("shiftwise")


def _load(data):
    from shiftwise.loader import load_dataset

    return load_dataset(data)


def _solve(data, preassigned=None):
    from shiftwise.solver.greedy import solve

    ds = _load(data)
    return ds, solve(ds, preassigned)


def _grid(ds, roster, shift_ids=None):
    out = []
    for s in ds.ordered_shifts():
        if shift_ids is None or s.id in shift_ids:
            out.append(f"{s.id}={'+'.join(roster.employees_on(s.id)) or '-'}")
    return " ".join(out)


# ---------------------------------------------------------------- probes


def probe_holiday_list():
    from shiftwise.holidays import HolidayCalendar, rule_from_dict

    cal = HolidayCalendar(rule_from_dict(r) for r in METRO_HOLIDAYS)
    return ",".join(d.isoformat() for d in cal.between(date(2025, 1, 1), date(2027, 12, 31)))


def probe_shift_minutes():
    from shiftwise.breaks import paid_minutes
    from shiftwise.clock import night_overlap_minutes
    from shiftwise.loader import shift_from_dict

    cells = []
    for i, time in enumerate(("09:00-15:00", "09:00-15:01", "05:00-11:00", "00:00-08:00", "21:00-07:00",
                              "08:00-18:00", "18:00-04:30", "03:30-14:00")):
        s = shift_from_dict(_shift(f"x{i}", "2025-12-23", time, "stock"))
        start, end = s.window()
        cells.append(f"{time}:{paid_minutes(s)}/{night_overlap_minutes(start, end)}")
    return " ".join(cells)


def probe_availability():
    from shiftwise.availability import is_available

    ds = _load({"employees": [e for e in MAIN_EMPLOYEES if e["id"] in ("E04", "E13", "E11")], "shifts": [
        _shift("a1", "2025-12-27", "00:00-08:00", "stock"),
        _shift("a2", "2025-12-27", "02:00-07:00", "stock"),
        _shift("a3", "2025-12-26", "22:00-06:00", "stock"),
        _shift("a4", "2025-12-23", "21:00-07:30", "stock"),
        _shift("a5", "2025-12-23", "05:00-09:00", "stock"),
        _shift("a6", "2025-12-28", "03:00-07:00", "stock"),
        _shift("a7", "2025-12-29", "01:00-05:00", "stock"),
        _shift("a8", "2025-12-26", "12:00-00:00", "cashier"),
        _shift("a9", "2025-12-27", "22:00-02:00", "cashier"),
    ], "holidays": []})
    out = []
    for emp_id in sorted(ds.employees):
        ok = [s.id for s in ds.ordered_shifts() if is_available(ds.employee(emp_id), s)]
        out.append(f"{emp_id}:{','.join(ok) or '-'}")
    return " ".join(out)


def probe_solve_rest():
    data = {
        "employees": [
            _emp("R1", ["cashier"], "20.00", 4),
            _emp("R2", ["cashier"], "20.00", 6),
            _emp("R3", ["cashier"], "20.00", 1),
        ],
        "shifts": [
            _shift("t1", "2025-03-03", "15:00-23:00", "cashier", headcount=2),
            _shift("t2", "2025-03-04", "10:00-18:00", "cashier", headcount=2),
            _shift("t3", "2025-03-04", "12:00-20:00", "cashier"),
            _shift("t4", "2025-03-05", "07:00-15:00", "cashier"),
            _shift("t5", "2025-03-05", "09:00-17:00", "cashier"),
            _shift("t6", "2025-03-06", "04:00-12:00", "cashier"),
            _shift("t7", "2025-03-06", "06:00-14:00", "cashier", headcount=2),
        ],
        "holidays": [],
    }
    ds, roster = _solve(data)
    return _grid(ds, roster) + " | unfilled=" + ",".join(f"{k}x{v}" for k, v in sorted(roster.unfilled.items()))


def probe_solve_streak():
    days = _days("2025-06-02", 12)
    data = {
        "employees": [
            _emp("S1", ["supervisor"], "26.00", 8),
            _emp("S2", ["supervisor"], "25.00", 5, leave=[d.isoformat() for d in days[:7]]),
            _emp("S3", ["supervisor"], "24.00", 2, contract="casual",
                 availability={"tue": "15:00-22:00", "wed": "15:00-22:00"}),
        ],
        "shifts": [_shift(f"d{i:02d}", d.isoformat(), "09:00-14:00", "supervisor") for i, d in enumerate(days)]
        + [_shift("x02", days[2].isoformat(), "15:00-20:00", "supervisor"),
           _shift("x08", days[8].isoformat(), "15:00-20:00", "supervisor")],
        "holidays": [],
    }
    ds, roster = _solve(data)
    return _grid(ds, roster) + " | unfilled=" + ",".join(sorted(roster.unfilled))


def probe_solve_newyear():
    days = _days("2025-12-29", 7)
    shifts = []
    for d in days:
        shifts.append(_shift(f"y{d.strftime('%m%d')}a", d.isoformat(), "08:00-14:00", "stock", headcount=2))
        shifts.append(_shift(f"y{d.strftime('%m%d')}b", d.isoformat(), "14:00-20:00", "stock"))
    data = {
        "employees": [
            _emp("Y1", ["stock"], "21.00", 5, contract="casual"),
            _emp("Y2", ["stock"], "21.00", 3, contract="casual"),
            _emp("Y3", ["stock"], "21.00", 1, contract="casual"),
            _emp("Y4", ["stock"], "21.00", 0, max_hours_week=17),
        ],
        "shifts": shifts,
        "holidays": [],
    }
    ds, roster = _solve(data)
    return _grid(ds, roster) + " | unfilled=" + ",".join(sorted(roster.unfilled))


def probe_solve_minors():
    data = {
        "employees": [
            _emp("M1", ["cashier"], "18.00", 3, birth_date="2007-12-27", contract="casual"),
            _emp("M2", ["cashier", "stock"], "16.50", 2, birth_date="2008-03-01", contract="casual"),
            _emp("M3", ["cashier", "stock"], "19.00", 0),
        ],
        "shifts": [
            _shift("k1", "2025-12-26", "16:00-22:30", "cashier"),
            _shift("k2", "2025-12-27", "15:00-23:00", "cashier"),
            _shift("k3", "2025-12-27", "05:30-12:00", "stock"),
            _shift("k4", "2025-12-28", "05:00-11:00", "stock"),
            _shift("k5", "2025-12-28", "14:00-21:30", "cashier"),
            _shift("k6", "2025-12-29", "06:00-12:00", "stock"),
        ],
        "holidays": [],
    }
    ds, roster = _solve(data)
    return _grid(ds, roster) + " | unfilled=" + ",".join(sorted(roster.unfilled))


def _pay_data():
    return {
        "employees": [
            _emp("P1", ["supervisor", "stock"], "24.00", 5, rates={"supervisor": "28.00"}),
            _emp("P2", ["stock"], "21.00", 3),
        ],
        "shifts": [
            _shift("m25", "2026-05-25", "07:00-17:45", "supervisor"),
            _shift("m26", "2026-05-26", "07:00-17:45", "supervisor"),
            _shift("m27", "2026-05-27", "07:00-17:30", "stock"),
            _shift("m28", "2026-05-28", "07:00-14:00", "stock"),
            _shift("m30", "2026-05-30", "08:00-19:00", "stock"),
            _shift("n29", "2026-05-29", "22:00-06:00", "stock"),
            _shift("n30", "2026-05-31", "18:00-04:00", "stock"),
            _shift("n31", "2026-06-02", "03:00-11:00", "stock"),
            _shift("j03", "2026-07-03", "09:00-17:00", "stock"),
            _shift("j05", "2026-07-05", "20:00-02:00", "stock"),
        ],
        "holidays": METRO_HOLIDAYS,
    }


def probe_payslip_memorial():
    from shiftwise.pay.payslip import payslip

    ds = _load(_pay_data())
    shifts = [ds.shift(s) for s in ("m25", "m26", "m27", "m28", "m30")]
    slip = payslip(ds.employee("P1"), shifts, ds.calendar, (2026, 22))
    parts = [f"{line.shift_id}:{line.amount}" for line in slip.lines]
    return " ".join(parts) + f" ot={slip.weekly_ot_minutes}m/{slip.weekly_ot} total={slip.total}"


def probe_payslip_nights():
    from shiftwise.pay.payslip import payslip

    ds = _load(_pay_data())
    out = []
    for key, ids in (((2026, 22), ("n29", "n30")), ((2026, 23), ("n31",)), ((2026, 27), ("j03", "j05"))):
        slip = payslip(ds.employee("P2"), [ds.shift(s) for s in ids], ds.calendar, key)
        out.extend(f"{line.shift_id}:{line.amount}" for line in slip.lines)
    return " ".join(out)


def probe_violations():
    from shiftwise.models import Roster
    from shiftwise.validate import validate_roster

    ds = _load({"employees": [e for e in MAIN_EMPLOYEES if e["id"] in ("E01", "E05", "E07", "E14")],
                "shifts": _main_shifts(), "holidays": METRO_HOLIDAYS})
    roster = Roster()
    plan = {
        "E01": ["N1222-sup", "N1223-sup", "N1224-sup", "N1225-sup", "N1226-sup", "N1227-sup", "N1228-sup"],
        "E05": ["N1226-mid", "N1227-pm", "N1229-am", "N1230-pm", "N1231-am"],
        "E07": ["N1229-pm", "N1230-late", "N1231-sup", "N0101-sup", "N0102-late", "N0103-sup", "N0104-sup"],
        "E14": ["N1222-pm", "N1223-late", "N1226-pm", "N1227-late", "N1228-am", "N1229-am", "N1230-am", "N1231-am", "N0101-am"],
    }
    for emp_id, shift_ids in plan.items():
        for sid in shift_ids:
            if sid in ds.shifts:
                roster.add(sid, emp_id)
    return " ".join(v.short() for v in validate_roster(ds, roster))


def probe_main_unfilled():
    ds, roster = _solve(MAIN)
    return ",".join(f"{k}x{v}" for k, v in sorted(roster.unfilled.items()))


def probe_main_payroll():
    from shiftwise.pay.payslip import payroll, payroll_total

    ds, roster = _solve(MAIN)
    out = []
    for key in ((2025, 52), (2026, 1)):
        out.append(f"{key[0]}-W{key[1]:02d}={payroll_total(payroll(ds, roster, key))}")
    return " ".join(out)


PROBES = {
    "holiday_list": probe_holiday_list,
    "shift_minutes": probe_shift_minutes,
    "availability": probe_availability,
    "solve_rest": probe_solve_rest,
    "solve_streak": probe_solve_streak,
    "solve_newyear": probe_solve_newyear,
    "solve_minors": probe_solve_minors,
    "payslip_memorial": probe_payslip_memorial,
    "payslip_nights": probe_payslip_nights,
    "violations": probe_violations,
    "main_unfilled": probe_main_unfilled,
    "main_payroll": probe_main_payroll,
}


def run_probes():
    _fresh()
    results = {}
    for name, fn in PROBES.items():
        try:
            results[name] = fn()
        except Exception as exc:  # reported, not raised: one probe must not hide the others
            results[name] = f"ERROR: {type(exc).__name__}: {exc}"
    return results


if __name__ == "__main__":
    for key, value in run_probes().items():
        print(f"{key} = {value}")
