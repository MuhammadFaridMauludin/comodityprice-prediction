# #!/usr/bin/env python3
# """
# ABLASI FITUR + PERMUTATION IMPORTANCE untuk pipeline ml-service (LSTM MIMO, target difference).

# Memakai modul yang sudah ada (config.py, data.py, models.py) sehingga data, split, scaler,
# arsitektur, dan evaluasinya SAMA PERSIS dengan training/train.py. Simpan file ini satu folder
# dengan train.py lalu jalankan dari folder itu.

# Skenario (sama dengan opsi --fitur di train.py):
#   A1_harga              harga saja
#   A2_harga+cuaca        harga + suhu, kelembapan, curah_hujan
#   A3_harga+kalender     harga + is_ramadan, pre_eid, is_adha, is_nataru
#   A4_semua              semua fitur  (+ permutation importance per fitur dan per kelompok)
# Setiap skenario dijalankan pada beberapa seed; hasil dilaporkan rata-rata +- simpangan baku.

# Contoh:
#   python ablation.py --komoditas 1 --wilayah 37 --dari 2022-01-01 --sampai 2026-10-15
#   python ablation.py --komoditas 1 --wilayah 37 --sampai 2026-10-15 --strategi ST-3 --seeds 7 17 42
#   python ablation.py ... --epochs 2 --seeds 7     (uji cepat alur kode)

# Tidak menulis apa pun ke tabel evaluasi_model / hasil_prediksi / system-log, dan tidak menyimpan
# model .keras. Hasil: <out>/hasil_ablasi.xlsx, grafik PNG, dan cache per-run di <out>/cache
# (bisa dilanjutkan bila terhenti).

# Sanity check: A4_semua + ST-1 + seed 7 harus (hampir) sama dengan hasil K01 seed 7 di JSON-mu
# (metrik RMSE uji sekitar 13.299,6). Jika cocok, pipeline-nya identik.
# """
# import argparse
# import contextlib
# import hashlib
# import io
# import json
# import os
# import time
# import warnings

# import numpy as np
# import pandas as pd

# warnings.filterwarnings("ignore")
# os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

# import tensorflow as tf  # noqa: E402
# from tensorflow.keras import callbacks  # noqa: E402

# from config import FIXED, MODEL_CONFIG, MODELS, STRATEGIES  # noqa: E402
# from data import EVENT_COLS, WEATHER_COLS, load_series, prepare  # noqa: E402
# from models import build_model  # noqa: E402

# tf.get_logger().setLevel("ERROR")

# GROUPS = {"cuaca": WEATHER_COLS, "kalender": EVENT_COLS}


# def scenarios(all_cols):
#     return {
#         "A1_harga": ["harga"],
#         "A2_harga+cuaca": ["harga"] + list(WEATHER_COLS),
#         "A3_harga+kalender": ["harga"] + list(EVENT_COLS),
#         "A4_semua": list(all_cols),
#     }


# # ----------------------------------------------------------------------------------------------
# # Disalin dari train.py (agar file ini tidak bergantung pada nama modul train / log_helper)
# # ----------------------------------------------------------------------------------------------
# def metrics(y_true, y_pred):
#     y_true = np.asarray(y_true).reshape(-1)
#     y_pred = np.asarray(y_pred).reshape(-1)
#     err = y_true - y_pred
#     ss_res = float(np.sum(err ** 2))
#     ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
#     return {
#         "rmse": float(np.sqrt(np.mean(err ** 2))),
#         "mae": float(np.mean(np.abs(err))),
#         "mape": float(np.mean(np.abs(err / y_true)) * 100),
#         "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else None,
#     }


# def metrics_per_step(y_true, y_pred):
#     return {f"h{h + 1}": metrics(y_true[:, h], y_pred[:, h]) for h in range(y_true.shape[1])}


# def _nan(v):  # BARU: R2 bisa None (jika varians nol) -> ubah ke NaN agar bisa dirata-rata
#     return float("nan") if v is None else v


# def to_price(model, X, last_price, d, target_mode):
#     pred_scaled = model.predict(X, verbose=0)
#     N, H = pred_scaled.shape
#     pred = d["y_scaler"].inverse_transform(pred_scaled.reshape(-1, 1)).reshape(N, H)
#     if target_mode == "difference":
#         pred = last_price[:, None] + np.cumsum(pred, axis=1)
#     return pred


# # ----------------------------------------------------------------------------------------------
# # PERMUTATION IMPORTANCE
# # ----------------------------------------------------------------------------------------------
# def permutation_importance(model, d, target_mode, feat_cols, n_repeats, seed):
#     """Kenaikan RMSE (skala harga, data uji) saat fitur/kelompok diacak antar-sampel.
#     Isi window tetap utuh (urutan waktu tidak dirusak); kolom dalam satu kelompok diacak bersamaan."""
#     rng = np.random.default_rng(seed)
#     X, y_true, last = d["X_te"], d["y_true_price_te"], d["last_price_te"]

#     def rmse_of(Xp):
#         return metrics(y_true, to_price(model, Xp, last, d, target_mode))["rmse"]

#     base = rmse_of(X)
#     groups = {c: [c] for c in feat_cols}
#     for g, cols in GROUPS.items():
#         present = [c for c in cols if c in feat_cols]
#         if len(present) > 1:
#             groups[f"[grup] {g}"] = present

#     out = {}
#     for name, cols in groups.items():
#         idx = [feat_cols.index(c) for c in cols]
#         deltas = []
#         for _ in range(n_repeats):
#             Xp = X.copy()
#             Xp[:, :, idx] = X[rng.permutation(len(X))][:, :, idx]
#             deltas.append(rmse_of(Xp) - base)
#         out[name] = {"delta_rmse": float(np.mean(deltas)),
#                      "delta_rmse_pct": float(np.mean(deltas) / base * 100)}
#     return base, out


# # ----------------------------------------------------------------------------------------------
# # SATU RUN (skenario x seed)
# # ----------------------------------------------------------------------------------------------
# def run_one(df, scen, cols, seed, args, st, with_perm):
#     tf.keras.backend.clear_session()
#     tf.keras.utils.set_random_seed(seed)

