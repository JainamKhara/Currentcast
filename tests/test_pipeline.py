import json
import sqlite3
from pathlib import Path
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from app import app
from train import prepare, metrics, FEATURES

ROOT = Path(__file__).resolve().parents[1]


def test_backtest_is_chronological_and_values_are_consistent():
    data = json.loads((ROOT / "static" / "data.json").read_text())
    assert data["train_end"] < data["validation_start"] < data["test_start"]
    assert data["threshold"] > 0
    assert len(data["rows"]) >= 1400
    for row in data["rows"]:
        assert row["flag"] == (abs(row["error"]) > data["threshold"] or abs(abs(row["error"]) - data["threshold"]) < .11)
        assert abs((row["actual"] - row["forecast"]) - row["error"]) < .16


def test_missing_hour_is_not_filled_or_used_as_lag(tmp_path):
    t = pd.date_range("2020-01-01", periods=200, freq="h", tz="UTC")
    frame = pd.DataFrame({"utc_timestamp":t.delete(20), "DE_load_actual_entsoe_transparency":range(199)})
    path = tmp_path / "input.csv"
    frame.to_csv(path, index=False)
    result = prepare(path)
    assert t[20] not in result.index
    assert t[20] + pd.Timedelta(hours=168) not in result.index


def test_prepare_accepts_reordered_source_columns(tmp_path):
    times = pd.date_range("2020-01-01", periods=220, freq="h", tz="UTC")
    frame = pd.DataFrame({"DE_load_actual_entsoe_transparency": range(220), "utc_timestamp": times})
    path = tmp_path / "reordered.csv"
    frame.to_csv(path, index=False)
    result = prepare(path)
    assert result.loc[times[200], "load"] == 200
    assert result.loc[times[200], "lag168"] == 32


def test_server_serves_app_and_data():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/data.json").json()["region"] == "Germany"
    assert client.get("/missing").status_code == 404


def test_baselines_and_window_metrics_are_reproducible_from_saved_rows():
    data = json.loads((ROOT / "static" / "data.json").read_text())
    rows = data["rows"]
    assert metrics([r["actual"] for r in rows], [r["weekly"] for r in rows]) == data["weekly_metrics"]
    assert len(data["rolling_windows"]) == 4
    for window in data["rolling_windows"]:
        assert window["train_end"] < window["validation_start"] < window["test_start"]
        assert len(window["feature_importance"]) == 6
        assert 0 <= window["drift"]["ks_statistic"] <= 1


def test_forecast_endpoint_matches_saved_model_and_validates_inputs():
    client = TestClient(app)
    data = client.get("/api/backtest").json()
    row = data["rows"][0]
    # Get the true inputs from source, if available; this also checks production model parity.
    if not (ROOT / "data" / "smard-load.csv").exists():
        pytest.skip("Source CSV not present")
    feature_row = prepare().loc[pd.Timestamp(row["time"])]
    payload = {"target_time": row["time"], **{key: float(feature_row[key]) for key in ("lag24", "lag48", "lag168")}}
    response = client.post("/api/forecast", json=payload)
    assert response.status_code == 200
    assert response.json()["forecast_mw"] == pytest.approx(row["forecast"], abs=0.1)
    assert response.json()["forecast_horizon_hours"] == 24
    assert response.json()["quantile_interval_90"]["lower_mw"] == pytest.approx(row["quantile_lower"], abs=.1)
    assert response.json()["quantile_interval_90"]["upper_mw"] == pytest.approx(row["quantile_upper"], abs=.1)
    assert client.post("/api/forecast", json={**payload, "lag24": -1}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "target_time": "2020-08-02T00:00:00"}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "target_time": "2020-08-02T00:15:00Z"}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "target_time": "2019-01-01T00:00:00Z"}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "target_time": "2020-06-03T00:00:00Z"}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "unexpected": 1}).status_code == 422


