"""Shared data shapes. Plain dataclasses: no pydantic, no runtime deps."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def _iso(epoch: int) -> str:
    """UTC timestamp the browser can parse; 0 means the source gave no date."""
    if not epoch:
        return ""
    return datetime.fromtimestamp(int(epoch), tz=UTC).isoformat(timespec="seconds")


@dataclass
class RawItem:
    """One normalized post / article / video harvested from any source."""

    platform: str
    external_id: str
    source_key: str
    text: str
    url: str = ""
    author: str = ""
    created_at: int = 0
    engagement: dict[str, float] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def engagement_value(self) -> float:
        """A single comparable number per platform.

        Views dominate on Telegram/YouTube, votes+comments on Reddit/HN.
        Weights are deliberately simple and documented in README.
        """
        e = self.engagement or {}
        return float(
            e.get("views", 0)
            + 3.0 * e.get("likes", 0)
            + 4.0 * e.get("comments", 0)
            + 5.0 * e.get("shares", 0)
            + 1.0 * e.get("votes", 0)
            + 0.5 * e.get("traffic", 0)
        )

    def age_hours(self, now: int | None = None) -> float:
        now = now or int(time.time())
        return max(0.0, (now - self.created_at) / 3600.0)


@dataclass
class Evidence:
    platform: str
    author: str
    url: str
    title: str
    engagement: float
    age_hours: float
    # The post's own words, not a paraphrase: a reader must be able to check the
    # claim against the sentence it came from. Empty when the collector only
    # stored a headline.
    excerpt: str = ""
    created_at: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "author": self.author,
            "url": self.url,
            "title": self.title,
            "engagement": round(self.engagement, 1),
            "age_hours": round(self.age_hours, 1),
            # 240 characters usually held a single sentence, so a topic's
            # thirteen cards could only quote one or two distinct sentences
            # between them (94 cards shipped with 7 quotes on 2026-12-14). The
            # card still shows one sentence; the longer excerpt is what gives
            # each card its own.
            "excerpt": " ".join((self.excerpt or "").split())[:600],
            "published_at": _iso(self.created_at),
        }


@dataclass
class Topic:
    key: str
    label: str
    keywords: list[str]
    platforms: list[str]
    post_count: int
    sources: int
    velocity: float
    baseline: float
    score: float
    niche: str
    evidence: list[Evidence]
    first_seen: int
    last_seen: int
    lift: float = 1.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "keywords": self.keywords,
            "platforms": self.platforms,
            "post_count": self.post_count,
            "sources": self.sources,
            "velocity": round(self.velocity, 2),
            "baseline": round(self.baseline, 2),
            "lift": round(self.lift, 2),
            "score": round(self.score, 1),
            "niche": self.niche,
            "evidence": [e.as_dict() for e in self.evidence],
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


@dataclass
class Idea:
    topic_key: str
    topic_label: str
    platform: str
    format: str
    hook: str
    angle: str
    why: str
    score: float
    confidence: str
    language: str = "fa"
    title: str = ""
    predicted: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        out = {
            "topic_key": self.topic_key,
            "topic": self.topic_label,
            "title": self.title,
            "platform": self.platform,
            "format": self.format,
            "hook": self.hook,
            "angle": self.angle,
            "why": self.why,
            "score": round(self.score, 1),
            "confidence": self.confidence,
            "language": self.language,
        }
        if self.predicted:
            out["predicted"] = self.predicted
        return out
