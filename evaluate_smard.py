"""Reproduce exploratory 2021 checks for the model trained on SMARD."""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
from train import ROOT, FEATURES, metrics, sha256


def evaluate(snapshot, start, end):
    model_path = ROOT / "artifacts" / "model.joblib"
    bundle = joblib.load(model_path)  # Only trusted, locally generated model files.
    frame = pd.read_csv(snapshot, parse_dates=["utc_timestamp"]).set_index("utc_timestamp").asfreq("h")
    for lag in (24, 48, 168):
        frame[f"lag{lag}"] = frame["load"].shift(lag)
    frame["hour"], frame["weekday"], frame["month"] = frame.index.hour, frame.index.day_of_week, frame.index.month
    start, end = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    rows = frame[(frame.index >= start) & (frame.index < end)].dropna()
    if len(rows) != int((end-start).total_seconds()/3600):
        raise ValueError("Incomplete evaluation snapshot")
    predictions = bundle["model"].predict(rows[FEATURES])
    low = bundle["quantile_models"]["low"].predict(rows[FEATURES])
    high = bundle["quantile_models"]["high"].predict(rows[FEATURES])
    expansion = bundle["manifest"]["calibration"]["quantile"]["validation_expansion_mw"]
    lower, upper = np.minimum(low, high)-expansion, np.maximum(low, high)+expansion
    return {"target_start":start.isoformat(), "target_end_exclusive":end.isoformat(),
            "expected_hours":len(rows), "evaluated_hours":len(rows), "hours":len(rows), "excluded_hours":0,
            "source":"Bundesnetzagentur | SMARD.de, series 410, CC BY 4.0", "model_sha256":sha256(model_path),
            "snapshot_sha256":sha256(snapshot), "evaluated_hours":len(rows),
            "model":metrics(rows["load"], predictions), "weekly_baseline":metrics(rows["load"], rows["lag168"]),
            "daily_baseline":metrics(rows["load"], rows["lag24"]),
            "quantile_coverage":round(float(((rows["load"] >= lower) & (rows["load"] <= upper)).mean()), 4),
            "mean_interval_width_mw":round(float((upper-lower).mean()),2),
            "limitations":"Exploratory same-source later-period check; publication times and revisions are unverified; no incident labels."}


if __name__ == "__main__":
    for snapshot, start, end, output in [
        ("smard-2021-holdout.csv", "2021-01-01", "2021-03-01", "holdout.json"),
        ("smard-2021-mar-apr.csv", "2021-03-01", "2021-05-01", "later-evaluation.json"),
    ]:
        report = evaluate(ROOT / "data" / snapshot, start, end)
        (ROOT / "static" / output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(output, report["model"], report["weekly_baseline"])
