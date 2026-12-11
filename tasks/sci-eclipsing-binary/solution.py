"""Reference solution: ensemble differential photometry, per-star airmass term,
robust clipping, variability census, phase-dispersion period search, eclipse
morphology to pick the true orbital period, fine refinement."""
import sys
import numpy as np
import pandas as pd

fr = pd.read_csv("data/frames.csv")
ph = pd.read_csv("data/photometry.csv")
ph = ph[ph.flag == 0]
M = ph.pivot(index="frame", columns="star", values="inst_mag").reindex(fr.frame)
t = fr.bjd_tdb.to_numpy()
X = fr.airmass.to_numpy()
stars = list(M.columns)
m = M.to_numpy()

use = np.ones(len(stars), bool)
for it in range(4):
    off = m - np.nanmedian(m, axis=0)
    zp = np.nanmedian(off[:, use], axis=1)            # per-frame ensemble zero point
    d = m - zp[:, None]
    # per-star airmass (colour) term and mean
    res = np.full_like(d, np.nan)
    for j in range(len(stars)):
        ok = np.isfinite(d[:, j])
        A = np.vstack([np.ones(ok.sum()), X[ok] - 1]).T
        c, *_ = np.linalg.lstsq(A, d[ok, j], rcond=None)
        res[ok, j] = d[ok, j] - A @ c
    mad = 1.4826 * np.nanmedian(np.abs(res - np.nanmedian(res, axis=0)), axis=0)
    # noise floor model per frame from the quiet stars: robust scatter of residuals
    use = mad < np.nanpercentile(mad, 60) * 2.0

# clip gross outliers per star (cosmic rays etc.) using a running robust scale
zres = res / mad
quality = np.nanmedian(np.abs(res[:, use]), axis=1)   # frames with poor transparency
good_frame = quality < 5 * np.nanmedian(quality)

def lc(j):
    ok = np.isfinite(res[:, j]) & good_frame & (np.abs(zres[:, j]) < 8)
    return t[ok], res[ok, j]

def pdm(tt, yy, freqs, nb=100):
    """Phase-dispersion statistic: within-bin variance / total variance, per trial frequency."""
    out = np.empty(len(freqs))
    tot = ((yy - yy.mean()) ** 2).sum()
    for i in range(0, len(freqs), 400):
        f = freqs[i:i + 400, None]
        b = (((tt[None, :] * f) % 1.0) * nb).astype(int)
        idx = (b + nb * np.arange(len(f))[:, None]).ravel()
        n = len(f) * nb
        cnt = np.bincount(idx, minlength=n).reshape(len(f), nb)
        s1 = np.bincount(idx, weights=np.broadcast_to(yy, b.shape).ravel(), minlength=n).reshape(len(f), nb)
        s2 = np.bincount(idx, weights=np.broadcast_to(yy * yy, b.shape).ravel(), minlength=n).reshape(len(f), nb)
        out[i:i + 400] = (s2 - s1 ** 2 / np.maximum(cnt, 1)).sum(axis=1) / tot
    return out

def folded(tt, yy, P, nb=100):
    b = (((tt / P) % 1.0) * nb).astype(int)
    return np.array([np.median(yy[b == k]) if np.any(b == k) else np.nan for k in range(nb)])

def refine(tt, yy, f0, half=3e-4, step=2e-7):
    g = np.arange(f0 - half, f0 + half, step)
    th = pdm(tt, yy, g)
    return g[np.argmin(th)], th.min()

# 1. period search on every star
freqs = np.arange(0.02, 4.0, 3e-5)
scan = {}
for j, s in enumerate(stars):
    tt, yy = lc(j)
    tt = tt - 2459000.0
    th = pdm(tt, yy, freqs)
    z = (np.median(th) - th.min()) / th.std()
    scan[s] = (tt, yy, freqs[np.argmin(th)], th.min(), z)
cands = sorted(scan, key=lambda s: -scan[s][4])[:5]
print("# strongest periodic signals:", [(s, round(1 / scan[s][2], 5), round(scan[s][3], 3), round(scan[s][4], 1)) for s in cands], file=sys.stderr)

# 2. morphology at the best period and at twice it: an eclipsing binary is flat
#    outside two narrow dips; folded at the true period the two dips differ in depth.
def describe(tt, yy, P, hw=0.012):
    """Depth of the deepest dip, depth half a cycle later (each with its standard
    error), and the fraction of the cycle spent below a quarter of the deepest dip."""
    phase = (tt / P) % 1.0
    shp = folded(tt, yy, P)
    shp = np.convolve(np.r_[shp[-2:], shp, shp[:2]], np.ones(5) / 5, mode="valid")
    base = np.nanmedian(shp)
    k1 = int(np.nanargmax(shp))
    c1 = (k1 + 0.5) / 100
    def depth(c):
        d = np.abs(((phase - c + 0.5) % 1.0) - 0.5)
        sel = yy[d < hw]
        return sel.mean() - base, sel.std() / np.sqrt(len(sel))
    (a1, e1), (a2, e2) = depth(c1), depth(c1 + 0.5)
    in_dip = np.mean(shp - base > 0.25 * (shp[k1] - base))
    return a1, e1, a2, e2, in_dip

best = None
for s in cands:
    tt, yy, f0, th0, z = scan[s]
    f1, th1 = refine(tt, yy, f0)
    f2, th2 = refine(tt, yy, f0 / 2, half=1.5e-4, step=1e-7)
    d1 = describe(tt, yy, 1 / f1)
    d2 = describe(tt, yy, 1 / f2)
    print(f"# {s}: P={1/f1:.5f} theta={th1:.3f} dip={d1[0]:.3f}+-{d1[1]:.3f} opposite={d1[2]:.3f}+-{d1[3]:.3f} "
          f"in-dip={d1[4]:.2f} | 2P={1/f2:.5f} theta={th2:.3f} dip={d2[0]:.3f}+-{d2[1]:.3f} "
          f"opposite={d2[2]:.3f}+-{d2[3]:.3f} in-dip={d2[4]:.2f}", file=sys.stderr)
    # eclipses: narrow dips, flat between them
    if d1[4] < 0.2 and d1[0] > 8 * d1[1]:
        # folded at twice the period, are the two dips of different depth?
        unequal = (d2[0] - d2[2]) > 4 * np.hypot(d2[1], d2[3]) and d2[2] > 4 * d2[3]
        P = 1 / f2 if unequal else 1 / f1
        if best is None or z > best[2]:
            best = (s, P, z)
s, P, z = best
print(f"# eclipsing binary: {s}", file=sys.stderr)
print(f"{P:.5f}")
