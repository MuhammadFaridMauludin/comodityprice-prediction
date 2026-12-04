import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import mysql.connector
import numpy as np
import tensorflow as tf
from tensorflow.keras import callbacks

from aggregate_weather import aggregate_weather
from config import (
    ARCH_LABEL,
    DB,
    FIXED,
    MODEL_CONFIG,
    MODELS,
    SAVE_DIR,
    STRATEGIES,
    scenario_code,
)
from data import load_series, prepare, lag_col_names   # BARU: lag_col_names
from models import build_model

# log_helper dipakai bersama dengan script scraping
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scraping" / "price"))
from log_helper import catat_log  # noqa: E402


FITUR = {
    "semua": None,
    "harga": ["harga"],
    "harga+kalender": [
        "harga",
        "is_ramadan",
        "pre_eid",
        "is_adha",
        "is_nataru",
    ],
    "harga+cuaca": [
        "harga",
        "suhu",
        "kelembapan",
        "curah_hujan",
    ],
    # BARU: kolom lag ditambahkan otomatis dari argumen --lag
    "harga+cuaca+lag": [
        "harga",
        "suhu",
        "kelembapan",
        "curah_hujan",
    ],
    "harga+kalender+lag": [
        "harga",
        "is_ramadan",
        "pre_eid",
        "is_adha",
        "is_nataru",
    ],
    "semua+lag": None,
}

# BARU: mode fitur yang memakai lag cuaca
FITUR_LAG = {"harga+cuaca+lag", "harga+kalender+lag", "semua+lag"}

# Samakan dengan nilai status yang dikenali <x-admin.badge> dan
# STATUS_OK di ModelController (Laravel).
STATUS_SELESAI = "berhasil"
STATUS_GAGAL = "gagal"


# ============================================================
# METRIK
# ============================================================

def metrics(y_true, y_pred):
    """Menghitung RMSE, MAE, MAPE, dan R²."""
    y_true = np.asarray(y_true).reshape(-1)
    y_pred = np.asarray(y_pred).reshape(-1)

    err = y_true - y_pred

    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))

    # None (bukan NaN) agar JSON tetap valid untuk PHP dan JavaScript.
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else None

    return {
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": float(np.mean(np.abs(err / y_true)) * 100),
        "r2": r2,
    }


def metrics_per_step(y_true, y_pred):
    """Menghitung metrik untuk setiap langkah horizon."""
    return {
        f"h{h + 1}": metrics(
            y_true[:, h],
            y_pred[:, h],
        )
        for h in range(y_true.shape[1])
    }


def to_price(model, X, last_price, d, target_mode):
    """Mengubah prediksi ke skala harga asli."""
    pred_scaled = model.predict(X, verbose=0)
    N, H = pred_scaled.shape

    pred = d["y_scaler"].inverse_transform(
        pred_scaled.reshape(-1, 1)
    ).reshape(N, H)

    if target_mode == "difference":
        # Harga prediksi = harga terakhir yang diketahui
        # + akumulasi prediksi perubahan harga.
        pred = (
            last_price[:, None]
            + np.cumsum(pred, axis=1)
        )

    return pred


# ============================================================
# PENCATATAN KE DATABASE
# ============================================================

def catat_ke_system_log(status, durasi, pesan):
    """Menulis satu baris ke system-log. Kegagalan di sini tidak
    boleh menggagalkan training."""
    try:
        conn = mysql.connector.connect(**DB)
        try:
            catat_log(
                conn,
                "Training Model",
                "ML Service",
                status,
                durasi,
                pesan[:500],
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        print(f"[PERINGATAN] Gagal menulis system-log: {exc}", flush=True)


def simpan_evaluasi(nilai):
    """INSERT satu baris ke evaluasi_model. Tidak pernah menimpa.

    Mengembalikan {"id_evaluasi", "id_model"} agar prediksi bisa
    dikaitkan ke run ini, atau None jika gagal.
    """
    try:
        conn = mysql.connector.connect(**DB)
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT id_model FROM model WHERE nama_model = %s",
                (nilai["model"],),
            )
            baris = cur.fetchone()

            if baris is None:
                raise ValueError(
                    f"Model {nilai['model']} tidak ada di tabel model_prediksi."
                )

            kolom = {k: v for k, v in nilai.items() if k != "model"}
            kolom["id_model"] = baris[0]

            cur.execute(
                f"INSERT INTO evaluasi_model ({', '.join(kolom)}) "
                f"VALUES ({', '.join(['%s'] * len(kolom))})",
                tuple(kolom.values()),
            )
            conn.commit()
            return {"id_evaluasi": cur.lastrowid, "id_model": baris[0]}
        finally:
            conn.close()
    except Exception as exc:
        print(f"[PERINGATAN] Gagal menyimpan evaluasi_model: {exc}", flush=True)
        catat_ke_system_log(
            "peringatan",
            0,
            f"Training selesai, tetapi gagal menyimpan evaluasi_model: {exc}",
        )
        return None


