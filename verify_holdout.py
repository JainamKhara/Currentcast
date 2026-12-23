"""Re-score the versioned SMARD snapshot with the frozen model, offline."""
import json
from pathlib import Path
import joblib
import pandas as pd
from train import ROOT, FEATURES, metrics, sha256


def verify():
    report = json.loads((ROOT / "static" / "holdout.json").read_text(encoding="utf-8"))
    snapshot = (ROOT / report.get("snapshot_file", "data/smard-2021-holdout.csv")).resolve()
    if not snapshot.is_relative_to((ROOT / "data").resolve()):
        raise ValueError("Snapshot must be inside the data directory.")
    artifact = ROOT / "artifacts" / "model.joblib"
    if sha256(snapshot) != report["snapshot_sha256"]:
        raise ValueError("Snapshot SHA-256 mismatch.")
    if sha256(artifact) != report["model_sha256"]:
        raise ValueError("Model SHA-256 mismatch. Use the frozen model from this evaluation.")
    frame = pd.read_csv(snapshot, parse_dates=["utc_timestamp"]).set_index("utc_timestamp").asfreq("h")
    for lag in (24, 48, 168):
        frame[f"lag{lag}"] = frame["load"].shift(lag)
    frame["hour"] = frame.index.hour
    frame["weekday"] = frame.index.day_of_week
    frame["month"] = frame.index.month
    test = frame[(frame.index >= report["target_start"]) & (frame.index < report["target_end_exclusive"])].dropna()
    model = joblib.load(artifact)["model"]
    result = metrics(test["load"], model.predict(test[FEATURES]))
    if len(test) != report["hours"] or result != report["model"]:
        raise ValueError("The saved snapshot did not reproduce the recorded model metrics.")
    print("Verified", len(test), "hours; model metrics", result)


if __name__ == "__main__":
    verify()
