"""Writes data/ for lb-payroll from scratch: SPEC.md, examples/, cases/.

Deterministic: every random choice comes from random.Random seeded per employee.
Example registers come from solution.py, which is checked independently (check_ref.py).
"""
import datetime
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

D = datetime.date
FIRST_DAY = S.PERIODS[0].start
LAST_DAY = S.PERIODS[-1].end
EMP_COLS = ["id", "name", "pay_type", "rate", "hired", "terminated", "filing", "allowances", "pension_pct",
            "health", "union", "local", "sick_bal", "vac_bal"]


def emp(id, name, pay_type, rate, hired, terminated="", filing="SINGLE", allowances=0, pension_pct="0",
        health="NONE", union="N", local="N", sick_bal="0.00", vac_bal="0.00", pattern=None, seed=0, **kw):
    return {"id": id, "name": name, "pay_type": pay_type, "rate": rate, "hired": hired, "terminated": terminated,
            "filing": filing, "allowances": str(allowances), "pension_pct": pension_pct, "health": health,
            "union": union, "local": local, "sick_bal": sick_bal, "vac_bal": vac_bal, "pattern": pattern,
            "seed": seed, "opts": kw}


def employed(e, d):
    h = D.fromisoformat(e["hired"])
    t = D.fromisoformat(e["terminated"]) if e["terminated"] else None
    return h <= d and (t is None or d <= t)


def days():
    d = FIRST_DAY
    while d <= LAST_DAY:
        yield d
        d += datetime.timedelta(days=1)


DAY_SHIFTS = [("08:00", "16:30", 70), ("07:00", "18:30", 12), ("08:00", "12:00", 6), ("06:00", "19:15", 4),
              ("09:00", "15:00", 4), ("07:30", "17:45", 4)]
NIGHT_SHIFTS = [("22:00", "06:30", 60), ("21:00", "07:30", 12), ("20:00", "02:00", 8), ("23:30", "08:00", 10),
                ("19:00", "07:15", 5), ("05:00", "14:00", 5)]
PART_SHIFTS = [("10:00", "14:00", 50), ("12:00", "18:15", 30), ("16:00", "22:30", 20)]


def pick(r, table):
    tot = sum(w for _, _, w in table)
    x = r.uniform(0, tot)
    for a, b, w in table:
        x -= w
        if x <= 0:
            return a, b
    return table[-1][0], table[-1][1]


def shift_bounds(d, a, b):
    start = datetime.datetime.combine(d, datetime.time(int(a[:2]), int(a[3:])))
    end = datetime.datetime.combine(d, datetime.time(int(b[:2]), int(b[3:])))
    if end <= start:
        end += datetime.timedelta(days=1)
    return start, end


