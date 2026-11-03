import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

MODELS = ["LSTM", "BiLSTM", "GRU"]
STRATEGI = ["ST-1", "ST-2", "ST-3"]

p = argparse.ArgumentParser()
p.add_argument("--model", choices=MODELS, default="LSTM")
p.add_argument("--strategi", choices=STRATEGI, default="ST-1")
p.add_argument("--komoditas", type=int, default=1)
p.add_argument("--wilayah", type=int, default=37)
p.add_argument("--window", type=int, default=28)
p.add_argument("--horizon", type=int, default=30)
p.add_argument("--seed", type=int, default=42)
a = p.parse_args()

# Kode skenario mengikuti scenario_code() di config.py
kode = f"K{STRATEGI.index(a.strategi) * 3 + MODELS.index(a.model) + 1:02d}"

pola = (f"hasil/{kode}_k{a.komoditas}_w{a.wilayah}_target-difference_"
        f"win{a.window}_h{a.horizon}_*_seed{a.seed}_s{a.seed}.json")
cari = sorted(glob.glob(pola), key=os.path.getmtime)
if not cari:
    sys.exit(f"Tidak ada file MIMO yang cocok dengan pola: {pola}")
if len(cari) > 1:
    print("[PERINGATAN] Lebih dari satu file cocok, dipakai yang terbaru:")
    for f in cari:
        print("  ", f)

file_rek = (f"hasil/rekursif_{a.model}_k{a.komoditas}_difference_win{a.window}"
            f"_h{a.horizon}_{a.strategi}_seed{a.seed}.json")

mimo = json.load(open(cari[-1]))
rek = json.load(open(file_rek))

print("MIMO     :", cari[-1], "| epoch aktual", mimo["epoch_aktual"])
print("Rekursif :", file_rek, "| epoch aktual", rek["epoch_aktual"])

# Pemeriksaan kesetaraan jendela uji
assert mimo["data"]["uji"] == rek["n_uji"], (mimo["data"]["uji"], rek["n_uji"])

# --- Metrik per langkah h1..hH (untuk lampiran) ---
rows = []
naive_beda = False
for h in range(1, a.horizon + 1):
    m = mimo["metrik_per_langkah"][f"h{h}"]
    r = rek["metrik_per_langkah"][f"h{h}"]
    n = mimo["metrik_naive_per_langkah"][f"h{h}"]
    n2 = rek["metrik_naive_per_langkah"][f"h{h}"]
    if not np.isclose(n["rmse"], n2["rmse"], rtol=1e-6):
        naive_beda = True
    rows.append(dict(
        h=h,
        rmse_mimo=m["rmse"], rmse_rek=r["rmse"], rmse_naive=n["rmse"],
        mae_mimo=m["mae"], mae_rek=r["mae"], mae_naive=n["mae"],
        mape_mimo=m["mape"], mape_rek=r["mape"], mape_naive=n["mape"],
    ))
per_langkah = pd.DataFrame(rows)
per_langkah.to_csv(f"hasil/perbandingan_{a.model}_{a.strategi}_per_langkah.csv",
                   index=False)

if naive_beda:
    print("[PERINGATAN] Naive di kedua JSON berbeda: jendela uji tidak identik, "
          "perbandingan tidak sepenuhnya sebanding.")


# --- Tabel gabungan 1..H ---
def gabung(s, kolom):
    """RMSE digabung lewat akar rata-rata kuadrat; MAE/MAPE lewat rata-rata."""
    if kolom.startswith("rmse"):
        return float(np.sqrt((s[kolom] ** 2).mean()))
    return float(s[kolom].mean())


daftar_h = [h for h in (1, 7, 14, 21, 30) if h <= a.horizon]
if a.horizon not in daftar_h:
    daftar_h.append(a.horizon)

tabel = []
for H in daftar_h:
    s = per_langkah[per_langkah.h <= H]
    tabel.append({
        "Horizon": H,
        "RMSE MIMO": gabung(s, "rmse_mimo"),
        "RMSE Rekursif": gabung(s, "rmse_rek"),
        "RMSE Naive": gabung(s, "rmse_naive"),
        "MAE MIMO": gabung(s, "mae_mimo"),
        "MAE Rekursif": gabung(s, "mae_rek"),
        "MAE Naive": gabung(s, "mae_naive"),
        "MAPE MIMO (%)": gabung(s, "mape_mimo"),
        "MAPE Rekursif (%)": gabung(s, "mape_rek"),
        "MAPE Naive (%)": gabung(s, "mape_naive"),
    })

tabel = pd.DataFrame(tabel)
out_csv = f"hasil/perbandingan_{a.model}_{a.strategi}_h{a.horizon}.csv"
tabel.to_csv(out_csv, index=False)

fmt0 = "{:,.0f}".format
fmt2 = "{:.2f}".format
print(f"\n=== {a.model} | {a.strategi} | MIMO vs Rekursif vs Naive (gabungan langkah 1..H) ===")
print(tabel.to_string(
    index=False,
    formatters={
        "RMSE MIMO": fmt0, "RMSE Rekursif": fmt0, "RMSE Naive": fmt0,
        "MAE MIMO": fmt0, "MAE Rekursif": fmt0, "MAE Naive": fmt0,
        "MAPE MIMO (%)": fmt2, "MAPE Rekursif (%)": fmt2, "MAPE Naive (%)": fmt2,
    },
))

# Rasio terhadap naive (di bawah 1 = lebih baik dari naive)
rasio = pd.DataFrame({
    "Horizon": tabel["Horizon"],
    "RMSE MIMO/Naive": tabel["RMSE MIMO"] / tabel["RMSE Naive"],
    "RMSE Rek/Naive": tabel["RMSE Rekursif"] / tabel["RMSE Naive"],
    "MAE MIMO/Naive": tabel["MAE MIMO"] / tabel["MAE Naive"],
    "MAE Rek/Naive": tabel["MAE Rekursif"] / tabel["MAE Naive"],
})
print("\nRasio terhadap naive (di bawah 1 = model mengalahkan naive):")
print(rasio.to_string(index=False, float_format=fmt2))

print("\nCSV tabel      :", out_csv)
print("CSV per langkah:", f"hasil/perbandingan_{a.model}_{a.strategi}_per_langkah.csv")