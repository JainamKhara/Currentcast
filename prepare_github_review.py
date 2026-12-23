"""Prepare a source-only review copy; this does not authorize publication.

The allowlist intentionally excludes model artifacts, datasets, derived reports,
images, fonts, databases, credentials, builds, and workflows that need them.
The resulting copy is incomplete and must be reviewed before it is published.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil

ROOT = Path(__file__).resolve().parent
ROOT_FILES = (
    "app.py", "storage.py", "train.py", "evaluate_holdout.py", "evaluate_later.py",
    "verify_holdout.py", "feature_ablation.py", "model_registry.py", "benchmark_local.py",
    "requirements.txt", "requirements.lock", "package.json", "package-lock.json",
    "tsconfig.json", "vite.config.ts", "Dockerfile", "compose.yaml", ".dockerignore",
    "CASE_STUDY.md", "DATA_PROVENANCE.md", "EVALUATION_PROTOCOL.md", "MODEL_OPERATIONS.md",
    "PRODUCT.md", "PRODUCTION.md", "SOURCE_REVIEW_README.md", "prepare_github_review.py",
)
TREE_RULES = {
    "frontend": {".ts", ".tsx", ".css", ".html"},
    "next-workspace/app": {".ts", ".tsx", ".css"},
    "next-workspace/components": {".ts", ".tsx", ".css"},
    "next-workspace/lib": {".ts", ".tsx"},
    "tests": {".py", ".cjs"},
}
NEXT_FILES = ("package.json", "package-lock.json", "tsconfig.json", "next.config.ts", "Dockerfile")


def source_files(root=ROOT):
    files = [root / name for name in ROOT_FILES]
    files += [root / "next-workspace" / name for name in NEXT_FILES]
    for folder, extensions in TREE_RULES.items():
        base = root / folder
        if base.exists():
            files += [p for p in base.rglob("*") if p.is_file() and p.suffix in extensions]
    for path in files:
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Refusing linked or external source: {path}")
        if not path.is_file():
            raise FileNotFoundError(path)
    return sorted(set(files))


def export(destination, root=ROOT):
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Destination already exists: {destination}")
    if destination.is_relative_to(root.resolve()):
        raise ValueError("Destination must be outside the working project.")
    files = source_files(root)
    destination.mkdir(parents=True)
    manifest = []
    for source in files:
        relative = source.relative_to(root)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        manifest.append({"path": relative.as_posix(), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
    (destination / "SOURCE_REVIEW_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (destination / "README.md").write_text((root / "SOURCE_REVIEW_README.md").read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Prepared {len(manifest)} source files for review in {destination}; this is not a runnable release.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", help="New directory outside the Currentcast project")
    export(parser.parse_args().destination)
