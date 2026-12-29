"""Train and evaluate an hourly 24-hour-ahead electricity forecast."""
from pathlib import Path
import hashlib
import argparse
import json
import platform
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.inspection import permutation_importance
from scipy.stats import ks_2samp

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "smard-load.csv"
OUT = ROOT / "static" / "data.json"
FEATURES = ["lag24", "lag48", "lag168", "hour", "weekday", "month"]
SOURCE = "https://www.smard.de/en/datennutzung"
EXPECTED_SOURCE_SHA256 = "92c04c861fe5b0b4d2ff48c10acba699e09228137b1c40bd4dd20f82d3a1ae6a"
WINDOWS = ["2019-01-01", "2019-07-01", "2020-01-01", "2020-08-02"]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(path=DATA, with_report=False):
    columns = ["utc_timestamp", "DE_load_actual_entsoe_transparency"]
    raw = pd.read_csv(path, usecols=columns)[columns]
    raw.columns = ["time", "load"]
    raw["time"] = pd.to_datetime(raw["time"], utc=True, errors="coerce")
    raw["load"] = pd.to_numeric(raw["load"], errors="coerce")
    report = {"raw_rows": len(raw), "invalid_timestamps": int(raw.time.isna().sum()),
              "missing_load": int(raw.load.isna().sum()), "negative_load": int((raw.load < 0).sum()),
              "duplicate_timestamps": int(raw.time.dropna().duplicated().sum())}
    raw = raw.dropna(subset=["time"]).sort_values("time").drop_duplicates("time", keep="first").set_index("time")
    raw.loc[raw.load < 0, "load"] = np.nan
    df = raw.asfreq("h")
    report["missing_timestamp_hours"] = len(df) - len(raw)
    report["missing_load_after_alignment"] = int(df.load.isna().sum())
    missing = df.index[df.load.isna()]
    report["missing_hours_sample_utc"] = [t.isoformat() for t in missing[:20]]
    for lag in (24, 48, 168):
        df[f"lag{lag}"] = df["load"].shift(lag)
    df["hour"] = df.index.hour
    df["weekday"] = df.index.day_of_week
    df["month"] = df.index.month
    result = df.dropna()
    report["usable_rows"] = len(result)
    report["excluded_rows_after_alignment"] = len(df) - len(result)
    report["source_start"] = df.index.min().isoformat()
    report["source_end"] = df.index.max().isoformat()
    return (result, report) if with_report else result


def metrics(y, prediction):
    return {"mae": round(float(mean_absolute_error(y, prediction)), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(y, prediction))), 2)}


def make_model():
    return HistGradientBoostingRegressor(max_iter=220, max_leaf_nodes=25,
                                        learning_rate=.07, l2_regularization=2, random_state=42)


