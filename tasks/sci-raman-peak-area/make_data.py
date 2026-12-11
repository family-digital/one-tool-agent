"""Generate data/ for sci-raman-peak-area and print the ground truth."""
import os
import numpy as np

rng = np.random.default_rng(20261208)
os.makedirs("data", exist_ok=True)

x = np.round(np.arange(1000.0, 1200.0 + 1e-9, 0.2), 1)

# Instrument line-spread function: asymmetric (Gaussian core with an exponential
# tail on the high-wavenumber side), normalised to unit area.
def lsf(u):
    sig, tau, frac = 1.6, 2.5, 0.35
    g = np.exp(-0.5 * (u / sig) ** 2) / (sig * np.sqrt(2 * np.pi))
    e = np.where(u >= 0, np.exp(-u / tau) / tau, 0.0)
    # smooth the exponential's leading edge with the same Gaussian core
    k = np.exp(-0.5 * (np.arange(-60, 61) * 0.05 / sig) ** 2)
    k /= k.sum()
    e = np.convolve(e, k, mode="same")
    return (1 - frac) * g + frac * e

def lorentz(xx, c, gamma):
    return (gamma / np.pi) / ((xx - c) ** 2 + gamma ** 2)

# fine grid for the forward model
fine = np.arange(940.0, 1260.0, 0.05)
ku = np.arange(-40.0, 40.0 + 1e-9, 0.05)
K = lsf(ku)
K /= K.sum()

peaks = [  # centre, area (counts*cm^-1), HWHM
    (1032.4, 63000.0, 3.1),
    (1081.3, 109400.0, 2.4),
    (1087.6, 35500.0, 2.0),
    (1096.8, 81000.0, 4.2),
    (1151.7, 49500.0, 2.8),
]

sig_fine = np.zeros_like(fine)
for c, a, g in peaks:
    sig_fine += a * lorentz(fine, c, g)
conv = np.convolve(sig_fine, K, mode="same")
model = np.interp(x, fine, conv)
t = (x - 1100.0) / 100.0
baseline = 2500.0 + 700.0 * t - 500.0 * t ** 2 + 350.0 * np.exp(-0.5 * ((x - 1125.0) / 140.0) ** 2)
lam = model + baseline
SCALE = 4.0
counts = rng.poisson(SCALE * lam)
with open("data/spectrum.csv", "w") as f:
    f.write("raman_shift_cm-1,counts\n")
    for xi, ci in zip(x, counts):
        f.write(f"{xi:.1f},{ci}\n")

# calibration measurement of the instrument response: a narrow atomic line
# (intrinsically much narrower than the resolution) recorded on a 0.2 cm^-1 grid
u = np.round(np.arange(-20.0, 20.0 + 1e-9, 0.2), 1)
lsf_true = np.interp(u, ku, K / 0.05)
cal = rng.poisson(150000.0 * 0.2 * lsf_true + 90.0)
with open("data/calibration_line.csv", "w") as f:
    f.write("offset_cm-1,counts\n")
    for ui, ci in zip(u, cal):
        f.write(f"{ui:.1f},{ci}\n")

print(f"{SCALE * peaks[1][1]:.0f}")
