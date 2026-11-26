# """
# Forecast REKURSIF: 1 model 1-langkah dipakai berulang sebanyak `horizon` kali.
# File tambahan, tidak mengubah train.py / data.py / models.py / config.py.

# Contoh:
# python train_recursive.py --komoditas 1 --wilayah 37 --sampai 2026-10-20 \
#     --model LSTM --strategi ST-1 --target-mode difference --window 35 --horizon 30
# """
# import argparse
# import json
# import time
# from pathlib import Path
# import requests
# import mysql.connector
# from config import DB

# import numpy as np
# import pandas as pd
# import tensorflow as tf
# from tensorflow.keras import callbacks

# from aggregate_weather import aggregate_weather
# from calendar_features import calendar_features
# from config import FIXED, MODEL_CONFIG, MODELS, STRATEGIES
# from data import EVENT_COLS, WEATHER_COLS, load_series, prepare, stack_prices
# from models import build_model
# from train import FITUR, metrics, metrics_per_step

# def ambil_koordinat(id_komoditas):
#     conn = mysql.connector.connect(**DB)
#     try:
#         cur = conn.cursor()
#         cur.execute(
#             """
#             SELECT kc.latitude, kc.longitude
#             FROM koordinat_cuaca kc
#             JOIN konfigurasi_agregasi_cuaca ka ON ka.id_wilayah = kc.id_wilayah
#             WHERE ka.id_komoditas = %s AND ka.aktif = 1
#             """,
#             (id_komoditas,),
#         )
#         return cur.fetchall()
#     finally:
#         conn.close()


# def forecast_cuaca_openmeteo(id_komoditas, days=16):
#     """Rata-rata forecast harian semua titik aktif komoditas."""
#     titik = ambil_koordinat(id_komoditas)
#     r = requests.get(
#         "https://api.open-meteo.com/v1/forecast",
#         params={
#             "latitude": ",".join(str(float(la)) for la, _ in titik),
#             "longitude": ",".join(str(float(lo)) for _, lo in titik),
#             "daily": "temperature_2m_mean,relative_humidity_2m_mean,precipitation_sum",
#             "timezone": "Asia/Jakarta",
#             "forecast_days": days,
#         },
#         timeout=60,
#     )
#     r.raise_for_status()
#     data = r.json()
#     if isinstance(data, dict):      # 1 titik -> dict, banyak titik -> list
#         data = [data]

#     frames = []
#     for loc in data:
#         d = loc["daily"]
#         frames.append(pd.DataFrame({
#             "tanggal": pd.to_datetime(d["time"]),
#             "suhu": d["temperature_2m_mean"],
#             "kelembapan": d["relative_humidity_2m_mean"],
#             "curah_hujan": d["precipitation_sum"],
#         }))
#     return pd.concat(frames).groupby("tanggal").mean()

# def recursive_forecast(model, d, X_start, last_price, exog, horizon, target_mode):
#     """
#     X_start   : (N, window, F) window awal, sudah di-scale
#     last_price: (N,) harga terakhir yang diketahui (skala asli)
#     exog      : (N, horizon, F) fitur hari-hari ke depan, sudah di-scale
#                 (kolom 0 / harga diabaikan, diisi dari prediksi sendiri)
#     return    : (N, horizon) harga prediksi skala asli
#     """
#     xs, ys = d["x_scaler"], d["y_scaler"]
#     window = X_start.copy()
#     prev = last_price.astype(np.float64).copy()
#     out = np.empty((len(window), horizon))

#     for h in range(horizon):
#         y_s = model.predict(window, verbose=0, batch_size=256)[:, 0]
#         y = ys.inverse_transform(y_s.reshape(-1, 1)).ravel()

#         price = prev + y if target_mode == "difference" else y
#         out[:, h] = price
#         prev = price

#         row = exog[:, h, :].copy()
#         row[:, 0] = price * xs.scale_[0] + xs.min_[0]   # harga -> skala x_scaler
#         window = np.concatenate([window[:, 1:, :], row[:, None, :]], axis=1)

#     return out

