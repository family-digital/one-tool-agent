"""Ground truth for sci-period-doubling (scipy allowed here).

System: x' = -y - z, y' = x + a y, z' = b + z (x - c), a = 0.23, b = 0.29.
Poincare section y = 0 crossed upwards. For the attracting period-2^k orbit
(k = 0, 1, 2, 3) find c where a Floquet multiplier of its return map passes -1.
Writes data/model.py (the system as the agent sees it) and prints the fourth
period-doubling value c4 (period-8 -> period-16).
"""
import os
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

A, B = 0.23, 0.29

def rhs(t, u, c):
    x, y, z = u[:3]
    J = np.array([[0, -1, -1], [1, A, 0], [u[2], 0, u[0] - c]])
    M = u[3:].reshape(3, 3)
    return np.concatenate([[-y - z, x + A * y, B + z * (x - c)], (J @ M).ravel()])

def sect(t, u, c):
    return u[1]
sect.direction = 1

def return_map(p, c, n):
    """Map (x, z) on the section through n returns; also its 2x2 Jacobian."""
    u = np.concatenate([[p[0], 0.0, p[1]], np.eye(3).ravel()])
    t = 0.0
    for _ in range(n):
        sol = solve_ivp(rhs, (t, t + 100), u, args=(c,), events=sect, method="DOP853",
                        rtol=1e-12, atol=1e-13, dense_output=False)
        # skip the starting point itself: integrate a little before arming the event
        te = [x for x in sol.t_events[0] if x > t + 1e-6]
        if not te:
            raise RuntimeError("no return")
        k = list(sol.t_events[0]).index(te[0])
        u = sol.y_events[0][k]
        t = te[0]
        # restart from the event point
    x, y, z = u[:3]
    M = u[3:].reshape(3, 3)
    f = np.array([-y - z, x + A * y, B + z * (x - c)])
    # project the monodromy onto the section (account for the varying return time)
    P = M - np.outer(f, M[1, :]) / f[1]
    D = P[np.ix_([0, 2], [0, 2])]
    return np.array([x, z]), D

def orbit(c, n, p):
    for _ in range(40):
        q, D = return_map(p, c, n)
        r = q - p
        if np.max(np.abs(r)) < 1e-11:
            return p, D
        p = p - np.linalg.solve(D - np.eye(2), r)
    raise RuntimeError("Newton did not converge")

def settle(c, n_skip=3000):
    u = np.concatenate([[1.0, 1.0, 0.0], np.eye(3).ravel()])
    sol = solve_ivp(rhs, (0, 6 * n_skip), u, args=(c,), events=sect, method="DOP853", rtol=1e-11, atol=1e-12)
    ev = sol.y_events[0][-1]
    return np.array([ev[0], ev[2]])

def min_mult(c, n, guess):
    p, D = orbit(c, n, guess.copy())
    ev = np.linalg.eigvals(D)
    assert np.all(np.abs(ev.imag) < 1e-9), ev
    return float(ev[np.argmax(np.abs(ev))].real), p   # the leading (non-trivial) multiplier

def pd_point(n, lo, hi, step):
    """Settle on the attractor at lo, then follow the period-n orbit by continuation
    while c increases, until its leading multiplier passes -1; then Brent."""
    p = settle(lo)
    c_prev, m_prev, p_prev = None, None, None
    for c in np.arange(lo, hi, step):
        m, p = min_mult(c, n, p)
        if n > 1:
            q, _ = return_map(p, c, n // 2)
            assert np.max(np.abs(q - p)) > 1e-4, "converged to the parent orbit"
        print(f"#   n={n} c={c:.4f} leading multiplier {m:+.5f}", flush=True)
        if m_prev is not None and m_prev > -1 >= m:
            g = p_prev
            return brentq(lambda cc: min_mult(cc, n, g)[0] + 1.0, c_prev, c, xtol=1e-12)
        c_prev, m_prev, p_prev = c, m, p
    raise RuntimeError("no crossing")

MODEL = '''"""A three-variable autonomous flow.

    dx/dt = -y - z
    dy/dt =  x + A*y
    dz/dt =  B + z*(x - c)

A and B are fixed; c is the control parameter.
"""
A = 0.23
B = 0.29


def rhs(state, c):
    x, y, z = state
    return (-y - z, x + A * y, B + z * (x - c))
'''

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    with open("data/model.py", "w") as f:
        f.write(MODEL)
    c1 = pd_point(1, 2.60, 2.80, 0.05)
    print(f"# c1 = {c1:.10f}", flush=True)
    c2 = pd_point(2, 3.40, 3.80, 0.05)
    print(f"# c2 = {c2:.10f}", flush=True)
    c3 = pd_point(4, c2 + 0.02, c2 + 0.30, 0.02)
    print(f"# c3 = {c3:.10f}", flush=True)
    c4 = pd_point(8, c3 + 0.01, c3 + 0.12, 0.005)
    print(f"# c4 = {c4:.10f}", flush=True)
    print(f"{c4:.6f}")
