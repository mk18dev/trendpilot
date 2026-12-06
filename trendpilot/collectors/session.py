"""Session-gated platforms: X, Instagram, LinkedIn.

These three block datacenter IPs and unauthenticated reads. The collector does
not scrape anything itself; it only queues jobs. A `runner` on the user's own
machine (residential IP + a logged-in browser profile) picks them up and posts
raw results back to /api/jobs/<id>/result.

That split is what makes a zero-budget deployment honest: the cloud part keeps
working when the home machine sleeps, and the fragile part never touches the
VPS IP.
"""

from __future__ import annotations

import json
import time
from typing import Any

from ..models import RawItem
from ..util import short_hash
from .base import Collector, Context


def queue_job(conn, platform: str, target: str, kind: str) -> int:
    now = int(time.time())
    cur = conn.execute(
        """INSERT INTO jobs(platform, target, status, payload, created_at, updated_at)
           VALUES(?,?,'queued',?,?,?)""",
        (platform, target, json.dumps({"kind": kind}), now, now),
    )
    return int(cur.lastrowid or 0)


def fresh_job(conn, platform: str, target: str, max_age_hours: int) -> bool:
    since = int(time.time()) - max_age_hours * 3600
    row = conn.execute(
        """SELECT 1 FROM jobs WHERE platform=? AND target=? AND created_at>=?
           AND status IN ('queued','running','done') LIMIT 1""",
        (platform, target, since),
    ).fetchone()
    return row is not None


class _SessionCollector(Collector):
    needs_session = True
    max_age_hours = 3
    kind_label = "posts"

    def targets(self, ctx: Context) -> list[str]:
        return list(ctx.cfg.get(f"collectors.{self.key}.targets", []))

    def fetch(self, ctx: Context) -> list[RawItem]:
        conn = getattr(ctx, "conn", None)
        if conn is None:
            return []
        queued = 0
        for target in self.targets(ctx):
            if fresh_job(conn, self.platform, target, self.max_age_hours):
                continue
            queue_job(conn, self.platform, target, self.kind_label)
            queued += 1
        if queued:
            ctx.log(f"{self.key}: queued {queued} job(s) for the home runner")
        # results arrive asynchronously through /api/jobs/<id>/result
        return []


class XSession(_SessionCollector):
    key = "x"
    kind = "social"
    platform = "x"
    label = "X / Twitter (home session)"
    max_age_hours = 2


class InstagramSession(_SessionCollector):
    key = "instagram"
    kind = "social"
    platform = "instagram"
    label = "Instagram (home session)"
    max_age_hours = 4


class LinkedInSession(_SessionCollector):
    key = "linkedin"
    kind = "social"
    platform = "linkedin"
    label = "LinkedIn (home session, low rate)"
    max_age_hours = 8


def rows_to_items(platform: str, source_key: str, rows: list[dict[str, Any]]) -> list[RawItem]:
    """Convert runner payload rows into RawItem objects defensively."""
    out: list[RawItem] = []
    for row in rows or []:
        text = (row.get("text") or "").strip()
        if not text:
            continue
        out.append(
            RawItem(
                platform=platform,
                # Two different posts with neither id nor url both got "", and
                # the dedupe key then merged them into one. A content hash is a
                # stable identity for the same post across runs.
                external_id=str(row.get("id") or row.get("url") or short_hash(text)),
                source_key=source_key,
                text=text[:4000],
                url=row.get("url") or "",
                author=row.get("author") or "",
                created_at=int(row.get("created_at") or 0),
                engagement={
                    "likes": float(row.get("likes") or 0),
                    "comments": float(row.get("comments") or 0),
                    "shares": float(row.get("shares") or 0),
                    "views": float(row.get("views") or 0),
                },
                meta={"via": "home-runner"},
            )
        )
    return out
