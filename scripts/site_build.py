"""Build the static app: the same shell and API shapes, as plain files.

GitHub Pages cannot run the Python server, so the daily job freezes the live
routes into files. The app asks for `api/digest`; Pages answers with the file
of that name, and `fetch().json()` does not care about its content type. The
model call moves to the browser: the keyless endpoint allows any origin.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trendpilot import __version__, config  # noqa: E402
from trendpilot import db as database  # noqa: E402
from trendpilot.api import server as api_server  # noqa: E402

WEB = ROOT / "trendpilot" / "api" / "web"


def _dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text, encoding="utf-8")


def _llm_config(cfg: config.Config) -> dict[str, Any]:
    return {
        "base_url": str(cfg.get("llm.base_url", "") or "").rstrip("/"),
        "model": str(cfg.get("llm.model", "") or ""),
        "allow_anonymous": bool(cfg.get("llm.allow_anonymous", False)),
    }


def build(out: Path) -> dict[str, Any]:
    cfg = config.load()
    app = api_server.App(cfg)
    try:
        return _build(cfg, app, out)
    finally:
        app.conn.close()


def _build(cfg: config.Config, app: Any, out: Path) -> dict[str, Any]:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for path in WEB.iterdir():
        if path.name in {
            "index.html",
            "app.js",
            "style.css",
            "sw.js",
            "manifest.webmanifest",
            "content.json",
        }:
            shutil.copy2(path, out / path.name)
    shutil.copytree(WEB / "icons", out / "icons")
    shutil.copytree(WEB / "fonts", out / "fonts")
    # Pages runs Jekyll unless this file exists, and Jekyll would drop the
    # extensionless api files.
    (out / ".nojekyll").write_text("", encoding="utf-8")

    digest = database.latest_digest(app.conn)
    if digest is None:
        raise SystemExit("no digest in the database: run `collect` and `digest` first")

    labelled = api_server._with_date_label(digest, cfg)  # noqa: SLF001
    counts = database.platform_counts(app.conn)
    total = int(app.conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"])

    _dump(out / "api" / "digest", labelled)
    _dump(out / "api" / "topics", {"topics": labelled.get("topics", [])})
    _dump(
        out / "api" / "feeds",
        {
            "ok": True,
            "counts": counts,
            "feeds": [{"key": key, "count": counts.get(key, 0)} for key in api_server.FEEDS],
        },
    )
    for key in api_server.FEEDS:
        _dump(out / "api" / "feed" / key, api_server._feed_items(app, key, 40))  # noqa: SLF001
    _dump(out / "api" / "content", app.content)
    _dump(
        out / "api" / "health",
        {
            "ok": True,
            "version": __version__,
            "counts": {
                "items": total,
                "feedback": app.conn.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"],
                "ratings": app.conn.execute("SELECT COUNT(*) AS n FROM ratings").fetchone()["n"],
                "jobs_queued": 0,
            },
            "llm": bool(cfg.get("llm.enabled", False)),
            "llm_config": _llm_config(cfg),
            "run": {"ok": True, "digest": labelled.get("date"), "static": True},
        },
    )

    files = sum(1 for p in out.rglob("*") if p.is_file())
    return {"out": str(out), "files": files, "date": labelled.get("date"), "items": total}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    out = Path(args[0]) if args else ROOT / "_site"
    result = build(out)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