def evaluate_window(df, start):
    start = pd.Timestamp(start, tz="UTC")
    end = start + pd.Timedelta(days=60)
    val_start = start - pd.Timedelta(days=60)
    train = df[df.index < val_start]
    val = df[(df.index >= val_start) & (df.index < start)]
    test = df[(df.index >= start) & (df.index < end)]
    if min(len(train), len(val), len(test)) < 500:
        raise ValueError("Insufficient data for window " + start.isoformat())
    model = make_model()
    model.fit(train[FEATURES], train["load"])
    importance = permutation_importance(model, val[FEATURES], val["load"],
                                        scoring="neg_mean_absolute_error", n_repeats=3,
                                        random_state=42, n_jobs=1)
    feature_importance = [{"feature": name, "mae_increase_mw": round(float(score), 2),
                           "repeat_std_mw": round(float(std), 2)}
                          for name, score, std in zip(FEATURES, importance.importances_mean,
                                                      importance.importances_std)]
    residuals = np.abs(val["load"] - model.predict(val[FEATURES]))
    threshold = float(residuals.quantile(.95))
    # Empirical symmetric residual intervals, calibrated on validation only.
    global_radius = float(residuals.quantile(.90))
    hourly_radius = residuals.groupby(val.index.hour).quantile(.90).to_dict()
    # Quantile models fit on training only. Validation calibrates a symmetric
    # expansion of the predicted 5th/95th percentile interval.
    quantile_models = {}
    for label, q in (("low", .05), ("high", .95)):
        estimator = HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=220,
                                                  max_leaf_nodes=25, learning_rate=.07,
                                                  l2_regularization=2, random_state=42)
        estimator.fit(train[FEATURES], train["load"])
        quantile_models[label] = estimator
    val_a = quantile_models["low"].predict(val[FEATURES])
    val_b = quantile_models["high"].predict(val[FEATURES])
    val_low, val_high = np.minimum(val_a, val_b), np.maximum(val_a, val_b)
    scores = np.maximum.reduce([val_low - val["load"].to_numpy(),
                                val["load"].to_numpy() - val_high, np.zeros(len(val))])
    expansion = float(np.quantile(scores, .90))
    prediction = model.predict(test[FEATURES])
    result = test.copy()
    result["prediction"] = prediction
    result["error"] = result["load"] - result["prediction"]
    result["flag"] = result["error"].abs() > threshold
    result["global_radius"] = global_radius
    result["hourly_radius"] = [float(hourly_radius[h]) for h in test.index.hour]
    test_a = quantile_models["low"].predict(test[FEATURES])
    test_b = quantile_models["high"].predict(test[FEATURES])
    result["quantile_lower"] = np.minimum(test_a, test_b) - expansion
    result["quantile_upper"] = np.maximum(test_a, test_b) + expansion
    summary = {"train_start": train.index.min().isoformat(), "train_end": train.index.max().isoformat(),
               "validation_start": val.index.min().isoformat(), "validation_end": val.index.max().isoformat(),
               "test_start": test.index.min().isoformat(), "test_end": test.index.max().isoformat(),
               "hours": len(test), "threshold": round(threshold, 1),
               "feature_importance": feature_importance,
               "drift": {"ks_statistic": round(float(ks_2samp(val["load"], test["load"]).statistic), 4),
                         "mean_shift_mw": round(float(test["load"].mean() - val["load"].mean()), 2)},
               "model_metrics": metrics(test["load"], prediction),
               "baseline_metrics": metrics(test["load"], test["lag24"]),
               "weekly_metrics": metrics(test["load"], test["lag168"]),
               "intervals": {
                   "global": {"radius_mw": round(global_radius, 2),
                              "coverage": round(float((result["error"].abs() <= global_radius).mean()), 4),
                              "mean_width_mw": round(2 * global_radius, 2)},
                   "hourly": {"coverage": round(float((result["error"].abs() <= result["hourly_radius"]).mean()), 4),
                              "mean_width_mw": round(float(2 * result["hourly_radius"].mean()), 2),
                              "radius_by_hour": {str(k): round(float(v), 2) for k, v in hourly_radius.items()}},
                   "quantile": {"coverage": round(float(((test["load"] >= result["quantile_lower"]) & (test["load"] <= result["quantile_upper"])).mean()), 4),
                                "mean_width_mw": round(float((result["quantile_upper"] - result["quantile_lower"]).mean()), 2),
                                "validation_expansion_mw": round(expansion, 2)}}}
    return model, quantile_models, result, summary


def run(allow_other_source=False):
    source_hash = sha256(DATA)
    if source_hash != EXPECTED_SOURCE_SHA256 and not allow_other_source:
        raise ValueError("Input differs from the documented SMARD snapshot. Verify the file or explicitly use --allow-other-source.")
    df, report = prepare(with_report=True)
    summaries = []
    for start in WINDOWS:
        model, quantile_models, result, summary = evaluate_window(df, start)
        summaries.append(summary)
        print(start, summary["model_metrics"], summary["weekly_metrics"], flush=True)
    rows = [{"time": t.isoformat(), "actual": round(float(r.load), 1),
             "forecast": round(float(r.prediction), 1), "baseline": round(float(r.lag24), 1),
             "weekly": round(float(r.lag168), 1), "error": round(float(r.error), 1), "flag": bool(r.flag),
             "global_radius": round(float(r.global_radius), 1), "hourly_radius": round(float(r.hourly_radius), 1),
             "quantile_lower": round(float(r.quantile_lower), 1), "quantile_upper": round(float(r.quantile_upper), 1)}
            for t, r in result.iterrows()]
    manifest = {"schema": 1, "model": "Histogram gradient boosting", "features": FEATURES,
                "horizon_hours": 24, "seed": 42, "source_sha256": source_hash,
                "python": platform.python_version(), "pandas": pd.__version__, "scikit_learn": sklearn.__version__,
                "source_url": SOURCE, "training_cutoff": summary["train_end"], "calibration": summary["intervals"]}
    data = {"source": "Bundesnetzagentur | SMARD.de, German total grid load, series 410, CC BY 4.0", "source_url": SOURCE,
            "region": "Germany", "unit": "MW", "timezone": "UTC", **summary,
            "rolling_windows": summaries, "quality": report, "manifest": manifest, "rows": rows}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    joblib.dump({"model": model, "quantile_models": quantile_models, "manifest": manifest}, artifacts / "model.joblib", compress=3)
    (artifacts / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Finished. Source SHA-256:", manifest["source_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-other-source", action="store_true", help="Explicitly accept a different source snapshot")
    run(allow_other_source=parser.parse_args().allow_other_source)
