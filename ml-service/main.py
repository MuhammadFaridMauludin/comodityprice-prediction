import os
import subprocess
import sys
from typing import Optional
import json
from datetime import date
from pydantic import BaseModel
from typing import Literal
import threading

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Ambil key
API_KEY = os.getenv("ML_SERVICE_KEY")

PRICE_DIR = os.path.join(BASE_DIR, "scraping", "price")
WEATHER_DIR = os.path.join(BASE_DIR, "scraping", "weather")

TRAINING_DIR = os.path.join(BASE_DIR, "training")

STAGES = [
    "AGREGASI_CUACA",
    "DATASET",
    "SPLIT",
    "TRAINING",
    "EVALUASI",
]

state_training = {
    "berjalan": False,
    "status": "idle",
    "request": None,
    "result": None,
    "error": None,
    "stage_index": -1,
}
# nama komoditas -> file script
SCRIPTS = {
    "bawang-merah": "bawangmerah.py",
    "cabai-merah-keriting": "cabemerahkeriting.py",
    "cabai-rawit-merah": "caberawitmerah.py",
}

# Cuaca hanya satu script
WEATHER_SCRIPT = "cuacajawatimur.py"

WILAYAH_VALID = (37, 32)

app = FastAPI()

# State terpisah, jadi scraping harga dan cuaca bisa jalan bersamaan
state_harga = {"berjalan": False}
state_cuaca = {"berjalan": False}


def cek_key(x_api_key):
    if not API_KEY or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="API key salah")

class TrainRequest(BaseModel):
    komoditas: int
    wilayah: int
    dari: date
    sampai: date
    model: Literal["LSTM", "BiLSTM", "GRU"]
    strategi: Literal["ST-1", "ST-2", "ST-3"]
    target_mode: Literal["price", "difference"] = "price"
    horizon: int = 30


def ambil_json_hasil(output: str):
    """
    Mencari objek JSON hasil eksperimen pada stdout train.py.
    Output training dapat berisi log TensorFlow sebelum JSON.
    """
    decoder = json.JSONDecoder()

    for posisi, karakter in enumerate(output):
        if karakter != "{":
            continue

        try:
            obj, _ = decoder.raw_decode(output[posisi:])
        except json.JSONDecodeError:
            continue

        if (
            isinstance(obj, dict)
            and "kode_skenario" in obj
            and "metrik" in obj
        ):
            return obj

    return None

def jalankan_script(state, folder, daftar_script):
    """Jalankan script satu per satu. Tiap script mencatat log-nya sendiri."""
    try:
        for nama_file in daftar_script:
            hasil = subprocess.run(
                [sys.executable, nama_file],
                cwd=folder,
            )
            if hasil.returncode != 0:
                print(f"[PERINGATAN] {nama_file} selesai dengan kode {hasil.returncode}")
    finally:
        state["berjalan"] = False

