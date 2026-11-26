import subprocess
import sys
from pathlib import Path

TRAIN_PY = Path(__file__).resolve().parent / "train.py"

COMPARISONS = [
    # K1 pembanding
    {
        "komoditas": 1,
        "model": "BiLSTM",
        "strategi": "ST-1",
        "window": 21,
        "dropout": 0.4,
        "lr": 0.01,
        "fitur": "harga+kalender",
        "seed": 24,
    },
    {
        "komoditas": 1,
        "model": "LSTM",
        "strategi": "ST-1",
        "window": 35,
        "dropout": 0.3,
        "lr": 0.01,
        "fitur": "harga+kalender",
        "seed": 38,
    },
    # K2 pembanding
    {
        "komoditas": 2,
        "model": "BiLSTM",
        "strategi": "ST-1",
        "window": 21,
        "dropout": 0.4,
        "lr": 0.01,
        "fitur": "harga",
        "seed": 6,
    },
    {
        "komoditas": 2,
        "model": "GRU",
        "strategi": "ST-1",
        "window": 14,
        "dropout": 0.1,
        "lr": 0.001,
        "fitur": "harga",
        "seed": 42,
    },
    # K3 pembanding
    {
        "komoditas": 3,
        "model": "GRU",
        "strategi": "ST-1",
        "window": 14,
        "dropout": 0.1,
        "lr": 0.001,
        "fitur": "harga",
        "seed": 38,
    },
    {
        "komoditas": 3,
        "model": "LSTM",
        "strategi": "ST-1",
        "window": 35,
        "dropout": 0.3,
        "lr": 0.01,
        "fitur": "harga",
        "seed": 38,
    },
]

for cfg in COMPARISONS:
    print(f"\n==========================================")
    print(f"TRAINING PEMBANDING K{cfg['komoditas']} - {cfg['model']} (Seed {cfg['seed']})")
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
        print(f"[ERROR] Failed training K{cfg['komoditas']} {cfg['model']}")
        sys.exit(res.returncode)

print("\n[SUCCESS] Semua 6 model pembanding berhasil dilatih, disimpan, dan dicatat ke database!")
