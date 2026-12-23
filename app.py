from datetime import datetime, timedelta, timezone
from typing import Literal
from functools import lru_cache
from pathlib import Path
from time import perf_counter
import hashlib
import json
import logging
import hmac
import os
import sqlite3
import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
import storage

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Currentcast", docs_url="/api/docs")
logger = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def request_log(request, call_next):
    start = perf_counter()
    origin = request.headers.get("origin")
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin and origin != expected_origin:
        return JSONResponse(status_code=403, content={"detail": "Cross-origin writes are disabled."})
    configured_token = os.environ.get("CURRENTCAST_ACCESS_TOKEN", "")
    if configured_token and request.url.path.startswith(("/api/experiments", "/api/reviews")):
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied.encode("utf-8"), ("Bearer " + configured_token).encode("utf-8")):
            return JSONResponse(status_code=401, content={"detail": "Workspace access token required."})
    response = await call_next(request)
    logger.info("method=%s path=%s status=%s duration_ms=%.1f", request.method,
                request.url.path, response.status_code, (perf_counter() - start) * 1000)
    return response


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_time: datetime
    lag24: float = Field(ge=0, le=200000, allow_inf_nan=False)
    lag48: float = Field(ge=0, le=200000, allow_inf_nan=False)
    lag168: float = Field(ge=0, le=200000, allow_inf_nan=False)

    @field_validator("target_time")
    @classmethod
    def valid_time(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Include a timezone offset.")
        value = value.astimezone(timezone.utc)
        if value.minute or value.second or value.microsecond:
            raise ValueError("Target time must be on an exact UTC hour.")
        return value


class ScenarioRequest(ForecastRequest):
    change_percent: float = Field(ge=-25, le=25, allow_inf_nan=False)


class ExperimentRequest(ScenarioRequest):
    name: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be blank.")
        return value


class BatchForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requests: list[ForecastRequest] = Field(min_length=1, max_length=24)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_time: datetime
    status: Literal["investigating", "reviewed"]
    note: str = Field(default="", max_length=500)

    @field_validator("target_time")
    @classmethod
    def valid_time(cls, value):
        return ForecastRequest.valid_time(value)


@lru_cache(maxsize=1)
def load_artifact(version):
    path = ROOT / "artifacts" / "model.joblib"
    if not path.exists():
        raise HTTPException(503, "Model artifact missing. Run train.py.")
    # Only load the locally generated, trusted artifact; joblib is not safe for untrusted files.
    try:
        artifact = joblib.load(path)
        artifact["model_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        return artifact
    except Exception as error:
        logger.exception("Model artifact could not be loaded")
        raise HTTPException(503, "Model artifact could not be loaded.") from error


@lru_cache(maxsize=2)
def read_backtest(version):
    try:
        result = json.loads((ROOT / "static" / "data.json").read_text(encoding="utf-8"))
        if not isinstance(result.get("rows"), list) or not result["rows"]:
            raise ValueError("Backtest has no observations")
        return result
    except (OSError, ValueError, TypeError) as error:
        logger.exception("Backtest data unavailable")
        raise HTTPException(503, "Backtest data is unavailable or invalid.") from error


@app.get("/api/backtest")
def backtest():
    try:
        path = ROOT / "static" / "data.json"
        return read_backtest(path.stat().st_mtime_ns)
    except OSError as error:
        raise HTTPException(503, "Backtest data is unavailable.") from error


@app.get("/api/model-info")
def model_info():
    """Identify the currently loaded trusted artifact without making a forecast."""
    path = ROOT / "artifacts" / "model.joblib"
    try:
        artifact = load_artifact(path.stat().st_mtime_ns)
    except OSError as error:
        raise HTTPException(503, "Model artifact missing. Run train.py.") from error
    manifest = artifact["manifest"]
    return {"model_sha256": artifact["model_sha256"], "model": manifest["model"],
            "source_sha256": manifest["source_sha256"], "training_cutoff": manifest["training_cutoff"],
            "features": manifest["features"]}


@app.get("/api/observations")
def observations(start: datetime | None = None, end: datetime | None = None,
                 limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    for value in (start, end):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(422, "Include a timezone offset in start and end.")
    if start is not None and end is not None and start > end:
        raise HTTPException(422, "Start must not be after end.")
    rows = backtest()["rows"]
    chosen = [row for row in rows if (start is None or datetime.fromisoformat(row["time"]) >= start)
              and (end is None or datetime.fromisoformat(row["time"]) <= end)]
    return {"total": len(chosen), "limit": limit, "offset": offset, "rows": chosen[offset:offset + limit]}


@app.get("/api/health")
def health():
    checks = {"data": "ok", "model": "ok", "database": "ok"}
    try:
        backtest()
    except HTTPException:
        checks["data"] = "unavailable"
    try:
        path = ROOT / "artifacts" / "model.joblib"
        load_artifact(path.stat().st_mtime_ns)
    except (OSError, HTTPException):
        checks["model"] = "unavailable"
    try:
        with storage.connect() as db:
            db.execute("SELECT 1").fetchone()
    except (OSError, sqlite3.Error):
        checks["database"] = "unavailable"
    status = "ok" if all(value == "ok" for value in checks.values()) else "degraded"
    return JSONResponse(status_code=200 if status == "ok" else 503, content={"status": status, "checks": checks})


@app.post("/api/forecast")
def forecast(request: ForecastRequest):
    path = ROOT / "artifacts" / "model.joblib"
    if not path.exists():
        raise HTTPException(503, "Model artifact missing. Run train.py.")
    artifact = load_artifact(path.stat().st_mtime_ns)
    cutoff = datetime.fromisoformat(artifact["manifest"]["training_cutoff"])
    if request.target_time < cutoff + timedelta(hours=24):
        raise HTTPException(422, "Target must be at least 24 hours after the training cutoff.")
    row = {"lag24": request.lag24, "lag48": request.lag48, "lag168": request.lag168,
           "hour": request.target_time.hour, "weekday": request.target_time.weekday(),
           "month": request.target_time.month}
    features = pd.DataFrame([row], columns=artifact["manifest"]["features"])
    value = float(artifact["model"].predict(features)[0])
    calibration = artifact["manifest"].get("calibration")
    quantile_interval = None
    if artifact.get("quantile_models") and calibration and calibration.get("quantile"):
        q_low = float(artifact["quantile_models"]["low"].predict(features)[0])
        q_high = float(artifact["quantile_models"]["high"].predict(features)[0])
        expansion = calibration["quantile"]["validation_expansion_mw"]
        quantile_interval = {"lower_mw": round(min(q_low, q_high) - expansion, 1),
                             "upper_mw": round(max(q_low, q_high) + expansion, 1)}
    return {"target_time": request.target_time.isoformat(), "forecast_mw": round(value, 1),
            "forecast_horizon_hours": 24, "training_cutoff": cutoff.isoformat(),
            "model": artifact["manifest"]["model"], "source_sha256": artifact["manifest"]["source_sha256"],
            "model_sha256": artifact["model_sha256"],
            "empirical_interval_90": (
                {"lower_mw": round(value - calibration["global"]["radius_mw"], 1),
                 "upper_mw": round(value + calibration["global"]["radius_mw"], 1)}
                if calibration else None),
            "quantile_interval_90": quantile_interval,
            "note": "Historical research model. User-supplied lagged values are assumed available at issue time."}


@app.post("/api/scenario")
def scenario(request: ScenarioRequest):
    """Compare a base forecast with a proportional shift to all three lag inputs."""
    base = ForecastRequest(**request.model_dump(exclude={"change_percent"}))
    original = forecast(base)
    factor = 1 + request.change_percent / 100
    if any(value * factor > 200000 for value in (base.lag24, base.lag48, base.lag168)):
        raise HTTPException(422, "Adjusted lag values must not exceed 200000 MW.")
    modified = ForecastRequest(target_time=base.target_time, lag24=base.lag24 * factor,
                               lag48=base.lag48 * factor, lag168=base.lag168 * factor)
    changed = forecast(modified)
    return {"baseline": original, "scenario": changed, "change_percent": request.change_percent,
            "difference_mw": round(changed["forecast_mw"] - original["forecast_mw"], 1),
            "assumption": "The same percentage is applied to all three historical lag values; this is not a causal estimate."}


@app.post("/api/forecast/batch")
def forecast_batch(request: BatchForecastRequest):
    """Run up to 24 separate rolling 24-hour-ahead forecasts."""
    return {"forecasts": [forecast(row) for row in request.requests],
            "note": "Each target has its own issue time 24 hours earlier. This is not a fixed-time day-ahead block."}


@app.get("/api/experiments")
def list_saved_experiments():
    return {"experiments": storage.list_experiments()}


@app.post("/api/experiments", status_code=201)
def create_experiment(request: ExperimentRequest):
    result = scenario(ScenarioRequest(**request.model_dump(exclude={"name"})))
    inputs = request.model_dump(mode="json", exclude={"name"})
    return storage.save(request.name, inputs, result)


@app.delete("/api/experiments/{experiment_id}", status_code=204)
def delete_experiment(experiment_id: int):
    if not storage.delete(experiment_id):
        raise HTTPException(404, "Experiment not found.")


@app.get("/api/reviews")
def reviews():
    return {"reviews": storage.list_reviews()}


@app.put("/api/reviews")
def review(request: ReviewRequest):
    target = request.target_time.isoformat()
    if not any(row["time"] == target for row in backtest()["rows"]):
        raise HTTPException(404, "The target hour is not in the historical test set.")
    return storage.save_review(target, request.status, request.note.strip())


@app.delete("/api/reviews", status_code=204)
def remove_review(target_time: datetime):
    if target_time.tzinfo is None or target_time.utcoffset() is None:
        raise HTTPException(422, "Include a timezone offset.")
    target = target_time.astimezone(timezone.utc).isoformat()
    if not storage.delete_review(target):
        raise HTTPException(404, "Review not found.")


@app.get("/", include_in_schema=False)
def landing():
    return FileResponse(ROOT / "static" / "landing.html")


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="dashboard")