def susun_baris_prediksi(df, d, y_pred, model, window, horizon,
                         target_mode, feature_cols):
    """Menyusun baris hasil_prediksi: backtest dan forecast.

    Backtest : satu titik awal tiap 7 hari pada data uji, termasuk titik
               awal paling akhir. y_pred berskala harga asli, bentuk
               (jumlah_jendela, horizon), urutannya sama dengan d["test_idx"].
    Forecast : `horizon` hari setelah hari terakhir pada data.
    """
    tanggal = df.index
    baris = []

    # 1. Backtest. i = indeks hari target pertama; hari ke-0 = i - 1.
    test_idx = d["test_idx"]

    for j in sorted(range(len(test_idx) - 1, -1, -7)):
        i = int(test_idx[j])
        awal = tanggal[i - 1].date()

        for k in range(horizon):
            baris.append((
                "backtest",
                awal,
                tanggal[i + k].date(),
                float(y_pred[j, k]),
            ))

    # 2. Forecast dari window terakhir.
    x_semua = df[feature_cols].to_numpy(dtype=np.float64)
    x_akhir = d["x_scaler"].transform(x_semua[-window:])[None, :, :]
    harga_akhir = np.array([float(df["harga"].iloc[-1])])

    f = to_price(model, x_akhir, harga_akhir, d, target_mode)[0]
    awal = tanggal[-1].date()

    for k in range(horizon):
        baris.append((
            "forecast",
            awal,
            (tanggal[-1] + timedelta(days=k + 1)).date(),
            float(f[k]),
        ))

    return baris


def simpan_prediksi(info, komoditas, wilayah, baris):
    """INSERT baris prediksi ke hasil_prediksi."""
    try:
        conn = mysql.connector.connect(**DB)
        try:
            cur = conn.cursor()
            sekarang = datetime.now()

            data = [
                (
                    info["id_model"], komoditas, wilayah, info["id_evaluasi"],
                    jenis, awal, tgl, harga, sekarang,
                )
                for jenis, awal, tgl, harga in baris
            ]

            cur.executemany(
                "INSERT INTO hasil_prediksi "
                "(id_model, id_komoditas, id_wilayah, id_evaluasi, jenis, "
                "tanggal_awal, tanggal_prediksi, harga_prediksi, tanggal_proses) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                data,
            )
            conn.commit()
            return len(data)
        finally:
            conn.close()
    except Exception as exc:
        print(f"[PERINGATAN] Gagal menyimpan hasil_prediksi: {exc}", flush=True)
        catat_ke_system_log(
            "peringatan",
            0,
            f"Training selesai, tetapi gagal menyimpan hasil_prediksi: {exc}",
        )
        return 0


# ============================================================
# PROSES TRAINING
# ============================================================

