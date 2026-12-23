import json
from pathlib import Path

import pytest

import prepare_github_review as review


def test_source_review_export_is_allowlisted_and_never_overwrites(tmp_path):
    output = tmp_path / "review"
    review.export(output)
    manifest = json.loads((output / "SOURCE_REVIEW_MANIFEST.json").read_text())
    names = {item["path"] for item in manifest}
    assert "app.py" in names
    assert "next-workspace/components/workspace.tsx" in names
    assert not any(name.startswith(("artifacts/", "data/", "static/", ".github/")) for name in names)
    assert not any(name.endswith((".sqlite3", ".joblib", ".csv", ".png", ".env")) for name in names)
    assert "not ready to publish" in (output / "README.md").read_text().lower()
    with pytest.raises(FileExistsError):
        review.export(output)


def test_source_review_refuses_output_inside_project():
    with pytest.raises(ValueError, match="outside"):
        review.export(Path(review.ROOT) / "does-not-exist-review")