def jalankan_training(params: dict):
    try:
        command = [
            sys.executable,
            "train.py",
            "--komoditas", str(params["komoditas"]),
            "--wilayah", str(params["wilayah"]),
            "--dari", params["dari"],
            "--sampai", params["sampai"],
            "--model", params["model"],
            "--strategi", params["strategi"],
            "--target-mode", params["target_mode"],
            "--horizon", str(params["horizon"]),
            "--no-save",
        ]

        proses = subprocess.Popen(
            command,
            cwd=TRAINING_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        # Pengganti timeout subprocess.run: matikan proses setelah 3600 detik.
        timer = threading.Timer(3600, proses.kill)
        timer.start()

        baris = []
        try:
            for line in proses.stdout:
                baris.append(line)
                teks = line.strip()
                if teks.startswith("PROGRESS:"):
                    nama = teks.split(":", 1)[1]
                    if nama in STAGES:
                        state_training["stage_index"] = STAGES.index(nama)
            proses.wait()
        finally:
            timer.cancel()

        output = "".join(baris)

        if proses.returncode != 0:
            state_training.update({
                "status": "failed",
                "berjalan": False,
                "error": output[-3000:],
                "result": None,
            })
            return

        hasil = ambil_json_hasil(output)

        if hasil is None:
            state_training.update({
                "status": "failed",
                "berjalan": False,
                "error": (
                    "Training selesai, tetapi JSON hasil eksperimen "
                    "tidak ditemukan pada output train.py."
                ),
                "result": None,
            })
            return

        state_training.update({
            "status": "completed",
            "berjalan": False,
            "error": None,
            "result": hasil,
        })

    except Exception as exc:
        state_training.update({
            "status": "failed",
            "berjalan": False,
            "error": str(exc),
            "result": None,
            "stage_index": -1,
        })

# HARGA
@app.post("/scrape/harga", status_code=202)
def scrape_harga(
    background: BackgroundTasks,
    komoditas: Optional[str] = None,
    x_api_key: str = Header(None),
):
    cek_key(x_api_key)

    if state_harga["berjalan"]:
        raise HTTPException(status_code=409, detail="Scraping harga masih berjalan")

    if komoditas is None:
        daftar = list(SCRIPTS.keys())
    elif komoditas in SCRIPTS:
        daftar = [komoditas]
    else:
        raise HTTPException(status_code=400, detail="Komoditas tidak dikenal")

    state_harga["berjalan"] = True
    background.add_task(
        jalankan_script, state_harga, PRICE_DIR, [SCRIPTS[n] for n in daftar]
    )
    return {"message": "Scraping harga dimulai", "komoditas": daftar}


@app.get("/scrape/harga/status")
def status_scrape_harga(x_api_key: str = Header(None)):
    cek_key(x_api_key)
    return state_harga


# CUACA
@app.post("/scrape/cuaca", status_code=202)
def scrape_cuaca(
    background: BackgroundTasks,
    x_api_key: str = Header(None),
):
    cek_key(x_api_key)

    if state_cuaca["berjalan"]:
        raise HTTPException(status_code=409, detail="Scraping cuaca masih berjalan")

    state_cuaca["berjalan"] = True
    background.add_task(jalankan_script, state_cuaca, WEATHER_DIR, [WEATHER_SCRIPT])
    return {"message": "Scraping cuaca dimulai"}


@app.get("/scrape/cuaca/status")
def status_scrape_cuaca(x_api_key: str = Header(None)):
    cek_key(x_api_key)
    return state_cuaca

@app.get("/health")
def health():
    return {
        "status": "ok",
        "scraping_harga": state_harga["berjalan"],
        "scraping_cuaca": state_cuaca["berjalan"],
        "training": state_training["berjalan"],
    }

@app.post("/train", status_code=202)
def mulai_training(
    request: TrainRequest,
    background: BackgroundTasks,
    x_api_key: str = Header(None),
):
    cek_key(x_api_key)

    if state_training["berjalan"]:
        raise HTTPException(
            status_code=409,
            detail="Training masih berjalan.",
        )

    if request.sampai < request.dari:
        raise HTTPException(
            status_code=422,
            detail="Tanggal akhir harus sama atau setelah tanggal awal.",
        )
    if request.horizon not in (1, 7, 30):
        raise HTTPException(
            status_code=422,
            detail="Horizon harus 1, 7, atau 30.",
        )

    if request.wilayah not in WILAYAH_VALID:
        raise HTTPException(
            status_code=422,
            detail="Wilayah tidak dikenal.",
        )

    if not os.path.isfile(os.path.join(TRAINING_DIR, "train.py")):
        raise HTTPException(
            status_code=500,
            detail="File training/train.py tidak ditemukan.",
        )

    params = {
        "komoditas": request.komoditas,
        "wilayah": request.wilayah,
        "dari": request.dari.isoformat(),
        "sampai": request.sampai.isoformat(),
        "model": request.model,
        "strategi": request.strategi,
        "target_mode": request.target_mode,
        "horizon": request.horizon,
    }

    state_training.update({
        "berjalan": True,
        "status": "running",
        "request": params,
        "result": None,
        "error": None,
        "stage_index": -1,
    })

    background.add_task(jalankan_training, params)

    return {
        "message": "Training dimulai.",
        "status": "running",
        "request": params,
    }


from predict_daily import run_daily_prediction

@app.post("/predict/daily")
def predict_daily(
    x_api_key: str = Header(None),
):
    cek_key(x_api_key)
    try:
        res = run_daily_prediction()
        return {
            "status": "success",
            "message": "Prediksi harian model terbaik berhasil dijalankan.",
            "data": res,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Gagal menjalankan prediksi harian: {exc}",
        )


@app.get("/train/status")
def status_training(x_api_key: str = Header(None)):
    cek_key(x_api_key)

    return state_training