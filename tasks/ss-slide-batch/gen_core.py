import random
from collections import deque

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

def random_board(rng, R, C, nwalls, nveh):
    grid = [["." for _ in range(C)] for _ in range(R)]
    # target A: horizontal length 2 in a random row, goal at the right edge of that row
    ar = rng.randrange(R)
    vehicles = []  # (letter, horizontal, fixed, pos, length)
    gc = C - 1
    ac = rng.randrange(0, C - 3)
    grid[ar][ac] = grid[ar][ac + 1] = "A"
    vehicles.append(("A", True, ar, ac, 2))
    walls = 0
    tries = 0
    while walls < nwalls and tries < 500:
        tries += 1
        r, c = rng.randrange(R), rng.randrange(C)
        if grid[r][c] == "." and not (r == ar and c == gc):
            grid[r][c] = "#"; walls += 1
    li = 1
    tries = 0
    while li <= nveh and tries < 5000:
        tries += 1
        h = rng.random() < 0.45
        ln = rng.choice([2, 2, 2, 3, 3])
        if h:
            r = rng.randrange(R); c = rng.randrange(C - ln + 1)
            cells = [(r, c + i) for i in range(ln)]
            if r == ar:
                continue  # keep other horizontals off the target row
        else:
            r = rng.randrange(R - ln + 1); c = rng.randrange(C)
            cells = [(r + i, c) for i in range(ln)]
        if all(grid[y][x] == "." for y, x in cells):
            L = LETTERS[li]
            for y, x in cells:
                grid[y][x] = L
            vehicles.append((L, h, r if h else c, c if h else r, ln))
            li += 1
    return grid, (ar, gc)

def parse_vehicles(grid):
    R, C = len(grid), len(grid[0])
    cells = {}
    for r in range(R):
        for c in range(C):
            ch = grid[r][c]
            if ch not in ".#":
                cells.setdefault(ch, []).append((r, c))
    veh = []
    for L in sorted(cells):
        cs = sorted(cells[L])
        if all(r == cs[0][0] for r, c in cs) and len(cs) > 1:
            veh.append((L, True, cs[0][0], cs[0][1], len(cs)))
        else:
            veh.append((L, False, cs[0][1], cs[0][0], len(cs)))
    return veh

def make_graph(grid):
    R, C = len(grid), len(grid[0])
    veh = parse_vehicles(grid)
    wallmask = 0
    for r in range(R):
        for c in range(C):
            if grid[r][c] == "#":
                wallmask |= 1 << (r * C + c)
    masks = []  # per vehicle: list of occupancy mask per position
    for L, h, fixed, pos, ln in veh:
        lim = (C if h else R) - ln + 1
        ms = []
        for p in range(lim):
            m = 0
            for i in range(ln):
                m |= 1 << ((fixed * C + p + i) if h else ((p + i) * C + fixed))
            ms.append(m)
        masks.append(ms)
    start = tuple(v[3] for v in veh)
    def neighbors(s):
        occ = wallmask
        for i, p in enumerate(s):
            occ |= masks[i][p]
        out = []
        for i, p in enumerate(s):
            ms = masks[i]
            base = occ & ~ms[p]
            q = p - 1
            while q >= 0 and not (ms[q] & base):
                out.append(s[:i] + (q,) + s[i + 1:]); q -= 1
            q = p + 1
            while q < len(ms) and not (ms[q] & base):
                out.append(s[:i] + (q,) + s[i + 1:]); q += 1
        return out
    return veh, start, neighbors

def component(start, neighbors, cap):
    seen = {start}
    dq = deque([start])
    while dq:
        s = dq.popleft()
        for t in neighbors(s):
            if t not in seen:
                seen.add(t); dq.append(t)
                if len(seen) > cap:
                    return None
    return seen