def test_forecast_synthetic_fixture_without_source_csv():
    """Synthetic inputs and frozen-artifact outputs are safe to exercise in clean CI."""
    client = TestClient(app)
    payload = {"target_time": "2020-09-30T23:00:00Z", "lag24": 45000,
               "lag48": 47000, "lag168": 46000}
    response = client.post("/api/forecast", json=payload)
    assert response.status_code == 200
    result = response.json()
    assert result["model_sha256"] == "af6eac1d382d3dc9c54d850a55f5c861676a2d03d7f1a3da55d7aafe99ba5445"
    assert result["forecast_mw"] == pytest.approx(44956.8, abs=.1)
    assert result["quantile_interval_90"]["lower_mw"] == pytest.approx(43308.5, abs=.1)
    assert result["quantile_interval_90"]["upper_mw"] == pytest.approx(47599.8, abs=.1)
    assert client.post("/api/forecast", json={**payload, "lag24": -1}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "target_time": "2020-09-30T23:30:00Z"}).status_code == 422
    assert client.post("/api/forecast", json={**payload, "unexpected": 1}).status_code == 422
    info = client.get("/api/model-info")
    assert info.status_code == 200
    assert info.json()["model_sha256"] == result["model_sha256"]
    assert info.json()["source_sha256"] == result["source_sha256"]


def test_data_quality_counts_and_negative_load(tmp_path):
    t = pd.date_range("2020-01-01", periods=220, freq="h", tz="UTC")
    frame = pd.DataFrame({"utc_timestamp": t, "DE_load_actual_entsoe_transparency": 50.0})
    frame.loc[20, "DE_load_actual_entsoe_transparency"] = -1
    frame = pd.concat([frame, frame.iloc[[4]]], ignore_index=True)
    path = tmp_path / "quality.csv"
    frame.to_csv(path, index=False)
    result, quality = prepare(path, with_report=True)
    assert quality["negative_load"] == 1
    assert quality["duplicate_timestamps"] == 1
    assert t[20] not in result.index
    assert t[20] + pd.Timedelta(hours=168) not in result.index


def test_scenario_uses_real_model_and_rejects_invalid_inputs():
    client = TestClient(app)
    payload = {"target_time": "2020-09-30T23:00:00Z", "lag24": 45000,
               "lag48": 47000, "lag168": 46000, "change_percent": 0}
    response = client.post("/api/scenario", json=payload)
    assert response.status_code == 200
    assert response.json()["difference_mw"] == 0
    assert response.json()["baseline"]["forecast_mw"] == response.json()["scenario"]["forecast_mw"]
    assert "not a causal estimate" in response.json()["assumption"]
    assert client.post("/api/scenario", json={**payload, "change_percent": 26}).status_code == 422
    assert client.post("/api/scenario", json={**payload, "lag24": 200000, "change_percent": 25}).status_code == 422
    assert client.post("/api/scenario", json={**payload, "target_time": "2020-08-02T00:30:00Z"}).status_code == 422


def test_batch_forecast_is_bounded_and_matches_individual_inference():
    client = TestClient(app)
    item = {"target_time": "2020-09-30T23:00:00Z", "lag24": 45000, "lag48": 47000, "lag168": 46000}
    batch = client.post("/api/forecast/batch", json={"requests": [item, item]})
    assert batch.status_code == 200
    assert len(batch.json()["forecasts"]) == 2
    assert batch.json()["forecasts"][0] == client.post("/api/forecast", json=item).json()
    assert client.post("/api/forecast/batch", json={"requests": []}).status_code == 422
    assert client.post("/api/forecast/batch", json={"requests": [item] * 25}).status_code == 422