#     cfg = MODEL_CONFIG[args.model]
#     units = cfg["units"]
#     dropout = args.dropout if args.dropout is not None else cfg["dropout"]
#     lr = args.lr if args.lr is not None else cfg["learning_rate"]
#     window = args.window if args.window is not None else FIXED["window_size"]
#     horizon = args.horizon

#     with contextlib.redirect_stdout(io.StringIO()):  # prepare() mencetak ringkasan; diredam
#         d = prepare(df, window, cols, target_mode=args.target_mode, horizon=horizon)

#     model = build_model(args.model, units, window, n_features=d["n_features"], lr=lr,
#                         dropout_rate=dropout, horizon=horizon, dense_units=0)
#     cbs = []
#     if st["patience"] is not None:
#         cbs.append(callbacks.EarlyStopping(monitor="val_loss", patience=st["patience"],
#                                            restore_best_weights=True))
#     t0 = time.time()
#     hist = model.fit(d["X_tr"], d["y_tr"], validation_data=(d["X_va"], d["y_va"]),
#                      epochs=st["epochs"], batch_size=FIXED["batch_size"], callbacks=cbs,
#                      verbose=0, shuffle=False)
#     dur = time.time() - t0

#     y_pred = to_price(model, d["X_te"], d["last_price_te"], d, args.target_mode)
#     y_true, y_naive = d["y_true_price_te"], d["naive_price_te"]
#     steps, nsteps = metrics_per_step(y_true, y_pred), metrics_per_step(y_true, y_naive)
#     keys = ("rmse", "mae", "mape", "r2")  # BARU: tambah r2

#     res = {
#         "scenario": scen, "seed": seed, "features": cols, "params": int(model.count_params()),
#         "epochs_run": len(hist.history["loss"]), "best_val_loss": float(min(hist.history["val_loss"])),
#         "duration_s": round(dur, 1),
#         "n_samples": {"train": d["n_train"], "val": d["n_val"], "test": d["n_test"]},
#         "total": metrics(y_true, y_pred), "naive_total": metrics(y_true, y_naive),
#         # BARU: _nan() agar R2 None tidak merusak rata-rata
#         "per_h": {m: [_nan(steps[f"h{h + 1}"][m]) for h in range(horizon)] for m in keys},
#         "naive_per_h": {m: [_nan(nsteps[f"h{h + 1}"][m]) for h in range(horizon)] for m in keys},
#     }
#     if with_perm:
#         base, imp = permutation_importance(model, d, args.target_mode, cols, args.perm_repeats, seed)
#         res["perm_base_rmse"], res["perm"] = base, imp
#     return res


# # ----------------------------------------------------------------------------------------------
# # LAPORAN
# # ----------------------------------------------------------------------------------------------
# def build_report(results, args, out_dir, horizon):
#     per_seed = pd.DataFrame([{
#         "scenario": r["scenario"], "seed": r["seed"], "n_fitur": len(r["features"]),
#         "epoch_aktual": r["epochs_run"], "durasi_s": r["duration_s"], "params": r["params"],
#         "RMSE": r["total"]["rmse"], "MAE": r["total"]["mae"], "MAPE_%": r["total"]["mape"],
#         "R2": _nan(r["total"]["r2"]), "RMSE_naive": r["naive_total"]["rmse"],
#         "MAE_naive": r["naive_total"]["mae"], "MAPE_naive_%": r["naive_total"]["mape"],
#         "R2_naive": _nan(r["naive_total"]["r2"]),  # BARU
#     } for r in results])

#     g = per_seed.groupby("scenario")
#     summ = g[["RMSE", "MAE", "MAPE_%", "R2"]].agg(["mean", "std"])
#     summ.columns = [f"{a} ({b})" for a, b in summ.columns]
#     summ = summ.reset_index()
#     nav = per_seed[["RMSE_naive", "MAE_naive", "MAPE_naive_%", "R2_naive"]].mean()  # BARU: R2_naive
#     a1 = summ.loc[summ.scenario == "A1_harga", "RMSE (mean)"]
#     a1 = float(a1.iloc[0]) if len(a1) else np.nan
#     summ["Δ RMSE vs A1 harga saja (%)"] = (summ["RMSE (mean)"] / a1 - 1) * 100
#     summ["Δ RMSE vs naive (%)"] = (summ["RMSE (mean)"] / nav["RMSE_naive"] - 1) * 100
#     summ["rata2 epoch aktual"] = g["epoch_aktual"].mean().values
#     summ = pd.concat([summ, pd.DataFrame([{
#         "scenario": "NAIVE (harga terakhir)", "RMSE (mean)": nav["RMSE_naive"],
#         "MAE (mean)": nav["MAE_naive"], "MAPE_% (mean)": nav["MAPE_naive_%"],
#         "R2 (mean)": nav["R2_naive"]}])], ignore_index=True)  # BARU: R2 naive

#     hz = {}
#     for scen in sorted({r["scenario"] for r in results}):
#         rs = [r for r in results if r["scenario"] == scen]
#         for m in ("rmse", "mae", "mape", "r2"):  # BARU: tambah r2
#             hz[(scen, m.upper())] = np.mean([r["per_h"][m] for r in rs], axis=0)
#     for m in ("rmse", "mae", "mape", "r2"):  # BARU: tambah r2
#         hz[("NAIVE", m.upper())] = np.asarray(results[0]["naive_per_h"][m])
#     ph = pd.DataFrame(hz, index=[f"h{i}" for i in range(1, horizon + 1)])
#     ph.index.name = "Horizon"

#     perm_rows = [{"fitur": n, "seed": r["seed"], **v}
#                  for r in results if "perm" in r for n, v in r["perm"].items()]
#     perm_df = pd.DataFrame(perm_rows)
#     perm_sum = None
#     if len(perm_df):
#         perm_sum = perm_df.groupby("fitur")[["delta_rmse", "delta_rmse_pct"]].agg(["mean", "std"])
#         perm_sum.columns = [f"{a} ({b})" for a, b in perm_sum.columns]
#         perm_sum = perm_sum.sort_values("delta_rmse (mean)", ascending=False).reset_index()