# def future_exog(df, feature_cols, horizon, cuaca_mode, id_komoditas=None):
#     dates = pd.date_range(df.index[-1] + pd.Timedelta(days=1),
#                           periods=horizon, freq="D")
#     fut = pd.DataFrame(index=dates)

#     # Kalender (deterministik)
#     ev = calendar_features(dates)
#     for c in EVENT_COLS:
#         fut[c] = ev[c].to_numpy()

#     # Dasar cuaca: klimatologi / persistence
#     for c in WEATHER_COLS:
#         clim = df[c].groupby([df.index.month, df.index.day]).mean()
#         if cuaca_mode == "persistence":
#             fut[c] = df[c].iloc[-1]
#         else:
#             fut[c] = [clim.get((t.month, t.day), df[c].mean()) for t in dates]

#     # Hybrid: Open-Meteo, lalu data aktual di DB (prioritas tertinggi)
#     if cuaca_mode == "hybrid":
#         try:
#             om = forecast_cuaca_openmeteo(id_komoditas).reindex(dates)
#             for c in WEATHER_COLS:
#                 fut[c] = om[c].where(om[c].notna(), fut[c])
#         except Exception as exc:
#             print(f"[PERINGATAN] Open-Meteo gagal: {exc}")

#         akt = cuaca_aktual(id_komoditas, dates)
#         for c in WEATHER_COLS:
#             fut[c] = akt[c].where(akt[c].notna(), fut[c])

#     # Placeholder harga: ditimpa oleh prediksi model di tiap langkah rekursi
#     fut["harga"] = df["harga"].iloc[-1]

#     return fut[feature_cols]

# def cuaca_aktual(id_komoditas, dates):
#     conn = mysql.connector.connect(**DB)
#     try:
#         df = pd.read_sql(
#             "SELECT tanggal, suhu, kelembapan, curah_hujan "
#             "FROM data_cuacaharian "
#             "WHERE id_komoditas = %s AND tanggal BETWEEN %s AND %s",
#             conn,
#             params=(id_komoditas, dates[0].date(), dates[-1].date()),
#         )
#     finally:
#         conn.close()
#     df["tanggal"] = pd.to_datetime(df["tanggal"]).dt.normalize()
#     return df.set_index("tanggal")[WEATHER_COLS].reindex(dates)

# def main():
#     p = argparse.ArgumentParser()
#     p.add_argument("--komoditas", type=int, required=True)
#     p.add_argument("--wilayah", type=int, required=True)
#     p.add_argument("--dari", default="2021-01-01")
#     p.add_argument("--sampai", required=True)
#     p.add_argument("--model", choices=MODELS, default="GRU")
#     p.add_argument("--strategi", choices=list(STRATEGIES), default="ST-3")
#     p.add_argument("--horizon", type=int, default=30)
#     p.add_argument("--window", type=int, default=None)
#     p.add_argument("--seed", type=int, default=7)
#     p.add_argument("--target-mode", choices=["price", "difference"], default="difference")
#     p.add_argument("--fitur", choices=list(FITUR), default="semua")
#     p.add_argument("--lr", type=float, default=None)
#     p.add_argument("--dropout", type=float, default=None)
#     p.add_argument("--cuaca-depan", choices=["klimatologi", "persistence", "hybrid"],
#                default="klimatologi")
#     p.add_argument("--validasi-sampai", default=None,
#                help="Tanggal data aktual terakhir untuk membandingkan forecast, mis. 2026-11-02")
#     p.add_argument("--cuaca-backtest", choices=["aktual", "klimatologi"], default="aktual")
    


#     a = p.parse_args()

#     tf.keras.utils.set_random_seed(a.seed)
#     cfg = MODEL_CONFIG[a.model]
#     dropout = a.dropout if a.dropout is not None else cfg["dropout"]
#     lr = a.lr if a.lr is not None else cfg["learning_rate"]
#     window = a.window if a.window is not None else FIXED["window_size"]
#     H = a.horizon
#     st = STRATEGIES[a.strategi]

