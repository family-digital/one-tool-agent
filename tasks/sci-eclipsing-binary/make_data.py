"""Generate data/ for sci-eclipsing-binary and print the ground truth (orbital period, d)."""
import os
import numpy as np

rng = np.random.default_rng(4242031)
os.makedirs("data", exist_ok=True)

NSTAR = 30
ids = [f"S{i:02d}" for i in range(1, NSTAR + 1)]
mean_mag = rng.uniform(11.0, 15.2, NSTAR)
mean_mag[ids.index("S03")] = 9.4           # bright: saturates on good nights
colour = rng.normal(0.0, 0.02, NSTAR)        # star-dependent extinction slope (mag/airmass)

EB, PULS, ROT = "S17", "S08", "S23"
mean_mag[ids.index(EB)] = 13.7
P_EB, T0_EB = 3.18724, 2459803.4172
P_PULS, P_ROT = 0.61273, 1.9104

def eb_lc(t):
    ph = ((t - T0_EB) / P_EB) % 1.0
    out = 0.003 * (1 - np.cos(4 * np.pi * ph))          # ellipsoidal
    for centre, depth, w in ((0.0, 0.066, 0.027), (0.5, 0.030, 0.027)):
        d = np.abs(((ph - centre + 0.5) % 1.0) - 0.5) / w
        out += np.where(d < 1, depth * np.clip(1 - d ** 2, 0, None) ** 0.6, 0.0)
    return out

def puls_lc(t):
    ph = (t / P_PULS + 0.37) % 1.0
    return 0.09 * (0.6 * np.sin(2 * np.pi * ph) + 0.25 * np.sin(4 * np.pi * ph + 0.9) + 0.1 * np.sin(6 * np.pi * ph + 1.7))

def rot_lc(t):
    amp = 0.03 + 0.015 * np.sin(2 * np.pi * t / 410.0)
    return amp * np.sin(2 * np.pi * t / P_ROT + 0.4 + 0.3 * np.sin(2 * np.pi * t / 290.0))

# observing log: three seasons, clear nights only, frames spaced through each night
frames = []
for season_start in (2459790.0, 2460150.0, 2460517.0):
    for night in range(118):
        if rng.uniform() > 0.55:
            continue
        mid = season_start + night + 0.5 + 0.08 * np.sin(2 * np.pi * night / 118)  # local midnight drift
        n = rng.integers(3, 11)
        start = mid - rng.uniform(0.05, 0.2)
        t = start + np.cumsum(rng.uniform(0.018, 0.045, n))
        for ti in t:
            ha = (ti - mid) * 2 * np.pi + (night - 59) / 118 * 1.4   # crude hour angle
            alt = np.clip(np.cos(ha) * 0.8 + 0.15, 0.25, 0.97)
            frames.append((ti, 1 / alt))
frames.sort()
frames = np.array(frames)
nf = len(frames)
t = frames[:, 0]
X = frames[:, 1]
zp = rng.normal(0, 0.07, nf) + np.where(rng.uniform(size=nf) < 0.05, rng.uniform(0.2, 1.2, nf), 0.0)
ext = 0.16 * (X - 1)

with open("data/frames.csv", "w") as f:
    f.write("frame,bjd_tdb,airmass,exposure_s\n")
    for i in range(nf):
        f.write(f"{i + 1},{t[i]:.6f},{X[i]:.3f},120\n")

with open("data/photometry.csv", "w") as f:
    f.write("frame,star,inst_mag,mag_err,flag\n")
    for s, sid in enumerate(ids):
        true = np.full(nf, mean_mag[s])
        if sid == EB:
            true = true + eb_lc(t)
        elif sid == PULS:
            true = true + puls_lc(t)
        elif sid == ROT:
            true = true + rot_lc(t)
        obs_noise = 0.004 + 0.006 * 10 ** (0.4 * (mean_mag[s] + zp - 13.0))
        obs_noise = np.minimum(obs_noise, 0.3)
        m = true - 2.5 + zp + ext + colour[s] * (X - 1) + rng.normal(0, 1, nf) * obs_noise
        flag = np.zeros(nf, int)
        if sid == "S03":
            sat = (zp + ext) < 0.03
            flag[sat] = 4
            m[sat] = m[sat] + rng.uniform(0.05, 0.4, sat.sum())   # saturated: too faint
        cosmic = rng.uniform(size=nf) < 0.004
        m[cosmic] = m[cosmic] - rng.uniform(0.2, 1.5, cosmic.sum())
        edge = rng.uniform(size=nf) < 0.003                       # star near a chip defect
        flag[edge] = 1
        m[edge] = m[edge] + rng.normal(0, 0.3, edge.sum())
        for i in range(nf):
            f.write(f"{i + 1},{sid},{m[i]:.4f},{obs_noise[i]:.4f},{flag[i]}\n")
print(f"frames={nf}", flush=True)
print(f"{P_EB}")
