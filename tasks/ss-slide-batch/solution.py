"""Reference solution for ss-slide-batch: reads data/ only."""
from collections import deque

def parse(path):
    blocks = open(path).read().strip().split("\n\n")
    out = []
    for b in blocks:
        lines = b.strip().splitlines()
        num = int(lines[0].split()[1])
        R, C = map(int, lines[1].split()[1:3])
        _, tgt, gr, gc = lines[2].split()
        grid = lines[3:3 + R]
        assert len(grid) == R and all(len(r) == C for r in grid)
        out.append((num, R, C, tgt, int(gr), int(gc), grid))
    return out

def solve(R, C, tgt, gr, gc, grid):
    cells = {}
    walls = 0
    for r in range(R):
        for c in range(C):
            ch = grid[r][c]
            if ch == "#":
                walls |= 1 << (r * C + c)
            elif ch != ".":
                cells.setdefault(ch, []).append((r, c))
    names = sorted(cells)
    vs = []          # (positions -> mask list, goal positions set)
    start = []
    for n in names:
        cs = sorted(cells[n])
        horiz = len({r for r, _ in cs}) == 1
        ln = len(cs)
        if horiz:
            r0 = cs[0][0]
            ms = [sum(1 << (r0 * C + p + i) for i in range(ln)) for p in range(C - ln + 1)]
            start.append(cs[0][1])
        else:
            c0 = cs[0][1]
            ms = [sum(1 << ((p + i) * C + c0) for i in range(ln)) for p in range(R - ln + 1)]
            start.append(cs[0][0])
        vs.append(ms)
    ti = names.index(tgt)
    gbit = 1 << (gr * C + gc)
    goal_pos = {p for p, m in enumerate(vs[ti]) if m & gbit}
    start = tuple(start)
    if start[ti] in goal_pos:
        return 0
    dist = {start: 0}
    q = deque([start])
    nv = len(vs)
    while q:
        s = q.popleft()
        d = dist[s] + 1
        occ = walls
        for i in range(nv):
            occ |= vs[i][s[i]]
        for i in range(nv):
            ms = vs[i]; p = s[i]
            free = ~(occ & ~ms[p])
            for step in (-1, 1):
                x = p + step
                while 0 <= x < len(ms) and (ms[x] & free) == ms[x]:
                    t = s[:i] + (x,) + s[i + 1:]
                    if t not in dist:
                        if i == ti and x in goal_pos:
                            return d
                        dist[t] = d
                        q.append(t)
                    x += step
    return -1

ans = []
for num, R, C, tgt, gr, gc, grid in parse("data/puzzles.txt"):
    v = solve(R, C, tgt, gr, gc, grid)
    print("puzzle", num, v, flush=True)
    ans.append(v)
print(",".join(map(str, ans)))
