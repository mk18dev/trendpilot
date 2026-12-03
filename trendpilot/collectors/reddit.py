"""Reddit listings through the public JSON API, with a keyless fallback.

Reddit now answers logged-out JSON requests with a JavaScript challenge on many
networks. Arctic Shift keeps a public, searchable mirror of Reddit posts and
needs no key, so it is the second route instead of dropping the source.
"""

from __future__ import annotations

import time
from typing import Any

from .. import http
from ..models import RawItem
from .base import Collector, Context

ARCTIC = "https://arctic-shift.photon-reddit.com/api/posts/search"


def _item(platform: str, key: str, sub: str, data: dict[str, Any]) -> RawItem | None:
    title = (data.get("title") or "").strip()
    if not title or data.get("stickied"):
        return None
    permalink = data.get("permalink") or ""
    return RawItem(
        platform=platform,
        external_id=data.get("name") or data.get("id") or "",
        source_key=key,
        text=f"{title}\n{data.get('selftext') or ''}".strip(),
        url="https://www.reddit.com" + permalink if permalink.startswith("/") else permalink,
        author=data.get("author") or f"r/{sub}",
        created_at=int(data.get("created_utc") or 0),
        engagement={
            "votes": float(data.get("score") or 0),
            "comments": float(data.get("num_comments") or 0),
        },
        meta={"subreddit": sub, "ratio": data.get("upvote_ratio")},
    )


class Reddit(Collector):
    key = "reddit"
    kind = "social"
    platform = "reddit"
    label = "Reddit subreddit listings (JSON + Arctic Shift fallback)"

    def targets(self, ctx: Context) -> list[str]:
        return list(ctx.cfg.get("collectors.reddit.subreddits", []))

    def _direct(self, ctx: Context, sub: str, limit: int) -> list[RawItem]:
        sort = ctx.cfg.get("collectors.reddit.sort", "top")
        window = ctx.cfg.get("collectors.reddit.window", "day")
        url = f"https://www.reddit.com/r/{sub}/{sort}.json?limit={limit}&t={window}"
        payload = http.json_get(url)
        children = (payload or {}).get("data", {}).get("children", [])
        out = [_item(self.platform, self.key, sub, child.get("data", {})) for child in children]
        return [item for item in out if item]

    def _arctic(self, ctx: Context, sub: str, limit: int) -> list[RawItem]:
        base = str(ctx.cfg.get("collectors.reddit.fallback_api", ARCTIC)).rstrip("/")
        url = f"{base}?subreddit={http.quote(sub)}&sort=desc&limit={limit}"
        # The mirror answers 422/429 under load and the same request succeeds a
        # second later, so one retry is worth it before reporting a dead source.
        last: Exception | None = None
        for attempt in range(2):
            try:
                payload = http.json_get(url)
                break
            except Exception as exc:
                last = exc
                if attempt == 0:
                    time.sleep(1.5)
        else:
            raise last if last else RuntimeError("arctic shift failed")
        rows = (payload or {}).get("data", []) if isinstance(payload, dict) else []
        out = [_item(self.platform, self.key, sub, row) for row in rows]
        return [item for item in out if item]

    def fetch(self, ctx: Context) -> list[RawItem]:
        limit = int(ctx.cfg.get("collectors.reddit.limit", 25))
        out: list[RawItem] = []
        for sub in self.targets(ctx):
            try:
                items = self._direct(ctx, sub, limit)
            except Exception as direct_exc:
                try:
                    items = self._arctic(ctx, sub, limit)
                except Exception as fallback_exc:
                    ctx.error(f"reddit: r/{sub}: {direct_exc} / {fallback_exc}")
                    continue
                if not items:
                    ctx.error(f"reddit: r/{sub}: empty fallback ({direct_exc})")
            out.extend(items)
        return out
