"""GitHub trending repositories.

Free, keyless (60 requests/hour unauthenticated) and an honest proxy for what
developers are picking up right now. Stars act as the engagement metric.
Add GITHUB_TOKEN to raise the limit to 5000/hour; the collector uses it if set.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

from .. import http
from ..models import RawItem
from ..util import parse_iso
from .base import Collector, Context


class GitHubTrending(Collector):
    key = "github"
    kind = "code"
    platform = "github"
    label = "GitHub trending repositories"

    def targets(self, ctx: Context) -> list[str]:
        return ["search"]

    def fetch(self, ctx: Context) -> list[RawItem]:
        days = int(ctx.cfg.get("collectors.github.days", 14))
        minimum = int(ctx.cfg.get("collectors.github.min_stars", 40))
        per_page = int(ctx.cfg.get("collectors.github.limit", 25))
        since = (datetime.now(tz=UTC) - timedelta(days=days)).strftime("%Y-%m-%d")
        url = (
            "https://api.github.com/search/repositories"
            f"?q=pushed:>{since}+stars:>{minimum}&sort=stars&order=desc&per_page={per_page}"
        )
        headers = {"Accept": "application/vnd.github+json"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = http.json_get(url, headers=headers)
        out: list[RawItem] = []
        for repo in (payload or {}).get("items", []):
            full_name = repo.get("full_name") or ""
            if not full_name:
                continue
            description = repo.get("description") or ""
            topics = " ".join(repo.get("topics") or [])
            out.append(
                RawItem(
                    platform=self.platform,
                    external_id=str(repo.get("id")),
                    source_key=self.key,
                    text=f"{full_name}: {description} {topics}".strip(),
                    url=repo.get("html_url") or "",
                    author=(repo.get("owner") or {}).get("login") or "",
                    # pushed_at, not created_at: the story is "what developers
                    # are pushing now". A repo created two years ago and pushed
                    # today is today's signal; created_at made the feed look
                    # 112 days stale while still reporting "healthy".
                    created_at=parse_iso(repo.get("pushed_at") or repo.get("updated_at"))
                    or parse_iso(repo.get("created_at"))
                    or ctx.now,
                    engagement={
                        "votes": float(repo.get("stargazers_count") or 0),
                        "comments": float(repo.get("forks_count") or 0),
                    },
                    meta={"language": repo.get("language"), "topics": repo.get("topics") or []},
                )
            )
        return out