def timesheet(e):
    """Generate timesheet rows for one employee according to its pattern."""
    r = random.Random(e["seed"])
    o = e["opts"]
    rows = []
    pat = e["pattern"]
    if pat is None:
        return rows
    vac_weeks = set(o.get("vac_weeks", []))
    sick_rate = o.get("sick_rate", 0.02)
    work_holidays = o.get("work_holidays", 0.2)
    seven_rate = o.get("seven_rate", 0.0)
    sat_rate = o.get("sat_rate", 0.15)
    week_is_seven = {}
    extra = o.get("extra_rows", [])
    extra_dates = {x[0] for x in extra}
    last_end = None  # absolute end of the previous shift, to keep shifts from overlapping
    for d in days():
        if not employed(e, d) or d.isoformat() in extra_dates:
            continue
        wk = (d - FIRST_DAY).days // 7
        if wk not in week_is_seven:
            week_is_seven[wk] = r.random() < seven_rate
        seven = week_is_seven[wk]
        wd = d.weekday()
        if e["pay_type"] == "SALARIED":
            if wd >= 5:
                continue
            if wk in vac_weeks:
                rows.append((d, "VAC", "", "", "8"))
            elif r.random() < sick_rate:
                rows.append((d, "SICK", "", "", r.choice(["8", "8", "4", "2.5"])))
            elif r.random() < o.get("unpaid_rate", 0.0):
                rows.append((d, "UNPAID", "", "", r.choice(["8", "4", "1.25"])))
            continue
        # hourly
        if wk in vac_weeks and wd < 5:
            rows.append((d, "VAC", "", "", "8"))
            continue
        if pat == "day":
            works = wd < 5 or (wd == 5 and r.random() < sat_rate) or seven
        elif pat == "night":
            works = wd in (6, 0, 1, 2, 3) or (wd == 4 and r.random() < sat_rate) or seven
        elif pat == "part":
            works = wd in o.get("part_days", (0, 2, 4)) or seven
        else:
            raise ValueError(pat)
        if d in S.HOLIDAYS and r.random() >= work_holidays and not seven:
            works = False
        if not works:
            continue
        if r.random() < sick_rate:
            rows.append((d, "SICK", "", "", r.choice(["8", "8", "6", "3.75"])))
            continue
        table = {"day": DAY_SHIFTS, "night": NIGHT_SHIFTS, "part": PART_SHIFTS}[pat]
        if wd >= 5 and pat == "day":
            a, b = r.choice([("09:00", "14:00"), ("10:00", "18:30"), ("08:00", "16:30")])
        else:
            a, b = pick(r, table)
            tries = 0
            while last_end is not None and shift_bounds(d, a, b)[0] < last_end and tries < 20:
                a, b = pick(r, table)
                tries += 1
            if last_end is not None and shift_bounds(d, a, b)[0] < last_end:
                continue
        rows.append((d, "WORK", a, b, ""))
        last_end = shift_bounds(d, a, b)[1]
        if pat == "day" and r.random() < o.get("double_rate", 0.0) and b <= "16:30":
            rows.append((d, "WORK", "18:00", "21:30", ""))  # a second shift the same day
            last_end = shift_bounds(d, "18:00", "21:30")[1]
    rows += [(D.fromisoformat(x[0]),) + tuple(x[1:]) for x in extra]
    return rows


def write_case(folder, employees, events):
    os.makedirs(folder)
    with open(os.path.join(folder, "employees.csv"), "w", newline="\n") as f:
        f.write(",".join(EMP_COLS) + "\n")
        for e in employees:
            f.write(",".join(e[c] for c in EMP_COLS) + "\n")
    allrows = []
    for e in employees:
        for row in timesheet(e):
            allrows.append((e["id"],) + row)
    # shuffle deterministically: the spec says rows come in no particular order
    rr = random.Random(len(allrows) * 7919 + len(employees))
    rr.shuffle(allrows)
    with open(os.path.join(folder, "timesheet.csv"), "w", newline="\n") as f:
        f.write("emp,date,kind,start,end,hours\n")
        for (i, d, k, a, b, h) in allrows:
            f.write(f"{i},{d.isoformat()},{k},{a},{b},{h}\n")
    with open(os.path.join(folder, "events.csv"), "w", newline="\n") as f:
        f.write("emp,kind,date,entered,amount,rate,ref\n")
        for ev in events:
            f.write(",".join(ev) + "\n")


def ev(emp_id, kind, date, entered="", amount="", rate="", ref=""):
    return (emp_id, kind, date, entered, amount, rate, ref)


EXAMPLES = {
    "ex1_office": (
        [emp("E101", "Ines Moreau", "SALARIED", "64000.00", "2019-03-11", filing="SINGLE", allowances=1,
             pension_pct="5", health="SINGLE", sick_bal="20.00", vac_bal="60.00", pattern="salary", seed=11,
             vac_weeks=[30], sick_rate=0.02),
         emp("E102", "Tomas Rey", "SALARIED", "91500.00", "2025-04-02", filing="JOINT", allowances=2,
             pension_pct="3.5", health="FAMILY", local="Y", pattern="salary", seed=12, sick_rate=0.03)],
        [ev("E101", "BONUS", "2025-12-10", amount="2500.00")],
    ),
    "ex2_shifts": (
        [emp("E201", "Ada Kerr", "HOURLY", "23.40", "2023-08-14", filing="SINGLE", allowances=0, pension_pct="4",
             health="SINGLE", union="Y", sick_bal="12.00", vac_bal="30.00", pattern="day", seed=21,
             sat_rate=0.3, seven_rate=0.08, work_holidays=0.4, vac_weeks=[20, 21]),
         emp("E202", "Bo Lindqvist", "HOURLY", "26.10", "2021-02-01", filing="JOINT", allowances=1,
             pension_pct="0", health="NONE", sick_bal="40.00", vac_bal="150.00", pattern="night", seed=22,
             sat_rate=0.25, seven_rate=0.05)],
        [],
    ),
    "ex3_orders": (
        [emp("E301", "Cy Ward", "HOURLY", "19.75", "2024-02-20", terminated="2025-10-22", filing="SINGLE",
             allowances=1, pension_pct="2", health="FAMILY", sick_bal="5.00", vac_bal="9.00", pattern="day",
             seed=31, sat_rate=0.1)],
        [ev("E301", "CHILD", "2025-03-01", amount="210.00", ref="CS-1"),
         ev("E301", "CREDIT", "2025-05-15", amount="1900.00", ref="CR-7"),
         ev("E301", "LOAN", "2025-02-01", amount="1200.00", rate="150.00", ref="LN-2")],
    ),
}