#     r0 = results[0]
#     info = pd.DataFrame({"parameter": ["komoditas", "wilayah", "dari", "sampai", "model", "strategi",
#                                        "epoch (override)", "horizon", "window", "target_mode", "seeds",
#                                        "sampel train/val/uji", "perm_repeats"],
#                          "nilai": [args.komoditas, args.wilayah, args.dari, args.sampai, args.model,
#                                    args.strategi, args.epochs, horizon,
#                                    args.window if args.window is not None else FIXED["window_size"],
#                                    args.target_mode, args.seeds, str(r0["n_samples"]), args.perm_repeats]})

#     xlsx = os.path.join(out_dir, "hasil_ablasi.xlsx")
#     with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
#         summ.to_excel(w, sheet_name="Ringkasan", index=False)
#         per_seed.to_excel(w, sheet_name="Per_Seed", index=False)
#         ph.to_excel(w, sheet_name="Per_Horizon")
#         if perm_sum is not None:
#             perm_sum.to_excel(w, sheet_name="Permutation_Importance", index=False)
#             perm_df.to_excel(w, sheet_name="Perm_Per_Seed", index=False)
#         info.to_excel(w, sheet_name="Konfigurasi", index=False)
#         from openpyxl.styles import Alignment, Font, PatternFill
#         from openpyxl.utils import get_column_letter
#         for ws in w.book.worksheets:
#             for r in range(1, (2 if ws.title == "Per_Horizon" else 1) + 1):
#                 for c in ws[r]:
#                     c.font = Font(name="Arial", bold=True)
#                     c.fill = PatternFill("solid", start_color="FFFF00")
#                     c.alignment = Alignment(horizontal="center", wrap_text=True)
#             for j in range(1, ws.max_column + 1):
#                 ws.column_dimensions[get_column_letter(j)].width = 16
#             ws.column_dimensions["A"].width = 26
#             for row in ws.iter_rows(min_row=2):
#                 for c in row:
#                     if isinstance(c.value, float):
#                         c.number_format = "#,##0.00"
#     print(f"\nExcel tersimpan: {xlsx}")

#     try:
#         import matplotlib
#         matplotlib.use("Agg")
#         import matplotlib.pyplot as plt
#         s = summ.dropna(subset=["RMSE (mean)"])
#         fig, ax = plt.subplots(figsize=(8, 4))
#         ax.bar(s["scenario"], s["RMSE (mean)"], yerr=s["RMSE (std)"].fillna(0), capsize=4, color="#4C78A8")
#         ax.set_ylabel("RMSE uji (rata-rata antar seed)")
#         ax.set_title("Perbandingan skenario ablasi")
#         plt.xticks(rotation=20, ha="right")
#         plt.tight_layout()
#         fig.savefig(os.path.join(out_dir, "ablasi_rmse.png"), dpi=150)
#         if perm_sum is not None:
#             fig, ax = plt.subplots(figsize=(7, 4))
#             ps = perm_sum.iloc[::-1]
#             ax.barh(ps["fitur"], ps["delta_rmse (mean)"], xerr=ps["delta_rmse (std)"].fillna(0),
#                     capsize=3, color="#F58518")
#             ax.set_xlabel("Kenaikan RMSE saat diacak")
#             ax.set_title("Permutation importance (A4 semua fitur)")
#             plt.tight_layout()
#             fig.savefig(os.path.join(out_dir, "permutation_importance.png"), dpi=150)
#     except Exception as e:
#         print("Grafik dilewati:", e)

#     pd.set_option("display.width", 220)
#     print("\n=== RINGKASAN ===")
#     # BARU: tambah MAE (mean)
#     print(summ[["scenario", "RMSE (mean)", "RMSE (std)", "MAE (mean)", "MAPE_% (mean)", "R2 (mean)",
#                 "Δ RMSE vs A1 harga saja (%)", "Δ RMSE vs naive (%)"]].round(2).to_string(index=False))
#     if perm_sum is not None:
#         print("\n=== PERMUTATION IMPORTANCE (A4) ===")
#         print(perm_sum[["fitur", "delta_rmse (mean)", "delta_rmse (std)"]].round(1).to_string(index=False))


# # ----------------------------------------------------------------------------------------------
# def main():
#     ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
#     ap.add_argument("--komoditas", type=int, required=True)
#     ap.add_argument("--wilayah", type=int, required=True)
#     ap.add_argument("--dari", default="2021-01-01")
#     ap.add_argument("--sampai", required=True)
#     ap.add_argument("--model", choices=MODELS, default="LSTM")
#     ap.add_argument("--strategi", choices=list(STRATEGIES), default="ST-1")
#     ap.add_argument("--horizon", type=int, default=30)
#     ap.add_argument("--target-mode", choices=["price", "difference"], default="difference")
#     ap.add_argument("--seeds", type=int, nargs="+", default=[7, 17, 42])
#     ap.add_argument("--window", type=int, default=None)
#     ap.add_argument("--dropout", type=float, default=None)
#     ap.add_argument("--lr", type=float, default=None)
#     ap.add_argument("--epochs", type=int, default=None, help="override epoch strategi (untuk uji cepat)")
#     ap.add_argument("--perm-repeats", type=int, default=10)
#     ap.add_argument("--agregasi", action="store_true",
#                     help="jalankan aggregate_weather dulu (default: lewati, pakai data_cuacaharian yang ada)")
#     ap.add_argument("--out", default="hasil_ablasi")
#     args = ap.parse_args()

#     st = dict(STRATEGIES[args.strategi])
#     if args.epochs:
#         st["epochs"] = args.epochs
#     out_dir = args.out
#     cache_dir = os.path.join(out_dir, "cache")
#     os.makedirs(cache_dir, exist_ok=True)

#     if args.agregasi:
#         from aggregate_weather import aggregate_weather
#         aggregate_weather(id_komoditas=args.komoditas, dari=args.dari, sampai=args.sampai)

