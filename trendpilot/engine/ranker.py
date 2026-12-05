"""Ranker calibration from real post performance.

Before any feedback exists, idea order is pure heuristic and the digest says
confidence=low. Once posts are recorded, this module measures how much better or
worse a platform or format actually did than the median, and scales idea scores
accordingly.

What "did better" means here: **engagement rate**, not raw impressions. A post
with 40k impressions and 20 likes is worse than one with 4k impressions and 15
likes, and comparing raw reach across platforms mostly compares audience size.
Reach is still reported, as a separate prediction, because it is what the user
sees in the platform's own analytics.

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
MIN_RATE_GROUP = 2.0
CLIP = (0.7, 1.5)
# A rating is a weaker signal than a real post: shrink it hard.
RATING_MIN_N = 4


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
        reactions = (
            float(row["likes"] or 0) + float(row["comments"] or 0) + float(row["shares"] or 0)
        )
        fmt = ""
        if row["payload"]:
            try:
                fmt = str(json.loads(row["payload"]).get("format") or "")
            except (json.JSONDecodeError, TypeError):
                fmt = ""
        if impressions > 0:
            rate = (
                float(row["likes"] or 0)
                + 2.0 * float(row["comments"] or 0)
                + 3.0 * float(row["shares"] or 0)
            ) / impressions
            out.append(
                {
                    "platform": row["platform"] or "unknown",
                    "format": fmt,
                    "reach": impressions,
                    "rate": rate,
                }
            )
        elif reactions > 0:
            # Impressions are hidden on some platforms; derive a comparable
            # reach from reactions only, and leave the rate out.
            reach = (
                float(row["likes"] or 0) * 20.0
                + float(row["comments"] or 0) * 50.0
                + float(row["shares"] or 0) * 80.0
            )
            out.append(
                {
                    "platform": row["platform"] or "unknown",
                    "format": fmt,
                    "reach": reach,
                    "rate": None,
                }
            )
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
        return {
            "samples": 0,
            "median": 0.0,
            "median_rate": 0.0,
            "platforms": {},
            "formats": {},
            "metric": "engagement_rate",
        }
    reach_median = statistics.median([r["reach"] for r in rows])
    rates = [r["rate"] for r in rows if r["rate"] is not None]
    rate_median = statistics.median(rates) if rates else 0.0
    # Zero engagement on every row is not a rate signal; it usually means the
    # operator recorded impressions only. Fall back to reach instead of telling
    # every platform it is exactly average.
    use_rates = rate_median > 0

    platforms: dict[str, list[dict[str, Any]]] = {}
    formats: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        platforms.setdefault(row["platform"], []).append(row)
        if row["format"]:
            formats.setdefault(row["format"], []).append(row)

    def group(rows_in: list[dict[str, Any]]) -> dict[str, Any]:
        group_rates = [r["rate"] for r in rows_in if r["rate"] is not None]
        rate_lift = _lift(group_rates, rate_median) if group_rates else 1.0
        reach_lift = _lift([r["reach"] for r in rows_in], reach_median)
        prefers_rate = use_rates and len(group_rates) >= MIN_RATE_GROUP
        return {
            "n": len(rows_in),
            "n_rates": len(group_rates),
            "lift": round(rate_lift if prefers_rate else reach_lift, 2),
            "rate_lift": round(rate_lift, 2),
            "reach_lift": round(reach_lift, 2),
            "median_rate": round(statistics.median(group_rates), 4) if group_rates else None,
            "median_reach": round(statistics.median([r["reach"] for r in rows_in]), 1),
        }

    return {
        "samples": len(rows),
        "metric": "engagement_rate" if use_rates else "reach",
        "median": round(reach_median, 1),
        "median_rate": round(rate_median, 4),
        "platforms": {name: group(values) for name, values in platforms.items()},
        "formats": {name: group(values) for name, values in formats.items()},
    }


def apply(
    ideas: list[Idea],
    calibration: dict[str, Any],
    ratings: dict[str, Any] | None = None,
) -> list[Idea]:
    """Scale scores and upgrade confidence only where a group has enough posts."""
    platforms = calibration.get("platforms") or {}
    formats = calibration.get("formats") or {}
    ratings = ratings or {}
    rating_formats = ratings.get("formats") or {}
    samples = int(calibration.get("samples") or 0)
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
        rating_stat = rating_formats.get(idea.format)
        if rating_stat and int(rating_stat.get("n") or 0) >= RATING_MIN_N:
            # A thumb is not a post: at most ±10% of score, always shrunk.
            multiplier *= 1.0 + 0.1 * float(rating_stat.get("preference") or 0.0)
        idea.score *= max(CLIP[0], min(CLIP[1], multiplier))

        if platform_stat and platform_stat.get("median_reach"):
            predicted = {
                "reach": int(round(platform_stat["median_reach"] * platform_stat["reach_lift"])),
                "source": "own_posts",
                "samples": platform_stat["n"],
            }
            if platform_stat.get("median_rate"):
                predicted["rate"] = round(
                    float(platform_stat["median_rate"]) * platform_stat["rate_lift"], 4
                )
            idea.predicted = predicted

        if evidence_groups and samples >= 5:
            idea.confidence = "medium"
        if evidence_groups >= 2 and samples >= 20:
            idea.confidence = "high"
    ideas.sort(key=lambda item: item.score, reverse=True)
    return ideas


def confidence_for(samples: int) -> str:
    if samples >= 20:
        return "high"
    if samples >= 5:
        return "medium"
    return "low"