#     aggregate_weather(a.komoditas, a.dari, a.validasi_sampai or a.sampai)
#     df, feature_cols = load_series(a.komoditas, a.wilayah, a.dari, a.sampai)
#     if FITUR[a.fitur] is not None:
#         feature_cols = FITUR[a.fitur]
#     assert feature_cols[0] == "harga", "kolom harga harus di posisi 0"

#     # Training 1-langkah (horizon=1)
#     d = prepare(df, window, feature_cols, target_mode=a.target_mode, horizon=1)
#     model = build_model(a.model, cfg["units"], window,
#                         n_features=d["n_features"], lr=lr,
#                         dropout_rate=dropout, horizon=1)
#     cbs = []
#     if st["patience"] is not None:
#         cbs.append(callbacks.EarlyStopping(monitor="val_loss",
#                                            patience=st["patience"],
#                                            restore_best_weights=True))
#     t0 = time.time()
#     hist = model.fit(d["X_tr"], d["y_tr"],
#                      validation_data=(d["X_va"], d["y_va"]),
#                      epochs=st["epochs"], batch_size=FIXED["batch_size"],
#                      callbacks=cbs, verbose=0, shuffle=False)
#     durasi = time.time() - t0

#     # Backtest rekursif pada test set (cuaca & kalender AKTUAL)
#     prices = df["harga"].to_numpy(dtype=np.float64)
#     n = len(df)
#     keep = d["test_idx"] <= n - H            # samakan dengan test set MIMO
#     idx = d["test_idx"][keep]
#     X_te = d["X_te"][keep]
#     X_all = d["x_scaler"].transform(df[feature_cols].to_numpy(dtype=np.float64))
#     exog = np.stack([X_all[i:i + H] for i in idx])
#     if a.cuaca_backtest == "klimatologi":
#         scx = d["x_scaler"]
#         # batas data latih: pakai key dari prepare() kalau ada, kalau tidak hitung dari jumlah sampel latih
#         batas = d.get("split_train_end", window + len(d["X_tr"]))
#         tr = df.iloc[:batas]                      # klimatologi hanya dari data latih
#         for c in WEATHER_COLS:
#             if c not in feature_cols:
#                 continue
#             k = feature_cols.index(c)
#             clim = tr[c].groupby([tr.index.month, tr.index.day]).mean()
#             rata = tr[c].mean()
#             for j, i in enumerate(idx):
#                 for h in range(H):
#                     t = df.index[i + h]
#                     v = clim.get((t.month, t.day), rata)
#                     exog[j, h, k] = v * scx.scale_[k] + scx.min_[k]

#     actual, naive, last = stack_prices(prices, idx, H)

#     pred = recursive_forecast(model, d, X_te, last, exog, H, a.target_mode)

#     # Forecast ke depan (cuaca = klimatologi / persistence)
#     fut = future_exog(df, feature_cols, H, a.cuaca_depan, a.komoditas)
#     fut_s = d["x_scaler"].transform(fut.to_numpy(dtype=np.float64))
#     fc = recursive_forecast(model, d, X_all[-window:][None], prices[-1:],
#                             fut_s[None], H, a.target_mode)[0]

#     out = {
#         "strategi_forecast": "rekursif",
#         "model": a.model, "strategi": a.strategi, "target_mode": a.target_mode,
#         "window_size": window, "horizon": H, "seed": a.seed,
#         "learning_rate": lr, "dropout": dropout, "fitur": feature_cols,
#         "epoch_aktual": len(hist.history["loss"]), "durasi_detik": round(durasi, 1),
#         "n_uji": int(len(idx)),
#         "metrik": metrics(actual, pred),
#         "metrik_naive": metrics(actual, naive),
#         "metrik_per_langkah": metrics_per_step(actual, pred),
#         "metrik_naive_per_langkah": metrics_per_step(actual, naive),
#         "forecast": {str(t.date()): float(v) for t, v in zip(fut.index, fc)},

