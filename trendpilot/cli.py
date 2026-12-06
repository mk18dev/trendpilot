"""Command line entry point:  python -m trendpilot <command>"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import __version__, pipeline
from . import db as database
from .api import server as api_server
from .config import APP_DIR, load
from .delivery import digest as digest_renderer
from .delivery import telegram, telegram_format
from .runner import home_runner


def _out(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def cmd_init(args) -> int:
    cfg_path = APP_DIR / "config.toml"
    source = APP_DIR / "config.example.toml"
    if not cfg_path.exists() and source.exists():
        shutil.copyfile(source, cfg_path)
        _out(f"created {cfg_path}")
    elif cfg_path.exists():
        _out(f"config already exists: {cfg_path}")
    cfg = load()
    conn = database.init(cfg.db_path)
    pipeline.register_sources(cfg, conn)
    _out(f"database ready: {cfg.db_path}")
    _out("next: edit config.toml, then run: python -m trendpilot collect")
    return 0


def cmd_collect(args) -> int:
    cfg = load()
    conn = database.init(cfg.db_path)
    stats = pipeline.collect(cfg, conn, _out)
    _out(json.dumps({"inserted": stats["inserted"], "failed": stats["failed"]}, ensure_ascii=False))
    return 0 if not stats["failed"] else 0


def cmd_digest(args) -> int:
    cfg = load()
    conn = database.init(cfg.db_path)
    digest = pipeline.analyze(cfg, conn, args.day, _out)
    pipeline.persist(cfg, conn, digest)
    markdown = digest_renderer.render(digest, cfg)
    path = digest_renderer.write(markdown, cfg, digest["date"])
    _out(f"digest written: {path}")
    if args.send:
        parts = telegram_format.messages(digest, cfg)
        results = [telegram.send(cfg, part, parse_mode="HTML") for part in parts]
        _out(f"telegram: {results}")
    if args.print_:
        _out("")
        _out(markdown)
    return 0


def cmd_status(args) -> int:
    cfg = load()
    conn = database.init(cfg.db_path)
    try:
        rows = database.source_health(conn, enabled_only=False)
        counts = {
            "items": conn.execute("SELECT COUNT(*) n FROM items").fetchone()["n"],
            "ideas": conn.execute("SELECT COUNT(*) n FROM ideas").fetchone()["n"],
            "feedback": conn.execute("SELECT COUNT(*) n FROM feedback").fetchone()["n"],
            "ratings": conn.execute("SELECT COUNT(*) n FROM ratings").fetchone()["n"],
            "jobs_queued": conn.execute(
                "SELECT COUNT(*) n FROM jobs WHERE status='queued'"
            ).fetchone()["n"],
        }
    finally:
        conn.close()
    _out(json.dumps({"counts": counts}, ensure_ascii=False))
    for row in rows:
        _out(
            f"{row['key']:<14} {row['status']:<10} "
            f"enabled={row['enabled']} failures={row['failures']} "
            f"{(row['last_error'] or '')[:80]}"
        )
    return 0


def cmd_serve(args) -> int:
    cfg = load()
    api_server.serve(cfg, args.host, args.port)
    return 0


def _next_run(at: str) -> datetime:
    hour, _, minute = at.partition(":")
    target = datetime.now().replace(
        hour=int(hour), minute=int(minute or 0), second=0, microsecond=0
    )
    if target <= datetime.now():
        target += timedelta(days=1)
    return target


def cmd_scheduler(args) -> int:
    cfg = load()
    conn = database.init(cfg.db_path)
    _out(f"scheduler: daily at {args.at} (Ctrl+C to stop)")
    while True:
        target = _next_run(args.at)
        _out(f"scheduler: next run {target:%Y-%m-%d %H:%M}")
        while True:
            remaining = (target - datetime.now()).total_seconds()
            if remaining <= 0:
                break
            time.sleep(min(60, max(1, remaining)))
        digest = pipeline.analyze(cfg, conn, None, _out)
        pipeline.persist(cfg, conn, digest)
        markdown = digest_renderer.render(digest, cfg)
        digest_renderer.write(markdown, cfg, digest["date"])
        results = [
            telegram.send(cfg, part, parse_mode="HTML")
            for part in telegram_format.messages(digest, cfg)
        ]
        _out(f"scheduler: digest {digest['date']} done, telegram={results}")


def cmd_runner(args) -> int:
    cfg = load()
    profile = Path(args.profile or cfg.data_dir / "runner-profile")
    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    if args.login:
        home_runner.login(args.login, profile)
        return 0
    home_runner.run(
        args.server or "http://127.0.0.1:8080",
        args.token or cfg.token,
        platforms,
        profile,
        interval=args.interval,
        once=args.once,
    )
    return 0


def cmd_feedback(args) -> int:
    cfg = load()
    conn = database.init(cfg.db_path)
    try:
        if getattr(args, "stats", False):
            _out(json.dumps(database.feedback_stats(conn), ensure_ascii=False))
            return 0
        if getattr(args, "csv", None):
            return _import_csv(conn, Path(args.csv))
        if getattr(args, "file", None):
            return _import_feedback(conn, Path(args.file))
        if not args.platform:
            _out("--platform is required unless --file/--csv/--stats is given")
            return 2
        conn.execute(
            """INSERT INTO feedback(idea_id, platform, posted_at, impressions,
               likes, comments, shares, note) VALUES(?,?,?,?,?,?,?,?)""",
            (
                args.idea_id,
                args.platform,
                int(args.posted_at or time.time()),
                args.impressions,
                args.likes,
                args.comments,
                args.shares,
                args.note or "",
            ),
        )
        _out("feedback saved")
        return 0
    finally:
        conn.close()


def _import_feedback(conn, path: Path) -> int:
    """Import the export from the app: ratings and post performance together.

    The hosted app has no writable backend, so it queues both kinds of signal in
    the browser and downloads one JSON file. This is the other half of that loop;
    re-importing the same file is idempotent for performance rows and skips a
    rating that is already there with the same idea and verdict.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    performance: list[dict] = []
    ratings: list[dict] = []
    if isinstance(payload, list):
        performance = payload
    else:
        performance = payload.get("performance") or []
        ratings = payload.get("ratings") or []
    added_p = 0
    for row in performance:
        platform = str(row.get("platform") or "unknown")[:40]
        posted_at = int(row.get("posted_at") or time.time())
        impressions = int(row.get("impressions") or 0)
        existing = conn.execute(
            """SELECT 1 FROM feedback WHERE platform=? AND posted_at=?
               AND impressions=? LIMIT 1""",
            (platform, posted_at, impressions),
        ).fetchone()
        if existing:
            continue
        # Attribution is what makes a metric teach the ranker. A row that names
        # its idea is trusted; otherwise the permalink is matched against the
        # publish log, because that is where the idea id actually lives.
        idea_id = row.get("idea_id")
        if not idea_id:
            url = str(row.get("url") or row.get("note") or "").strip()
            if url:
                found = conn.execute(
                    "SELECT idea_id FROM published WHERE url=? AND idea_id IS NOT NULL LIMIT 1",
                    (url,),
                ).fetchone()
                idea_id = int(found["idea_id"]) if found else None
        conn.execute(
            """INSERT INTO feedback(idea_id, platform, posted_at, impressions,
               likes, comments, shares, note) VALUES(?,?,?,?,?,?,?,?)""",
            (
                idea_id,
                platform,
                posted_at,
                impressions,
                int(row.get("likes") or 0),
                int(row.get("comments") or 0),
                int(row.get("shares") or 0),
                str(row.get("url") or row.get("note") or "")[:500],
            ),
        )
        added_p += 1
    added_r = 0
    for row in ratings:
        current = conn.execute(
            """SELECT verdict FROM ratings WHERE idea_id IS ? AND topic_key=?
               ORDER BY id DESC LIMIT 1""",
            (row.get("idea_id"), str(row.get("topic_key") or "")[:80]),
        ).fetchone()
        verdict = -1 if int(row.get("verdict") or 0) < 0 else 1
        if current and int(current["verdict"]) == verdict:
            continue
        database.add_rating(
            conn,
            idea_id=row.get("idea_id"),
            topic_key=str(row.get("topic_key") or "")[:80],
            platform=str(row.get("platform") or "")[:40],
            fmt=str(row.get("format") or "")[:40],
            verdict=verdict,
            created_at=int(row.get("created_at") or time.time()),
        )
        added_r += 1
    _out(
        json.dumps(
            {"ok": True, "performance": added_p, "ratings": added_r},
            ensure_ascii=False,
        )
    )
    return 0