def test_interval_coverage_calculated_from_test_rows():
    data = json.loads((ROOT / "static" / "data.json").read_text())
    for method in ("global", "hourly"):
        radius = method + "_radius"
        covered = sum(abs(r["error"]) <= r[radius] for r in data["rows"]) / len(data["rows"])
        assert covered == pytest.approx(data["intervals"][method]["coverage"], abs=.002)
        assert data["intervals"][method]["mean_width_mw"] > 0
    for window in data["rolling_windows"]:
        for method in ("global", "hourly", "quantile"):
            assert 0 <= window["intervals"][method]["coverage"] <= 1
    quantile_coverage = sum(r["quantile_lower"] <= r["actual"] <= r["quantile_upper"] for r in data["rows"]) / len(data["rows"])
    assert quantile_coverage == pytest.approx(data["intervals"]["quantile"]["coverage"], abs=.002)


def test_experiment_persists_then_deletes(tmp_path, monkeypatch):
    monkeypatch.setenv("CURRENTCAST_DB", str(tmp_path / "test.sqlite3"))
    client = TestClient(app)
    payload = {"name": "Test scenario", "target_time": "2020-09-30T23:00:00Z",
               "lag24": 45000, "lag48": 47000, "lag168": 46000, "change_percent": 5}
    created = client.post("/api/experiments", json=payload)
    assert created.status_code == 201
    item = created.json()
    assert item["name"] == payload["name"]
    assert item["inputs"]["lag24"] == payload["lag24"]
    assert item["result"]["baseline"]["empirical_interval_90"]["lower_mw"] < item["result"]["baseline"]["forecast_mw"]
    quantiles = item["result"]["baseline"]["quantile_interval_90"]
    assert quantiles["lower_mw"] <= quantiles["upper_mw"]
    assert len(client.get("/api/experiments").json()["experiments"]) == 1
    # A new client and connection see the same SQLite row.
    assert TestClient(app).get("/api/experiments").json()["experiments"][0]["id"] == item["id"]
    assert client.post("/api/experiments", json={**payload, "name": "  "}).status_code == 422
    assert client.delete("/api/experiments/" + str(item["id"])).status_code == 204
    assert client.delete("/api/experiments/" + str(item["id"])).status_code == 404
    assert client.get("/api/experiments").json()["experiments"] == []


def test_review_upsert_validation_persistence_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("CURRENTCAST_DB", str(tmp_path / "reviews.sqlite3"))
    client = TestClient(app)
    payload = {"target_time": "2020-09-30T23:00:00Z", "status": "investigating", "note": "Check this hour"}
    assert client.put("/api/reviews", json=payload).status_code == 200
    assert client.put("/api/reviews", json={**payload, "status": "reviewed"}).json()["status"] == "reviewed"
    assert len(TestClient(app).get("/api/reviews").json()["reviews"]) == 1
    assert client.put("/api/reviews", json={**payload, "status": "invalid"}).status_code == 422
    assert client.put("/api/reviews", json={**payload, "note": "x" * 501}).status_code == 422
    assert client.put("/api/reviews", json={**payload, "target_time": "2018-01-01T00:00:00Z"}).status_code == 404
    assert client.delete("/api/reviews", params={"target_time": payload["target_time"]}).status_code == 204
    assert client.delete("/api/reviews", params={"target_time": payload["target_time"]}).status_code == 404


