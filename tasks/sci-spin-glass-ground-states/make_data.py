"""Generate data/ for sci-spin-glass-ground-states and print the ground truth.

A +-J Ising spin glass on an L x W square lattice with periodic boundaries in both
directions (a torus). Spin labels and bond order are shuffled so the file does not
reveal the geometry. Ground truth: exact ground-state energy and number of ground
states, by a min-plus transfer sweep (spin by spin) over the known geometry,
conditioned on the state of the first column, carrying counts.
"""
import os
import sys
import json
import itertools
import numpy as np

def lattice(L, W, rng):
    J = {}
    for c in range(W):
        for r in range(L):
            J[((r, c), ((r + 1) % L, c))] = int(rng.choice([-1, 1]))
            J[((r, c), (r, (c + 1) % W))] = int(rng.choice([-1, 1]))
    return J

def coupling(J, a, b):
    return J.get((a, b), J.get((b, a), 0))

def ground(L, W, J, chunk=256):
    """Exact (E0, count). Columns swept left to right; the first column's state is
    fixed (batched), spin (0,0) fixed to -1 and the count doubled (global flip)."""
    N = 1 << L
    st = np.arange(N)
    sp = [(((st >> r) & 1) * 2 - 1) for r in range(L)]
    INF = 1 << 30
    firsts = np.arange(0, N, 2)           # bit 0 clear: spin (0,0) = -1
    # internal energy of column 0 for each of its states
    e0 = np.zeros(N, np.int64)
    for r in range(L):
        e0 -= coupling(J, (r, 0), ((r + 1) % L, 0)) * sp[r] * sp[(r + 1) % L]
    best, count = None, 0
    for k in range(0, len(firsts), chunk):
        f = firsts[k:k + chunk]
        S = len(f)
        E = np.full((S, N), INF, np.int64)
        C = np.zeros((S, N), np.int64)
        E[np.arange(S), f] = e0[f]
        C[np.arange(S), f] = 1
        for c in range(1, W):
            for r in range(L):
                Jl = coupling(J, (r, c), (r, c - 1))
                Ju = coupling(J, (r, c), (r - 1, c)) if r > 0 else 0
                Jw = coupling(J, (r, c), (0, c)) if r == L - 1 else 0
                En = np.full((S, N), INF, np.int64); Cn = np.zeros((S, N), np.int64)
                for s in (-1, 1):
                    sb = (s + 1) // 2
                    for ob in (0, 1):
                        old = st[((st >> r) & 1) == ob]
                        new = (old & ~(1 << r)) | (sb << r)
                        e = -s * (Jl * (2 * ob - 1) + Ju * (sp[r - 1][old] if r > 0 else 0)
                                  + Jw * (sp[0][old] if r == L - 1 else 0))
                        tot = np.where(E[:, old] < INF, E[:, old] + e, INF)
                        cur = En[:, new]
                        better = tot < cur
                        same = (tot == cur) & (tot < INF)
                        Cn[:, new] = np.where(better, C[:, old], np.where(same, Cn[:, new] + C[:, old], Cn[:, new]))
                        En[:, new] = np.minimum(cur, tot)
                E, C = En, Cn
        # close the horizontal wrap: column W-1 (frontier) against column 0 (fixed state)
        close = np.zeros((S, N), np.int64)
        for r in range(L):
            Jr = coupling(J, (r, W - 1), (r, 0))
            close -= Jr * sp[r][None, :] * sp[r][f][:, None]
        tot = np.where(E < INF, E + close, INF)
        m = int(tot.min())
        n = int(C[tot == m].sum())
        if best is None or m < best:
            best, count = m, n
        elif m == best:
            count += n
    return best, 2 * count

def brute(L, W, J):
    sites = [(r, c) for c in range(W) for r in range(L)]
    best, cnt = None, 0
    for conf in itertools.product((-1, 1), repeat=len(sites)):
        s = dict(zip(sites, conf))
        e = -sum(v * s[a] * s[b] for (a, b), v in J.items())
        if best is None or e < best:
            best, cnt = e, 1
        elif e == best:
            cnt += 1
    return best, cnt

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        for L, W, seed in [(3, 3, 1), (3, 4, 2), (4, 3, 3), (4, 4, 4), (3, 5, 5), (4, 5, 6)]:
            J = lattice(L, W, np.random.default_rng(seed))
            print(f"torus {L}x{W}: brute force {brute(L, W, J)}  transfer sweep {ground(L, W, J)}", flush=True)
        sys.exit()
    L, W = 12, 15
    rng = np.random.default_rng(91817)
    J = lattice(L, W, rng)
    os.makedirs("data", exist_ok=True)
    perm = rng.permutation(L * W)
    label = {(r, c): int(perm[c * L + r]) for c in range(W) for r in range(L)}
    items = list(J.items())
    with open("data/couplings.txt", "w") as fh:
        fh.write("# i j J_ij\n")
        for k in rng.permutation(len(items)):
            (a, b), v = items[k]
            a, b = label[a], label[b]
            if rng.uniform() < 0.5:
                a, b = b, a
            fh.write(f"{a} {b} {v:+d}\n")
    E0, n = ground(L, W, J)
    print(json.dumps({"E0": E0, "n_ground_states": n}))