CASES = {
    "c01_salary": (
        [emp("E110", "Mara Holt", "SALARIED", "78000.00", "2020-06-01", filing="SINGLE", allowances=1,
             pension_pct="5", health="SINGLE", sick_bal="16.00", vac_bal="80.00", pattern="salary", seed=101,
             vac_weeks=[27, 28], sick_rate=0.015)],
        [],
    ),
    "c02_dayshift": (
        [emp("E120", "Rui Costa", "HOURLY", "24.50", "2018-09-17", filing="JOINT", allowances=2, pension_pct="3",
             health="FAMILY", sick_bal="30.00", vac_bal="100.00", pattern="day", seed=102, sat_rate=0.2,
             work_holidays=0.0, vac_weeks=[33])],
        [],
    ),
    "c03_nights": (
        [emp("E130", "Lena Ott", "HOURLY", "27.80", "2022-01-10", filing="SINGLE", allowances=0, pension_pct="6",
             health="SINGLE", union="Y", sick_bal="24.00", vac_bal="56.00", pattern="night", seed=103,
             sat_rate=0.35, seven_rate=0.06, work_holidays=0.5),
         emp("E131", "Omar Said", "HOURLY", "31.15", "2016-05-02", filing="JOINT", allowances=3, pension_pct="4.5",
             health="FAMILY", union="Y", local="Y", sick_bal="48.00", vac_bal="120.00", pattern="night", seed=104,
             sat_rate=0.2, seven_rate=0.1, work_holidays=0.3, vac_weeks=[40, 41])],
        [],
    ),
    "c04_leave": (
        [emp("E140", "Pia Brandt", "HOURLY", "21.35", "2024-11-04", filing="SINGLE", allowances=1, pension_pct="2.5",
             health="NONE", sick_bal="2.00", vac_bal="6.00", pattern="day", seed=105, sick_rate=0.09,
             vac_weeks=[8, 9, 45], work_holidays=0.6, sat_rate=0.25,
             extra_rows=[("2025-10-11", "WORK", "09:00", "17:30", "")]),
         emp("E141", "Jon Ekberg", "SALARIED", "58400.00", "2012-02-06", filing="SINGLE", allowances=0,
             pension_pct="4", health="SINGLE", sick_bal="47.50", vac_bal="158.00", pattern="salary", seed=106,
             sick_rate=0.08, unpaid_rate=0.02, vac_weeks=[10, 11, 12, 13, 14, 30, 31, 32, 33, 34, 35])],
        [],
    ),
    "c05_executive": (
        [emp("E150", "Vera Lund", "SALARIED", "246000.00", "2015-01-12", filing="JOINT", allowances=2,
             pension_pct="7", health="FAMILY", local="Y", sick_bal="10.00", vac_bal="140.00", pattern="salary",
             seed=107, vac_weeks=[25, 26]),
         emp("E151", "Hal Brook", "SALARIED", "158000.00", "2019-07-01", filing="SINGLE", allowances=0,
             pension_pct="4", health="SINGLE", local="Y", sick_bal="30.00", vac_bal="90.00", pattern="salary",
             seed=108)],
        [ev("E150", "BONUS", "2025-03-14", amount="60000.00"),
         ev("E150", "BONUS", "2025-11-20", amount="15500.50"),
         ev("E151", "BONUS", "2025-06-30", amount="9000.00"),
         ev("E151", "BONUS", "2025-12-05", amount="12000.00")],
    ),
    "c06_comings_goings": (
        [emp("E160", "Nia Dove", "SALARIED", "70200.00", "2025-03-12", filing="SINGLE", allowances=1,
             pension_pct="5", health="SINGLE", pattern="salary", seed=109),
         emp("E161", "Ari Penn", "HOURLY", "22.90", "2024-06-25", terminated="2025-09-03", filing="SINGLE",
             allowances=0, pension_pct="3", health="FAMILY", sick_bal="8.00", vac_bal="40.00", pattern="day",
             seed=110, sat_rate=0.2),
         emp("E162", "Kai Moss", "SALARIED", "88400.00", "2017-04-03", terminated="2025-07-16", filing="JOINT",
             allowances=1, pension_pct="6", health="FAMILY", sick_bal="20.00", vac_bal="111.25", pattern="salary",
             seed=111, sick_rate=0.03),
         emp("E163", "Sol Varga", "HOURLY", "20.15", "2025-08-27", filing="SINGLE", allowances=0, pension_pct="0",
             health="SINGLE", pattern="part", seed=112, part_days=(1, 3, 5))],
        [],
    ),
    "c07_garnish": (
        [emp("E170", "Dev Rana", "HOURLY", "25.60", "2020-10-05", filing="SINGLE", allowances=1, pension_pct="2",
             health="SINGLE", union="Y", sick_bal="16.00", vac_bal="40.00", pattern="day", seed=113, sat_rate=0.2),
         emp("E171", "Eli Shaw", "SALARIED", "49900.00", "2021-01-04", filing="SINGLE", allowances=0,
             pension_pct="0", health="FAMILY", union="Y", sick_bal="10.00", vac_bal="20.00", pattern="salary",
             seed=114),
         emp("E172", "Fay Cole", "HOURLY", "17.40", "2023-03-20", filing="SINGLE", allowances=0, pension_pct="0",
             health="NONE", union="Y", sick_bal="4.00", vac_bal="10.00", pattern="part", seed=115,
             part_days=(2, 5))],
        [ev("E170", "CHILD", "2025-01-01", amount="260.00", ref="CS-10"),
         ev("E170", "CHILD", "2025-06-10", amount="140.00", ref="CS-11"),
         ev("E170", "CREDIT", "2025-02-14", amount="2600.00", ref="CR-20"),
         ev("E171", "CREDIT", "2025-04-01", amount="1500.00", ref="CR-21"),
         ev("E171", "CREDIT", "2025-04-01", amount="700.00", ref="CR-19"),
         ev("E171", "LOAN", "2025-01-15", amount="3000.00", rate="250.00", ref="LN-5"),
         ev("E172", "LOAN", "2025-03-01", amount="2400.00", rate="400.00", ref="LN-6"),
         ev("E172", "CHILD", "2025-07-01", amount="90.00", ref="CS-12")],
    ),
    "c08_backpay": (
        [emp("E180", "Gil Moraes", "HOURLY", "28.00", "2014-08-11", filing="JOINT", allowances=1, pension_pct="5",
             health="SINGLE", sick_bal="30.00", vac_bal="90.00", pattern="day", seed=116, sat_rate=0.15),
         emp("E181", "Ivy Tan", "SALARIED", "67600.00", "2022-09-19", filing="SINGLE", allowances=0,
             pension_pct="3", health="NONE", sick_bal="12.00", vac_bal="44.00", pattern="salary", seed=117,
             unpaid_rate=0.03),
         emp("E182", "Lou Berg", "HOURLY", "19.90", "2024-12-02", filing="SINGLE", allowances=0, pension_pct="0",
             health="NONE", pattern="night", seed=118, sat_rate=0.1)],
        [ev("E180", "RAISE", "2025-04-14", entered="2025-06-02", rate="29.85"),
         ev("E181", "RAISE", "2025-07-07", entered="2025-07-07", rate="71200.00"),
         ev("E182", "RAISE", "2025-02-17", entered="2025-05-30", rate="21.35")],
    ),
    "c09_thin": (
        [emp("E190", "Max Hale", "HOURLY", "16.25", "2023-05-08", terminated="2025-11-30", filing="SINGLE",
             allowances=0, pension_pct="1", health="FAMILY", sick_bal="3.00", vac_bal="7.50", pattern="part",
             seed=119, part_days=(6,), sick_rate=0.1),
         emp("E191", "Uma Reyes", "HOURLY", "18.05", "2025-01-27", filing="SINGLE", allowances=0, pension_pct="0",
             health="SINGLE", pattern="part", seed=120, part_days=(1, 4))],
        [ev("E190", "LOAN", "2025-02-01", amount="900.00", rate="120.00", ref="LN-9"),
         ev("E191", "LOAN", "2025-03-03", amount="1000.00", rate="175.00", ref="LN-8"),
         ev("E191", "BONUS", "2025-07-25", amount="300.00")],
    ),
    "c10_company": (
        [emp("E201", "Ana Ruiz", "SALARIED", "132500.00", "2016-11-07", filing="JOINT", allowances=2,
             pension_pct="6", health="FAMILY", local="Y", sick_bal="40.00", vac_bal="130.00", pattern="salary",
             seed=121, vac_weeks=[22, 23], sick_rate=0.02),
         emp("E202", "Ben Ito", "HOURLY", "26.75", "2019-04-15", filing="SINGLE", allowances=1, pension_pct="4",
             health="SINGLE", union="Y", sick_bal="20.00", vac_bal="70.00", pattern="day", seed=122,
             sat_rate=0.3, seven_rate=0.07, work_holidays=0.3, double_rate=0.05, vac_weeks=[35]),
         emp("E203", "Cat Novak", "HOURLY", "29.40", "2024-09-30", filing="SINGLE", allowances=0, pension_pct="5",
             health="NONE", union="Y", local="Y", sick_bal="6.00", vac_bal="12.00", pattern="night", seed=123,
             sat_rate=0.3, seven_rate=0.08, work_holidays=0.5),
         emp("E204", "Dan Wolfe", "SALARIED", "56000.00", "2025-05-19", terminated="2025-12-03", filing="SINGLE",
             allowances=1, pension_pct="2", health="SINGLE", pattern="salary", seed=124, sick_rate=0.05),
         emp("E205", "Eva Sund", "HOURLY", "18.60", "2022-02-28", filing="SINGLE", allowances=0, pension_pct="0",
             health="FAMILY", pattern="part", seed=125, part_days=(0, 3), sick_rate=0.06),
         emp("E206", "Fin Abara", "HOURLY", "24.05", "2021-07-12", terminated="2025-08-08", filing="JOINT",
             allowances=2, pension_pct="3", health="FAMILY", union="Y", sick_bal="30.00", vac_bal="66.50",
             pattern="day", seed=126, sat_rate=0.2),
         emp("E207", "Gus Olsen", "SALARIED", "104000.00", "2018-01-08", filing="SINGLE", allowances=0,
             pension_pct="10", health="SINGLE", sick_bal="48.00", vac_bal="160.00", pattern="salary", seed=127,
             sick_rate=0.03, unpaid_rate=0.01)],
        [ev("E201", "BONUS", "2025-12-12", amount="20000.00"),
         ev("E202", "RAISE", "2025-03-03", entered="2025-04-18", rate="27.90"),
         ev("E202", "CHILD", "2025-02-01", amount="180.00", ref="CS-31"),
         ev("E203", "BONUS", "2025-06-06", amount="750.00"),
         ev("E205", "LOAN", "2025-04-01", amount="1500.00", rate="260.00", ref="LN-30"),
         ev("E205", "CREDIT", "2025-08-01", amount="400.00", ref="CR-30"),
         ev("E206", "CREDIT", "2025-03-01", amount="5000.00", ref="CR-31"),
         ev("E207", "RAISE", "2025-09-29", entered="2025-11-10", rate="109200.00")],
    ),
}


def main():
    data = os.path.join(HERE, "data")
    if os.path.exists(data):
        shutil.rmtree(data)
    os.makedirs(os.path.join(data, "examples"))
    os.makedirs(os.path.join(data, "cases"))
    with open(os.path.join(HERE, "spec.md"), encoding="utf-8") as f:
        spec = f.read()
    with open(os.path.join(data, "SPEC.md"), "w", newline="\n") as f:
        f.write(spec)
    for name, (emps, evs) in EXAMPLES.items():
        folder = os.path.join(data, "examples", name)
        write_case(folder, emps, evs)
        ans, text = S.run_case(folder)
        with open(os.path.join(folder, "register.txt"), "w", newline="\n") as f:
            f.write(text)
        with open(os.path.join(folder, "answer.txt"), "w", newline="\n") as f:
            f.write(ans + "\n")
    for name, (emps, evs) in CASES.items():
        write_case(os.path.join(data, "cases", name), emps, evs)


if __name__ == "__main__":
    main()
