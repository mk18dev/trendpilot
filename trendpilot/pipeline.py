"""Pipeline: collect -> cluster -> score -> ideas -> digest."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from . import db as database
from .collectors import COLLECTORS, Context, enabled_collectors
from .config import Config
from .engine import cluster as cluster_mod
from .engine import ideas as ideas_mod
from .engine import llm as llm_mod
from .engine import ranker as ranker_mod
from .engine import trend as trend_mod
from .util import short_hash

Logger = Callable[[str], None]


def _noop(_: str) -> None:
    pass


def persian_headline(hook: str, title: str = "", limit: int = 68) -> str:
    """A short Persian label for a topic.

    The model's explicit title wins. Otherwise the idea's first line is already
    Persian and specific, so it is cut at a sentence end (or a word boundary)
    instead of showing the raw English headline.
    """
    text = " ".join((title or "").split())
    if text:
        return text[:limit].rsplit(" ", 1)[0] if len(text) > limit else text
    text = " ".join((hook or "").split())
    if not text:
        return ""
    for mark in ("؟", "?", "!", "."):
        at = text.find(mark)
        if 8 <= at <= limit:
            return text[: at + 1]
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0]
    return text.rstrip(" ،؛:—–-…")


def register_sources(cfg: Config, conn) -> None:
    for key, collector in COLLECTORS.items():
        enabled = bool(cfg.get(f"collectors.{key}.enabled", False))
        database.register_source(conn, key, collector.kind, collector.label, enabled)


def source_status(errors: list[str]) -> str:
    """A rate limit is a throttle, not a block; the digest says which.

    Repeated runs on a free endpoint earn HTTP 429 for a minute. Calling that
    "blocked" told the user a source was dead when waiting fixed it, so a
    failure that carries a throttle anywhere in it is reported as `degraded`.
    """
    if not errors:
        return "empty"
    throttled = ("429", "too many requests", "timed out", "timeout", "503")
    if any(any(token in error.lower() for token in throttled) for error in errors):
        return "degraded"
    return "blocked"


def collect(cfg: Config, conn, log: Logger = _noop) -> dict[str, Any]:
    now = int(time.time())
    from . import http

    http.configure(
        cfg.get("network.proxy") or None,
        cfg.get("network.timeout", 15),
        cfg.get("network.retries", 1),
        bool(cfg.get("network.bridge", True)),
    )
    run_id = short_hash(f"{now}:{id(conn)}")
    conn.execute("INSERT OR REPLACE INTO runs(id, started, ok) VALUES(?,?,0)", (run_id, now))
    ctx = Context(cfg=cfg, now=now, logger=log, conn=conn)
    register_sources(cfg, conn)
    stats: dict[str, Any] = {"sources": {}, "inserted": 0, "failed": []}
    for collector in enabled_collectors(ctx):
        started = time.time()
        log(f"{collector.key}: fetching...")
        ctx.errors.clear()
        try:
            items = collector.fetch(ctx)
            inserted = database.insert_items(conn, items)
            if ctx.errors:
                status = "degraded" if items else source_status(ctx.errors)
                detail = "; ".join(ctx.errors[:3])
            else:
                status = "healthy" if items else "empty"
                detail = ""
            database.mark_source(conn, collector.key, status, detail)
            stats["sources"][collector.key] = {
                "ok": status in ("healthy", "degraded"),
                "status": status,
                "items": len(items),
                "inserted": inserted,
                "errors": len(ctx.errors),
                "seconds": round(time.time() - started, 2),
            }
            stats["inserted"] += inserted
            log(f"{collector.key}: {len(items)} items ({inserted} new) [{status}]")
            if status == "blocked":
                stats["failed"].append(collector.key)
        except Exception as exc:  # one broken source never stops the run
            database.mark_source(conn, collector.key, "blocked", str(exc))
            stats["sources"][collector.key] = {
                "ok": False,
                "status": "blocked",
                "error": str(exc)[:300],
            }
            stats["failed"].append(collector.key)
            log(f"{collector.key}: FAILED {exc}")
    conn.execute(
        "UPDATE runs SET finished=?, ok=?, stats=?, errors=? WHERE id=?",
        (
            int(time.time()),
            1 if not stats["failed"] else 0,
            json.dumps(stats, ensure_ascii=False),
            json.dumps(stats["failed"], ensure_ascii=False),
            run_id,
        ),
    )
    return stats


def analyze(cfg: Config, conn, day: str | None = None, log: Logger = _noop) -> dict[str, Any]:
    now = int(time.time())
    day = day or datetime.now(ZoneInfo(str(cfg.get("app.timezone", "Asia/Tehran")))).strftime(
        "%Y-%m-%d"
    )
    window = int(cfg.get("app.cluster_window_hours", 96))
    items = database.recent_items(conn, hours=max(168, window + 24))
    clusters = cluster_mod.build_clusters(items, now=now, window_hours=window)
    topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
    # The radar is for a tech audience: one exploration slot is enough, and an
    # off-topic cluster ("Sánchez lost") must not take a slot from the niche.
    wanted = int(cfg.get("digest.topics", 8))
    exploration_slots = int(cfg.get("digest.exploration_slots", 1))
    picked: list[Any] = []
    general_seen = 0
    for topic in topics:
        if getattr(topic, "niche", "general") == "general":
            if general_seen >= exploration_slots:
                continue
            general_seen += 1
        picked.append(topic)
        if len(picked) >= wanted:
            break
    topics = picked

    feedback_count = conn.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"]
    per_topic = int(cfg.get("digest.ideas_per_topic", 3))
    generated = llm_mod.llm_ideas(topics, cfg, day, per_topic)
    # The studio promises three angles per topic and the model occasionally
    # returns two. Fill only the shortfall with the structural layer: a topic
    # with zero model ideas still gets its full set, a topic with two gets one.
    have: dict[str, int] = {}
    for idea in generated:
        have[idea.topic_key] = have.get(idea.topic_key, 0) + 1
    used = {(idea.topic_key, idea.platform, idea.format) for idea in generated}
    templates: list[Any] = []
    for topic in topics:
        short = per_topic - have.get(topic.key, 0)
        if short <= 0:
            continue
        pool = ideas_mod.template_ideas(topic, cfg, day, per_topic)
        novel = [i for i in pool if (i.topic_key, i.platform, i.format) not in used]
        templates.extend(novel[:short])
    ideas = ideas_mod.rank_ideas(generated + templates, feedback_count)

    calibration = ranker_mod.calibrate(conn)
    ratings = database.rating_summary(conn)
    ideas = ranker_mod.apply(ideas, calibration, ratings)

    titles: dict[str, str] = {}
    for idea in ideas:
        if idea.topic_key in titles:
            continue
        label = persian_headline(idea.hook, getattr(idea, "title", ""))
        if label:
            titles[idea.topic_key] = label

    idea_payloads = [idea.as_dict() for idea in ideas]
    for payload in idea_payloads:
        payload["topic_fa"] = titles.get(payload["topic_key"], "")
    run_id = short_hash(f"{day}:{now}")
    for payload, idea_id in zip(
        idea_payloads, database.insert_ideas(conn, run_id, idea_payloads), strict=True
    ):
        payload["id"] = idea_id

    by_topic: dict[str, list[dict[str, Any]]] = {}
    platforms_by_topic = {topic.key: topic.platforms for topic in topics}
    for payload in idea_payloads:
        payload["sources"] = platforms_by_topic.get(payload["topic_key"], [])
        by_topic.setdefault(payload["topic_key"], []).append(payload)
    topic_payload = []
    for topic in topics:
        payload = topic.as_dict()
        payload["fa"] = titles.get(topic.key, "")
        payload["ideas"] = by_topic.get(topic.key, [])
        topic_payload.append(payload)

    picks: list[dict[str, Any]] = []
    wanted_picks = int(cfg.get("digest.picks", 3))
    used_platforms: set[str] = set()

    def add_pick(idea: dict[str, Any]) -> None:
        used_platforms.add(idea["platform"])
        picks.append(idea)

    # In-niche first: the exploration budget may surface a football match, and
    # it should not take one of three slots from a topic the user actually works on.
    in_niche = [t for t in topic_payload if t.get("niche") != "general"]
    exploratory = [t for t in topic_payload if t.get("niche") == "general"]
    for row in in_niche:
        if len(picks) >= wanted_picks:
            break
        for idea in row.get("ideas", []):
            if idea["platform"] in used_platforms:
                continue
            add_pick(idea)
            break
    # Still short? Repeat in-niche topics with a second platform before giving a
    # slot to an exploratory topic.
    for row in in_niche:
        if len(picks) >= wanted_picks:
            break
        if any(pick["topic_key"] == row["key"] for pick in picks):
            continue
        for idea in row.get("ideas", []):
            add_pick(idea)
            break
    for row in exploratory + in_niche:
        if len(picks) >= wanted_picks:
            break
        for idea in row.get("ideas", []):
            if idea in picks:
                continue
            add_pick(idea)
            break
    for payload in idea_payloads:
        if len(picks) >= wanted_picks:
            break
        if payload in picks:
            continue
        add_pick(payload)

    digest: dict[str, Any] = {
        "date": day,
        "generated_at": now,
        "run_id": run_id,
        "language": cfg.get("app.output_language", "fa"),
        "stats": {
            "items_window": len(items),
            "clusters": len(clusters),
            "topics": len(topics),
            "ideas": len(ideas),
        },
        "sources": database.source_health(conn),
        "topics": topic_payload,
        "ideas": idea_payloads,
        "picks": picks,
        "engine": {
            "ideas_backend": "llm" if generated else "templates",
            "feedback_samples": feedback_count,
            "confidence": ranker_mod.confidence_for(calibration.get("samples", 0)),
            "calibration": calibration,
            "ratings": ratings,
        },
    }
    log(f"analyze: {len(topics)} topics, {len(ideas)} ideas")
    return digest


def persist(cfg: Config, conn, digest: dict[str, Any]) -> None:
    database.save_digest(conn, digest["date"], digest)
    path = cfg.digests_dir / f"{digest['date']}.json"
    path.write_text(json.dumps(digest, ensure_ascii=False, indent=2), encoding="utf-8")
