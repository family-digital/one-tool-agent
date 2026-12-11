"""Reference solution for df-freezer-excursions: reads data/ only."""
import glob
import os

import pandas as pd

frames = []
for path in sorted(glob.glob("data/readings/*/*.csv")):
    unit = os.path.basename(os.path.dirname(path))
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if "temp_c" in df.columns:
        t = pd.to_datetime(df["timestamp"], utc=True)
        val = pd.to_numeric(df["temp_c"].replace("", None), errors="coerce")
        celsius = val
    elif "temp_f" in df.columns:
        t = pd.to_datetime(df["epoch_ms"].astype("int64"), unit="ms", utc=True)
        val = pd.to_numeric(df["temp_f"].replace("", None), errors="coerce")
        celsius = (val - 32) * 5 / 9
    else:
        raise SystemExit(f"{path}: unknown header {list(df.columns)}")
    reset = (celsius - 85.0).abs() < 0.05
    frames.append(pd.DataFrame({
        "unit": unit,
        "slot": t.dt.round("15min"),
        "c": celsius.where(~reset),
    }))

r = pd.concat(frames, ignore_index=True).drop_duplicates()
# a slot with any valid reading keeps it (duplicates are identical)
r = r.sort_values(["unit", "slot", "c"]).groupby(["unit", "slot"], as_index=False)["c"].first()

total = 0
for unit, g in r.groupby("unit"):
    g = g.set_index("slot").sort_index()
    full = pd.date_range(g.index.min(), g.index.max(), freq="15min")
    hot = (g["c"].reindex(full) > -15.0).to_numpy()
    run = 0
    for h in hot:
        if h:
            run += 1
        else:
            total += run >= 2
            run = 0
    total += run >= 2
print(int(total))
