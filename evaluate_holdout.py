"""Evaluate the frozen 2020 model on later hourly SMARD data, without fitting."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import tempfile
import joblib
import numpy as np
import pandas as pd
from train import ROOT, FEATURES, metrics, prepare, sha256

BASE = "https://www.smard.de/app/chart_data/410/DE/"
START = pd.Timestamp("2021-01-01T00:00:00Z")
END = pd.Timestamp("2021-03-01T00:00:00Z")


def get_json(url):
    request = Request(url, headers={"User-Agent": "Currentcast-research/1.0"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def main():
    index = get_json(BASE + "index_hour.json")["timestamps"]
    # Include overlap for a source consistency check and enough history for 168h lags.
    bounds = [(pd.Timestamp("2020-08-24", tz="UTC"), pd.Timestamp("2020-10-02", tz="UTC")),
              (pd.Timestamp("2020-12-20", tz="UTC"), END)]
    timestamps = [ms for ms in index if any(a <= pd.Timestamp(ms, unit="ms", tz="UTC") < b for a, b in bounds)]
    def chunk(ms):
        return get_json(BASE + "410_DE_hour_" + str(ms) + ".json")["series"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        series = [item for block in pool.map(chunk, timestamps) for item in block]
    frame = pd.DataFrame(series, columns=["time_ms", "load"])
    frame["time"] = pd.to_datetime(frame.pop("time_ms"), unit="ms", utc=True)
    frame["load"] = pd.to_numeric(frame["load"], errors="coerce")
    frame = frame.drop_duplicates("time").sort_values("time").set_index("time")
    # SMARD uses MWh for an hourly block. The numeric value equals mean MW for that hour.
    original = prepare()
    overlap = frame.rename(columns={"load": "load_smard"}).join(original[["load"]].rename(columns={"load": "load_opsd"}), how="inner")
    overlap = overlap.loc["2020-09-01":"2020-09-30"].dropna()
    lag_source = frame.loc["2020-12-24":"2021-02-28"].asfreq("h")
    for lag in (24, 48, 168):
        lag_source[f"lag{lag}"] = lag_source["load"].shift(lag)
    lag_source["hour"] = lag_source.index.hour
    lag_source["weekday"] = lag_source.index.day_of_week
    lag_source["month"] = lag_source.index.month
    holdout = lag_source[(lag_source.index >= START) & (lag_source.index < END)].dropna()
    if len(holdout) < 1300 or len(overlap) < 500:
        raise ValueError("Insufficient SMARD holdout or overlap observations")
    artifact_path = ROOT / "artifacts" / "model.joblib"
    bundle = joblib.load(artifact_path)
    predicted = bundle["model"].predict(holdout[FEATURES])
    qa = bundle["quantile_models"]["low"].predict(holdout[FEATURES])
    qb = bundle["quantile_models"]["high"].predict(holdout[FEATURES])
    expansion = bundle["manifest"]["calibration"]["quantile"]["validation_expansion_mw"]
    lo, hi = np.minimum(qa, qb) - expansion, np.maximum(qa, qb) + expansion
    out = {"title": "SMARD external evaluation", "source": "Bundesnetzagentur | SMARD",
           "source_url": "https://www.smard.de/en/datennutzung",
           "license": "CC BY 4.0", "series": "410, total grid load, DE, hourly",
           "units_note": "Hourly MWh numerically equals the average MW for that one-hour interval.",
           "retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "target_start": START.isoformat(),
           "target_end_exclusive": END.isoformat(), "hours": len(holdout),
           "expected_hours": int((END-START).total_seconds()/3600), "model_sha256": sha256(artifact_path),
           "original_training_source_sha256": bundle["manifest"]["source_sha256"],
           "model": metrics(holdout["load"], predicted),
           "weekly_baseline": metrics(holdout["load"], holdout["lag168"]),
           "daily_baseline": metrics(holdout["load"], holdout["lag24"]),
           "quantile_coverage": round(float(((holdout["load"] >= lo) & (holdout["load"] <= hi)).mean()), 4),
           "quantile_mean_width_mw": round(float(np.mean(hi-lo)), 2),
           "overlap": {"hours": len(overlap), "mae_between_sources_mw": round(float(np.abs(overlap.load_smard-overlap.load_opsd).mean()), 2),
                       "max_difference_mw": round(float(np.abs(overlap.load_smard-overlap.load_opsd).max()), 2)},
           "limitation": "Historical frozen model on a different source, not point-in-time data. No tuning was performed on these observations."}
    snapshot = ROOT / "data"
    snapshot.mkdir(exist_ok=True)
    # Stage the snapshot and keep earlier versions when the upstream series is revised.
    with tempfile.TemporaryDirectory(prefix="currentcast-holdout-", dir=snapshot) as work:
        candidate = Path(work) / "snapshot.csv"
        lag_source[["load"]].to_csv(candidate, index_label="utc_timestamp")
        digest = sha256(candidate)
        target = snapshot / f"smard-2021-holdout-{digest}.csv"
        if target.exists():
            if sha256(target) != digest:
                raise ValueError("Existing content-addressed snapshot has an unexpected hash")
        else:
            os.replace(candidate, target)
        out["snapshot_sha256"] = digest
        out["snapshot_file"] = target.relative_to(ROOT).as_posix()
        report_path = ROOT / "static" / "holdout.json"
        report_temp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=report_path.parent,
                                             prefix=".holdout-report-", delete=False) as stream:
                report_temp = Path(stream.name)
                json.dump(out, stream, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(report_temp, report_path)
        finally:
            if report_temp is not None:
                report_temp.unlink(missing_ok=True)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
