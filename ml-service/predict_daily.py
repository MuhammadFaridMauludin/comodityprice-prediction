import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import mysql.connector
import numpy as np
import pandas as pd
import tensorflow as tf
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DB = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "prediksi-komoditas"),
)

SAVED_MODELS_DIR = ROOT / "saved_models"

# 18 Models (9 Surabaya w37 + 9 Malang w32)
ALL_MODELS = [
    # ==================== KOTA SURABAYA (ID 37) ====================
    # K1 - Cabai Rawit Merah (w37)
    {
        "id_wilayah": 37,
        "id_komoditas": 1,
        "id_model": 3,  # GRU (Champion)
        "id_evaluasi": 29,
        "window": 14,
        "features": ["harga", "is_ramadan", "pre_eid", "is_adha", "is_nataru"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k1_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+kalender_seed38.keras",
        "x_scaler_file": "K03_k1_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+kalender_seed38_x_scaler.pkl",
        "y_scaler_file": "K03_k1_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+kalender_seed38_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 1,
        "id_model": 2,  # BiLSTM
        "id_evaluasi": 32,
        "window": 21,
        "features": ["harga", "is_ramadan", "pre_eid", "is_adha", "is_nataru"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k1_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+kalender_seed24.keras",
        "x_scaler_file": "K02_k1_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+kalender_seed24_x_scaler.pkl",
        "y_scaler_file": "K02_k1_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+kalender_seed24_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 1,
        "id_model": 1,  # LSTM
        "id_evaluasi": 33,
        "window": 35,
        "features": ["harga", "is_ramadan", "pre_eid", "is_adha", "is_nataru"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k1_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+kalender_seed38.keras",
        "x_scaler_file": "K01_k1_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+kalender_seed38_x_scaler.pkl",
        "y_scaler_file": "K01_k1_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+kalender_seed38_y_scaler.pkl",
    },

    # K2 - Cabai Merah Keriting (w37)
    {
        "id_wilayah": 37,
        "id_komoditas": 2,
        "id_model": 1,  # LSTM (Champion)
        "id_evaluasi": 30,
        "window": 35,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k2_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38.keras",
        "x_scaler_file": "K01_k2_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38_x_scaler.pkl",
        "y_scaler_file": "K01_k2_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 2,
        "id_model": 2,  # BiLSTM
        "id_evaluasi": 34,
        "window": 21,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k2_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed6.keras",
        "x_scaler_file": "K02_k2_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed6_x_scaler.pkl",
        "y_scaler_file": "K02_k2_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed6_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 2,
        "id_model": 3,  # GRU
        "id_evaluasi": 35,
        "window": 14,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k2_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed42.keras",
        "x_scaler_file": "K03_k2_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed42_x_scaler.pkl",
        "y_scaler_file": "K03_k2_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed42_y_scaler.pkl",
    },

    # K3 - Bawang Merah (w37)
    {
        "id_wilayah": 37,
        "id_komoditas": 3,
        "id_model": 2,  # BiLSTM (Champion)
        "id_evaluasi": 31,
        "window": 21,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k3_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed38.keras",
        "x_scaler_file": "K02_k3_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed38_x_scaler.pkl",
        "y_scaler_file": "K02_k3_w37_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed38_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 3,
        "id_model": 3,  # GRU
        "id_evaluasi": 36,
        "window": 14,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k3_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed38.keras",
        "x_scaler_file": "K03_k3_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed38_x_scaler.pkl",
        "y_scaler_file": "K03_k3_w37_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed38_y_scaler.pkl",
    },
    {
        "id_wilayah": 37,
        "id_komoditas": 3,
        "id_model": 1,  # LSTM
        "id_evaluasi": 37,
        "window": 35,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k3_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38.keras",
        "x_scaler_file": "K01_k3_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38_x_scaler.pkl",
        "y_scaler_file": "K01_k3_w37_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed38_y_scaler.pkl",
    },

    # ==================== KOTA MALANG (ID 32) ====================
    # K1 - Cabai Rawit Merah (w32)
    {
        "id_wilayah": 32,
        "id_komoditas": 1,
        "id_model": 1,  # LSTM (Champion)
        "id_evaluasi": 38,
        "window": 35,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k1_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed38.keras",
        "x_scaler_file": "K01_k1_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed38_x_scaler.pkl",
        "y_scaler_file": "K01_k1_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed38_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 1,
        "id_model": 2,  # BiLSTM
        "id_evaluasi": 41,
        "window": 21,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k1_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed6.keras",
        "x_scaler_file": "K02_k1_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed6_x_scaler.pkl",
        "y_scaler_file": "K02_k1_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed6_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 1,
        "id_model": 3,  # GRU
        "id_evaluasi": 42,
        "window": 14,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k1_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42.keras",
        "x_scaler_file": "K03_k1_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42_x_scaler.pkl",
        "y_scaler_file": "K03_k1_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42_y_scaler.pkl",
    },

    # K2 - Cabai Merah Keriting (w32)
    {
        "id_wilayah": 32,
        "id_komoditas": 2,
        "id_model": 1,  # LSTM (Champion)
        "id_evaluasi": 39,
        "window": 35,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k2_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed6.keras",
        "x_scaler_file": "K01_k2_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed6_x_scaler.pkl",
        "y_scaler_file": "K01_k2_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga+cuaca_seed6_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 2,
        "id_model": 2,  # BiLSTM
        "id_evaluasi": 43,
        "window": 21,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k2_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed42.keras",
        "x_scaler_file": "K02_k2_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed42_x_scaler.pkl",
        "y_scaler_file": "K02_k2_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga+cuaca_seed42_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 2,
        "id_model": 3,  # GRU
        "id_evaluasi": 44,
        "window": 14,
        "features": ["harga", "suhu", "kelembapan", "curah_hujan"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k2_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42.keras",
        "x_scaler_file": "K03_k2_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42_x_scaler.pkl",
        "y_scaler_file": "K03_k2_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga+cuaca_seed42_y_scaler.pkl",
    },

    # K3 - Bawang Merah (w32)
    {
        "id_wilayah": 32,
        "id_komoditas": 3,
        "id_model": 1,  # LSTM
        "id_evaluasi": 46,
        "window": 35,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K01_k3_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed24.keras",
        "x_scaler_file": "K01_k3_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed24_x_scaler.pkl",
        "y_scaler_file": "K01_k3_w32_target-difference_win35_h30_lr0.01_dr0.3_d0_fharga_seed24_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 3,
        "id_model": 2,  # BiLSTM (Champion)
        "id_evaluasi": 40,
        "window": 21,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K02_k3_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed10.keras",
        "x_scaler_file": "K02_k3_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed10_x_scaler.pkl",
        "y_scaler_file": "K02_k3_w32_target-difference_win21_h30_lr0.01_dr0.4_d0_fharga_seed10_y_scaler.pkl",
    },
    {
        "id_wilayah": 32,
        "id_komoditas": 3,
        "id_model": 3,  # GRU
        "id_evaluasi": 45,
        "window": 14,
        "features": ["harga"],
        "target_mode": "difference",
        "horizon": 30,
        "model_file": "K03_k3_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed6.keras",
        "x_scaler_file": "K03_k3_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed6_x_scaler.pkl",
        "y_scaler_file": "K03_k3_w32_target-difference_win14_h30_lr0.001_dr0.1_d0_fharga_seed6_y_scaler.pkl",
    },
]

sys.path.insert(0, str(ROOT / "training"))
from calendar_features import calendar_features


def get_db():
    return mysql.connector.connect(**DB)


def run_daily_prediction():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    results = []

    for c in ALL_MODELS:
        kid = c["id_komoditas"]
        wilayah = c["id_wilayah"]

        # 1. Ambil data harga historis terbaru
        query_harga = (
            "SELECT tanggal, harga FROM data_harga "
            "WHERE id_komoditas = %s AND id_wilayah = %s "
            "ORDER BY tanggal ASC"
        )
        cur.execute(query_harga, (kid, wilayah))
        rows = cur.fetchall()

        if not rows:
            print(f"[SKIP] Data harga kosong untuk komoditas {kid} wilayah {wilayah}")
            continue

        df_harga = pd.DataFrame(rows)
        df_harga["tanggal"] = pd.to_datetime(df_harga["tanggal"])
        df_harga.set_index("tanggal", inplace=True)
        df_harga["harga"] = df_harga["harga"].astype(float)

        df_full = df_harga.copy()

        # 2a. Tambah cuaca jika dibutuhkan
        if any(f in c["features"] for f in ["suhu", "kelembapan", "curah_hujan"]):
            cur.execute(
                "SELECT tanggal, suhu, kelembapan, curah_hujan FROM data_cuacaharian "
                "WHERE id_komoditas = %s ORDER BY tanggal ASC",
                (kid,)
            )
            c_rows = cur.fetchall()
            if c_rows:
                df_cuaca = pd.DataFrame(c_rows)
                df_cuaca["tanggal"] = pd.to_datetime(df_cuaca["tanggal"])
                df_cuaca.set_index("tanggal", inplace=True)
                for col in ["suhu", "kelembapan", "curah_hujan"]:
                    df_cuaca[col] = df_cuaca[col].astype(float)
                df_full = df_full.join(df_cuaca, how="left").ffill().bfill()

        # 2b. Tambah kalender jika dibutuhkan
        if "is_ramadan" in c["features"]:
            cal = calendar_features(df_harga.index)
            df_full = df_full.join(cal, how="left").fillna(0)

        # 3. Load model & scaler
        m_path = SAVED_MODELS_DIR / c["model_file"]
        xs_path = SAVED_MODELS_DIR / c["x_scaler_file"]
        ys_path = SAVED_MODELS_DIR / c["y_scaler_file"]

        if not (m_path.exists() and xs_path.exists() and ys_path.exists()):
            print(f"[SKIP] Model/scaler tidak lengkap untuk k{kid} w{wilayah}: {m_path}")
            continue

        model = tf.keras.models.load_model(m_path)
        x_scaler = joblib.load(xs_path)
        y_scaler = joblib.load(ys_path)

        # 4. Ambil input window terakhir
        window = c["window"]
        horizon = c["horizon"]
        feat_data = df_full[c["features"]].to_numpy(dtype=np.float64)

        if len(feat_data) < window:
            print(f"[SKIP] Data kurang dari window ({len(feat_data)} < {window})")
            continue

        last_window = feat_data[-window:]
        last_window_scaled = x_scaler.transform(last_window)[None, :, :]
        last_price = float(df_full["harga"].iloc[-1])
        last_date = df_full.index[-1].date()

        # 5. Inferensi Forecast 30 hari ke depan
        pred_scaled = model.predict(last_window_scaled, verbose=0)
        pred_diff = y_scaler.inverse_transform(pred_scaled)[0]
        pred_price = last_price + pred_diff
        sekarang = datetime.now()

        # 6. Simpan forecast ke hasil_prediksi
        cur.execute(
            "DELETE FROM hasil_prediksi WHERE id_evaluasi = %s AND jenis = 'forecast'",
            (c["id_evaluasi"],),
        )

        insert_sql = (
            "INSERT INTO hasil_prediksi "
            "(id_model, id_komoditas, id_wilayah, id_evaluasi, jenis, tanggal_awal, tanggal_prediksi, harga_prediksi, tanggal_proses) "
            "VALUES (%s, %s, %s, %s, 'forecast', %s, %s, %s, %s)"
        )

        forecast_rows = []
        for h in range(horizon):
            tgl_pred = last_date + timedelta(days=h + 1)
            val = float(np.round(pred_price[h] / 100) * 100)
            forecast_rows.append((
                c["id_model"],
                kid,
                wilayah,
                c["id_evaluasi"],
                last_date,
                tgl_pred,
                val,
                sekarang,
            ))

        cur.executemany(insert_sql, forecast_rows)

        # Update tanggal_berakhir di evaluasi_model agar matching dengan last_date
        cur.execute(
            "UPDATE evaluasi_model SET tanggal_berakhir = %s WHERE id_evaluasi = %s",
            (last_date, c["id_evaluasi"]),
        )

        conn.commit()

        results.append({
            "wilayah": wilayah,
            "id_komoditas": kid,
            "id_model": c["id_model"],
            "id_evaluasi": c["id_evaluasi"],
            "last_date": str(last_date),
            "forecast_start": str(forecast_rows[0][5]),
            "forecast_end": str(forecast_rows[-1][5]),
            "count": len(forecast_rows),
        })

    cur.close()
    conn.close()
    return results


if __name__ == "__main__":
    print("Menjalankan prediksi harian untuk 18 model (9 Surabaya + 9 Malang)...")
    res = run_daily_prediction()
    print("Selesai! Hasil:")
    for r in res:
        print(f"  Wilayah {r['wilayah']} K{r['id_komoditas']} Eval {r['id_evaluasi']}: {r['forecast_start']} s.d. {r['forecast_end']} ({r['count']} hari)")
