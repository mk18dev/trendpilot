"""Refuse to publish a digest that is not today's or is too thin.

`collect` is allowed to fail one source without stopping the run, so a network
block must not publish yesterday's (or an empty) digest as today's. This gate
runs after `digest` and before the site is frozen; a red step notifies the
operator instead of shipping stale content.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trendpilot import config  # noqa: E402
from trendpilot import db as database  # noqa: E402


def problems(
    payload: dict[str, Any] | None,
    expected_day: str,
    *,
    min_topics: int = 5,
    min_items: int = 50,
    min_fresh_sources: int = 3,
    max_age_hours: float = 12.0,
) -> list[str]:
    if not payload:
        return ["no digest in the database"]
    found: list[str] = []
    if str(payload.get("date")) != expected_day:
        found.append(f"digest date {payload.get('date')} is not {expected_day}")
    stats = payload.get("stats") or {}
    topics = int(stats.get("topics") or 0)
    items = int(stats.get("items_window") or 0)
    if topics < min_topics:
        found.append(f"only {topics} topics (need {min_topics})")
    if items < min_items:
        found.append(f"only {items} items in the window (need {min_items})")
    # `collect` may fail every source and still leave the previous window in the
    # database: the item count alone cannot tell a fresh run from a stale one.
    sources = payload.get("sources") or []
    now = int(time.time())
    fresh = [
        s
        for s in sources
        if s.get("status") == "healthy"
        and (
            (s.get("last_ok") and now - int(s["last_ok"]) <= max_age_hours * 3600)
            or (
                not s.get("last_ok")
                and isinstance(s.get("newest_age_hours"), (int, float))
                and float(s["newest_age_hours"]) <= max_age_hours
            )
        )
    ]
    if len(fresh) < min_fresh_sources:
        found.append(f"only {len(fresh)} sources fetched something in {max_age_hours}h")
    keys = {str(t.get("key")) for t in payload.get("topics") or []}
    picks = payload.get("picks") or []
    if len(picks) < 3:
        found.append(f"only {len(picks)} picks (need 3)")
    for pick in picks:
        if str(pick.get("topic_key")) not in keys:
            found.append(f"pick {pick.get('id')} points at a missing topic")
        if not str(pick.get("hook") or "").strip():
            found.append(f"pick {pick.get('id')} has no hook")
    if any(not str(t.get("fa") or "").strip() for t in payload.get("topics") or []):
        found.append("a topic has no Persian label")
    return found


def main() -> int:
    cfg = config.load()
    today = datetime.now(ZoneInfo(str(cfg.get("app.timezone", "Asia/Tehran")))).date()
    conn = database.init(cfg.db_path)
    try:
        payload = database.latest_digest(conn)
    finally:
        conn.close()
    found = problems(payload, today.isoformat())
    if found:
        print(json.dumps({"ok": False, "problems": found}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "date": payload["date"], "topics": len(payload["topics"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