def test_migration_preserves_legacy_experiments(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE experiments(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created_at TEXT NOT NULL, inputs_json TEXT NOT NULL, result_json TEXT NOT NULL)")
        db.execute("INSERT INTO experiments(name,created_at,inputs_json,result_json) VALUES(?,?,?,?)",
                   ("Old record", "2020-01-01", "{}", "{}"))
    monkeypatch.setenv("CURRENTCAST_DB", str(path))
    client = TestClient(app)
    record = client.get("/api/experiments").json()["experiments"][0]
    assert record["name"] == "Old record" and record["model_sha256"] is None
    assert client.get("/api/experiments").status_code == 200
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall() == [(1,), (2,)]
        assert db.execute("SELECT count(*) FROM experiments").fetchone()[0] == 1


def test_initialized_reads_do_not_acquire_write_lock(tmp_path, monkeypatch):
    import storage
    path = tmp_path / "read-lock.sqlite3"
    monkeypatch.setenv("CURRENTCAST_DB", str(path))
    with storage.connect() as db:
        db.execute("SELECT 1")
    with sqlite3.connect(path, timeout=1) as writer:
        writer.execute("BEGIN IMMEDIATE")
        with storage.connect() as reader:
            assert reader.execute("SELECT count(*) FROM experiments").fetchone()[0] == 0


def test_feature_ablation_validation_split_stays_before_test():
    from feature_ablation import validation_splits
    index = pd.date_range("2018-01-01", "2019-01-10", freq="h", tz="UTC")
    frame = pd.DataFrame({"load": 50.0}, index=index)
    label, train, validation = next(validation_splits(frame, ["2019-01-01"]))
    assert label == "2019-01-01"
    assert train.index.max() < validation.index.min()
    assert validation.index.max() < pd.Timestamp("2019-01-01", tz="UTC")
    assert len(validation) == 60 * 24


def test_published_ablation_reports_validation_provenance():
    from feature_ablation import VARIANTS
    from train import DATA, EXPECTED_SOURCE_SHA256, sha256
    assert sha256(DATA) == EXPECTED_SOURCE_SHA256
    report = json.loads((ROOT / "static" / "feature-ablation.json").read_text(encoding="utf-8"))
    assert report["source_sha256"] == "92c04c861fe5b0b4d2ff48c10acba699e09228137b1c40bd4dd20f82d3a1ae6a"
    assert len(report["windows"]) == 4
    for window in report["windows"]:
        assert pd.Timestamp(window["train_end"]) < pd.Timestamp(window["validation_start"])
        assert pd.Timestamp(window["validation_end"]) < pd.Timestamp(window["test_window_start"], tz="UTC")
        assert window["validation_hours"] >= 500
        assert set(window["models"]) == set(VARIANTS)
        assert all(value["mae"] >= 0 for value in window["models"].values())


def test_local_benchmark_refuses_external_origins():
    from benchmark_local import local_origin
    assert local_origin("http://127.0.0.1:3001/") == "http://127.0.0.1:3001"
    with pytest.raises(ValueError, match="loopback"):
        local_origin("https://example.com")
    with pytest.raises(ValueError, match="credentials"):
        local_origin("http://user:password@127.0.0.1")


def test_registry_preserves_snapshot_and_detects_tampering(tmp_path):
    import model_registry
    model = tmp_path / "candidate.joblib"
    manifest = tmp_path / "manifest.json"
    model.write_bytes(b"synthetic bytes; never deserialized")
    manifest.write_text(json.dumps({"model":"test", "source_sha256":"source", "training_cutoff":"2020-01-01", "features":["lag24"]}), encoding="utf-8")
    registry = tmp_path / "registry"
    entry = model_registry.register(model, manifest, registry)
    assert model_registry.verify(entry)["model_sha256"] == model_registry.digest(model)
    assert model_registry.register(model, manifest, registry) == entry
    model.write_bytes(b"a different candidate")
    assert (entry / "model.joblib").read_bytes() == b"synthetic bytes; never deserialized"
    (entry / "model.joblib").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="model hash mismatch"):
        model_registry.verify(entry)