#     df, all_cols = load_series(args.komoditas, args.wilayah, args.dari, args.sampai)
#     data_id = hashlib.md5(pd.util.hash_pandas_object(df, index=True).values.tobytes()).hexdigest()[:8]
#     scen_map = scenarios(all_cols)
#     print(f"\nModel={args.model} {args.strategi} (epoch={st['epochs']}, patience={st['patience']}) | "
#           f"target={args.target_mode} | horizon={args.horizon} | seeds={args.seeds}")

#     results, total, k = [], len(scen_map) * len(args.seeds), 0
#     for scen, cols in scen_map.items():
#         for seed in args.seeds:
#             k += 1
#             tag = (f"{scen}_{args.model}_{args.strategi}_e{st['epochs']}_k{args.komoditas}_w{args.wilayah}_"
#                    f"{args.target_mode}_h{args.horizon}_win{args.window or FIXED['window_size']}_s{seed}_d{data_id}")
#             path = os.path.join(cache_dir, tag + ".json")
#             if os.path.exists(path):
#                 cached = json.load(open(path))
#                 # BARU: cache lama tidak punya R2 per langkah -> run itu diulang otomatis
#                 if "r2" in cached.get("per_h", {}) and "r2" in cached.get("naive_per_h", {}):
#                     results.append(cached)
#                     print(f"[{k}/{total}] {scen} seed={seed}  (dari cache)")
#                     continue
#                 print(f"[{k}/{total}] {scen} seed={seed}  (cache lama tanpa R2 per langkah, diulang)")
#             res = run_one(df, scen, cols, seed, args, st, with_perm=(scen == "A4_semua"))
#             json.dump(res, open(path, "w"))
#             results.append(res)
#             # BARU: tampilkan MAE dan R2
#             r2 = res["total"]["r2"]
#             r2_txt = "-" if r2 is None else f"{r2:.3f}"
#             print(f"[{k}/{total}] {scen} seed={seed}  epoch={res['epochs_run']}  "
#                   f"RMSE={res['total']['rmse']:.1f}  MAE={res['total']['mae']:.1f}  "
#                   f"MAPE={res['total']['mape']:.2f}%  R2={r2_txt}  ({res['duration_s']}s)")

#     build_report(results, args, out_dir, args.horizon)


# if __name__ == "__main__":
#     main()

#!/usr/bin/env python3
"""
FEATURE ABLATION MIMO DENGAN PEMISAHAN VALIDASI DAN TEST.

Fase:
  1) --fase seleksi
     - Melatih FA-1 s.d. FA-4.
     - Mengukur metrik pada VALIDASI untuk memilih kombinasi fitur.
     - Permutation importance A4 dihitung pada VALIDASI.
     - Metrik TEST tidak dihitung pada fase ini.

  2) --fase uji-semua
     - Melatih FA-1 s.d. FA-4 dengan konfigurasi yang sama.
     - Mengukur dan melaporkan metrik VALIDASI serta TEST untuk semua skenario.
     - TEST hanya untuk pelaporan/perbandingan yang sudah direncanakan, bukan untuk
       memilih atau mengganti skenario terpilih dari VALIDASI.

  3) --fase uji-terpilih --skenario <skenario-terpilih>
     - Melatih ulang hanya skenario yang dipilih berdasarkan VALIDASI.
     - Mengukur metrik VALIDASI dan TEST untuk laporan akhir yang terfokus.

Jalankan satu model per eksekusi. Untuk memilih satu kombinasi fitur per komoditas:
  - Jalankan fase seleksi untuk LSTM, GRU, dan BiLSTM.
  - Gabungkan RMSE VALIDASI ketiga model pada setiap skenario.
  - Pilih satu skenario dengan rata-rata RMSE VALIDASI terendah.
  - Jalankan fase uji-semua untuk LSTM, GRU, dan BiLSTM jika ingin tabel test lengkap.
  - Fase uji-terpilih bersifat opsional, untuk laporan test yang hanya memuat skenario final.

Cache memakai fingerprint konfigurasi lengkap (termasuk LR dan dropout) agar hasil
konfigurasi berbeda tidak saling tertukar. Cache versi lama tidak akan digunakan.
"""

import argparse
import contextlib
import hashlib
import io
import json
import os
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import tensorflow as tf  # noqa: E402
from tensorflow.keras import callbacks  # noqa: E402

from config import FIXED, MODEL_CONFIG, MODELS, STRATEGIES  # noqa: E402
from data import EVENT_COLS, WEATHER_COLS, load_series, prepare  # noqa: E402
from models import build_model  # noqa: E402


tf.get_logger().setLevel("ERROR")

CACHE_VERSION = "ablation_validation_test_v3"
SCENARIO_NAMES = (
    "A1_harga",
    "A2_harga+cuaca",
    "A3_harga+kalender",
    "A4_semua",
)
GROUPS = {"cuaca": WEATHER_COLS, "kalender": EVENT_COLS}
METRIC_KEYS = ("rmse", "mae", "mape", "r2")


def scenarios(all_cols):
    return {
        "A1_harga": ["harga"],
        "A2_harga+cuaca": ["harga"] + list(WEATHER_COLS),
        "A3_harga+kalender": ["harga"] + list(EVENT_COLS),
        "A4_semua": list(all_cols),
    }


def metrics(y_true, y_pred):
    """Metrik dalam skala harga, konsisten dengan train.py."""
    y_true = np.asarray(y_true).reshape(-1)
    y_pred = np.asarray(y_pred).reshape(-1)
    if y_true.shape != y_pred.shape:
        raise ValueError(
            f"Bentuk y_true {y_true.shape} tidak sama dengan y_pred {y_pred.shape}."
        )
    err = y_true - y_pred
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    # Harga komoditas semestinya positif. Guard ini mencegah pembagian nol pada MAPE.
    nonzero = np.abs(y_true) > 1e-12
    mape = float(np.mean(np.abs(err[nonzero] / y_true[nonzero])) * 100) if np.any(nonzero) else None
    return {
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": mape,
        "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else None,
    }


