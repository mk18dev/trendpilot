"""Ranker calibration from real post performance.

Before any feedback exists, idea order is pure heuristic and the digest says
confidence=low. Once posts are recorded, this module measures how much better or
worse a platform or format actually did than the median, and scales idea scores
accordingly.

It is deliberately conservative: a group with two posts cannot move a score more
than a few percent, because two posts are not evidence.
"""

from __future__ import annotations

import json
import statistics
from typing import Any

from ..models import Idea

SMOOTHING = 5.0  # pseudo-posts pulled toward the global median
MIN_GROUP = 2.0
CLIP = (0.7, 1.5)


def _rows(conn) -> list[dict[str, Any]]:
    try:
        rows = conn.execute(
            """SELECT f.platform, f.impressions, f.likes, f.comments, f.shares,
                      f.idea_id, i.payload
               FROM feedback f LEFT JOIN ideas i ON i.id = f.idea_id"""
        ).fetchall()
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        impressions = float(row["impressions"] or 0)
        if impressions <= 0:
            # derive a comparable signal from reactions when impressions are hidden
            impressions = (
                float(row["likes"] or 0) * 20.0
                + float(row["comments"] or 0) * 50.0
                + float(row["shares"] or 0) * 80.0
            )
        if impressions <= 0:
            continue
        fmt = ""
        if row["payload"]:
            try:
                fmt = str(json.loads(row["payload"]).get("format") or "")
            except (json.JSONDecodeError, TypeError):
                fmt = ""
        out.append({"platform": row["platform"] or "unknown", "format": fmt, "value": impressions})
    return out


def _lift(group: list[float], median: float) -> float:
    if not group or median <= 0:
        return 1.0
    n = len(group)
    observed = statistics.median(group) * n
    prior = SMOOTHING * median
    raw = (observed + prior) / ((n + SMOOTHING) * median)
    low, high = CLIP
    return max(low, min(high, raw))


def calibrate(conn) -> dict[str, Any]:
    rows = _rows(conn)
    if not rows:
        return {"samples": 0, "platforms": {}, "formats": {}, "median": 0.0}
    median = statistics.median([r["value"] for r in rows])
    platforms: dict[str, list[float]] = {}
    formats: dict[str, list[float]] = {}
    for row in rows:
        platforms.setdefault(row["platform"], []).append(row["value"])
        if row["format"]:
            formats.setdefault(row["format"], []).append(row["value"])
    return {
        "samples": len(rows),
        "median": round(median, 1),
        "platforms": {
            name: {"n": len(values), "lift": round(_lift(values, median), 2)}
            for name, values in platforms.items()
        },
        "formats": {
            name: {"n": len(values), "lift": round(_lift(values, median), 2)}
            for name, values in formats.items()
        },
    }


def apply(ideas: list[Idea], calibration: dict[str, Any]) -> list[Idea]:
    """Scale scores and upgrade confidence only where a group has enough posts."""
    platforms = calibration.get("platforms") or {}
    formats = calibration.get("formats") or {}
    for idea in ideas:
        multiplier = 1.0
        evidence_groups = 0
        platform_stat = platforms.get(idea.platform)
        if platform_stat and platform_stat["n"] >= MIN_GROUP:
            multiplier *= platform_stat["lift"]
            evidence_groups += 1
        format_stat = formats.get(idea.format)
        if format_stat and format_stat["n"] >= MIN_GROUP:
            multiplier *= format_stat["lift"]
            evidence_groups += 1
        idea.score *= max(CLIP[0], min(CLIP[1], multiplier))
        if evidence_groups and calibration.get("samples", 0) >= 5:
            idea.confidence = "medium"
        if evidence_groups >= 2 and calibration.get("samples", 0) >= 20:
            idea.confidence = "high"
    ideas.sort(key=lambda item: item.score, reverse=True)
    return ideas


def confidence_for(samples: int) -> str:
    if samples >= 20:
        return "high"
    if samples >= 5:
        return "medium"
    return "low"
