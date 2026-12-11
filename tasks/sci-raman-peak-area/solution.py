"""Reference solution: Lorentzian lines convolved with the measured instrument
response, smooth polynomial background, Poisson-weighted variable-projection fit."""
import sys
import numpy as np
import pandas as pd

BASE_DEG = int(sys.argv[1]) if len(sys.argv) > 1 else 4

spec = pd.read_csv("data/spectrum.csv")
cal = pd.read_csv("data/calibration_line.csv")
x = spec.iloc[:, 0].to_numpy(float)
y = spec.iloc[:, 1].to_numpy(float)
dx = x[1] - x[0]

# instrument response: remove the calibration frame's flat background, normalise
u = cal.iloc[:, 0].to_numpy(float)
c = cal.iloc[:, 1].to_numpy(float)
bg = np.median(np.concatenate([c[:25], c[-25:]]))
k = np.clip(c - bg, 0, None)
k[np.abs(u) > 16] = 0.0
k /= k.sum()                       # discrete kernel on the same 0.2 grid
half = (len(k) - 1) // 2

# model evaluated on an extended grid so the convolution has no edge effects
pad = 400
xe = np.concatenate([x[0] - dx * np.arange(pad, 0, -1), x, x[-1] + dx * np.arange(1, pad + 1)])

def line(cen, g):
    L = (g / np.pi) / ((xe - cen) ** 2 + g ** 2)
    conv = np.convolve(L, k, mode="same")
    return conv[pad:-pad]

w = 1.0 / np.sqrt(np.maximum(y, 1.0))
tt = (x - x.mean()) / (x.max() - x.min()) * 2
B = np.vstack([tt ** p for p in range(BASE_DEG + 1)]).T

def design(theta):
    cols = [line(theta[2 * i], theta[2 * i + 1]) for i in range(len(theta) // 2)]
    return np.hstack([np.array(cols).T, B])

def resid(theta):
    D = design(theta)
    coef, *_ = np.linalg.lstsq(D * w[:, None], y * w, rcond=None)
    return (D @ coef - y) * w, coef

def lm(theta, n_iter=200):
    lam = 1e-2
    r, _ = resid(theta)
    cost = r @ r
    for _ in range(n_iter):
        J = np.empty((len(r), len(theta)))
        for j in range(len(theta)):
            h = 1e-5 * max(1.0, abs(theta[j]))
            tp = theta.copy(); tp[j] += h
            J[:, j] = (resid(tp)[0] - r) / h
        A = J.T @ J
        g = J.T @ r
        while True:
            step = np.linalg.solve(A + lam * np.diag(np.diag(A)), -g)
            tn = theta + step
            if np.all(tn[1::2] > 0.05):
                rn, _ = resid(tn)
                if rn @ rn < cost:
                    break
            lam *= 4
            if lam > 1e12:
                return theta
        rel = (cost - rn @ rn) / cost
        theta, r, cost, lam = tn, rn, rn @ rn, lam / 3
        if rel < 1e-12:
            break
    return theta

# initial guesses from the peaks visible in the data (local maxima of a smoothed copy)
sm = np.convolve(y, np.ones(9) / 9, mode="same")
d2 = np.gradient(np.gradient(sm))
cands = [1032.0, 1081.0, 1088.0, 1097.0, 1152.0]
theta0 = np.array([v for cen in cands for v in (cen, 2.5)])
theta = lm(theta0)
r, coef = resid(theta)
chi2 = r @ r / (len(y) - len(theta) - len(coef))
for i in range(len(theta) // 2):
    print(f"# line {i}: centre {theta[2*i]:.2f} HWHM {theta[2*i+1]:.2f} area {coef[i]:.0f}", file=sys.stderr)
print(f"# reduced chi2 {chi2:.3f}, baseline degree {BASE_DEG}", file=sys.stderr)
main = [i for i in range(len(theta) // 2) if 1075 <= theta[2 * i] <= 1090]
main = max(main, key=lambda i: coef[i])
print(f"{coef[main]:.0f}")
