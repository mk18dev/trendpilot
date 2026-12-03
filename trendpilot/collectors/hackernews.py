"""Hacker News top stories.

Primary path is the official Firebase API. Where that host is unreachable (some
national networks reset it), we fall back to the plain RSS feed on
news.ycombinator.com, which carries points and comment counts in its description.
"""

from __future__ import annotations

import re

from .. import http
from ..models import RawItem
from ..util import truncate
from .base import Collector, Context
from .feeds import parse_feed

POINTS = re.compile(r"Points:\s*(\d+)")
COMMENTS = re.compile(r"#\s*Comments:\s*(\d+)")


def parse_hn_rss(xml_text: str, limit: int = 30) -> list[RawItem]:
    out: list[RawItem] = []
    for entry in parse_feed(xml_text)[:limit]:
        title = entry.get("title") or ""
        if not title:
            continue
        summary = entry.get("summary") or ""
        points = POINTS.search(summary)
        comments = COMMENTS.search(summary)
        out.append(
            RawItem(
                platform="hackernews",
                external_id=entry.get("guid") or entry.get("link") or title,
                source_key="hackernews",
                text=truncate(title, 300),
                url=entry.get("link") or "",
                author=(entry.get("author") or "hn").split("@")[0],
                created_at=entry.get("created_at") or 0,
                engagement={
                    "votes": float(points.group(1)) if points else 0.0,
                    "comments": float(comments.group(1)) if comments else 0.0,
                },
                meta={"via": "rss"},
            )
        )
    return out


class HackerNews(Collector):
    key = "hackernews"
    kind = "social"
    platform = "hackernews"
    label = "Hacker News front page (API, RSS fallback)"

    def targets(self, ctx: Context) -> list[str]:
        return ["top"]

    def fetch(self, ctx: Context) -> list[RawItem]:
        limit = int(ctx.cfg.get("collectors.hackernews.limit", 30))
        try:
            return self._via_api(ctx, limit)
        except Exception as exc:
            ctx.log(f"hackernews: api unavailable ({exc}); trying RSS")
            return parse_hn_rss(http.text("https://news.ycombinator.com/rss"), limit)

    def _via_api(self, ctx: Context, limit: int) -> list[RawItem]:
        base = "https://hacker-news.firebaseio.com/v0"
        ids = http.json_get(f"{base}/topstories.json") or []
        out: list[RawItem] = []
        for story_id in list(ids)[:limit]:
            try:
                story = http.json_get(f"{base}/item/{story_id}.json") or {}
            except Exception:
                continue
            title = story.get("title")
            if not title:
                continue
            out.append(
                RawItem(
                    platform=self.platform,
                    external_id=str(story_id),
                    source_key=self.key,
                    text=title,
                    url=story.get("url") or f"https://news.ycombinator.com/item?id={story_id}",
                    author=story.get("by") or "hn",
                    created_at=int(story.get("time") or 0),
                    engagement={
                        "votes": float(story.get("score") or 0),
                        "comments": float(story.get("descendants") or 0),
                    },
                    meta={"hn_url": f"https://news.ycombinator.com/item?id={story_id}"},
                )
            )
        return out
