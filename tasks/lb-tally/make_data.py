"""Writes data/ for lb-tally from scratch: SPEC.md, tables/, examples/, queries/.

Deterministic (random.Random with fixed seeds). The examples' expected outputs come from
solution.py, which is checked independently (check_ref.py).
"""
import datetime
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

FIRST = ["Ada", "Ben", "Carla", "Dmitri", "Eve", "Farah", "Gus", "Hana", "Ivo", "Jae-won", "Jo", "Kofi",
         "Lena", "Liam", "Maya", "Mei", "Nils", "Noor", "Omar", "Paz", "Quinn", "Rosa", "Sam", "Tariq",
         "Uma", "Vera", "Wen", "Xavier", "Yara", "Zoe", "Bo", "Ines", "Raj", "Tom", "Lucia", "Femi"]
LAST = ["Brook", "Okafor", "Diaz", "Volkov", "Martin", "Iqbal", "Ortega", "Sato", "Petrov", "Kim", "March",
        "Mensah", "Fischer", "O'Brien", "Rossi", "Chen", "Berg", "Haddad", "Farouk", "Romero", "Adler",
        "Vega", "Cole", "Aziz", "Rao", "Novak", "Li", "Roux", "Silva", "Clark", "Dahl", "de Vries", "van Dam"]


def q(text):
    """CSV-quote a text field when needed."""
    if text is None:
        return ""
    if text == "" or any(c in text for c in ',"') or text != text.strip():
        return '"' + text.replace('"', '""') + '"'
    return text


