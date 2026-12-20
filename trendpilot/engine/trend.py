"""Trend scoring: velocity vs. baseline, corroboration across sources, recency."""

from __future__ import annotations

import math
import re
import statistics
import time
from collections import defaultdict
from typing import Any

from ..config import Config
from ..models import Evidence, Topic
from ..util import short_hash, truncate
from .cluster import Cluster
from .topics import document_frequency, tokenize

AGE_FLOOR_HOURS = 1.0

# Words that two different AI repos or posts almost always share. They keep a
# cluster together only when paired with a specific term: on 2026-12-19 two
# unrelated GitHub repos ("hermes-agent" and "affaan-m/ECC") formed one topic
# because both tag lists carried "ai-agents" and "claude-code", and the cards
# about Hermes quoted ECC.
GENERIC_MATCH = {
    "ai",
    "agent",
    "agents",
    "ai-agent",
    "ai-agents",
    "anthropic",
    "chatgpt",
    "claude",
    "claude-code",
    "codex",
    "developer-tools",
    "gemini",
    "llm",
    "llms",
    "mcp",
    "openai",
    "productivity",
    "tool",
    "tools",
}


def item_velocity(item: dict[str, Any], now: int) -> float:
    """Engagement per hour, floored so a fresh post cannot divide by ~zero."""
    from ..models import RawItem

    raw = RawItem(
        platform=item["platform"],
        external_id=item["external_id"],
        source_key=item["source_key"],
        text=item["text"],
        created_at=int(item.get("created_at") or now),
        engagement=item.get("engagement") or {},
    )
    age = max(AGE_FLOOR_HOURS, raw.age_hours(now))
    return raw.engagement_value() / age


def platform_baselines(items: list[dict[str, Any]], now: int) -> dict[str, float]:
    """Median velocity per platform. Fallback 1.0 keeps first runs sane."""
    buckets: dict[str, list[float]] = defaultdict(list)
    for item in items:
        if item.get("created_at"):
            buckets[item["platform"]].append(item_velocity(item, now))
    out = {}
    for platform, values in buckets.items():
        positive = [v for v in values if v > 0]
        out[platform] = statistics.median(positive) if positive else 1.0
    return out


def _niche_match(cfg: Config, terms: list[str], text: str) -> tuple[str, float]:
    """Whole-word match, not substring.

    Substring matching is how "ai" ends up matching "said" and "email" and every
    topic gets labelled ai. A keyword counts if it is one of the topic's label
    terms, or if it appears as a whole word anywhere in the sampled posts.
    """
    term_set = set(terms)
    lowered = text.lower()
    best, weight = "general", 0.0
    for niche, raw_weight in cfg.section("niches").items():
        keywords = cfg.get(f"niche_keywords.{niche}", []) or []
        hits = 0
        for keyword in keywords:
            probe = str(keyword).lower().strip()
            if not probe:
                continue
            if " " in probe:
                hits += 1 if probe in lowered else 0
            elif probe in term_set or re.search(
                rf"(?<![\w\u0600-\u06FF]){re.escape(probe)}(?![\w\u0600-\u06FF])", lowered
            ):
                hits += 1
        if hits:
            score = float(raw_weight) * min(1.0, 0.4 + 0.2 * hits)
            if score > weight:
                best, weight = niche, score
    return best, weight


def _stem(token: str) -> str:
    """Cheap 5-char prefix so sabotage/sabotaging compare equal."""
    return token[:5]


def _signature(text: str) -> set[str]:
    return {_stem(token) for token in tokenize(text) if len(token) >= 4}


