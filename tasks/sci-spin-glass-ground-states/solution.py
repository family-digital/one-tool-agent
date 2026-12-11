"""Reference solution.

1. Recover the geometry from the shuffled bond list: every spin has degree 4 and
   every bond lies on 4-cycles, so it is a square lattice on a torus. Two
   neighbours of a spin are perpendicular when they share a second common
   neighbour; that fixes directions, and the grid is grown plaquette by plaquette.
2. Exact ground-state energy and degeneracy: transfer sweep in the min-plus
   semiring with counts, along the longer direction with the shorter one as the
   frontier, batched over every state of the first column (to close the wrap).
"""
import json
import sys
from collections import defaultdict
import numpy as np

adj = defaultdict(dict)
for line in open("data/couplings.txt"):
    f = line.split("#")[0].split()
    if f:
        a, b, J = int(f[0]), int(f[1]), int(f[2])
        assert a != b and b not in adj[a], f"bad or repeated bond {a} {b}"
        adj[a][b] = J; adj[b][a] = J
nodes = sorted(adj)
assert {len(adj[v]) for v in nodes} == {4}, "not 4-regular"

def common(u, v, exclude):
    return [w for w in adj[u] if w in adj[v] and w not in exclude]

def straight(prev, cur):
    """The neighbour of cur continuing the line prev -> cur (shares no square with prev)."""
    out = [w for w in adj[cur] if w != prev and not common(w, prev, {cur})]
    assert len(out) == 1
    return out[0]

v0 = nodes[0]
n = list(adj[v0])
a = n[0]
perp = [w for w in n[1:] if common(a, w, {v0})]
b = perp[0]

def line(start, first):
    seq = [start, first]
    while True:
        nx = straight(seq[-2], seq[-1])
        if nx == start:
            return seq
        seq.append(nx)

col_line = line(v0, a)      # down the first column
row_line = line(v0, b)      # along the first row
L, W = len(col_line), len(row_line)
grid = np.full((L, W), -1, dtype=np.int64)
grid[:, 0] = col_line
grid[0, :] = row_line
for i in range(1, L):
    for j in range(1, W):
        c = common(grid[i, j - 1], grid[i - 1, j], {grid[i - 1, j - 1]})
        assert len(c) == 1
        grid[i, j] = c[0]
assert len(set(grid.ravel())) == L * W == len(nodes)
for i in range(L):
    for j in range(W):
        assert set(adj[grid[i, j]]) == {grid[(i + 1) % L, j], grid[i - 1, j], grid[i, (j + 1) % W], grid[i, j - 1]}
if L > W:
    grid, (L, W) = grid.T.copy(), (W, L)
print(f"# torus {L} x {W}", file=sys.stderr)

J = lambda u, v: adj[int(u)][int(v)]
N = 1 << L
st = np.arange(N)
spin = np.array([(((st >> r) & 1) * 2 - 1) for r in range(L)], dtype=np.int64)   # spin[r, state]
BIG = np.int64(1 << 40)

# internal energy of a column-0 state
e_first = np.zeros(N, np.int64)
for r in range(L):
    e_first -= J(grid[r, 0], grid[(r + 1) % L, 0]) * spin[r] * spin[(r + 1) % L]
# closing energy between the last column (frontier) and the first column (fixed state)
Jc = np.array([J(grid[r, W - 1], grid[r, 0]) for r in range(L)])

best, total = None, 0
CH = 512
for c0 in range(0, N, CH):
    first = st[c0:c0 + CH]
    S = len(first)
    E = np.full((S, N), BIG, np.int64); E[np.arange(S), first] = e_first[first]
    C = np.zeros((S, N), np.int64); C[np.arange(S), first] = 1
    for c in range(1, W):
        for r in range(L):
            v = grid[r, c]
            Jl = J(v, grid[r, c - 1])
            Ju = J(v, grid[r - 1, c]) if r > 0 else 0
            Jw = J(v, grid[0, c]) if r == L - 1 else 0
            A, B = N >> (r + 1), 1 << r
            E4 = E.reshape(S, A, 2, B); C4 = C.reshape(S, A, 2, B)
            field = (Jl * spin[r] + (Ju * spin[r - 1] if r > 0 else 0)
                     + (Jw * spin[0] if r == L - 1 else 0)).reshape(A, 2, B)
            En = np.empty_like(E4); Cn = np.empty_like(C4)
            for k, s in enumerate((-1, 1)):
                tot = E4 - s * field
                m = tot.min(axis=2)
                En[:, :, k, :] = m
                Cn[:, :, k, :] = (C4 * (tot == m[:, :, None, :])).sum(axis=2)
            E, C = En.reshape(S, N), Cn.reshape(S, N)
    close = -(Jc[:, None, None] * spin[:, None, :] * spin[:, first][:, :, None]).sum(axis=0)
    tot = E + close
    m = int(tot.min())
    k = int(C[tot == m].sum())
    if best is None or m < best:
        best, total = m, k
    elif m == best:
        total += k
print(json.dumps({"E0": best, "n_ground_states": total}))