def run(args):
    t_run = time.time()

    # Mengatur seed untuk Python, NumPy, dan TensorFlow.
    tf.keras.utils.set_random_seed(args.seed)

    # Konfigurasi per model (units, dropout, learning rate).
    cfg = MODEL_CONFIG[args.model]
    units = cfg["units"]
    dropout = args.dropout if args.dropout is not None else cfg["dropout"]

    window = (
        args.window
        if args.window is not None
        else FIXED["window_size"]
    )

    # Default LR mengikuti model; --lr hanya untuk override saat tuning.
    lr = args.lr if args.lr is not None else cfg["learning_rate"]

    horizon = args.horizon

    # BARU: apakah mode fitur ini memakai lag cuaca
    pakai_lag = args.fitur in FITUR_LAG
    lag_days = sorted(set(args.lag)) if (pakai_lag and args.lag) else None

    if pakai_lag and not lag_days:
        raise ValueError(f"--lag wajib diisi untuk --fitur {args.fitur}.")

    if args.lag and not pakai_lag:
        print(
            "[PERINGATAN] --lag diabaikan karena --fitur tidak memakai lag.",
            flush=True,
        )

    max_lag = max(lag_days) if lag_days else 0

    # 1. Agregasi data cuaca (mundur sebanyak lag terpanjang).
    if not args.skip_agregasi:
        print("PROGRESS:AGREGASI_CUACA", flush=True)

    dari_agregasi = (
        datetime.strptime(args.dari, "%Y-%m-%d").date()
        - timedelta(days=max_lag)
    ).isoformat()

    aggregate_weather(
        id_komoditas=args.komoditas,
        dari=dari_agregasi,     # BARU: sebelumnya args.dari
        sampai=args.sampai,
    )

    # 2. Memuat data harga dan cuaca.
    print("PROGRESS:DATASET", flush=True)

    df, feature_cols = load_series(
        args.komoditas,
        args.wilayah,
        args.dari,
        args.sampai,
        lag_days=lag_days,          # BARU
        lag_params=args.lag_param,  # BARU
    )

    # 3. Memilih kelompok fitur.
    fitur_pilihan = FITUR[args.fitur]

    if fitur_pilihan is not None:
        if pakai_lag:               # BARU: tambahkan kolom lag
            fitur_pilihan = fitur_pilihan + lag_col_names(
                lag_days, args.lag_param
            )

        missing = set(fitur_pilihan) - set(feature_cols)

        if missing:
            raise ValueError(
                f"Fitur tidak tersedia: {sorted(missing)}"
            )

        feature_cols = fitur_pilihan

    # 4. Menyiapkan data latih, validasi, dan uji.
    print("PROGRESS:SPLIT", flush=True)

    d = prepare(
        df,
        window,
        feature_cols,
        target_mode=args.target_mode,
        horizon=horizon,
    )

    # 5. Konfigurasi strategi.
    st = STRATEGIES[args.strategi]

    kode = scenario_code(args.model, args.strategi)

    # 6. Membangun model.
    model = build_model(
        args.model,
        units,
        window,
        n_features=d["n_features"],
        lr=lr,
        dropout_rate=dropout,
        horizon=horizon,
        dense_units=args.dense,
    )

    # 7. Callback pelatihan.
    cbs = []

    if st["patience"] is not None:
        cbs.append(
            callbacks.EarlyStopping(
                monitor="val_loss",
                patience=st["patience"],
                restore_best_weights=True,
            )
        )

    # 8. Melatih model.
    t0 = time.time()

    print("PROGRESS:TRAINING", flush=True)

    hist = model.fit(
        d["X_tr"],
        d["y_tr"],
        validation_data=(
            d["X_va"],
            d["y_va"],
        ),
        epochs=st["epochs"],
        batch_size=FIXED["batch_size"],
        callbacks=cbs,
        verbose=0,
        shuffle=False,
    )

    durasi = time.time() - t0

    # 9. Evaluasi model.
    print("PROGRESS:EVALUASI", flush=True)

    y_pred_va = to_price(
        model,
        d["X_va"],
        d["last_price_va"],
        d,
        args.target_mode,
    )

    y_pred = to_price(
        model,
        d["X_te"],
        d["last_price_te"],
        d,
        args.target_mode,
    )

    y_true_va = d["y_true_price_va"]
    y_naive_va = d["naive_price_va"]

    y_true = d["y_true_price_te"]
    y_naive = d["naive_price_te"]

    # 10. Menyimpan model dan scaler.
    lag_tag = ""
    if pakai_lag:
        lag_tag = "_lag" + "-".join(map(str, lag_days))
        if args.lag_param:
            lag_tag += "_lp" + "-".join(args.lag_param)

    stem = (
        f"{kode}"
        f"_k{args.komoditas}"
        f"_w{args.wilayah}"
        f"_target-{args.target_mode}"
        f"_win{window}"
        f"_h{horizon}"
        f"_lr{lr}"
        f"_dr{dropout}"
        f"_d{args.dense}"
        f"_f{args.fitur}{lag_tag}"   # BARU: tambah {lag_tag}
        f"_seed{args.seed}"
    )

    if not args.no_save:
        SAVE_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        model.save(SAVE_DIR / f"{stem}.keras")

        joblib.dump(
            d["x_scaler"],
            SAVE_DIR / f"{stem}_x_scaler.pkl",
        )

        joblib.dump(
            d["y_scaler"],
            SAVE_DIR / f"{stem}_y_scaler.pkl",
        )

    # 11. Menyusun hasil evaluasi.
    out = {
        "kode_skenario": kode,
        "id_komoditas": args.komoditas,
        "id_wilayah": args.wilayah,
        "model": args.model,
        "arsitektur": ARCH_LABEL,
        "units": ",".join(map(str, units)),
        "dropout": dropout,
        "dense_units": args.dense,
        "strategi": args.strategi,
        "epoch_maks": st["epochs"],
        "epoch_aktual": len(hist.history["loss"]),
        "early_stopping": st["patience"] is not None,
        "patience": st["patience"],
        "jumlah_parameter": int(model.count_params()),
        "durasi_detik": round(durasi, 1),
        "seed": args.seed,
        "window_size": window,
        "horizon": horizon,
        "batch_size": FIXED["batch_size"],
        "learning_rate": lr,
        "fitur_mode": args.fitur,
        "fitur": feature_cols,
        "lag_days": lag_days,            # BARU
        "lag_param": args.lag_param,     # BARU
        "data": {
            "total": d["n_total"],
            "latih": d["n_train"],
            "validasi": d["n_val"],
            "uji": d["n_test"],
        },
        "val_loss_terbaik": float(min(hist.history["val_loss"])),
        "metrik_validasi": metrics(y_true_va, y_pred_va),
        "metrik_naive_validasi": metrics(y_true_va, y_naive_va),
        "metrik": metrics(y_true, y_pred),
        "metrik_naive": metrics(y_true, y_naive),
        "metrik_per_langkah": metrics_per_step(y_true, y_pred),
        "metrik_naive_per_langkah": metrics_per_step(y_true, y_naive),
        "target_mode": args.target_mode,
    }

    print(
        json.dumps(
            out,
            indent=2,
            ensure_ascii=False,
        )
    )

    if not args.no_save:
        Path("hasil").mkdir(exist_ok=True)
        Path("hasil", f"{stem}_s{args.seed}.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    info = None
    # 12. Simpan ke database dan system-log (hanya jika log aktif dan bukan no-save).
    if args.log and not args.no_save:
        m = out["metrik"]

        info = simpan_evaluasi({
            "model": args.model,
            "id_komoditas": args.komoditas,
            "id_wilayah": args.wilayah,
            "kode_skenario": kode,
            "epoch": st["epochs"],
            "batch_size": FIXED["batch_size"],
            "window_size": window,
            "horizon": horizon,
            "learning_rate": lr,
            "dropout": dropout,
            "tanggal_evaluasi": datetime.now(),
            "rmse": m["rmse"],
            "rmse_validasi": out["metrik_validasi"]["rmse"],
            "mae": m["mae"],
            "mape": m["mape"],
            "r2": m["r2"],
            "tanggal_mulai": df.index.min().date(),
            "tanggal_berakhir": df.index.max().date(),
            "units": out["units"],
            "early_stopping": int(out["early_stopping"]),
            "patience": st["patience"],
            "epoch_aktual": out["epoch_aktual"],
            "jumlah_parameter": out["jumlah_parameter"],
            "durasi_detik": out["durasi_detik"],
            "nama_file": stem,
            "status": STATUS_SELESAI,
        })

    if info:
        try:
            baris = susun_baris_prediksi(
                df, d, y_pred, model, window, horizon,
                args.target_mode, feature_cols,
            )
            simpan_prediksi(info, args.komoditas, args.wilayah, baris)
        except Exception as exc:
            print(f"[PERINGATAN] Gagal menyusun prediksi: {exc}", flush=True)
            catat_ke_system_log(
                "gagal", 0, f"Evaluasi tersimpan, prediksi gagal: {exc}"
            )

        r2_txt = "-" if m["r2"] is None else f"{m['r2']:.3f}"

        pesan = (
            f"{args.model} komoditas {args.komoditas}, horizon {horizon}, "
            f"{args.strategi}: RMSE {m['rmse']:.2f}, "
            f"MAPE {m['mape']:.2f}%, R2 {r2_txt}"
        )

        catat_ke_system_log("sukses", time.time() - t_run, pesan)

    return out


# ============================================================
# CLI
# ============================================================

if __name__ == "__main__":
    p = argparse.ArgumentParser()

    p.add_argument(
        "--komoditas",
        type=int,
        required=True,
    )

    p.add_argument(
        "--wilayah",
        type=int,
        required=True,
    )

    p.add_argument(
        "--dari",
        default="2021-01-01",
    )

    p.add_argument(
        "--sampai",
        required=True,
    )

    p.add_argument(
        "--model",
        choices=MODELS,
        default="LSTM",
    )

    p.add_argument(
        "--horizon",
        type=int,
        default=30,
        help="Jumlah hari ke depan yang diprediksi sekaligus.",
    )

    p.add_argument(
        "--strategi",
        choices=list(STRATEGIES),
        default="ST-3",
    )

    p.add_argument(
        "--seed",
        type=int,
        default=42,
    )

    p.add_argument(
        "--target-mode",
        choices=["price", "difference"],
        default="price",
        help=(
            "Target prediksi: harga langsung "
            "atau selisih harga."
        ),
    )

    p.add_argument(
        "--window",
        type=int,
        default=None,
        help=(
            "Jumlah hari historis. "
            "Default mengikuti FIXED['window_size']."
        ),
    )

    p.add_argument(
        "--dense",
        type=int,
        default=0,
        help=(
            "Unit Dense tengah. "
            "0 berarti tanpa Dense tengah."
        ),
    )

    p.add_argument(
        "--lr",
        type=float,
        default=None,
        help=(
            "Learning rate. "
            "Default mengikuti MODEL_CONFIG per model."
        ),
    )

    p.add_argument(
        "--dropout",
        type=float,
        default=None,
        help="Dropout rate. Default mengikuti MODEL_CONFIG per model.",
    )

    p.add_argument(
        "--fitur",
        choices=list(FITUR),
        default="semua",
        help="Kelompok fitur yang digunakan untuk training.",
    )

    # BARU
    p.add_argument(
        "--lag",
        type=int,
        nargs="+",
        default=None,
        help=(
            "Daftar lag cuaca dalam hari, contoh: --lag 21 30 45. "
            "Wajib untuk --fitur yang berakhiran +lag."
        ),
    )

    # BARU
    p.add_argument(
        "--lag-param",
        nargs="+",
        choices=["suhu", "kelembapan", "curah_hujan"],
        default=None,
        help="Parameter cuaca yang diberi lag. Default: ketiganya.",
    )
    p.add_argument(
        "--skip-agregasi",
        action="store_true",
        help="Lewati agregasi cuaca (data_cuacaharian sudah terisi).",
    )

    p.add_argument(
        "--no-save",
        action="store_true",
        help="Mode simulasi/uji coba: tidak menyimpan file .keras, .pkl, dan tidak mencatat ke database.",
    )

    p.add_argument(
        "--log",
        action="store_true",
        help=(
            "Simpan hasil ke evaluasi_model dan catat ke system-log "
            "(dipakai oleh ML service)."
        ),
    )

    args = p.parse_args()
    mulai = time.time()

    try:
        run(args)
    except Exception as exc:
        if args.log and not args.no_save:
            simpan_evaluasi({
                "model": args.model,
                "id_komoditas": args.komoditas,
                "id_wilayah": args.wilayah,
                "kode_skenario": scenario_code(args.model, args.strategi),
                "horizon": args.horizon,
                "tanggal_evaluasi": datetime.now(),
                "status": STATUS_GAGAL,
            })
            catat_ke_system_log(
                "gagal",
                time.time() - mulai,
                f"{args.model} komoditas {args.komoditas}, "
                f"horizon {args.horizon}: "
                f"{type(exc).__name__}: {exc}",
            )
        raise