def metrics_per_step(y_true, y_pred):
    return {
        f"h{h + 1}": metrics(y_true[:, h], y_pred[:, h])
        for h in range(y_true.shape[1])
    }


def _nan(value):
    return float("nan") if value is None else float(value)


def to_price(model, X, last_price, d, target_mode):
    pred_scaled = model.predict(X, verbose=0)
    n_samples, horizon = pred_scaled.shape
    pred = d["y_scaler"].inverse_transform(
        pred_scaled.reshape(-1, 1)
    ).reshape(n_samples, horizon)
    if target_mode == "difference":
        pred = last_price[:, None] + np.cumsum(pred, axis=1)
    return pred


def permutation_importance(model, d, target_mode, feat_cols, n_repeats, seed, split="va"):
    """Permutation importance pada VALIDASI (bukan TEST) untuk menghindari pemilihan
    atau interpretasi fitur berdasarkan data test.

    Window tiap sampel tetap utuh; urutan fitur di dalam sebuah window tidak diacak.
    Yang diacak adalah pasangan sampel untuk kolom fitur yang diuji.
    """
    if split not in ("va",):
        raise ValueError("Permutation importance pada script ini hanya menggunakan validasi.")

    rng = np.random.default_rng(seed)
    X = d["X_va"]
    y_true = d["y_true_price_va"]
    last = d["last_price_va"]

    def rmse_of(X_perm):
        prediction = to_price(model, X_perm, last, d, target_mode)
        return metrics(y_true, prediction)["rmse"]

    baseline = rmse_of(X)
    groups = {column: [column] for column in feat_cols}
    for group_name, group_columns in GROUPS.items():
        present = [column for column in group_columns if column in feat_cols]
        if len(present) > 1:
            groups[f"[grup] {group_name}"] = present

    output = {}
    for name, columns in groups.items():
        indices = [feat_cols.index(column) for column in columns]
        deltas = []
        for _ in range(n_repeats):
            X_perm = X.copy()
            permutation = rng.permutation(len(X))
            X_perm[:, :, indices] = X[permutation][:, :, indices]
            deltas.append(rmse_of(X_perm) - baseline)
        output[name] = {
            "delta_rmse": float(np.mean(deltas)),
            "delta_rmse_pct": float(np.mean(deltas) / baseline * 100) if baseline else None,
        }
    return baseline, output


def run_one(df, scenario_name, feature_columns, seed, args, strategy, with_perm):
    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(seed)

    model_config = MODEL_CONFIG[args.model]
    units = model_config["units"]
    dropout = args.dropout if args.dropout is not None else model_config["dropout"]
    learning_rate = args.lr if args.lr is not None else model_config["learning_rate"]
    window = args.window if args.window is not None else FIXED["window_size"]
    horizon = args.horizon

    with contextlib.redirect_stdout(io.StringIO()):
        data = prepare(
            df,
            window,
            feature_columns,
            target_mode=args.target_mode,
            horizon=horizon,
        )

    model = build_model(
        args.model,
        units,
        window,
        n_features=data["n_features"],
        lr=learning_rate,
        dropout_rate=dropout,
        horizon=horizon,
        dense_units=0,
    )

    callbacks_list = []
    if strategy["patience"] is not None:
        callbacks_list.append(
            callbacks.EarlyStopping(
                monitor="val_loss",
                patience=strategy["patience"],
                restore_best_weights=True,
            )
        )

    start_time = time.time()
    history = model.fit(
        data["X_tr"],
        data["y_tr"],
        validation_data=(data["X_va"], data["y_va"]),
        epochs=strategy["epochs"],
        batch_size=FIXED["batch_size"],
        callbacks=callbacks_list,
        verbose=0,
        shuffle=False,
    )
    duration = time.time() - start_time

    # SELALU hitung metrik VALIDASI karena inilah dasar pemilihan kombinasi fitur.
    prediction_va = to_price(
        model, data["X_va"], data["last_price_va"], data, args.target_mode
    )
    actual_va = data["y_true_price_va"]
    naive_va = data["naive_price_va"]
    metrics_va = metrics(actual_va, prediction_va)
    metrics_naive_va = metrics(actual_va, naive_va)
    steps_va = metrics_per_step(actual_va, prediction_va)
    naive_steps_va = metrics_per_step(actual_va, naive_va)

    result = {
        "cache_version": CACHE_VERSION,
        "phase": args.fase,
        "scenario": scenario_name,
        "feature_columns": list(feature_columns),
        "seed": seed,
        "features": list(feature_columns),
        "params": int(model.count_params()),
        "epochs_run": len(history.history["loss"]),
        "best_val_loss": float(min(history.history["val_loss"])),
        "duration_s": round(duration, 1),
        "n_samples": {
            "train": int(data["n_train"]),
            "val": int(data["n_val"]),
            "test": int(data["n_test"]),
        },
        "validation": metrics_va,
        "validation_naive": metrics_naive_va,
        "validation_per_h": {
            metric: [_nan(steps_va[f"h{h + 1}"][metric]) for h in range(horizon)]
            for metric in METRIC_KEYS
        },
        "validation_naive_per_h": {
            metric: [_nan(naive_steps_va[f"h{h + 1}"][metric]) for h in range(horizon)]
            for metric in METRIC_KEYS
        },
        "test": None,
        "test_naive": None,
        "test_per_h": None,
        "test_naive_per_h": None,
    }

    if with_perm:
        baseline, importance = permutation_importance(
            model,
            data,
            args.target_mode,
            feature_columns,
            args.perm_repeats,
            seed,
            split="va",
        )
        result["permutation_validation_rmse"] = baseline
        result["permutation"] = importance

    # Metrik TEST dihitung hanya pada fase uji-semua/uji-terpilih.
    # Pemilihan skenario tetap harus berdasarkan metrik VALIDASI.
    if args.fase in ("uji-semua", "uji-terpilih"):
        prediction_te = to_price(
            model, data["X_te"], data["last_price_te"], data, args.target_mode
        )
        actual_te = data["y_true_price_te"]
        naive_te = data["naive_price_te"]
        steps_te = metrics_per_step(actual_te, prediction_te)
        naive_steps_te = metrics_per_step(actual_te, naive_te)
        result["test"] = metrics(actual_te, prediction_te)
        result["test_naive"] = metrics(actual_te, naive_te)
        result["test_per_h"] = {
            metric: [_nan(steps_te[f"h{h + 1}"][metric]) for h in range(horizon)]
            for metric in METRIC_KEYS
        }
        result["test_naive_per_h"] = {
            metric: [_nan(naive_steps_te[f"h{h + 1}"][metric]) for h in range(horizon)]
            for metric in METRIC_KEYS
        }

    return result