def _evidence(
    candidates: list[tuple[float, dict[str, Any]]],
    now: int,
    limit: int = 4,
    *,
    rare_stems: set[str] | None = None,
    require: set[str] | None = None,
) -> list[Evidence]:
    """Top stories, skipping near-duplicates of one another.

    A news event covered by six outlets is one story, not six pieces of evidence.
    Two headlines are the same story when their token sets overlap heavily, or
    when they share a distinctive (rare) term plus at least one other word. The
    second rule is what catches "Anthropic denies sabotage" and "Anthropic seen
    sabotaging" without merging unrelated Anthropic coverage.
    """
    if require:
        # Evidence must share at least two content terms with the topic and at
        # least one of them must be specific, not a generic AI tag. The old
        # fallback accepted a single shared word ("tidy") and attached an
        # unrelated arXiv paper to a Paul Graham tweet on 2026-12-19; another
        # topic took a Qwen benchmark review as evidence for Swarmholler.
        scored: list[tuple[tuple[int, int], tuple[float, dict[str, Any]]]] = []
        for pair in candidates:
            tokens = set(tokenize(pair[1].get("text", "")))
            shared = tokens & require
            scored.append(((len(shared), len(shared - GENERIC_MATCH)), pair))
        kept = [pair for (total, specific), pair in scored if total >= 2 and specific >= 1]
        if kept:
            candidates = kept
        elif scored:
            candidates = [max(scored, key=lambda item: item[0])[1]]
    rare_stems = rare_stems or set()
    seen: list[set[str]] = []
    unique: list[tuple[float, dict[str, Any]]] = []
    for velocity, item in candidates:
        signature = _signature(item.get("text", ""))
        duplicate = False
        for previous in seen:
            shared = signature & previous
            if len(shared) / max(1, len(signature | previous)) >= 0.5:
                duplicate = True
                break
            overlap = len(shared) / max(1, min(len(signature), len(previous)))
            # 0.4 merged two different posts that only shared a rare name plus
            # one filler word; a real rewrite overlaps half of the shorter text.
            if len(shared) >= 2 and overlap >= 0.5 and shared & rare_stems:
                duplicate = True
                break
        if duplicate:
            continue
        seen.append(signature)
        unique.append((velocity, item))

    # One story told by reddit, x and an rss feed is corroborated; three reddit
    # posts are one platform repeating itself. The score already rewards
    # cross-platform clusters, and the app only calls evidence "high" with three
    # items on two platforms, so the first pick of each platform has to come
    # before a second item from a platform already represented.
    first_per_platform: dict[str, tuple[float, dict[str, Any]]] = {}
    rest: list[tuple[float, dict[str, Any]]] = []
    for pair in unique:
        platform = str(pair[1].get("platform") or "")
        if platform not in first_per_platform:
            first_per_platform[platform] = pair
        else:
            rest.append(pair)
    ordered = list(first_per_platform.values()) + rest

    chosen: list[Evidence] = []
    for velocity, item in ordered[:limit]:
        chosen.append(
            Evidence(
                platform=item["platform"],
                author=item.get("author") or "",
                url=item.get("url") or "",
                title=truncate(item.get("text", ""), 110),
                engagement=velocity,
                age_hours=max(0.0, (now - int(item.get("created_at") or now)) / 3600.0),
                excerpt=truncate(item.get("text", ""), 700),
                created_at=int(item.get("created_at") or 0),
            )
        )
    return chosen


def _headline_label(evidence: list[Evidence]) -> str:
    """A readable topic name taken from the best story, or "" if unusable.

    ``meta · muse · bots`` reads like a search query, not like a topic. The
    strongest story's headline is already a phrase a human wrote, so it beats
    any set of keywords -- as long as it is long enough to say something and
    short enough to sit in a heading. Publisher suffixes (" - The Verge") and
    wrapping quotes are dropped; a hard cut lands on a word boundary.
    """
    for entry in evidence:
        text = " ".join((entry.title or "").split())
        # "owner/repo: a list of..." is a GitHub item, and the repo name is the
        # topic; the description is not a headline and used to be cut mid-word.
        repo = re.match(r"^([\w.-]+/[\w.-]+):\s+", text)
        if repo:
            text = repo.group(1).split("/")[-1]
        elif len(text) > 72:
            text = text[:72].rsplit(" ", 1)[0]
            # " - Publisher" / " — developers": the source appends its own name.
            tail = re.sub(r"^.*\s+[-–—]\s+", "", text)
            if text is not tail and len(tail) <= 24:
                text = re.sub(r"\s+[-–—]\s+[^-–—]*$", "", text)
            text = re.sub(r"^(?:The|A|An)\s+", "", text)
        text = text.rstrip(" ,.;:،؛-–—")
        for left, right in (("“", "”"), ("‘", "’"), ("«", "»"), ('"', '"'), ("'", "'")):
            if text.startswith(left) and text.endswith(right) and len(text) > 2:
                text = text[1:-1].strip()
        if len(text) < 12:
            continue
        return text
    return ""


