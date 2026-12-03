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
    rows = database.source_health(conn)
    counts = {
        "items": conn.execute("SELECT COUNT(*) n FROM items").fetchone()["n"],
        "ideas": conn.execute("SELECT COUNT(*) n FROM ideas").fetchone()["n"],
        "feedback": conn.execute("SELECT COUNT(*) n FROM feedback").fetchone()["n"],
        "jobs_queued": conn.execute("SELECT COUNT(*) n FROM jobs WHERE status='queued'").fetchone()[
            "n"
        ],
    }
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
    digest = pipeline.analyze(cfg, conn, None, _out)
    pipeline.persist(cfg, conn, digest)
    markdown = digest_renderer.render(digest, cfg)
    path = digest_renderer.write(markdown, cfg, digest["date"])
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
    feedback.add_argument("--platform", required=True)
    feedback.add_argument("--impressions", type=int, default=0)
    feedback.add_argument("--likes", type=int, default=0)
    feedback.add_argument("--comments", type=int, default=0)
    feedback.add_argument("--shares", type=int, default=0)
    feedback.add_argument("--idea-id", type=int, default=None)
    feedback.add_argument("--posted-at", type=int, default=0)
    feedback.add_argument("--note", default="")
    feedback.set_defaults(func=cmd_feedback)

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
