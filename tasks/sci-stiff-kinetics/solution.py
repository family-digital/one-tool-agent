"""Reference solution: rapid-equilibrium reduction of the stiff mechanism, Arrhenius
(van 't Hoff for the binding constant) temperature dependence, one global robust
weighted least-squares fit (gross errors rejected iteratively), Levenberg-Marquardt."""
import sys
import numpy as np
import pandas as pd

R = 8.314462618
TREF = 303.15          # parameterise at the temperature asked for
df = pd.read_csv("data/kinetics.csv")
exps = []
for _, g in df.groupby("run"):
    g = g.sort_values("time_s")
    exps.append(dict(T=g.temperature_C.iloc[0] + 273.15, A0=g.A0_mM.iloc[0], B0=g.B0_mM.iloc[0],
                     t=g.time_s.to_numpy(float), yA=g.A_total_mM.to_numpy(float),
                     yD=g.D_mM.to_numpy(float)))

def free_A(Atot, K, B0):
    # Atot = A + K A B0 / (1 + K A)  ->  K A^2 + (1 + K B0 - K Atot) A - Atot = 0
    b = 1 + K * B0 - K * Atot
    return (-b + np.sqrt(b * b + 4 * K * Atot)) / (2 * K)

def consts(p, T):
    x = 1 / T - 1 / TREF
    K = np.exp(p[0] - p[1] * 1e4 * x / R)     # p[1]: -dH/1e4 (J/mol), sign absorbed
    k2 = np.exp(p[2] - p[3] * 1e4 * x / R)
    k3 = np.exp(p[4] - p[5] * 1e4 * x / R)
    return K, k2, k3

def simulate(p, e, nstep=1500):
    K, k2, k3 = consts(p, e["T"])
    B0 = e["B0"]
    def f(s):
        At, D = s
        A = free_A(At, K, B0)
        C = At - A
        return np.array([-k2 * C - k3 * D * A, k2 * C - k3 * D * A])
    h = e["t"][-1] / nstep
    s = np.array([e["A0"], 0.0]); traj = [s]
    for _ in range(nstep):
        a = f(s); b = f(s + h / 2 * a); c = f(s + h / 2 * b); d = f(s + h * c)
        s = s + h / 6 * (a + 2 * b + 2 * c + d); traj.append(s)
    traj = np.array(traj); ts = np.linspace(0, e["t"][-1], nstep + 1)
    return np.interp(e["t"], ts, traj[:, 0]), np.interp(e["t"], ts, traj[:, 1])

def residuals(p, masks):
    out = []
    for e, (mA, mD) in zip(exps, masks):
        At, D = simulate(p, e)
        rA = (e["yA"] - At) / np.sqrt((0.02 * At) ** 2 + 0.002 ** 2)
        rD = (e["yD"] - D) / np.sqrt((0.02 * D) ** 2 + 0.002 ** 2)
        out.append(np.where(mA, rA, 0.0)); out.append(np.where(mD, rD, 0.0))
    return np.concatenate(out)

def lm(p, masks, iters=100):
    lam = 1e-3; r = residuals(p, masks); cost = r @ r
    for _ in range(iters):
        J = np.empty((len(r), len(p)))
        for j in range(len(p)):
            q = p.copy(); q[j] += 1e-6; J[:, j] = (residuals(q, masks) - r) / 1e-6
        A = J.T @ J; g = J.T @ r
        while True:
            pn = p + np.linalg.solve(A + lam * np.diag(np.diag(A)), -g)
            rn = residuals(pn, masks)
            if rn @ rn < cost: break
            lam *= 5
            if lam > 1e10: return p, J, cost
        done = (cost - rn @ rn) < 1e-10 * cost
        p, r, cost, lam = pn, rn, rn @ rn, lam / 3
        if done: break
    return p, J, cost

full = [(np.ones_like(e["t"], bool), np.ones_like(e["t"], bool)) for e in exps]
masks = full
p = np.array([np.log(0.3), 0.0, np.log(0.03), 5.0, np.log(0.002), 5.0])
for rnd in range(8):
    p, J, cost = lm(p, masks)
    r = residuals(p, full)      # every point, rejected ones included, against the current fit
    new, k = [], 0
    for e in exps:
        n = len(e["t"])
        new.append((np.abs(r[k:k + n]) < 4, np.abs(r[k + n:k + 2 * n]) < 4))
        k += 2 * n
    if all((a == c).all() and (b == d).all() for (a, b), (c, d) in zip(new, masks)):
        break
    masks = new
nrej = sum((~a).sum() + (~b).sum() for a, b in masks)
dof = sum(a.sum() + b.sum() for a, b in masks) - len(p)
cov = np.linalg.inv(J.T @ J) * cost / dof
K, k2, k3 = consts(p, TREF)
print(f"# at 30 C: K={K:.4g} /mM k2={k2:.5g} /s k3={k3:.4g} /mM/s; Ea2={p[3]*10:.1f} kJ/mol; "
      f"rejected={nrej} chi2/dof={cost/dof:.3f} rel.sd(k2)={np.sqrt(cov[2,2]):.4f}", file=sys.stderr)
print(f"{k2:.4g}")