def cache_path(cache_dir, scenario_name, feature_columns, seed, args, strategy, data_id):
    model_config = MODEL_CONFIG[args.model]
    payload = {
        "cache_version": CACHE_VERSION,
        "phase": args.fase,
        "scenario": scenario_name,
        "feature_columns": list(feature_columns),
        "seed": seed,
        "model": args.model,
        "units": model_config["units"],
        "strategy": args.strategi,
        "epochs": strategy["epochs"],
        "patience": strategy["patience"],
        "komoditas": args.komoditas,
        "wilayah": args.wilayah,
        "dari": args.dari,
        "sampai": args.sampai,
        "data_id": data_id,
        "target_mode": args.target_mode,
        "horizon": args.horizon,
        "window": args.window if args.window is not None else FIXED["window_size"],
        "learning_rate": args.lr if args.lr is not None else model_config["learning_rate"],
        "dropout": args.dropout if args.dropout is not None else model_config["dropout"],
        "batch_size": FIXED["batch_size"],
        "dense_units": 0,
        "perm_repeats": args.perm_repeats if args.fase == "seleksi" and scenario_name == "A4_semua" else 0,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    fingerprint = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:20]
    filename = f"{scenario_name}_{args.model}_{args.fase}_s{seed}_{fingerprint}.json"
    return os.path.join(cache_dir, filename)


def _write_excel(path, sheets):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=sheet_name[:31], index=False)
        for worksheet in writer.book.worksheets:
            for cell in worksheet[1]:
                cell.font = Font(name="Arial", bold=True)
                cell.fill = PatternFill("solid", start_color="D9EAF7")
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            for column_index in range(1, worksheet.max_column + 1):
                values = [len(str(worksheet.cell(row, column_index).value or ""))
                          for row in range(1, min(worksheet.max_row, 100) + 1)]
                width = min(max(max(values, default=12) + 2, 12), 32)
                worksheet.column_dimensions[get_column_letter(column_index)].width = width
            for row in worksheet.iter_rows(min_row=2):
                for cell in row:
                    if isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                        cell.number_format = "#,##0.00"


def _summary_table(results, metric_prefix):
    rows = []
    for result in results:
        metric = result[metric_prefix]
        naive = result[f"{metric_prefix}_naive"]
        rows.append({
            "Skenario": result["scenario"],
            "Seed": result["seed"],
            "Jumlah fitur": len(result["features"]),
            "Epoch aktual": result["epochs_run"],
            "Durasi (detik)": result["duration_s"],
            "RMSE": metric["rmse"],
            "MAE": metric["mae"],
            "MAPE (%)": metric["mape"],
            "R2": _nan(metric["r2"]),
            "RMSE naive": naive["rmse"],
            "MAE naive": naive["mae"],
            "MAPE naive (%)": naive["mape"],
            "R2 naive": _nan(naive["r2"]),
        })
    return pd.DataFrame(rows)


def _per_horizon_table(results, prefix, horizon):
    values = {}
    for scenario_name in sorted({item["scenario"] for item in results}):
        scenario_results = [item for item in results if item["scenario"] == scenario_name]
        for metric in METRIC_KEYS:
            arrays = [np.asarray(item[f"{prefix}_per_h"][metric], dtype=float)
                      for item in scenario_results]
            values[f"{scenario_name} | {metric.upper()}"] = np.nanmean(arrays, axis=0)
    naive_arrays = [np.asarray(item[f"{prefix}_naive_per_h"][metric], dtype=float)
                    for item in results[:1] for metric in METRIC_KEYS]
    for metric, array in zip(METRIC_KEYS, naive_arrays):
        values[f"NAIVE | {metric.upper()}"] = array
    table = pd.DataFrame(values, index=[f"H{i}" for i in range(1, horizon + 1)])
    table.index.name = "Horizon"
    table = table.reset_index()
    return table