#     }
#     if a.validasi_sampai:
#         df_full, _ = load_series(a.komoditas, a.wilayah, a.dari, a.validasi_sampai)
#         real = df_full["harga"].reindex(fut.index).dropna()
#         pred_s = pd.Series(fc, index=fut.index).reindex(real.index)
#         out["validasi_nyata"] = {
#             "n_hari": int(len(real)),
#             "tanggal": [str(t.date()) for t in real.index],
#             "aktual": real.tolist(),
#             "prediksi": pred_s.tolist(),
#             "metrik": metrics(real.to_numpy(), pred_s.to_numpy()),
#             "metrik_naive": metrics(real.to_numpy(),
#                                     np.full(len(real), prices[-1])),
#         }
#         print("\n=== VALIDASI NYATA ===")
#         print("Model:", out["validasi_nyata"]["metrik"])
#         print("Naive:", out["validasi_nyata"]["metrik_naive"])

#     Path("hasil").mkdir(exist_ok=True)
#     stem = (f"rekursif_{a.model}_k{a.komoditas}_{a.target_mode}_win{window}"
#             f"_h{H}_{a.strategi}_seed{a.seed}")
#     Path("hasil", f"{stem}.json").write_text(
#         json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

#     print(f"\n=== REKURSIF {a.model} h={H} ({a.strategi}) ===")
#     print("Total :", out["metrik"])

#     # Tabel per langkah h1..hH + simpan ke CSV
#     baris = []
#     print(f"\n{'h':>3} | {'RMSE':>9} {'MAE':>9} {'MAPE':>7} | "
#           f"{'NAIVE RMSE':>10} | rasio")
#     for h in range(1, H + 1):
#         m = out["metrik_per_langkah"][f"h{h}"]
#         n = out["metrik_naive_per_langkah"][f"h{h}"]
#         rasio = m["rmse"] / n["rmse"]
#         print(f"{h:>3} | {m['rmse']:>9.0f} {m['mae']:>9.0f} "
#               f"{m['mape']:>6.2f}% | {n['rmse']:>10.0f} | {rasio:.2f}")
#         baris.append({
#             "langkah": h,
#             "rmse": m["rmse"], "mae": m["mae"], "mape": m["mape"],
#             "naive_rmse": n["rmse"], "naive_mae": n["mae"],
#             "naive_mape": n["mape"], "rasio_rmse": rasio,
#         })

#     pd.DataFrame(baris).to_csv(Path("hasil", f"{stem}_per_langkah.csv"),
#                                index=False)


# if __name__ == "__main__":
#     main()

"""
Forecast REKURSIF: 1 model 1-langkah dipakai berulang sebanyak `horizon` kali.
File tambahan, tidak mengubah train.py / data.py / models.py / config.py.

Contoh:
python train_recursive.py --komoditas 1 --wilayah 37 --sampai 2026-10-20 \
    --model LSTM --strategi ST-1 --target-mode difference --window 35 --horizon 30
"""
import argparse
import json
import time
from pathlib import Path
import requests
import mysql.connector
from config import DB

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow.keras import callbacks

from aggregate_weather import aggregate_weather
from calendar_features import calendar_features
from config import FIXED, MODEL_CONFIG, MODELS, STRATEGIES
from data import EVENT_COLS, WEATHER_COLS, load_series, prepare, stack_prices
from models import build_model
from train import FITUR, metrics, metrics_per_step

