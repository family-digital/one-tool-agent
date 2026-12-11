"""Generate data/ for sci-stiff-kinetics and print the ground truth: k2 at 30.0 C (s^-1).

Mechanism (full, stiff):
  A + B -> C      k1   (mM^-1 s^-1)
  C -> A + B      km1  (s^-1)
  C -> D + B      k2   (s^-1)          <- asked for, at 303.15 K
  D + A -> E      k3   (mM^-1 s^-1)
Every rate constant follows Arrhenius' law. Observed: total A (A + C) and D,
with multiplicative noise and a few gross errors.
"""
import os
import numpy as np
from scipy.integrate import solve_ivp

rng = np.random.default_rng(77031)
os.makedirs("data", exist_ok=True)
R = 8.314462618
TREF = 298.15
# value at 298.15 K, activation energy (J/mol)
P = dict(k1=(4.0e3, 18e3), km1=(1.2e4, 46e3), k2=(0.0331, 71e3), k3=(0.0019, 38e3))

def rate(name, T):
    v, Ea = P[name]
    return v * np.exp(-Ea / R * (1 / T - 1 / TREF))

def run(T, A0, B0, t):
    k1, km1, k2, k3 = (rate(n, T) for n in ("k1", "km1", "k2", "k3"))
    def rhs(_, s):
        A, B, C, D, E = s
        r1 = k1 * A * B - km1 * C; r2 = k2 * C; r3 = k3 * D * A
        return [-r1 - r3, -r1 + r2, r1 - r2, r2 - r3, r3]
    def jac(_, s):
        A, B, C, D, E = s
        return np.array([
            [-k1 * B - k3 * D, -k1 * A, km1, -k3 * A, 0],
            [-k1 * B, -k1 * A, km1 + k2, 0, 0],
            [k1 * B, k1 * A, -km1 - k2, 0, 0],
            [-k3 * D, 0, k2, -k3 * A, 0],
            [k3 * D, 0, 0, k3 * A, 0]])
    sol = solve_ivp(rhs, (0, t[-1]), [A0, B0, 0, 0, 0], method="Radau", jac=jac,
                    t_eval=t, rtol=1e-10, atol=1e-13)
    assert sol.success
    return sol.y

temps_C = [15.0, 25.0, 37.0, 45.0]
design = [(0.6, 0.20), (2.5, 0.20), (9.0, 0.06), (25.0, 0.15)]
rows = []
run_id = 0
for TC in temps_C:
    T = TC + 273.15
    k2T = rate("k2", T)
    for A0, B0 in design:
        run_id += 1
        tend = float(np.round(12.0 / k2T))
        n = 30
        u = np.sort(rng.uniform(0, 1, n))
        t = np.unique(np.clip(np.round(tend * u ** 1.5, 1), 0.5, None))
        A, B, C, D, E = run(T, A0, B0, t)
        yA = (A + C) * np.exp(rng.normal(0, 0.02, len(t)))
        yD = D * np.exp(rng.normal(0, 0.02, len(t))) + rng.normal(0, 0.002, len(t))
        for ti, a, d in zip(t, yA, yD):
            rows.append([run_id, TC, A0, B0, ti, a, d])

bad = rng.choice(len(rows), 5, replace=False)
for j, b in enumerate(bad):
    col = 5 if j % 2 == 0 else 6
    rows[b][col] *= (10.0 if j < 3 else 0.1)
with open("data/kinetics.csv", "w") as f:
    f.write("run,temperature_C,A0_mM,B0_mM,time_s,A_total_mM,D_mM\n")
    for r in rows:
        f.write(f"{r[0]},{r[1]:.1f},{r[2]:g},{r[3]:g},{r[4]:.1f},{r[5]:.4f},{r[6]:.4f}\n")
print(f"{rate('k2', 303.15):.5g}")
