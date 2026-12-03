"""Build the delivery zip: source only, no data, no secrets, no binaries."""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.parent / "trendpilot-0.1.0.zip"
SKIP_DIRS = {
    "data",
    "build",
    "dist",
    "design",  # the scratch preview next to the app, not part of the delivery
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".git",
}
SKIP_FILES = {"config.toml", ".env"}
SKIP_SUFFIX = {".pyc", ".exe", ".log", ".err", ".out", ".db", ".db-wal", ".db-shm"}


def wanted(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in rel.parts):
        return False
    return not (path.name in SKIP_FILES or path.suffix in SKIP_SUFFIX)


def main() -> int:
    if OUT.exists():
        OUT.unlink()
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and wanted(p))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    print(f"{OUT.name}: {len(files)} files, {OUT.stat().st_size // 1024} KiB")
    for path in files:
        print(" ", path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
