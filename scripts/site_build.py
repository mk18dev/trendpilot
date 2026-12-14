"""Build the static app: the same shell and API shapes, as plain files.

GitHub Pages cannot run the Python server, so the daily job freezes the live
routes into files. The app asks for `api/digest`; Pages answers with the file
of that name, and `fetch().json()` does not care about its content type. The
model call moves to the browser: the keyless endpoint allows any origin.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trendpilot import __version__, config  # noqa: E402
from trendpilot import db as database  # noqa: E402
from trendpilot.api import server as api_server  # noqa: E402

WEB = ROOT / "trendpilot" / "api" / "web"

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text, encoding="utf-8")


def _llm_config(cfg: config.Config) -> dict[str, Any]:
    """What the public site is allowed to know about the model.

    This used to publish the upstream base URL and whether anonymous access was
    allowed — neither is a credential, but both advertised backend wiring on a
    URL anyone can fetch. The browser studio carries its own public endpoint, so
    the health file now only says whether the studio is switched on.
    """
    return {"studio": bool(cfg.get("llm.enabled", False))}


def _content_for(digest_date: str) -> dict[str, Any]:
    """Serve curated copy only on the day it was written for.

    The hand-written angles are joined against one digest. Shipping that file
    after a new run produced a layer that matched zero topics while still being
    downloaded by every client. A date mismatch is now an explicit empty layer
    and the app falls back to the engine's angles.
    """
    bundled = WEB / "content.json"
    try:
        payload = json.loads(bundled.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if str(payload.get("digest_date") or "") != str(digest_date or ""):
        return {
            "generated_at": int(time.time()),
            "digest_date": str(digest_date or ""),
            "topics": [],
            "translations": {},
        }
    return payload


def _text_page(digest: dict[str, Any]) -> str:
    """A no-JavaScript digest: plain HTML, same data, readable in any browser.

    The app is a single-page shell; with scripts blocked it showed nothing at
    all. Every other failure mode had a fallback, so this is the last one.
    """
    import html as htmllib

    def esc(value: Any) -> str:
        return htmllib.escape(str(value if value is not None else ""))

    def num(value: Any) -> str:
        # The app writes Persian digits everywhere; a fallback page that writes
        # 4102 next to a diamond ۱۰ looks like a different product.
        return esc(str(value if value is not None else "").translate(_FA_DIGITS))

    date = esc(digest.get("date", ""))
    stats = digest.get("stats") or {}
    freshness = digest.get("freshness") or {}
    if not freshness:
        # Older digests predate the block; the per-source rows already carry the
        # same numbers, so the text page does not have to say nothing.
        rows = digest.get("sources") or []
        ages = [
            row.get("newest_age_hours") for row in rows if row.get("newest_age_hours") is not None
        ]
        if rows:
            freshness = {
                "sources": len(rows),
                "fresh": sum(1 for row in rows if row.get("fresh")),
                "degraded": sum(1 for row in rows if row.get("status") == "degraded"),
                "blocked": sum(1 for row in rows if row.get("status") == "blocked"),
                "newest_age_hours": min(ages) if ages else None,
            }
    parts: list[str] = [
        "<!doctype html>",
        '<html lang="fa" dir="rtl"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>رادار ترند — {date}</title>",
        "<style>body{font:16px/1.9 system-ui,Vazirmatn,sans-serif;max-width:46rem;"
        "margin:2rem auto;padding:0 1rem;color:#0c1614;background:#eef2f1}"
        "h1,h2{line-height:1.35}a{color:#0e7c6b}small{color:#56665f}"
        "li{margin:.4rem 0}hr{border:0;border-top:1px solid #d3ddd9;margin:2rem 0}</style>",
        "</head><body>",
        f"<h1>رادار ترند — {date}</h1>",
        f"<p><small>{num(stats.get('items_window', 0))} پست · "
        f"{num(stats.get('topics', 0))} موضوع · {num(stats.get('ideas', 0))} ایده"
        + (
            f" · {num(freshness.get('fresh', 0))} از {num(freshness.get('sources', 0))} منبع تازه"
            if freshness
            else ""
        )
        + "</small></p>",
    ]
    picks = digest.get("picks") or []
    if picks:
        parts.append("<h2>سه انتخاب امروز</h2><ol>")
        for idea in picks:
            parts.append(
                f'<li><a href="{esc(idea.get("url") or "#")}">{esc(idea.get("hook"))}</a>'
                f"<br><small>{esc(idea.get('platform'))} · {esc(idea.get('format'))}</small>"
                f"<br>{esc(idea.get('why'))}</li>"
            )
        parts.append("</ol>")
    parts.append("<h2>موضوع‌های داغ</h2><ul>")
    for topic in digest.get("topics") or []:
        title = topic.get("fa") or topic.get("label") or topic.get("key")
        evidence = (topic.get("evidence") or [])[:2]
        parts.append(
            f"<li><b>{esc(title)}</b> — {num(round(float(topic.get('score') or 0)))}/۱۰۰"
            f"<br><small>{num(topic.get('post_count'))} پست · "
            f"{num(len(topic.get('platforms') or []))} منبع</small>"
        )
        if evidence:
            links = " · ".join(
                f'<a href="{esc(item.get("url"))}">{esc(item.get("title"))}</a>'
                for item in evidence
            )
            parts.append(f"<br>{links}")
        parts.append("</li>")
    parts.append("</ul>")
    cal = (digest.get("engine") or {}).get("calibration") or {}
    samples = int(cal.get("samples") or 0)
    parts.append(
        "<hr><p><small>"
        + (
            "اطمینان هنوز heuristic است؛ داده بازخورد واقعی ثبت نشده."
            if samples <= 0
            else f"کالیبره‌شده روی {num(samples)} پست واقعی."
        )
        + ' · <a href="./">نسخهٔ کامل</a> · <a href="./api/digest">JSON</a></small></p>'
    )
    parts.append("</body></html>")
    return "\n".join(parts)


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
            "_headers",
            "report.html",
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
    _dump(out / "api" / "content", _content_for(str(labelled.get("date") or "")))
    # Provenance: without this, "the site is live" and "the site is the run I
    # think it is" are different questions and the live URL cannot answer the
    # second one. The smoke gate reads this file.
    built_at = int(time.time())
    _dump(
        out / "api" / "build",
        {
            "ok": True,
            "version": __version__,
            "digest_date": labelled.get("date"),
            "built_at": built_at,
            "built_at_iso": datetime.fromtimestamp(built_at, UTC).isoformat(),
            "run_id": os.environ.get("GITHUB_RUN_ID", ""),
            "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", ""),
            "sha": os.environ.get("GITHUB_SHA", ""),
            "event": os.environ.get("GITHUB_EVENT_NAME", ""),
            "source": "site_build",
        },
    )
    (out / "text.html").write_text(_text_page(labelled), encoding="utf-8")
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
