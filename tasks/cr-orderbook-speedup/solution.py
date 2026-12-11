"""Reference solution for cr-orderbook-speedup: a price-level engine equivalent to data/engine.py."""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import csv
import heapq
import importlib.util
import sys
from collections import deque

MOD = (1 << 61) - 1


class Side:
    def __init__(self, is_bid):
        self.is_bid = is_bid
        self.levels = {}      # price -> deque of (order id, entry number), time priority
        self.size = {}        # price -> total resting qty
        self.prices = []      # heap of keys (-price for bids), may hold empty levels

    def key(self, price):
        return -price if self.is_bid else price

    def add(self, entry, price, qty):
        q = self.levels.get(price)
        if q is None:
            q = self.levels[price] = deque()
            heapq.heappush(self.prices, self.key(price))
        q.append(entry)
        self.size[price] = self.size.get(price, 0) + qty

    def best_price(self, orders):
        while self.prices:
            price = -self.prices[0] if self.is_bid else self.prices[0]
            q = self.levels.get(price)
            if q is not None:
                # an id can rest again after a replace: only its newest entry is live
                while q and (orders.get(q[0][0]) is None or orders[q[0][0]][4] != q[0][1]):
                    q.popleft()
                if q:
                    return price
                del self.levels[price]
            heapq.heappop(self.prices)
        return None


class Book:
    def __init__(self):
        self.orders = {}       # id -> [trader, side, price, qty, entry number]
        self.entries = 0
        self.sides = {"B": Side(True), "S": Side(False)}
        self.trades = self.volume = self.notional = self.digest = self.quotes = 0

    def head(self, side):
        s = self.sides[side]
        p = s.best_price(self.orders)
        if p is None:
            return None, None
        oid = s.levels[p][0][0]
        return oid, self.orders[oid]

    def drop(self, oid):
        o = self.orders.pop(oid)
        sz = self.sides[o[1]].size
        sz[o[2]] -= o[3]
        if not sz[o[2]]:
            del sz[o[2]]

    def match(self, oid, trader, side, price, qty):
        other = "S" if side == "B" else "B"
        while qty:
            rid, r = self.head(other)
            if r is None or (price is not None and (r[2] > price if side == "B" else r[2] < price)):
                break
            if r[0] == trader:
                self.drop(rid)
                continue
            fill = min(qty, r[3])
            b, s = (oid, rid) if side == "B" else (rid, oid)
            self.trades += 1
            self.volume += fill
            self.notional += r[2] * fill
            self.digest = (self.digest * 1_000_003 + b * 7 + s * 13 + r[2] * 17 + fill * 19 + self.trades) % MOD
            qty -= fill
            if fill == r[3]:
                self.drop(rid)
            else:
                r[3] -= fill
                self.sides[other].size[r[2]] -= fill
        return qty

    def new(self, oid, trader, side, price, qty, tif):
        if tif == "POST":
            _, r = self.head("S" if side == "B" else "B")
            if r is not None and (r[2] <= price if side == "B" else r[2] >= price):
                return
        left = self.match(oid, trader, side, price, qty)
        if left and tif != "IOC":
            self.entries += 1
            self.orders[oid] = [trader, side, price, left, self.entries]
            self.sides[side].add((oid, self.entries), price, left)

    def replace(self, oid, price, qty):
        o = self.orders.get(oid)
        if o is None:
            return
        if qty <= 0:
            self.drop(oid)
        elif price == o[2] and qty <= o[3]:
            self.sides[o[1]].size[price] -= o[3] - qty
            o[3] = qty
        else:
            self.drop(oid)
            self.new(oid, o[0], o[1], price, qty, "GTC")

    def quote(self):
        bp = self.sides["B"].best_price(self.orders) or 0
        ap = self.sides["S"].best_price(self.orders) or 0
        bs = self.sides["B"].size.get(bp, 0)
        as_ = self.sides["S"].size.get(ap, 0)
        self.quotes = (self.quotes * 1_000_033 + bp * 3 + ap + bs * 5 + as_ * 11) % MOD


def run(path):
    book = Book()
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            op = row["op"]
            if op == "N":
                book.new(int(row["id"]), row["trader"], row["side"], int(row["price"]), int(row["qty"]), row["tif"])
            elif op == "M":
                book.match(int(row["id"]), row["trader"], row["side"], None, int(row["qty"]))
            elif op == "C":
                if int(row["id"]) in book.orders:
                    book.drop(int(row["id"]))
            elif op == "R":
                book.replace(int(row["id"]), int(row["price"]), int(row["qty"]))
            else:
                raise ValueError(op)
            book.quote()
    return "{} {} {} {} {}".format(book.trades, book.volume, book.notional, book.digest, book.quotes)


# validate against the provided reference output and the reference engine on a prefix
assert run("data/orders_small.csv") == open("data/orders_small.out").read().strip()
spec = importlib.util.spec_from_file_location("engine", "data/engine.py")
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
import os, tempfile
with tempfile.TemporaryDirectory() as tmp:
    lines = open("data/orders.csv").read().splitlines(True)
    p = os.path.join(tmp, "prefix.csv")
    open(p, "w").writelines(lines[:4001])
    assert run(p) == engine.run(p)
print(run("data/orders.csv"))