def test_observation_pagination_health_and_access_control(tmp_path, monkeypatch):
    monkeypatch.setenv("CURRENTCAST_DB", str(tmp_path / "health.sqlite3"))
    client = TestClient(app)
    response = client.get("/api/observations", params={"limit": 10, "offset": 10})
    assert response.status_code == 200
    assert response.json()["total"] == 1440 and len(response.json()["rows"]) == 10
    assert client.get("/api/observations", params={"limit": 501}).status_code == 422
    assert client.get("/api/observations", params={"start": "2020-08-02T00:00:00"}).status_code == 422
    assert client.get("/api/observations", params={"start": "2020-09-01T00:00:00Z", "end": "2020-08-01T00:00:00Z"}).status_code == 422
    assert client.get("/api/health").json()["status"] == "ok"
    monkeypatch.setenv("CURRENTCAST_ACCESS_TOKEN", "example-secret")
    assert client.get("/api/experiments").status_code == 401
    assert client.get("/api/experiments", headers={"Authorization": "Bearer example-secret"}).status_code == 200
    assert client.get("/api/reviews", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/api/scenario", headers={"Origin": "https://untrusted.example"}, json={}).status_code == 403
    assert client.post("/api/scenario", headers={"Origin": "http://testserver"}, json={}).status_code == 422


def test_health_reports_corrupt_model_and_missing_data(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "ROOT", tmp_path)
    monkeypatch.setenv("CURRENTCAST_DB", str(tmp_path / "health.sqlite3"))
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "model.joblib").write_bytes(b"invalid")
    app_module.load_artifact.cache_clear()
    client = TestClient(app)
    assert client.get("/api/backtest").status_code == 503
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["checks"] == {"data": "unavailable", "model": "unavailable", "database": "ok"}
    app_module.load_artifact.cache_clear()


def test_external_evaluation_reproduces_offline():
    from verify_holdout import verify
    verify()


def test_external_evaluation_rejects_snapshot_outside_data(tmp_path, monkeypatch):
    import verify_holdout
    (tmp_path / "static").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "static" / "holdout.json").write_text(
        json.dumps({"snapshot_file": "../outside.csv"}), encoding="utf-8")
    monkeypatch.setattr(verify_holdout, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="inside the data directory"):
        verify_holdout.verify()


def test_training_rejects_unexpected_snapshot(tmp_path, monkeypatch):
    import train
    source = tmp_path / "unexpected.csv"
    source.write_text("not the documented snapshot", encoding="utf-8")
    monkeypatch.setattr(train, "DATA", source)
    with pytest.raises(ValueError, match="differs from the documented"):
        train.run()


def test_later_evaluation_snapshot_reproduces_metrics():
    from evaluate_later import REPORT, SNAPSHOT, score
    from train import sha256
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    snapshot = ROOT / report["snapshot_file"] if report.get("snapshot_file") else SNAPSHOT
    assert sha256(snapshot) == report["snapshot_sha256"]
    for key, value in score(snapshot).items():
        assert report[key] == value


def test_later_evaluation_publish_keeps_previous_report_on_failure(tmp_path, monkeypatch):
    import evaluate_later
    report_path = tmp_path / "report.json"
    report_path.write_text('{"previous": true}', encoding="utf-8")
    frame = pd.DataFrame({"load": [50.0]}, index=pd.DatetimeIndex(["2021-03-01T00:00:00Z"]))
    def fail(_):
        raise ValueError("scoring failed")
    monkeypatch.setattr(evaluate_later, "score", fail)
    with pytest.raises(ValueError, match="scoring failed"):
        evaluate_later.publish(frame, tmp_path / "snapshots", report_path)
    assert json.loads(report_path.read_text(encoding="utf-8")) == {"previous": True}
    assert list((tmp_path / "snapshots").iterdir()) == []


def test_later_evaluation_publish_versions_revised_snapshots(tmp_path, monkeypatch):
    import evaluate_later
    from train import sha256
    monkeypatch.setattr(evaluate_later, "score", lambda _: {"evaluated_hours": 1})
    path = tmp_path / "report.json"
    snapshots = tmp_path / "snapshots"
    index = pd.DatetimeIndex(["2021-03-01T00:00:00Z"])
    first = evaluate_later.publish(pd.DataFrame({"load": [50.0]}, index=index), snapshots, path)
    second = evaluate_later.publish(pd.DataFrame({"load": [51.0]}, index=index), snapshots, path)
    assert first["snapshot_sha256"] != second["snapshot_sha256"]
    assert sha256(Path(first["snapshot_file"])) == first["snapshot_sha256"]
    assert sha256(Path(second["snapshot_file"])) == second["snapshot_sha256"]
    assert json.loads(path.read_text(encoding="utf-8"))["snapshot_sha256"] == second["snapshot_sha256"]