def ambil_koordinat(id_komoditas):
    conn = mysql.connector.connect(**DB)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT kc.latitude, kc.longitude
            FROM koordinat_cuaca kc
            JOIN konfigurasi_agregasi_cuaca ka ON ka.id_wilayah = kc.id_wilayah
            WHERE ka.id_komoditas = %s AND ka.aktif = 1
            """,
            (id_komoditas,),
        )
        return cur.fetchall()
    finally:
        conn.close()


def forecast_cuaca_openmeteo(id_komoditas, days=16):
    """Rata-rata forecast harian semua titik aktif komoditas."""
    titik = ambil_koordinat(id_komoditas)
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": ",".join(str(float(la)) for la, _ in titik),
            "longitude": ",".join(str(float(lo)) for _, lo in titik),
            "daily": "temperature_2m_mean,relative_humidity_2m_mean,precipitation_sum",
            "timezone": "Asia/Jakarta",
            "forecast_days": days,
        },
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict):      # 1 titik -> dict, banyak titik -> list
        data = [data]

    frames = []
    for loc in data:
        d = loc["daily"]
        frames.append(pd.DataFrame({
            "tanggal": pd.to_datetime(d["time"]),
            "suhu": d["temperature_2m_mean"],
            "kelembapan": d["relative_humidity_2m_mean"],
            "curah_hujan": d["precipitation_sum"],
        }))
    return pd.concat(frames).groupby("tanggal").mean()

def recursive_forecast(model, d, X_start, last_price, exog, horizon, target_mode):
    """
    X_start   : (N, window, F) window awal, sudah di-scale
    last_price: (N,) harga terakhir yang diketahui (skala asli)
    exog      : (N, horizon, F) fitur hari-hari ke depan, sudah di-scale
                (kolom 0 / harga diabaikan, diisi dari prediksi sendiri)
    return    : (N, horizon) harga prediksi skala asli
    """
    xs, ys = d["x_scaler"], d["y_scaler"]
    window = X_start.copy()
    prev = last_price.astype(np.float64).copy()
    out = np.empty((len(window), horizon))

    for h in range(horizon):
        y_s = model.predict(window, verbose=0, batch_size=256)[:, 0]
        y = ys.inverse_transform(y_s.reshape(-1, 1)).ravel()

        price = prev + y if target_mode == "difference" else y
        out[:, h] = price
        prev = price

        row = exog[:, h, :].copy()
        row[:, 0] = price * xs.scale_[0] + xs.min_[0]   # harga -> skala x_scaler
        window = np.concatenate([window[:, 1:, :], row[:, None, :]], axis=1)

    return out

def future_exog(df, feature_cols, horizon, cuaca_mode, id_komoditas=None):
    dates = pd.date_range(df.index[-1] + pd.Timedelta(days=1),
                          periods=horizon, freq="D")
    fut = pd.DataFrame(index=dates)

    # Kalender (deterministik)
    ev = calendar_features(dates)
    for c in EVENT_COLS:
        fut[c] = ev[c].to_numpy()

    # Dasar cuaca: klimatologi / persistence
    for c in WEATHER_COLS:
        clim = df[c].groupby([df.index.month, df.index.day]).mean()
        if cuaca_mode == "persistence":
            fut[c] = df[c].iloc[-1]
        else:
            fut[c] = [clim.get((t.month, t.day), df[c].mean()) for t in dates]

    # Hybrid: Open-Meteo, lalu data aktual di DB (prioritas tertinggi)
    if cuaca_mode == "hybrid":
        try:
            om = forecast_cuaca_openmeteo(id_komoditas).reindex(dates)
            for c in WEATHER_COLS:
                fut[c] = om[c].where(om[c].notna(), fut[c])
        except Exception as exc:
            print(f"[PERINGATAN] Open-Meteo gagal: {exc}")

        akt = cuaca_aktual(id_komoditas, dates)
        for c in WEATHER_COLS:
            fut[c] = akt[c].where(akt[c].notna(), fut[c])

    # Placeholder harga: ditimpa oleh prediksi model di tiap langkah rekursi
    fut["harga"] = df["harga"].iloc[-1]

    return fut[feature_cols]

def cuaca_aktual(id_komoditas, dates):
    conn = mysql.connector.connect(**DB)
    try:
        df = pd.read_sql(
            "SELECT tanggal, suhu, kelembapan, curah_hujan "
            "FROM data_cuacaharian "
            "WHERE id_komoditas = %s AND tanggal BETWEEN %s AND %s",
            conn,
            params=(id_komoditas, dates[0].date(), dates[-1].date()),
        )
    finally:
        conn.close()
    df["tanggal"] = pd.to_datetime(df["tanggal"]).dt.normalize()
    return df.set_index("tanggal")[WEATHER_COLS].reindex(dates)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--komoditas", type=int, required=True)
    p.add_argument("--wilayah", type=int, required=True)
    p.add_argument("--dari", default="2021-01-01")
    p.add_argument("--sampai", required=True)
    p.add_argument("--model", choices=MODELS, default="GRU")
    p.add_argument("--strategi", choices=list(STRATEGIES), default="ST-3")
    p.add_argument("--horizon", type=int, default=30)
    p.add_argument("--window", type=int, default=None)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--target-mode", choices=["price", "difference"], default="difference")
    p.add_argument("--fitur", choices=list(FITUR), default="semua")
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--dropout", type=float, default=None)
    p.add_argument("--cuaca-depan", choices=["klimatologi", "persistence", "hybrid"],
               default="klimatologi")
    p.add_argument("--validasi-sampai", default=None,
               help="Tanggal data aktual terakhir untuk membandingkan forecast, mis. 2026-11-02")
    p.add_argument("--cuaca-backtest", choices=["aktual", "klimatologi"], default="aktual")
    


    a = p.parse_args()

    tf.keras.utils.set_random_seed(a.seed)
    cfg = MODEL_CONFIG[a.model]
    dropout = a.dropout if a.dropout is not None else cfg["dropout"]
    lr = a.lr if a.lr is not None else cfg["learning_rate"]
    window = a.window if a.window is not None else FIXED["window_size"]
    H = a.horizon
    st = STRATEGIES[a.strategi]

    aggregate_weather(a.komoditas, a.dari, a.validasi_sampai or a.sampai)
    df, feature_cols = load_series(a.komoditas, a.wilayah, a.dari, a.sampai)
    if FITUR[a.fitur] is not None:
        feature_cols = FITUR[a.fitur]
    assert feature_cols[0] == "harga", "kolom harga harus di posisi 0"

    # Training 1-langkah (horizon=1)
    d = prepare(df, window, feature_cols, target_mode=a.target_mode, horizon=1)
    model = build_model(a.model, cfg["units"], window,
                        n_features=d["n_features"], lr=lr,
                        dropout_rate=dropout, horizon=1)
    cbs = []
    if st["patience"] is not None:
        cbs.append(callbacks.EarlyStopping(monitor="val_loss",
                                           patience=st["patience"],
                                           restore_best_weights=True))
    t0 = time.time()
    hist = model.fit(d["X_tr"], d["y_tr"],
                     validation_data=(d["X_va"], d["y_va"]),
                     epochs=st["epochs"], batch_size=FIXED["batch_size"],
                     callbacks=cbs, verbose=0, shuffle=False)
    durasi = time.time() - t0

    # Backtest rekursif pada test set (cuaca & kalender AKTUAL)
    prices = df["harga"].to_numpy(dtype=np.float64)
    n = len(df)
    keep = d["test_idx"] <= n - H            # samakan dengan test set MIMO
    idx = d["test_idx"][keep]
    X_te = d["X_te"][keep]
    X_all = d["x_scaler"].transform(df[feature_cols].to_numpy(dtype=np.float64))
    exog = np.stack([X_all[i:i + H] for i in idx])
    if a.cuaca_backtest == "klimatologi":
        scx = d["x_scaler"]
        # batas data latih: pakai key dari prepare() kalau ada, kalau tidak hitung dari jumlah sampel latih
        batas = d.get("split_train_end", window + len(d["X_tr"]))
        tr = df.iloc[:batas]                      # klimatologi hanya dari data latih
        for c in WEATHER_COLS:
            if c not in feature_cols:
                continue
            k = feature_cols.index(c)
            clim = tr[c].groupby([tr.index.month, tr.index.day]).mean()
            rata = tr[c].mean()
            for j, i in enumerate(idx):
                for h in range(H):
                    t = df.index[i + h]
                    v = clim.get((t.month, t.day), rata)
                    exog[j, h, k] = v * scx.scale_[k] + scx.min_[k]

    actual, naive, last = stack_prices(prices, idx, H)

    pred = recursive_forecast(model, d, X_te, last, exog, H, a.target_mode)

    # Forecast ke depan (cuaca = klimatologi / persistence)
    fut = future_exog(df, feature_cols, H, a.cuaca_depan, a.komoditas)
    fut_s = d["x_scaler"].transform(fut.to_numpy(dtype=np.float64))
    fc = recursive_forecast(model, d, X_all[-window:][None], prices[-1:],
                            fut_s[None], H, a.target_mode)[0]

    out = {
        "strategi_forecast": "rekursif",
        "model": a.model, "strategi": a.strategi, "target_mode": a.target_mode,
        "window_size": window, "horizon": H, "seed": a.seed,
        "learning_rate": lr, "dropout": dropout, "fitur": feature_cols,
        "epoch_aktual": len(hist.history["loss"]), "durasi_detik": round(durasi, 1),
        "n_uji": int(len(idx)),
        "metrik": metrics(actual, pred),
        "metrik_naive": metrics(actual, naive),
        "metrik_per_langkah": metrics_per_step(actual, pred),
        "metrik_naive_per_langkah": metrics_per_step(actual, naive),
        "forecast": {str(t.date()): float(v) for t, v in zip(fut.index, fc)},

    }
    if a.validasi_sampai:
        df_full, _ = load_series(a.komoditas, a.wilayah, a.dari, a.validasi_sampai)
        real = df_full["harga"].reindex(fut.index).dropna()
        pred_s = pd.Series(fc, index=fut.index).reindex(real.index)
        out["validasi_nyata"] = {
            "n_hari": int(len(real)),
            "tanggal": [str(t.date()) for t in real.index],
            "aktual": real.tolist(),
            "prediksi": pred_s.tolist(),
            "metrik": metrics(real.to_numpy(), pred_s.to_numpy()),
            "metrik_naive": metrics(real.to_numpy(),
                                    np.full(len(real), prices[-1])),
        }
        print("\n=== VALIDASI NYATA ===")
        print("Model:", out["validasi_nyata"]["metrik"])
        print("Naive:", out["validasi_nyata"]["metrik_naive"])

    Path("hasil").mkdir(exist_ok=True)
    stem = (f"rekursif_{a.model}_k{a.komoditas}_{a.target_mode}_win{window}"
            f"_h{H}_{a.strategi}_seed{a.seed}")
    Path("hasil", f"{stem}.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n=== REKURSIF {a.model} h={H} ({a.strategi}) ===")
    print("Total model :", out["metrik"])
    print("Total naive :", out["metrik_naive"])

    # Tabel metrik per langkah H1..HH + simpan ke CSV.
    # R2 dihitung terpisah untuk setiap horizon oleh metrics_per_step().
    baris = []
    print(
        f"\n{'h':>3} | {'RMSE':>9} {'MAE':>9} {'MAPE':>8} {'R2':>8} | "
        f"{'NAIVE RMSE':>10} {'NAIVE R2':>9} | {'Rasio RMSE':>10}"
    )
    for h in range(1, H + 1):
        m = out["metrik_per_langkah"][f"h{h}"]
        n = out["metrik_naive_per_langkah"][f"h{h}"]
        rasio = m["rmse"] / n["rmse"] if n["rmse"] else np.nan
        r2_model = "-" if m.get("r2") is None else f"{m['r2']:.3f}"
        r2_naive = "-" if n.get("r2") is None else f"{n['r2']:.3f}"

        print(
            f"{h:>3} | {m['rmse']:>9.0f} {m['mae']:>9.0f} "
            f"{m['mape']:>7.2f}% {r2_model:>8} | "
            f"{n['rmse']:>10.0f} {r2_naive:>9} | {rasio:>10.2f}"
        )
        baris.append({
            "langkah": h,
            "rmse": m["rmse"], "mae": m["mae"], "mape": m["mape"],
            "r2": m.get("r2"),
            "naive_rmse": n["rmse"], "naive_mae": n["mae"],
            "naive_mape": n["mape"], "naive_r2": n.get("r2"),
            "rasio_rmse": rasio,
        })

    csv_path = Path("hasil", f"{stem}_per_langkah.csv")
    pd.DataFrame(baris).to_csv(csv_path, index=False)
    print("\nCSV per langkah:", csv_path)


if __name__ == "__main__":
    main()