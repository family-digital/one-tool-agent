"""Reference solution (numpy only).

Return map on the section y = 0 (crossed upwards), computed with fixed-step RK4 on
plain floats and the crossing located by Newton on the last step size. Periodic
orbits of period 1, 2, 4 returns found by Newton on P^n(p) - p, the Jacobian of
P^n by central differences. The fourth period doubling (period-8 orbit -> period-16) is reported.
A period doubling of the period-n orbit is where its
leading multiplier passes -1; located by scanning c from the settled attractor,
then bisection, following the orbit by continuation.
"""
import importlib.util
import sys
sys.dont_write_bytecode = True   # leave data/ untouched
import numpy as np

spec = importlib.util.spec_from_file_location("model", "data/model.py")
model = importlib.util.module_from_spec(spec); spec.loader.exec_module(model)
a, b = model.A, model.B
H = 0.004

def step(x, y, z, c, h):
    def f(x, y, z):
        return -y - z, x + a * y, b + z * (x - c)
    k1 = f(x, y, z)
    k2 = f(x + h / 2 * k1[0], y + h / 2 * k1[1], z + h / 2 * k1[2])
    k3 = f(x + h / 2 * k2[0], y + h / 2 * k2[1], z + h / 2 * k2[2])
    k4 = f(x + h * k3[0], y + h * k3[1], z + h * k3[2])
    return (x + h / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]),
            y + h / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]),
            z + h / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]))

def ret(p, c, n):
    """n upward crossings of y = 0 starting on the section at (x, 0, z)."""
    x, y, z = p[0], 0.0, p[1]
    for _ in range(n):
        # leave the section first
        for _ in range(10):
            x, y, z = step(x, y, z, c, H)
        while True:
            xn, yn, zn = step(x, y, z, c, H)
            if y < 0 <= yn:
                break
            x, y, z = xn, yn, zn
        # Newton on the step length h so that y(h) = 0 (dy/dt = x + a y)
        h = H * (-y) / (yn - y)
        for _ in range(4):
            xh, yh, zh = step(x, y, z, c, h)
            h -= yh / (xh + a * yh)
        x, y, z = step(x, y, z, c, h)
    return np.array([x, z])

def jac(p, c, n, e=1e-5):
    D = np.empty((2, 2))
    for j in range(2):
        d = np.zeros(2); d[j] = e
        D[:, j] = (ret(p + d, c, n) - ret(p - d, c, n)) / (2 * e)
    return D

def periodic(p, c, n):
    for _ in range(30):
        r = ret(p, c, n) - p
        D = jac(p, c, n)
        dp = np.linalg.solve(D - np.eye(2), -r)
        p = p + dp
        if np.max(np.abs(dp)) < 1e-10:
            return p, jac(p, c, n)
    raise RuntimeError(f"Newton failed at c={c}, n={n}")

def lead(D):
    ev = np.linalg.eigvals(D)
    v = ev[np.argmax(np.abs(ev))]
    assert abs(v.imag) < 1e-8
    return v.real

def settle(c, n_skip=2500):
    p = np.array([2.0, 0.5])
    p = ret(p, c, 50)
    for _ in range(n_skip // 50):
        p = ret(p, c, 50)
    return p

def doubling(n, lo, hi, dc):
    """Scan c upward; the period-n attractor's leading multiplier crosses -1."""
    c = lo
    p, D = periodic(settle(c), c, n)
    if n > 1:   # must be the new orbit, not the old one it doubled from
        assert np.max(np.abs(ret(p, c, n // 2) - p)) > 1e-4, "converged to the parent orbit"
    m = lead(D)
    print(f"#  n={n} c={c:.4f} multiplier {m:+.5f}", file=sys.stderr, flush=True)
    while c < hi:
        c2 = c + dc
        p2, D2 = periodic(p.copy(), c2, n)       # continuation from the previous orbit
        m2 = lead(D2)
        print(f"#  n={n} c={c2:.4f} multiplier {m2:+.5f}", file=sys.stderr, flush=True)
        if m2 <= -1 < m:
            lo_c, hi_c, plo = c, c2, p
            while hi_c - lo_c > 1e-9:
                mid = 0.5 * (lo_c + hi_c)
                pm, Dm = periodic(plo.copy(), mid, n)
                if lead(Dm) > -1:
                    lo_c, plo = mid, pm
                else:
                    hi_c = mid
            return 0.5 * (lo_c + hi_c)
        c, p, m = c2, p2, m2
    raise RuntimeError("no period doubling found")

c1 = doubling(1, 2.55, 3.0, 0.05)
print(f"# first period doubling  c1 = {c1:.7f}", file=sys.stderr, flush=True)
c2 = doubling(2, c1 + 0.1, 4.0, 0.05)
print(f"# second period doubling c2 = {c2:.7f}", file=sys.stderr, flush=True)
c3 = doubling(4, c2 + 0.03, c2 + 0.4, 0.02)
print(f"# third period doubling  c3 = {c3:.7f}", file=sys.stderr, flush=True)
c4 = doubling(8, c3 + 0.01, c3 + 0.12, 0.005)
print(f"# fourth period doubling c4 = {c4:.7f}", file=sys.stderr, flush=True)
print(f"{c4:.5f}")