def score_clusters(
    clusters: list[Cluster],
    items: list[dict[str, Any]],
    cfg: Config,
    *,
    now: int | None = None,
) -> list[Topic]:
    now = now or int(time.time())
    baselines = platform_baselines(items, now)
    exponent = float(cfg.get("ranking.velocity_exponent", 0.6))
    platform_bonus = float(cfg.get("ranking.platform_bonus", 1.0))
    half_life = float(cfg.get("ranking.recency_half_life_hours", 18.0))
    niche_floor = float(cfg.get("ranking.niche_floor", 0.5))
    exploration = float(cfg.get("app.niche_exploration", 0.15))
    # Audience weight: a platform the user publishes on counts more than a wire
    # feed. Blending the best platform with the mean keeps a cluster that spans
    # Reddit and X from being dragged down to the news-only level.
    weights = {
        str(key).lower(): float(value)
        for key, value in (cfg.get("ranking.platform_weights", {}) or {}).items()
        if isinstance(value, (int, float))
    }

    topics: list[Topic] = []
    docs = [set(tokenize(item.get("text", ""))) for item in items]
    df = document_frequency(docs)
    total_docs = max(1, len(docs))
    rare_cut = max(2, int(total_docs * 0.02))
    rare_stems = {_stem(term) for term, count in df.items() if count <= rare_cut and len(term) >= 5}
    for cluster in clusters:
        velocities = [(item_velocity(item, now), item) for item in cluster.items]
        velocities.sort(key=lambda pair: pair[0], reverse=True)
        top = velocities[:3]
        if not top:
            continue
        velocity = sum(v for v, _ in top) / len(top)
        platforms = sorted({item["platform"] for item in cluster.items})
        sources = len({item["source_key"] for item in cluster.items})
        ref = statistics.mean(baselines.get(p, 1.0) for p in platforms)
        # 1 + lift keeps sources without a public engagement number (RSS, News)
        # rankable instead of scoring every one of them exactly zero.
        ratio = 1.0 + velocity / max(ref, 1.0)

        newest = max(int(item.get("created_at") or 0) for item in cluster.items)
        newest_age = max(0.0, (now - newest) / 3600.0)
        recency = 0.5 ** (newest_age / max(half_life, 1.0))
        corroboration = len(platforms) ** 0.5
        present = [weights.get(p, 1.0) for p in platforms]
        audience = 0.6 * max(present) + 0.4 * (sum(present) / len(present))

        # Label terms: count inside the cluster weighted by rarity in the corpus.
        # Raw counts promote connectors ("against", "report") that say nothing.
        # Two-post clusters keep singletons; stems are deduped so
        # sabotage/sabotaging do not both appear in one label.
        min_count = 1 if cluster.cardinality <= 2 else 2
        weighted = []
        for term, count in cluster.terms.items():
            if count < min_count:
                continue
            idf = math.log((1 + total_docs) / (1 + df.get(term, 1))) + 1.0
            weighted.append((term, count * idf))
        weighted.sort(key=lambda pair: pair[1], reverse=True)
        terms = []
        used_stems: set[str] = set()
        for term, _ in weighted:
            stem = _stem(term)
            if stem in used_stems:
                continue
            used_stems.add(stem)
            terms.append(term)
            if len(terms) >= 8:
                break
        if len(terms) < 2:
            # A one-word label ("domain") cannot be judged and makes evidence
            # matching accept anything containing that word; keep the runner-up.
            for term, _ in sorted(
                (
                    (t, c * (math.log((1 + total_docs) / (1 + df.get(t, 1))) + 1.0))
                    for t, c in cluster.terms.items()
                    if _stem(t) not in used_stems
                ),
                key=lambda pair: pair[1],
                reverse=True,
            )[:1]:
                terms.append(term)
                used_stems.add(_stem(term))
        sample_text = " ".join(item.get("text", "")[:400] for item in cluster.items[:5])
        niche, niche_weight = _niche_match(cfg, terms, sample_text)
        niche_factor = niche_floor + niche_weight
        if niche_weight == 0.0:
            niche_factor *= 1.0 + exploration

        raw = (
            (ratio**exponent)
            * (1.0 + platform_bonus * corroboration)
            * recency
            * niche_factor
            * audience
        )
        # Soft saturation instead of a hard 100 cap: several hot topics used to
        # tie at exactly 100 and the order became meaningless.
        score = 100.0 * raw / (raw + 12.0)

        # Twelve candidates, not eight: dedupe and the one-per-platform pass can
        # spend several of them on the same story, and three real sources is the
        # bar for calling evidence confident. Six are kept rather than four
        # because the digest quotes a different sentence on every card: a topic
        # with four kept rows had three sentences to cite and could not fill its
        # angle set without repeating one of them.
        evidence = _evidence(
            velocities[:16],
            now,
            limit=int(cfg.get("digest.evidence_per_topic", 6)),
            rare_stems=rare_stems,
            require=set(terms[:3]),
        )
        label_terms = terms[:3] or tokenize(sample_text)[:3] or ["topic"]
        label = _headline_label(evidence) or " · ".join(label_terms)
        topics.append(
            Topic(
                key=short_hash("|".join(sorted(label_terms))),
                label=label,
                keywords=terms,
                platforms=platforms,
                post_count=cluster.cardinality,
                sources=sources,
                velocity=velocity,
                baseline=ref,
                score=score,
                niche=niche,
                evidence=evidence,
                first_seen=min(int(i.get("created_at") or now) for i in cluster.items),
                last_seen=newest,
                lift=ratio,
            )
        )

    topics.sort(key=lambda t: t.score, reverse=True)
    return topics
