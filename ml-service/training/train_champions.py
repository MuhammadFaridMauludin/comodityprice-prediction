import subprocess
import sys
from pathlib import Path

TRAIN_PY = Path(__file__).resolve().parent / "train.py"

CHAMPIONS = [
    {
        "komoditas": 1,
        "model": "GRU",
        "strategi": "ST-1",
        "window": 14,
        "dropout": 0.1,
        "lr": 0.001,
        "fitur": "harga+kalender",
        "seed": 38,
    },
    {
        "komoditas": 2,
        "model": "LSTM",
        "strategi": "ST-1",
        "window": 35,
        "dropout": 0.3,
        "lr": 0.01,
        "fitur": "harga",
        "seed": 38,
    },
    {
        "komoditas": 3,
        "model": "BiLSTM",
        "strategi": "ST-1",
        "window": 21,
        "dropout": 0.4,
        "lr": 0.01,
        "fitur": "harga",
        "seed": 38,
    },
]

for cfg in CHAMPIONS:
    print(f"\n==========================================")
    print(f"TRAINING CHAMPION K{cfg['komoditas']} - {cfg['model']} (Seed {cfg['seed']})")
    print(f"==========================================")
    cmd = [
        sys.executable,
        str(TRAIN_PY),
        "--komoditas", str(cfg["komoditas"]),
        "--wilayah", "37",
        "--dari", "2022-01-01",
        "--sampai", "2026-11-01",
        "--model", cfg["model"],
        "--strategi", cfg["strategi"],
        "--target-mode", "difference",
        "--horizon", "30",
        "--window", str(cfg["window"]),
        "--dropout", str(cfg["dropout"]),
        "--lr", str(cfg["lr"]),
        "--fitur", cfg["fitur"],
        "--seed", str(cfg["seed"]),
        "--skip-agregasi",
        "--log",
    ]
    res = subprocess.run(cmd, cwd=TRAIN_PY.parent)
    if res.returncode != 0:
        print(f"[ERROR] Failed training K{cfg['komoditas']}")
        sys.exit(res.returncode)

print("\n[SUCCESS] Semua 3 model champion berhasil dilatih, disimpan, dan dicatat ke database!")