def build_report(results, args, out_dir, horizon):
    os.makedirs(out_dir, exist_ok=True)
    phase = args.fase
    def make_summary(prefix):
        per_seed_frame = _summary_table(results, prefix)
        grouped_frame = per_seed_frame.groupby("Skenario")
        metric_columns = ["RMSE", "MAE", "MAPE (%)", "R2"]
        summary_frame = grouped_frame[metric_columns].agg(["mean", "std"])
        summary_frame.columns = [
            f"{metric} ({statistic})" for metric, statistic in summary_frame.columns
        ]
        summary_frame = summary_frame.reset_index()

        naive_rows_frame = per_seed_frame[[
            "RMSE naive", "MAE naive", "MAPE naive (%)", "R2 naive"
        ]]
        naive_mean_frame = naive_rows_frame.mean(numeric_only=True)
        summary_frame["RMSE vs naive (%)"] = (
            (summary_frame["RMSE (mean)"] / naive_mean_frame["RMSE naive"]) - 1
        ) * 100
        if phase == "seleksi":
            baseline_frame = summary_frame.loc[
                summary_frame["Skenario"] == "A1_harga", "RMSE (mean)"
            ]
            baseline_value_frame = (
                float(baseline_frame.iloc[0]) if len(baseline_frame) else np.nan
            )
            summary_frame["RMSE vs A1 harga (%)"] = (
                summary_frame["RMSE (mean)"] / baseline_value_frame - 1
            ) * 100
        # Pada fase seleksi, urutan RMSE validasi membantu membaca kandidat terbaik.
        # Pada fase uji, pertahankan urutan FA-1..FA-4; jangan mengurutkan berdasarkan TEST.
        if phase == "seleksi":
            summary_frame = summary_frame.sort_values("RMSE (mean)").reset_index(drop=True)
        else:
            scenario_order = {name: index for index, name in enumerate(SCENARIO_NAMES)}
            summary_frame["_order"] = summary_frame["Skenario"].map(scenario_order)
            summary_frame = (
                summary_frame.sort_values("_order")
                .drop(columns="_order")
                .reset_index(drop=True)
            )
        return per_seed_frame, summary_frame

    # Semua fase selalu melaporkan hasil VALIDASI. Fase seleksi berhenti di sini;
    # fase uji-semua/uji-terpilih juga menyertakan TEST untuk pelaporan.
    validation_per_seed, validation_summary = make_summary("validation")
    validation_per_horizon = _per_horizon_table(results, "validation", horizon)
    sheets = {
        "Ringkasan_Validasi": validation_summary,
        "Per_Seed_Validasi": validation_per_seed,
        "Per_Horizon_Validasi": validation_per_horizon,
    }

    if phase in ("uji-semua", "uji-terpilih"):
        test_per_seed, test_summary = make_summary("test")
        test_per_horizon = _per_horizon_table(results, "test", horizon)
        sheets["Ringkasan_Test"] = test_summary
        sheets["Per_Seed_Test"] = test_per_seed
        sheets["Per_Horizon_Test"] = test_per_horizon

    # Permutation importance hanya tersedia pada fase seleksi dan dihitung dari VALIDASI.
    permutation_rows = [
        {"Fitur": feature, "Seed": item["seed"], **importance}
        for item in results
        for feature, importance in item.get("permutation", {}).items()
    ]
    if permutation_rows:
        permutation_per_seed = pd.DataFrame(permutation_rows)
        permutation_summary = permutation_per_seed.groupby("Fitur")[[
            "delta_rmse", "delta_rmse_pct"
        ]].agg(["mean", "std"])
        permutation_summary.columns = [f"{metric} ({stat})" for metric, stat in permutation_summary.columns]
        permutation_summary = permutation_summary.reset_index()
        sheets["Permutation_Validasi"] = permutation_summary
        sheets["Perm_Per_Seed"] = permutation_per_seed

    first_result = results[0]
    model_config = MODEL_CONFIG[args.model]
    info = pd.DataFrame({
        "Parameter": [
            "fase", "komoditas", "wilayah", "tanggal awal", "tanggal akhir", "model",
            "strategi", "epoch strategi", "patience", "horizon", "window", "target mode",
            "learning rate", "dropout", "batch size", "seed", "skenario uji",
            "sampel train/validasi/test", "cache version",
        ],
        "Nilai": [
            phase, args.komoditas, args.wilayah, args.dari, args.sampai, args.model,
            args.strategi, args.epochs if args.epochs is not None else STRATEGIES[args.strategi]["epochs"],
            STRATEGIES[args.strategi]["patience"], horizon,
            args.window if args.window is not None else FIXED["window_size"], args.target_mode,
            args.lr if args.lr is not None else model_config["learning_rate"],
            args.dropout if args.dropout is not None else model_config["dropout"],
            FIXED["batch_size"], args.seeds,
            args.skenario if phase == "uji-terpilih" else (
                "semua skenario" if phase == "uji-semua" else "tidak berlaku (semua skenario pada validasi)"
            ),
            first_result["n_samples"], CACHE_VERSION,
        ],
    })
    sheets["Konfigurasi"] = info

    xlsx_path = os.path.join(out_dir, "hasil_ablasi.xlsx")
    _write_excel(xlsx_path, sheets)
    print(f"\nExcel tersimpan: {xlsx_path}")

    # Grafik mengikuti fase, supaya labelnya tidak menyebut TEST pada fase seleksi.
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        figure, axis = plt.subplots(figsize=(8, 4))
        plot_summary = validation_summary if phase == "seleksi" else test_summary
        x = plot_summary["Skenario"]
        y = plot_summary["RMSE (mean)"]
        yerr = plot_summary["RMSE (std)"].fillna(0)
        axis.bar(x, y, yerr=yerr, capsize=4)
        axis.set_ylabel("RMSE validasi" if phase == "seleksi" else "RMSE test")
        if phase == "seleksi":
            axis.set_title("Feature Ablation — pemilihan berdasarkan validasi")
        elif phase == "uji-semua":
            axis.set_title("Feature Ablation — seluruh skenario pada data test")
        else:
            axis.set_title(f"Evaluasi test — {args.skenario}")
        plt.xticks(rotation=20, ha="right")
        plt.tight_layout()
        figure.savefig(os.path.join(out_dir, "ablasi_rmse.png"), dpi=150)
        plt.close(figure)

        if permutation_rows:
            figure, axis = plt.subplots(figsize=(7, 4))
            plot_frame = permutation_summary.sort_values("delta_rmse (mean)")
            axis.barh(plot_frame["Fitur"], plot_frame["delta_rmse (mean)"])
            axis.set_xlabel("Kenaikan RMSE validasi setelah pengacakan")
            axis.set_title("Permutation importance — validasi")
            plt.tight_layout()
            figure.savefig(os.path.join(out_dir, "permutation_importance_validasi.png"), dpi=150)
            plt.close(figure)
    except Exception as error:
        print("Grafik dilewati:", error)

    print("\n=== RINGKASAN VALIDASI ===")
    print(validation_summary.round(3).to_string(index=False))
    if phase in ("uji-semua", "uji-terpilih"):
        print("\n=== RINGKASAN TEST ===")
        print(test_summary.round(3).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--komoditas", type=int, required=True)
    parser.add_argument("--wilayah", type=int, required=True)
    parser.add_argument("--dari", default="2021-01-01")
    parser.add_argument("--sampai", required=True)
    parser.add_argument("--model", choices=MODELS, default="LSTM")
    parser.add_argument("--strategi", choices=list(STRATEGIES), default="ST-1")
    parser.add_argument("--horizon", type=int, default=30)
    parser.add_argument("--target-mode", choices=["price", "difference"], default="difference")
    parser.add_argument("--seeds", "--seed", dest="seeds", type=int, nargs="+", default=[42],
                        help="Satu atau beberapa seed; --seed 42 juga diterima.")
    parser.add_argument("--window", type=int, default=None)
    parser.add_argument("--dropout", type=float, default=None)
    parser.add_argument("--lr", type=float, default=None)
    parser.add_argument("--epochs", type=int, default=None,
                        help="Override jumlah epoch strategi (untuk uji cepat).")
    parser.add_argument("--perm-repeats", type=int, default=10)
    parser.add_argument("--agregasi", action="store_true",
                        help="Jalankan aggregate_weather sebelum load_series.")
    parser.add_argument(
        "--fase",
        choices=["seleksi", "uji-semua", "uji-terpilih"],
        default="seleksi",
        help=(
            "seleksi: semua skenario dinilai pada validasi; "
            "uji-semua: semua skenario dilaporkan pada validasi dan test; "
            "uji-terpilih: hanya skenario terpilih dilaporkan pada validasi dan test."
        ),
    )
    parser.add_argument(
        "--skenario", choices=SCENARIO_NAMES, default=None,
        help="Wajib hanya pada --fase uji-terpilih; pilih berdasarkan hasil validasi.",
    )
    parser.add_argument("--out", default="hasil_ablasi")
    args = parser.parse_args()

    if args.fase in ("seleksi", "uji-semua") and args.skenario is not None:
        parser.error("Jangan gunakan --skenario pada fase seleksi/uji-semua; semua FA akan dijalankan.")
    if args.fase == "uji-terpilih" and args.skenario is None:
        parser.error("--skenario wajib diisi pada --fase uji-terpilih berdasarkan hasil validasi.")
    if args.perm_repeats < 1:
        parser.error("--perm-repeats harus minimal 1.")

    strategy = dict(STRATEGIES[args.strategi])
    if args.epochs is not None:
        if args.epochs < 1:
            parser.error("--epochs harus minimal 1.")
        strategy["epochs"] = args.epochs

    os.makedirs(args.out, exist_ok=True)
    cache_dir = os.path.join(args.out, "cache")
    os.makedirs(cache_dir, exist_ok=True)

    if args.agregasi:
        from aggregate_weather import aggregate_weather
        aggregate_weather(
            id_komoditas=args.komoditas,
            dari=args.dari,
            sampai=args.sampai,
        )

    dataframe, all_columns = load_series(
        args.komoditas, args.wilayah, args.dari, args.sampai
    )
    data_id = hashlib.sha256(
        pd.util.hash_pandas_object(dataframe, index=True).values.tobytes()
    ).hexdigest()[:16]
    scenario_map = scenarios(all_columns)

    if args.fase in ("seleksi", "uji-semua"):
        selected_scenarios = scenario_map
    else:
        selected_scenarios = {args.skenario: scenario_map[args.skenario]}

    print(
        f"\nFASE={args.fase.upper()} | Model={args.model} | Strategi={args.strategi} "
        f"(epoch={strategy['epochs']}, patience={strategy['patience']}) | "
        f"target={args.target_mode} | horizon={args.horizon} | seeds={args.seeds}"
    )
    if args.fase == "seleksi":
        print("Seleksi fitur memakai VALIDASI; data TEST tidak dihitung pada fase ini.")
    elif args.fase == "uji-semua":
        print("Semua skenario dihitung pada VALIDASI dan TEST. Jangan memilih ulang fitur berdasarkan TEST.")
    else:
        print(f"Skenario {args.skenario} diuji pada VALIDASI dan TEST; pilihan harus berasal dari VALIDASI.")

    results = []
    total_runs = len(selected_scenarios) * len(args.seeds)
    run_index = 0

    for scenario_name, feature_columns in selected_scenarios.items():
        missing = set(feature_columns) - set(all_columns)
        if missing:
            raise ValueError(f"Fitur {scenario_name} tidak tersedia dalam dataset: {sorted(missing)}")

        for seed in args.seeds:
            run_index += 1
            path = cache_path(cache_dir, scenario_name, feature_columns, seed, args, strategy, data_id)
            cached_result = None
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as cache_file:
                        candidate = json.load(cache_file)
                    valid_cache = (
                        candidate.get("cache_version") == CACHE_VERSION
                        and candidate.get("phase") == args.fase
                        and candidate.get("scenario") == scenario_name
                        and "validation" in candidate
                    )
                    if args.fase in ("uji-semua", "uji-terpilih"):
                        valid_cache = valid_cache and candidate.get("test") is not None
                    if valid_cache:
                        cached_result = candidate
                except (OSError, json.JSONDecodeError):
                    cached_result = None

            if cached_result is not None:
                result = cached_result
                print(f"[{run_index}/{total_runs}] {scenario_name} seed={seed} (dari cache konfigurasi cocok)")
            else:
                result = run_one(
                    dataframe,
                    scenario_name,
                    feature_columns,
                    seed,
                    args,
                    strategy,
                    with_perm=(args.fase == "seleksi" and scenario_name == "A4_semua"),
                )
                with open(path, "w", encoding="utf-8") as cache_file:
                    json.dump(result, cache_file, ensure_ascii=False, allow_nan=True)
                selected_metric = result["validation"] if args.fase == "seleksi" else result["test"]
                r2_text = "-" if selected_metric["r2"] is None else f"{selected_metric['r2']:.3f}"
                phase_name = "VALIDASI" if args.fase == "seleksi" else "TEST"
                print(
                    f"[{run_index}/{total_runs}] {scenario_name} seed={seed} "
                    f"epoch={result['epochs_run']} {phase_name}: "
                    f"RMSE={selected_metric['rmse']:.1f} "
                    f"MAE={selected_metric['mae']:.1f} "
                    f"MAPE={selected_metric['mape']:.2f}% R2={r2_text} "
                    f"({result['duration_s']}s)"
                )
            results.append(result)

    build_report(results, args, args.out, args.horizon)


if __name__ == "__main__":
    main()