def make_tables():
    r = random.Random(20261208)
    tables = {}

    # customers ---------------------------------------------------------------
    names = []
    used = set()
    while len(names) < 52:
        n = f"{r.choice(FIRST)} {r.choice(LAST)}"
        if n.lower() not in used:
            used.add(n.lower())
            names.append(n)
    # deliberate collation and trimming cases
    extra = ["carla diaz", "Carla Diaz", "de Vries Anna", "De Vries Anna", "  Ann Lee", "Ann Lee ",
             "Xena Fox", "zoe ng"]
    names = names[:20] + extra[:4] + names[20:40] + extra[4:] + names[40:52]
    regions = ["North", "South", "East", "West"]
    tiers = ["gold", "silver", "bronze"]
    lines = ["id:int,name:text,region:text,tier:text,joined:date,credit:dec,referrer:int"]
    cust_region = {}
    for i, n in enumerate(names, start=1):
        reg = r.choice(regions) if r.random() > 0.08 else None
        cust_region[i] = reg
        tier = r.choice(tiers) if r.random() > 0.15 else None
        joined = datetime.date(2021, 1, 1) + datetime.timedelta(days=r.randint(0, 1000))
        cr = r.choice(["500", "750.5", "1000.00", "1250.75", "300.25", "2000", "50.5"]) if r.random() > 0.1 else ""
        ref = str(r.randint(1, len(names))) if r.random() < 0.45 else ""
        if ref == str(i):
            ref = ""
        lines.append(",".join([str(i), q(n), q(reg), q(tier), joined.isoformat(), cr, ref]))
    tables["customers"] = "\n".join(lines) + "\n"
    ncust = len(names)

    # products ----------------------------------------------------------------
    cats = ["tools", "garden", "kitchen", "Tools", None]
    pnames = ["Hammer", "Trowel", "Whisk", "Saw", "Hose", "Ladle", "Pliers", "Rake", "Kettle", "Drill",
              "Shears", "Grater", "Level", "Planter", "Skillet", "Wrench", "Seed Tray", "Colander", "Clamp",
              "Pruner", "Peeler", "Chisel", "Watering Can", "Mixing Bowl", "Sander", "Hoe", "Tongs",
              "File", "Sprinkler", "Teapot", "Mallet", "Wheelbarrow", "Spatula", "Vise", "Gloves",
              "Cleaver", "Tape", "Shovel", "Sieve", "Hacksaw"]
    lines = ["sku:text,name:text,category:text,price:dec,cost:dec,active:bool,launched:date"]
    products = []
    for i, pn in enumerate(pnames):
        sku = f"P-{100 + i * 7}"
        cat = cats[i % 5] if i % 11 != 10 else None
        cents = r.randint(399, 8999)
        if i % 9 == 4:
            cents = (cents // 4) * 4 + 2  # price/4 lands on a half cent
        price = f"{cents // 100}.{cents % 100:02d}"
        cost_m = r.randint(400, 900)
        cost = cents * cost_m // 1000
        cost_s = f"{cost // 100}.{cost % 100:02d}" if i % 3 else f"{cost // 100}.{cost % 100:02d}{r.randint(0, 9)}"
        active = "false" if i % 7 == 3 else "true"
        launched = (datetime.date(2019, 1, 1) + datetime.timedelta(days=r.randint(0, 1500))).isoformat()
        products.append((sku, cents))
        lines.append(",".join([sku, q(pn), q(cat), price, cost_s, active, launched]))
    # two products sharing a price (ties for ranking)
    tables["products"] = "\n".join(lines) + "\n"

    # orders ------------------------------------------------------------------
    lines = ["oid:int,cust:int,sku:text,qty:int,unit_price:dec,discount:dec,ordered:date,shipped:date,status:text,channel:text"]
    disc_choices = ["", "", "", "0", "0.05", "0.1", "0.10", "0.125", "0.15", "0.2", "0.25"]
    special_days = [datetime.date(2024, 1, 31), datetime.date(2024, 1, 30), datetime.date(2023, 1, 31),
                    datetime.date(2024, 3, 31), datetime.date(2023, 5, 31), datetime.date(2024, 8, 31),
                    datetime.date(2023, 10, 31), datetime.date(2024, 12, 31), datetime.date(2023, 12, 31)]
    orders = []
    oid = 1000
    for k in range(1500):
        oid += r.choice([1, 1, 1, 2, 3])
        if k % 97 == 13:
            cust = r.randint(ncust + 1, ncust + 5)  # unknown customer
        else:
            cust = r.randint(1, ncust - 3)  # the last three customers never order
        if k % 151 == 77:
            sku, cents = "ZZ-999", 1999
        else:
            sku, cents = r.choice(products)
        if k % 37 == 5:
            qty = r.choice([0, -1, -2])
        else:
            qty = r.choice([1, 1, 1, 2, 2, 3, 4, 5, 6, 8, 10, 12])
        if k % 41 == 7:
            up = f"{cents // 100}.{(cents % 100) // 10}"  # scale 1
        elif k % 53 == 9:
            up = f"{cents // 100}.{cents % 100:02d}5"  # scale 3
        else:
            up = f"{cents // 100}.{cents % 100:02d}"
        disc = r.choice(disc_choices)
        if k % 61 == 0:
            ordered = special_days[(k // 61) % len(special_days)]
        else:
            ordered = datetime.date(2023, 1, 1) + datetime.timedelta(days=r.randint(0, 730))
        status = r.choices(["shipped", "pending", "cancelled", "returned"], [70, 10, 10, 10])[0]
        if status in ("shipped", "returned"):
            shipped = (ordered + datetime.timedelta(days=r.choice([0, 1, 1, 2, 2, 3, 4, 5, 6, 8, 11]))).isoformat()
        else:
            shipped = ""
        channel = r.choices(["web", "store", "phone", None], [50, 30, 15, 5])[0]
        orders.append((oid, cust, status))
        lines.append(",".join([str(oid), str(cust), sku, str(qty), up, disc, ordered.isoformat(), shipped,
                               status, q(channel)]))
    tables["orders"] = "\n".join(lines) + "\n"

    # returns -----------------------------------------------------------------
    lines = ["oid:int,returned:date,reason:text,refund:dec"]
    returned = [o for o in orders if o[2] == "returned"]
    reasons = ["damaged", "wrong item", "late", None, "changed mind", "Damaged"]
    for o in returned:
        if r.random() < 0.15:
            continue  # returned without a refund row
        for _ in range(2 if r.random() < 0.2 else 1):
            day = datetime.date(2023, 1, 5) + datetime.timedelta(days=r.randint(0, 740))
            refund = r.choice([f"{r.randint(1, 120)}.{r.randint(0, 99):02d}", f"{r.randint(1, 60)}.5", "0.00"])
            lines.append(",".join([str(o[0]), day.isoformat(), q(r.choice(reasons)), refund]))
    tables["returns"] = "\n".join(lines) + "\n"

    # targets -----------------------------------------------------------------
    lines = ["region:text,year:int,target:dec"]
    for reg in regions:
        for yr in (2021, 2022, 2023, 2024):
            t = r.randint(4, 30) * 1000
            lines.append(f"{reg},{yr},{t}" if yr % 2 else f"{reg},{yr},{t}.00")
    tables["targets"] = "\n".join(lines) + "\n"
    return tables


EXAMPLES = {
    "e1_top_products": """# Five most expensive active products.
from products
| where price > 20.00 and active
| select sku, name, price
| sort -price, sku
| take 5
""",
    "e2_line_math": """# Arithmetic on the first orders.
from orders
| where oid <= 1012
| derive gross = qty * unit_price,
         net = gross * (1 - coalesce(discount, 0)),
         lead = shipped - ordered
| select oid, qty, unit_price, discount, gross, net, lead
""",
    "e3_channels": """from orders
| where status == "shipped"
| group channel agg n = count(), units = sum(qty), avg_qty = avg(qty), first_day = min(ordered)
| sort channel
""",
    "e4_buyers": """# Customers from id 50 on: who ordered (semi join) and who did not (anti join).
let buyers = from customers | where id >= 50 | join orders on id == orders.cust kind semi
  | derive flag = "buyer" | select id, name, flag;
let idle = from customers | where id >= 50 | join orders on id == orders.cust kind anti
  | derive flag = "idle" | select id, name, flag;
from buyers
| append idle
| sort name
""",
    "e5_running": """from orders
| where cust == 7 and status != "cancelled"
| window order ordered, oid compute rn = row_number(), run_qty = running_sum(qty), prev = lag(qty, 1)
| select oid, ordered, qty, rn, run_qty, prev
""",
}

QUERIES = {
    "q01_margins": """# Active tools and garden products by margin.
from products
| where category in ("tools", "garden") and active
| derive margin = price - cost, pct = round(margin / price * 100, 1)
| select sku, category, price, cost, margin, pct
| sort -margin, sku
""",
    "q02_march": """# March 2024 order lines that were not cancelled.
from orders
| where ordered >= @2024-03-01 and ordered < @2024-04-01 and status != "cancelled"
| derive gross = qty * unit_price,
         net = round(gross * (1 - coalesce(discount, 0)), 2),
         wait = shipped - ordered
| sort ordered, oid
| select oid, cust, sku, qty, gross, discount, net, wait
""",
    "q03_region_year": """# Revenue by customer region and year (orders that went out).
from orders
| where status in ("shipped", "returned")
| join customers on cust == customers.id
| derive yr = year(ordered), amount = qty * unit_price
| group region, yr
  agg orders = count(), buyers = count_distinct(cust), revenue = sum(amount),
      avg_amount = avg(amount), biggest = max(amount)
| sort region, -yr
""",
    "q04_names": """# Customer names: cleaning, substrings and collation order.
from customers
| derive clean = trim(name),
         first3 = substr(clean, 1, 3),
         edge = substr(clean, -1, 4),
         tail = substr(clean, len(clean) - 2, 10),
         shout = upper(replace(clean, " ", "_")),
         n = len(name)
| where not contains(lower(clean), "x")
| distinct clean
| select id, clean, first3, edge, tail, shout, n
| sort clean, -id
""",
    "q05_three_valued": """# Three-valued logic over discounts and channels.
from orders
| where not (channel == "phone")
| derive big_disc = discount > 0.1,
         web_or_unknown = channel in ("web", null),
         mid = discount between 0.05 and 0.1,
         not_pending = not (status in ("pending", null))
| group status
  agg n = count(),
      with_disc = count(discount),
      big = count_if(big_disc),
      not_big = count_if(not big_disc),
      unknown_big = count_if(big_disc is null),
      web_u = count_if(web_or_unknown),
      web_u_null = count_if(web_or_unknown is null),
      mid_n = count_if(mid),
      np_null = count_if(not_pending is null),
      np_true = count_if(not_pending)
| sort status
""",
    "q06_ranking": """# Each customer's three largest orders, with ranks and running totals in date order.
from orders
| where status != "cancelled" and qty > 0
| derive total = qty * unit_price
| window partition cust order -total
  compute rk = rank(), drk = dense_rank(), cnt = part_count(), tot = part_sum(total)
| window partition cust order ordered, oid
  compute run = running_sum(total), prev_total = lag(total, 1), next_day = lead(ordered, 1)
| where rk <= 3
| derive share = round(total / tot * 100, 2)
| sort cust, rk, oid
| select cust, oid, ordered, total, rk, drk, cnt, run, prev_total, next_day, share
| take 80
""",
    "q07_refunds": """# Refunds per customer from returned orders.
let refunds = from returns
  | group oid agg refund = sum(refund), pieces = count(), why = string_agg(reason, "/");
let ret_orders = from orders
  | where status == "returned"
  | join refunds on oid == refunds.oid kind left
  | derive refund = coalesce(refund, 0.00);
let summary = from ret_orders
  | group cust
    agg n = count(), refunded = sum(refund), pieces = sum(coalesce(pieces, 0)),
        med_qty = median(qty), reasons = string_agg(why, "; "), last_ret = max(ordered),
        clash = count(refunds_oid);
let nobody = from summary | where n > 1000;
from summary
| where refunded > 50
| append nobody
| sort -refunded, cust
| take 25
""",
    "q08_decimals": """# Decimal arithmetic and grouping by decimal values.
let lines = from orders
  | where qty > 0
  | derive quarter_price = unit_price / 4,
           r_away = round(quarter_price, 2),
           r_even = to_dec(quarter_price, 2),
           tiny = unit_price * coalesce(discount, 0) * coalesce(discount, 0);
from lines
| group discount
  agg n = count(),
      away_minus_even = sum(r_away) - sum(r_even),
      tiny_sum = sum(tiny),
      mean_price = avg(unit_price),
      per_unit = sum(unit_price * qty) / sum(qty),
      floor_mix = sum(qty // 5) - sum(qty % -5),
      zero_check = -(min(unit_price) * 0)
| sort -discount
""",
    "q09_dates": """# Shipping calendar by order month.
from orders
| where shipped is not null
| derive wait = shipped - ordered,
         due = add_months(ordered, 1),
         wd = weekday(shipped),
         ms = month_start(ordered),
         late = wait > 5
| group ms
  agg n = count(),
      late_n = count_if(late),
      weekend = count_if(wd >= 6),
      max_wait = max(wait),
      med_wait = median(wait),
      last_due = max(due),
      first_ship = min(shipped),
      back = min(add_months(ordered, -13))
| where n >= 20
| sort -ms
| take 12
""",
    "q10_guarded": """# Evaluation order keeps this query free of type errors.
let unused = from orders | derive broken = status + 1;
from orders
| derive code = if(qty > 9, "bulk", qty),
         label = coalesce(channel, "ch" ++ to_text(oid % 7))
| where qty > 9 or code > 6
| where status == "returned" and (qty > 9 or code * 2 > 15 or label == "web")
| select oid, qty, code, label, status
| sort oid
""",
    "q11_referrals": """# Customers with their referrer, regional targets and spending.
let active = from orders | where status != "cancelled"
  | group cust agg spent = sum(qty * unit_price), last_order = max(ordered);
from customers
| join customers as ref on referrer == ref.id kind left
| join active on id == active.cust kind left
| join targets on region == targets.region and year(coalesce(last_order, joined)) == targets.year kind left
| derive ratio = round(spent / target * 1000, 3)
| select id, name, ref_name, ref_region, region, targets_region, spent, target, ratio
| sort -ratio, id
""",
    "q12_garden": """# Which customers bought garden products?
from orders
| join products on sku == products.sku
| where category == "garden"
| join customers on cust == id
| group name agg n = count()
| sort -n, name
""",
}


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    data = os.path.join(HERE, "data")
    if os.path.exists(data):
        shutil.rmtree(data)
    for sub in ("tables", "examples", "queries"):
        os.makedirs(os.path.join(data, sub))
    with open(os.path.join(HERE, "spec.md"), encoding="utf-8") as f:
        write(os.path.join(data, "SPEC.md"), f.read())
    for name, text in make_tables().items():
        write(os.path.join(data, "tables", name + ".csv"), text)
    tables = S.load_tables(os.path.join(data, "tables"))
    for name, text in EXAMPLES.items():
        write(os.path.join(data, "examples", name + ".tq"), text)
        ans, out = S.run_query(text, tables)
        write(os.path.join(data, "examples", name + ".out"), out if out is not None else ans + "\n")
        write(os.path.join(data, "examples", name + ".answer"), ans + "\n")
    for name, text in QUERIES.items():
        write(os.path.join(data, "queries", name + ".tq"), text)


if __name__ == "__main__":
    main()