def _epoch(value) -> int:
    """A CSV from an analytics export says 2026-12-05 or 05/12/2026."""
    if value in (None, ""):
        return int(time.time())
    text = str(value).strip()
    if text.isdigit():
        number = int(text)
        # Milliseconds from a JS export vs seconds from a shell export.
        return number // 1000 if number > 10_000_000_000 else number
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return int(datetime.strptime(text[: len(fmt) + 2], fmt).timestamp())
        except ValueError:
            continue
    return int(time.time())


def _import_csv(conn, path: Path) -> int:
    """Import the metrics table X, Instagram and LinkedIn let you export as CSV.

    This is the door the product was missing: the app only saw performance the
    user typed by hand. Column names are matched loosely because every network
    names them differently (impressions/views/plays, likes/reactions).
    """
    import csv

    aliases = {
        "platform": ("platform", "network", "channel"),
        "posted_at": ("posted_at", "date", "published", "created_at", "time"),
        "impressions": ("impressions", "views", "plays", "reach", "impressions_total"),
        "likes": ("likes", "reactions", "favorites", "saves"),
        "comments": ("comments", "replies"),
        "shares": ("shares", "reposts", "retweets", "shares_total"),
        "url": ("url", "link", "permalink", "post_url"),
        "note": ("note", "caption", "title", "text"),
    }

    def pick(row: dict[str, str], field: str) -> str:
        lowered = {str(k or "").strip().lower(): v for k, v in row.items()}
        for name in aliases[field]:
            if name in lowered and str(lowered[name]).strip():
                return str(lowered[name]).strip()
        return ""

    added = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if not row:
                continue
            platform = (pick(row, "platform") or "unknown")[:40]
            posted_at = _epoch(pick(row, "posted_at"))
            impressions = int(float(pick(row, "impressions") or 0))
            likes = int(float(pick(row, "likes") or 0))
            existing = conn.execute(
                """SELECT 1 FROM feedback WHERE platform=? AND posted_at=?
                   AND impressions=? LIMIT 1""",
                (platform, posted_at, impressions),
            ).fetchone()
            if existing:
                continue
            conn.execute(
                """INSERT INTO feedback(idea_id, platform, posted_at, impressions,
                   likes, comments, shares, note) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    None,
                    platform,
                    posted_at,
                    impressions,
                    likes,
                    int(float(pick(row, "comments") or 0)),
                    int(float(pick(row, "shares") or 0)),
                    (pick(row, "url") or pick(row, "note"))[:500],
                ),
            )
            added += 1
    _out(json.dumps({"ok": True, "csv_rows": added, **database.feedback_stats(conn)}))
    return 0


def cmd_calibrate(args) -> int:
    """Show what the ranker learned, and what it would tell each format.

    `feedback --stats` answered "is there data?". This answers "does the data
    change anything?": the lift per platform and format, the confidence it buys,
    and the minimum it needs. Without this the operator cannot tell a calibrated
    ranker from a heuristic one that happens to have rows.
    """
    from .engine import ranker as ranker_mod

    cfg = load()
    conn = database.init(cfg.db_path)
    try:
        calibration = ranker_mod.calibrate(conn)
        stats = database.feedback_stats(conn)
        samples = int(calibration.get("samples") or 0)
        payload = {
            "samples": samples,
            "metric": calibration.get("metric"),
            "median": calibration.get("median"),
            "confidence": ranker_mod.confidence_for(samples),
            "needs_more_for_medium": max(0, 5 - samples),
            "needs_more_for_high": max(0, 20 - samples),
            "platforms": calibration.get("platforms") or {},
            "formats": calibration.get("formats") or {},
            "realtime": stats,
        }
        _out(json.dumps(payload, ensure_ascii=False, indent=2 if args.pretty else None))
        return 0
    finally:
        conn.close()


def cmd_publish(args) -> int:
    """One line that turns a published post into attributable data."""
    cfg = load()
    conn = database.init(cfg.db_path)
    try:
        if args.list:
            _out(json.dumps(database.list_published(conn, args.limit), ensure_ascii=False))
            return 0
        if not args.platform:
            _out("--platform is required (or --list)")
            return 2
        publish_id = database.record_publish(
            conn,
            platform=args.platform,
            url=args.url,
            note=args.note,
            idea_id=args.idea_id,
            posted_at=args.posted_at or None,
        )
        _out(json.dumps({"ok": True, "id": publish_id, **database.feedback_stats(conn)}))
        return 0
    finally:
        conn.close()


def cmd_demo(args) -> int:
    """Seed deterministic sample data so the pipeline can be verified offline."""
    import random

    cfg = load()
    conn = database.init(cfg.db_path)
    pipeline.register_sources(cfg, conn)
    from .models import RawItem

    rng = random.Random(42)
    now = int(time.time())
    topics = {
        "ai-agents": ["ai", "agents", "agentic", "llm", "tool-calling"],
        "rust": ["rust", "memory", "borrow", "compiler"],
        "startup": ["startup", "funding", "seed", "founder"],
        "gpu": ["gpu", "nvidia", "inference", "cuda"],
        "growth": ["growth", "retention", "funnel", "onboarding"],
    }
    rows: list[RawItem] = []
    platforms = ["telegram", "x", "reddit", "hackernews", "youtube"]
    for name, words in topics.items():
        for index in range(6):
            platform = rng.choice(platforms)
            age_hours = rng.randint(1, 40)
            base = rng.randint(500, 9000)
            rows.append(
                RawItem(
                    platform=platform,
                    external_id=f"demo-{name}-{index}",
                    source_key="demo",
                    text=f"[SAMPLE DATA] {name} discussion {index}: " + ", ".join(words),
                    url="https://example.com/sample",
                    author="sample",
                    created_at=now - age_hours * 3600,
                    engagement={"views": base, "likes": base // 20, "comments": base // 200},
                    meta={"demo": True},
                )
            )
    inserted = database.insert_items(conn, rows)
    _out(f"demo: seeded {inserted} sample items (marked meta.demo=true)")
    try:
        digest = pipeline.analyze(cfg, conn, None, _out)
        pipeline.persist(cfg, conn, digest)
        markdown = digest_renderer.render(digest, cfg)
        path = digest_renderer.write(markdown, cfg, digest["date"])
    finally:
        conn.close()
    _out(f"demo digest: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trendpilot", description="Daily trend radar for creators"
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create config.toml and the database").set_defaults(func=cmd_init)
    sub.add_parser("collect", help="fetch every enabled source").set_defaults(func=cmd_collect)

    digest = sub.add_parser("digest", help="score topics and build today's digest")
    digest.add_argument("--day", default=None)
    digest.add_argument("--send", action="store_true", help="also send to Telegram")
    digest.add_argument("--print", action="store_true", dest="print_", help="print markdown")
    digest.set_defaults(func=cmd_digest)

    status = sub.add_parser("status", help="source health and counts")
    status.set_defaults(func=cmd_status)

    serve = sub.add_parser("serve", help="run the API and dashboard")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.set_defaults(func=cmd_serve)

    scheduler = sub.add_parser("scheduler", help="run the daily job at a local time")
    scheduler.add_argument("--at", default="08:00")
    scheduler.set_defaults(func=cmd_scheduler)

    runner = sub.add_parser("runner", help="home runner for X / Instagram / LinkedIn")
    runner.add_argument("--server", default="")
    runner.add_argument("--token", default="")
    runner.add_argument("--platforms", default="x,instagram,linkedin")
    runner.add_argument("--profile", default="")
    runner.add_argument("--interval", type=int, default=60)
    runner.add_argument("--once", action="store_true")
    runner.add_argument(
        "--login", default="", help="open a browser to sign in (x/instagram/linkedin)"
    )
    runner.set_defaults(func=cmd_runner)

    feedback = sub.add_parser("feedback", help="record real performance for calibration")
    feedback.add_argument("--platform", default="")
    feedback.add_argument("--impressions", type=int, default=0)
    feedback.add_argument("--likes", type=int, default=0)
    feedback.add_argument("--comments", type=int, default=0)
    feedback.add_argument("--shares", type=int, default=0)
    feedback.add_argument("--idea-id", type=int, default=None)
    feedback.add_argument("--posted-at", type=int, default=0)
    feedback.add_argument("--note", default="")
    feedback.add_argument(
        "--file", default="", help="import the JSON exported by the app (ratings + performance)"
    )
    feedback.add_argument(
        "--csv", default="", help="import a metrics export (platform,date,impressions,likes,...)"
    )
    feedback.add_argument(
        "--stats", action="store_true", help="how much real signal exists and whether it calibrates"
    )
    feedback.set_defaults(func=cmd_feedback)

    publish = sub.add_parser("publish", help="log a published idea so metrics can be attributed")
    publish.add_argument("--idea-id", type=int, default=None)
    publish.add_argument("--platform", default="")
    publish.add_argument("--url", default="")
    publish.add_argument("--note", default="")
    publish.add_argument("--posted-at", type=int, default=0)
    publish.add_argument("--list", action="store_true")
    publish.add_argument("--limit", type=int, default=20)
    publish.set_defaults(func=cmd_publish)

    calibrate = sub.add_parser("calibrate", help="what the ranker learned from real posts")
    calibrate.add_argument("--pretty", action="store_true")
    calibrate.set_defaults(func=cmd_calibrate)

    demo = sub.add_parser("demo", help="seed sample data and render a digest offline")
    demo.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
