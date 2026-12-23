import sqlite3

import pytest

import storage


def test_sqlite_backup_restore_preserves_local_records_and_rolls_back_failures(tmp_path, monkeypatch):
    original = tmp_path / "original.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    monkeypatch.setenv("CURRENTCAST_DB", str(original))
    storage.save("Review scenario", {"lag24": 45000}, {"baseline": {"model_sha256": "test"}})
    storage.save_review("2020-09-30T23:00:00Z", "reviewed", "Checked")
    with pytest.raises(RuntimeError):
        with storage.connect() as db:
            db.execute("INSERT INTO error_reviews VALUES(?,?,?,?)", ("failed", "reviewed", "", "now"))
            raise RuntimeError("simulate failed write")
    with sqlite3.connect(original) as source, sqlite3.connect(backup) as target:
        source.backup(target)
    monkeypatch.setenv("CURRENTCAST_DB", str(backup))
    assert storage.list_experiments()[0]["name"] == "Review scenario"
    assert [entry["target_time"] for entry in storage.list_reviews()] == ["2020-09-30T23:00:00Z"]
