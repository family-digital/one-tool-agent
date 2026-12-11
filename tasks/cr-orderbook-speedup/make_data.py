"""Generator for cr-orderbook-speedup.

Writes data/: the slow reference matching engine, a small event file with the
reference's output, and the large event file. The ground truth for the large
file comes from a fast engine written here, which is first checked against the
reference on many random small and medium event streams and on a prefix of the
large file.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import csv
import heapq
import io
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SEED = 424242
N_BIG = 195_000

REFERENCE = '''"""Reference matching engine.

Reads an event file (CSV with header op,id,trader,side,price,qty,tif) and
prints one line: the number of trades, the traded volume, the traded notional,
a digest of the trade tape and a digest of the best bid and offer (price and
total quantity resting at that price) after every event.

Events
  N  new limit order: id, trader, side (B or S), price, qty, tif
     tif is GTC (rest what is left), IOC (cancel what is left) or POST
     (post-only: rejected outright if it would trade on arrival).
  M  market order: id, trader, side, qty. Never rests.
  C  cancel: id.
  R  replace: id, price, qty (the new values for a resting order).

This implementation is the specification: any other engine must print exactly
what this one prints for every input.
"""
import csv
import sys

MOD = (1 << 61) - 1


class Engine:
    def __init__(self):
        self.book = []          # resting orders
        self.trades = 0
        self.volume = 0
        self.notional = 0
        self.digest = 0
        self.quotes = 0

    # ------------------------------------------------------------ book access
    def queue(self, side):
        """Resting orders on `side`, best first: price, then time priority."""
        if side == "S":
            return sorted((o for o in self.book if o["side"] == "S"), key=lambda o: (o["price"], o["stamp"]))
        return sorted((o for o in self.book if o["side"] == "B"), key=lambda o: (-o["price"], o["stamp"]))

    def best(self, side):
        """The resting order an incoming order on `side` would meet first."""
        q = self.queue("S" if side == "B" else "B")
        return q[0] if q else None

    def quote(self):
        bids, asks = self.queue("B"), self.queue("S")
        bid = bids[0]["price"] if bids else 0
        ask = asks[0]["price"] if asks else 0
        bid_size = sum(o["qty"] for o in bids if o["price"] == bid)
        ask_size = sum(o["qty"] for o in asks if o["price"] == ask)
        self.quotes = (self.quotes * 1_000_033 + bid * 3 + ask + bid_size * 5 + ask_size * 11) % MOD

    def find(self, oid):
        for o in self.book:
            if o["id"] == oid:
                return o
        return None

    def remove(self, order):
        self.book = [o for o in self.book if o is not order]

    # ------------------------------------------------------------ matching
    def crosses(self, side, price, resting):
        if price is None:
            return True
        return resting["price"] <= price if side == "B" else resting["price"] >= price

    def record(self, buy_id, sell_id, price, qty):
        self.trades += 1
        self.volume += qty
        self.notional += price * qty
        self.digest = (self.digest * 1_000_003 + buy_id * 7 + sell_id * 13 + price * 17 + qty * 19
                       + self.trades) % MOD

    def match(self, oid, trader, side, price, qty):
        """Trade an incoming order against the book; return the quantity left."""
        while qty > 0:
            resting = self.best(side)
            if resting is None or not self.crosses(side, price, resting):
                break
            if resting["trader"] == trader:
                # self-trade prevention: the resting order is cancelled
                self.remove(resting)
                continue
            fill = min(qty, resting["qty"])
            if side == "B":
                self.record(oid, resting["id"], resting["price"], fill)
            else:
                self.record(resting["id"], oid, resting["price"], fill)
            qty -= fill
            resting["qty"] -= fill
            if resting["qty"] == 0:
                self.remove(resting)
        return qty

    def rest(self, oid, trader, side, price, qty, stamp):
        self.book.append({"id": oid, "trader": trader, "side": side, "price": price,
                          "qty": qty, "stamp": stamp})

    # ------------------------------------------------------------ events
    def new(self, stamp, oid, trader, side, price, qty, tif):
        if tif == "POST":
            resting = self.best(side)
            if resting is not None and self.crosses(side, price, resting):
                return
        left = self.match(oid, trader, side, price, qty)
        if left > 0 and tif in ("GTC", "POST"):
            self.rest(oid, trader, side, price, left, stamp)

    def market(self, oid, trader, side, qty):
        self.match(oid, trader, side, None, qty)

    def cancel(self, oid):
        order = self.find(oid)
        if order is not None:
            self.remove(order)

    def replace(self, stamp, oid, price, qty):
        order = self.find(oid)
        if order is None:
            return
        if qty <= 0:
            self.remove(order)
            return
        if price == order["price"] and qty <= order["qty"]:
            order["qty"] = qty          # keeps its place in the queue
            return
        self.remove(order)
        self.new(stamp, oid, order["trader"], order["side"], price, qty, "GTC")

    def handle(self, stamp, row):
        op = row["op"]
        if op == "N":
            self.new(stamp, int(row["id"]), row["trader"], row["side"], int(row["price"]),
                     int(row["qty"]), row["tif"])
        elif op == "M":
            self.market(int(row["id"]), row["trader"], row["side"], int(row["qty"]))
        elif op == "C":
            self.cancel(int(row["id"]))
        elif op == "R":
            self.replace(stamp, int(row["id"]), int(row["price"]), int(row["qty"]))
        else:
            raise ValueError("unknown op {!r} at event {}".format(op, stamp))
        self.quote()


def run(path):
    engine = Engine()
    with open(path, newline="") as fh:
        for stamp, row in enumerate(csv.DictReader(fh)):
            engine.handle(stamp, row)
    return "{} {} {} {} {}".format(engine.trades, engine.volume, engine.notional, engine.digest, engine.quotes)


if __name__ == "__main__":
    print(run(sys.argv[1]))
'''


# ---------------------------------------------------------------- fast engine (ground truth)
MOD = (1 << 61) - 1


def fast_run(rows, stats=False):
    orders = {}                 # id -> [trader, side, price, qty, stamp]
    heaps = {"B": [], "S": []}  # entries (key, stamp, id); key = -price for bids, price for asks
    st = {"trades": 0, "volume": 0, "notional": 0, "digest": 0, "quotes": 0}
    levels = {"B": {}, "S": {}}   # side -> price -> resting quantity

    def adj(side, price, dq):
        lv = levels[side]
        v = lv.get(price, 0) + dq
        if v:
            lv[price] = v
        else:
            del lv[price]

    def top(side):
        h = heaps[side]
        while h:
            key, stamp, oid = h[0]
            o = orders.get(oid)
            if o is not None and o[4] == stamp and o[1] == side:
                return oid, o
            heapq.heappop(h)
        return None, None

    def record(b, s, price, qty):
        st["trades"] += 1
        st["volume"] += qty
        st["notional"] += price * qty
        st["digest"] = (st["digest"] * 1_000_003 + b * 7 + s * 13 + price * 17 + qty * 19 + st["trades"]) % MOD

    def crosses(side, price, rprice):
        return price is None or (rprice <= price if side == "B" else rprice >= price)

    def match(oid, trader, side, price, qty):
        other = "S" if side == "B" else "B"
        while qty > 0:
            rid, r = top(other)
            if r is None or not crosses(side, price, r[2]):
                break
            if r[0] == trader:
                adj(other, r[2], -r[3])
                del orders[rid]
                continue
            fill = min(qty, r[3])
            if side == "B":
                record(oid, rid, r[2], fill)
            else:
                record(rid, oid, r[2], fill)
            qty -= fill
            r[3] -= fill
            adj(other, r[2], -fill)
            if r[3] == 0:
                del orders[rid]
        return qty

    def rest(oid, trader, side, price, qty, stamp):
        orders[oid] = [trader, side, price, qty, stamp]
        adj(side, price, qty)
        heapq.heappush(heaps[side], (-price if side == "B" else price, stamp, oid))

    def new(stamp, oid, trader, side, price, qty, tif):
        if tif == "POST":
            _, r = top("S" if side == "B" else "B")
            if r is not None and crosses(side, price, r[2]):
                return
        left = match(oid, trader, side, price, qty)
        if left > 0 and tif in ("GTC", "POST"):
            rest(oid, trader, side, price, left, stamp)

    for stamp, row in enumerate(rows):
        op = row["op"]
        if op == "N":
            new(stamp, int(row["id"]), row["trader"], row["side"], int(row["price"]), int(row["qty"]), row["tif"])
        elif op == "M":
            match(int(row["id"]), row["trader"], row["side"], None, int(row["qty"]))
        elif op == "C":
            o = orders.pop(int(row["id"]), None)
            if o is not None:
                adj(o[1], o[2], -o[3])
        elif op == "R":
            oid, price, qty = int(row["id"]), int(row["price"]), int(row["qty"])
            o = orders.get(oid)
            if o is None:
                pass
            elif qty <= 0:
                adj(o[1], o[2], -o[3])
                del orders[oid]
            elif price == o[2] and qty <= o[3]:
                adj(o[1], o[2], qty - o[3])
                o[3] = qty
            else:
                adj(o[1], o[2], -o[3])
                del orders[oid]
                new(stamp, oid, o[0], o[1], price, qty, "GTC")
        _, b = top("B")
        _, a = top("S")
        bp, ap = (b[2] if b else 0), (a[2] if a else 0)
        st["quotes"] = (st["quotes"] * 1_000_033 + bp * 3 + ap + levels["B"].get(bp, 0) * 5
                        + levels["S"].get(ap, 0) * 11) % MOD
    if stats:
        print("resting orders at end:", len(orders), file=sys.stderr)
    return "{} {} {} {} {}".format(st["trades"], st["volume"], st["notional"], st["digest"], st["quotes"])


# ---------------------------------------------------------------- events
FIELDS = ["op", "id", "trader", "side", "price", "qty", "tif"]


def make_events(rng, n, traders=300, deep=0.35, p_new=0.58, p_market=0.05, p_cancel=0.22):
    names = ["T%03d" % i for i in range(traders)]
    weights = [1.0 / (i + 1) ** 0.9 for i in range(traders)]
    rows = []
    live = []                     # ids that may still rest (approximate)
    mid = 10_000
    next_id = 1
    for _ in range(n):
        mid += rng.choice((-1, 0, 0, 1))
        r = rng.random()
        trader = rng.choices(names, weights)[0]
        side = rng.choice("BS")
        if r < p_new or not live:
            if rng.random() < deep:
                off = 5 * rng.randrange(8, 500)
            else:
                off = rng.randrange(-6, 25)
            price = mid - off if side == "B" else mid + off
            qty = rng.choice((1, 1, 2, 5, 10, 10, 25, 50, 100, rng.randrange(1, 400)))
            tif = rng.choices(["GTC", "IOC", "POST"], [80, 12, 8])[0]
            oid = next_id
            next_id += 1
            rows.append({"op": "N", "id": oid, "trader": trader, "side": side, "price": price, "qty": qty, "tif": tif})
            live.append(oid)
        elif r < p_new + p_market:
            oid = next_id
            next_id += 1
            rows.append({"op": "M", "id": oid, "trader": trader, "side": side, "price": "",
                         "qty": rng.choice((1, 5, 20, 60, 150)), "tif": ""})
        elif r < p_new + p_market + p_cancel:
            i = rng.randrange(max(0, len(live) - 1500), len(live)) if rng.random() < 0.9 else rng.randrange(len(live))
            live[i], live[-1] = live[-1], live[i]
            oid = live.pop()
            rows.append({"op": "C", "id": oid, "trader": "", "side": "", "price": "", "qty": "", "tif": ""})
        else:
            oid = rng.choice(live[-2000:])
            kind = rng.random()
            if kind < 0.1:
                price, qty = mid, 0
            else:
                price = mid + rng.randrange(-30, 31)
                qty = rng.choice((1, 3, 10, 40, 120))
            rows.append({"op": "R", "id": oid, "trader": "", "side": "", "price": price, "qty": qty, "tif": ""})
    return rows


def to_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def reference_run(ref_module, text):
    path = os.path.join(DATA, ".tmp_events.csv")
    with open(path, "w") as fh:
        fh.write(text)
    try:
        return ref_module.run(path)
    finally:
        os.remove(path)


def main():
    rng = random.Random(SEED)
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    os.makedirs(DATA)
    with open(os.path.join(DATA, "engine.py"), "w") as fh:
        fh.write(REFERENCE)
    ns = {}
    exec(compile(REFERENCE, "engine.py", "exec"), ns)

    class Ref:
        run = staticmethod(ns["run"])

    # cross-check the fast engine on many random small streams with a tight book
    for k in range(150):
        r2 = random.Random(1000 + k)
        rows = make_events(r2, r2.randrange(50, 700), traders=r2.choice((2, 4, 12, 50)), deep=r2.random() * 0.5)
        text = to_csv(rows)
        got = fast_run(list(csv.DictReader(io.StringIO(text))))
        want = reference_run(Ref, text)
        assert got == want, (k, got, want)

    small = make_events(rng, 3000)
    big = make_events(rng, N_BIG, traders=120, deep=0.85, p_new=0.76, p_market=0.05, p_cancel=0.05)
    small_text, big_text = to_csv(small), to_csv(big)
    with open(os.path.join(DATA, "orders_small.csv"), "w") as fh:
        fh.write(small_text)
    with open(os.path.join(DATA, "orders_small.out"), "w") as fh:
        fh.write(reference_run(Ref, small_text) + "\n")
    with open(os.path.join(DATA, "orders.csv"), "w") as fh:
        fh.write(big_text)
    assert fast_run(list(csv.DictReader(io.StringIO(small_text)))) == open(os.path.join(DATA, "orders_small.out")).read().strip()
    prefix = "".join(big_text.splitlines(True)[:6001])
    assert fast_run(list(csv.DictReader(io.StringIO(prefix)))) == reference_run(Ref, prefix)
    print("cross-checks passed (150 random streams, small file, 6000-event prefix)", file=sys.stderr)
    print(fast_run(list(csv.DictReader(io.StringIO(big_text))), stats=True))


if __name__ == "__main__":
    main()
