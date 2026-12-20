"""Pipeline: collect -> cluster -> score -> ideas -> digest."""

from __future__ import annotations

import json
import re
import sys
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
from .util import short_hash, to_fa_digits

Logger = Callable[[str], None]

# A digest needs four named, citable topics to be worth publishing; keep in step
# with scripts/check_digest.py and the smoke gates. 2026-12-20 was a Sunday with
# only four stories that carried a quotable sentence; three padded topics were
# worse than a thin honest digest.
MIN_TOPICS = 4

# A quote has to be a sentence a reader can weigh. A Google Trends row's whole
# text can be nine characters ("gio lopez"); citing one made 13 cards on
# 2026-12-13 claim a quote that said nothing. Keep this bar in step with
# MIN_QUOTE in web/scripts/expand-ideas.mjs, which fills and judges the same
# field.
MIN_QUOTE = 40

# A length bar alone still lets a repository description through: "owner/repo:
# Fair-code ... ai ai-agent anthropic claude ..." is 166 characters of tags and
# cites nothing a reader can weigh. Prose is measured by stop words instead, and
# a repo header is refused outright. Keep in step with isProse in
# web/scripts/expand-ideas.mjs.
QUOTE_STOP = frozenset(
    """the a an of to and in is are for that this with on as it its you your we our i my
    not but or by from at be was were has have had will would can could about after
    before more than when what which who how why if then they their he she them us been
    do does did so up out all just one no now new only also get got into over because
    while where there here these those his her him me said says""".split()  # noqa: SIM905
)
# Split after sentence punctuation, including a closing quote before the space:
# `...should I use?" awesome ...` is two parts (sentence, then tag list), not one.
_SENTENCE_END = re.compile(r'(?<=[.!?…])(?=["\'»)]\s)|(?<=[.!?…])(?=\s)')
_REPO_HEADER = re.compile(r"^[\w.-]+/[\w.-]+:")


def is_prose(text: str) -> bool:
    """True when the text is a sentence worth quoting, not a list of tags."""
    text = " ".join((text or "").split())
    # A repository description after its `owner/repo:` header can be a real
    # sentence ("The definitive list that answers..."). Strip the header and
    # judge the description; a pure tag list is still refused below.
    text = _REPO_HEADER.sub("", text).strip()
    if len(text) < MIN_QUOTE:
        return False
    words = re.findall(r"[A-Za-z][A-Za-z0-9''_\-]*", text)
    if len(words) < 6:
        return False
    # Three hyphenated tokens in a row is a GitHub topic list ("ai-agents
    # claude-code hermes-agent"), not prose.
    if len(words) > 10 and sum("-" in word for word in words) >= 3:
        return False
    stop = sum(word.lower() in QUOTE_STOP for word in words) / len(words)
    # A tag list ("awesome awesome-list python python-frameworks ...") has no
    # function words at all, however short it is.
    if stop < 0.1:
        return False
    # Long and stop-word-poor is a keyword list; short titles are fine without
    # one, so the length test only applies once the list is clearly a list.
    return not (len(words) > 18 and stop < 0.12)


def quote_sentences(text: str) -> list[str]:
    """Split a post into sentences that pass the prose bar."""
    sentences = [part.strip().lstrip("\"'»").strip() for part in _SENTENCE_END.split(text or "")]
    return [sentence for sentence in sentences if is_prose(sentence)]


def _row_dict(row: Any) -> dict[str, Any]:
    """Evidence as a dict, whether the collector kept an object or a mapping."""
    if isinstance(row, dict):
        return row
    to_dict = getattr(row, "as_dict", None)
    if callable(to_dict):
        return to_dict()
    return {
        "url": getattr(row, "url", ""),
        "platform": getattr(row, "platform", ""),
        "title": getattr(row, "title", ""),
        "excerpt": getattr(row, "excerpt", ""),
        "published_at": getattr(row, "published_at", None) or getattr(row, "created_at", None),
        "engagement": getattr(row, "engagement", 0),
    }


def _quote_pool(topic: Any) -> list[tuple[dict[str, Any], str]]:
    """Every (post, sentence) pair a topic can cite, strongest post first."""
    rows = [row for row in (getattr(topic, "evidence", None) or []) if getattr(row, "url", "")]
    rows.sort(key=lambda row: getattr(row, "engagement", 0) or 0, reverse=True)
    pool: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    for row in rows:
        for sentence in quote_sentences(getattr(row, "excerpt", "") or ""):
            # Two posts can republish the same sentence; a card must not claim
            # a distinct quote that is the identical string.
            key = " ".join(sentence.lower().split())
            if key in seen:
                continue
            seen.add(key)
            pool.append((_row_dict(row), sentence))
    return pool


def cap_to_quotes(
    payloads: list[dict[str, Any]], pools: dict[str, list[tuple[dict[str, Any], str]]]
) -> list[dict[str, Any]]:
    """One card per sentence: a topic cannot publish more cards than it can cite.

    The gate that gives every card a citation still let a topic with one
    quotable sentence carry thirteen cards: the pool was consumed in order and
    then wrapped, so thirteen cards quoted the same sentence. The page said
    "80 cards, 80 citations" while only 23 sentences were behind them. A card
    that would have to repeat a sentence another card already claims is dropped
    instead of being padded with someone else's words. Order is preserved, so
    the cards that survive are the highest-ranked ones.
    """
    kept: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for payload in payloads:
        key = str(payload.get("topic_key") or "")
        limit = len(pools.get(key) or [])
        if limit and used.get(key, 0) >= limit:
            continue
        used[key] = used.get(key, 0) + 1
        kept.append(payload)
    return kept


def _noop(_: str) -> None:
    pass


def _latin_share(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for ch in letters if "a" <= ch.lower() <= "z") / len(letters)


def _clip(text: str, limit: int) -> str:
    """Cut at a word boundary without leaving an unbalanced quote behind.

    A model title like ``چرا کروم کلیدش را عوض کرد؟ «Google rushed to replace
    the P-256 key`` fits 68 chars only after the guillemet, so the naive
    truncation published a heading that opened a quote and never closed it.
    """
    text = " ".join(text.split())
    for opener, closer in (("«", "»"), ("(", ")")):
        if text.count(opener) > text.count(closer):
            text = text[: text.rfind(opener)]
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0]
    return re.sub(r"[ ،؛:—–\-…«(]+$", "", text)


QUOTED = re.compile(r"«[^»]{0,160}»|\([^)]{0,160}\)")


def _drop_quoted_english(text: str) -> str:
    """Remove a quoted Latin headline before the label is measured.

    The structural template hooks read ``اگر می‌خواهی از موج «AI boom is
    pricing us out of…» ...``: the Persian scaffolding is short and the quote
    is long, so a raw Latin-share test rejected a label that is legitimately
    Persian. The quoted English is a citation, not the heading.
    """

    def replace(match: re.Match[str]) -> str:
        span = match.group(0)
        return "" if _latin_share(span) > 0.5 else span

    cleaned = QUOTED.sub(replace, text)
    return " ".join(cleaned.split())


def _clean_label(text: str) -> str:
    """A label worth showing, or "" when the text is not really Persian."""
    text = _drop_quoted_english(" ".join((text or "").split())).strip(" ،؛:—–-…")
    # A placeholder cached from an earlier all-unnamed run must never become a
    # real heading: on 2026-12-20 one came back through the translation cache
    # and blocked the whole digest at check_digest.
    if text.startswith("موضوع داغ امروز"):
        return ""
    if len(text) < 6:
        return ""
    if len(ideas_mod.ARABIC_SCRIPT.findall(text)) < 3:
        return ""
    if _latin_share(text) > 0.4:
        return ""
    if text.count("«") > text.count("»") or text.count("(") > text.count(")"):
        text = _clip(text, 10_000)
    return text


def persian_headline(hook: str, title: str = "", limit: int = 68) -> str:
    """A short Persian label for a topic.

    The model's explicit title wins — but only when it is actually Persian.
    A mixed title is dropped instead of clipped, because the clipped tail is
    an English headline: that is how ``امروز «I will not promote | Have a…``
    reached the page. The idea's hook is the Persian fallback.

    A "." ends a sentence only when whitespace follows it. Without that rule a
    hook naming ``Kvark-Sparkle-2.0`` or a domain was sliced at the dot and the
    heading became "… درباره Kvark-Sparkle-2." — broken, and invisible until the
    rendered digest was read.
    """
    label = _clean_label(title or "")
    if label:
        return _clip(label, limit)
    text = " ".join((hook or "").split())
    if not text:
        return ""
    # A structural template hook embeds the English headline as a citation
    # (``اگر می‌خواهی از موج «AI boom is...»``). Its Persian part is scaffolding,
    # not a heading, so the caller must use its own placeholder instead.
    for match in QUOTED.finditer(text):
        if _latin_share(match.group(0)) > 0.5:
            return ""
    for mark in ("؟", "?", "!", "…"):
        at = text.find(mark)
        if 8 <= at <= limit:
            return _clean_label(text[: at + 1])[:limit]
    dot = text.find(". ")
    if 8 <= dot <= limit:
        return _clean_label(text[:dot])[:limit]
    return _clean_label(_clip(text, limit))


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
            database.mark_source(conn, collector.key, status, detail, delivered=bool(items))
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


def split_unnamed(
    topics: list[Any], ideas: list[Any], titles: dict[str, str]
) -> tuple[list[Any], list[Any], set[str]]:
    """Keep only the topics the digest can name in Persian.

    A topic with no Persian heading has no Persian text at all, and the old
    fallback (``موضوع داغ امروز · N``) put an invented name on the page. Drop
    such a topic and its ideas, but only while at least MIN_TOPICS named topics
    remain: a thin offline demo keeps numbered headings so it still renders.
    """
    unnamed = [topic.key for topic in topics if not titles.get(topic.key)]
    # Drop an unnamed topic as soon as anything named survives; keep numbered
    # headings only when the run is entirely unnamed (offline demo).
    if not unnamed or len(unnamed) == len(topics):
        return topics, ideas, set()
    keys = set(unnamed)
    return (
        [topic for topic in topics if topic.key not in keys],
        [idea for idea in ideas if idea.topic_key not in keys],
        keys,
    )


def split_uncitable(topics: list[Any], ideas: list[Any]) -> tuple[list[Any], list[Any], set[str]]:
    """Keep only the topics that have a post worth quoting.

    A Google Trends row is a keyword, not a story: its ``excerpt`` is the search
    term itself, so thirteen cards on that topic shipped with no citation at all
    (2026-12-13). Drop such a topic and its ideas, but only while at least
    MIN_TOPICS citable topics remain, because a thin offline demo still renders.
    """
    bad = {topic.key for topic in topics if not _quote_pool(topic)}
    # Drop every uncitable topic as soon as one citable topic remains; keep
    # them only for an entirely uncitable offline demo. Publishing a mix put
    # seven cards without a source URL on the site on 2026-12-20.
    if not bad or len(bad) == len(topics):
        return topics, ideas, set()
    return (
        [topic for topic in topics if topic.key not in bad],
        [idea for idea in ideas if idea.topic_key not in bad],
        bad,
    )


def _citation_row(topic: Any) -> Any:
    """The post a topic's cards are cited from.

    Reach picks the order, but a citation is the sentence an idea was written
    from, so the strongest post that carries one wins. ``evidence[0]`` is
    sometimes a bare trend row whose whole text is a nine-character name, and
    quoting it made 13 cards on 2026-12-13 cite nothing at all. The JS side
    (``strongestEvidence`` in web/scripts/expand-ideas.mjs) and both publish
    gates use the same rule, so a card cannot be quoted from one post and
    judged against another.
    """
    rows = [row for row in (getattr(topic, "evidence", None) or []) if getattr(row, "url", "")]
    rows.sort(key=lambda row: getattr(row, "engagement", 0) or 0, reverse=True)
    for row in rows:
        if quote_sentences(getattr(row, "excerpt", "") or ""):
            return row
    return rows[0] if rows else None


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

    # A topic whose evidence is a headline has exactly one quotable sentence and
    # publishes exactly one card; the lead story of 2026-12-14 shipped that way.
    # Fetching the linked article gives the topic its real sentences. Off by
    # default so tests and offline runs never touch the network, on in the cloud
    # config, and it only reads pages the publisher already serves.
    if bool(cfg.get("digest.enrich_bodies", False)):
        from . import enrich as enrich_mod

        filled = enrich_mod.enrich(topics)
        if filled:
            print(f"enriched {filled} evidence row(s) with article text", file=sys.stderr)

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

    def _label(idea: Any) -> str:
        return persian_headline(idea.hook, getattr(idea, "title", ""))

    def _persian(label: str) -> bool:
        return len(ideas_mod.ARABIC_SCRIPT.findall(label)) >= 3

    # A Persian heading first: the model occasionally answers one topic in
    # English while the rest are Persian, and the digest then mixes scripts in
    # its own table of contents.
    for idea in ideas:
        if idea.topic_key in titles:
            continue
        label = _label(idea)
        if label and _persian(label):
            titles[idea.topic_key] = label

    # Yesterday's heading, when today's model call failed. The key is derived
    # from the topic's own terms, so the same story keeps the same Persian name
    # across runs; without this cache one rate-limited run replaced every
    # heading with a quoted English headline.
    cache_key = {topic.key: f"topic-title:{topic.key}" for topic in topics}
    cached = database.get_translations(conn, list(cache_key.values()))
    for topic in topics:
        if topic.key in titles:
            continue
        # The cache is written by older code too, so a label that would fail
        # the publish gate must not be resurrected from it.
        label = _clean_label(cached.get(cache_key.get(topic.key, ""), ""))
        if label and _persian(label):
            titles[topic.key] = label

    for idea in ideas:
        if idea.topic_key in titles:
            continue
        label = _label(idea)
        if label:
            titles[idea.topic_key] = label
    # The idea layer can answer a whole topic in English, and then the topic has
    # no Persian heading at all: every card on it is a template wrapping an
    # English headline, which persian_headline will not turn into a title. The
    # story and its sources are still real -- on 2026-12-16 three of eight were
    # dropped this way and the page lost a third of its topics -- so the heading
    # is asked for directly, and checked like any other claim.
    named_by_model = 0
    for topic in topics:
        if titles.get(topic.key):
            continue
        title = llm_mod.persian_title(topic, cfg)
        if title:
            titles[topic.key] = title
            named_by_model += 1

    # A topic with no Persian heading has no Persian text at all: every card on
    # it is a template wrapping an English headline, which persian_headline will
    # not turn into a title. The old code invented "موضوع داغ امروز · N" here
    # and that fake name reached the page. A Latin heading now fails the digest
    # gate, so publish without the topic instead of naming it: no reader can act
    # on a story the digest cannot name. The numbered heading survives only when
    # the run is already too thin to publish (offline demo), where an empty page
    # would be worse.
    unnamed = [topic for topic in topics if not titles.get(topic.key)]
    topics, ideas, dropped = split_unnamed(topics, ideas, titles)
    if dropped:
        print(
            f"dropped {len(dropped)} topic(s) with no Persian heading: {sorted(dropped)}",
            file=sys.stderr,
        )
    else:
        for n, topic in enumerate(unnamed, 1):
            titles[topic.key] = f"موضوع داغ امروز · {to_fa_digits(n)}"
    # A topic whose only evidence is a trend row cannot be cited: the row is a
    # search term, not a sentence. Such cards shipped with an empty citation
    # block, so the topic goes with them instead of padding the page.
    topics, ideas, uncited = split_uncitable(topics, ideas)
    if uncited:
        print(
            f"dropped {len(uncited)} topic(s) with no quotable post: {sorted(uncited)}",
            file=sys.stderr,
        )
    for topic in topics:
        label = titles.get(topic.key, "")
        key = cache_key.get(topic.key, "")
        # Only a heading the model actually wrote in Persian is worth keeping;
        # the quoted-English fallback must not be frozen into the cache, or one
        # rate-limited run would own that topic's name for good.
        if (
            label
            and key
            and "«" not in label
            and _persian(label)
            and not label.startswith("موضوع داغ امروز")
            and label != cached.get(key)
        ):
            database.save_translation(conn, key, label, "ideas")

    idea_payloads = [idea.as_dict() for idea in ideas]
    # A topic's cards used to quote one sentence between them: 94 cards shipped
    # on 2026-12-14 with seven distinct quotes, so "every card is cited" meant
    # "every topic is cited". Each card now takes the next sentence from its
    # topic's pool, and a topic never publishes more cards than it has sentences:
    # a repeated quote is padding, not depth.
    pools = {topic.key: _quote_pool(topic) for topic in topics}
    idea_payloads = cap_to_quotes(idea_payloads, pools)
    taken: dict[str, int] = {}
    cited = quoted = dated = 0
    for payload in idea_payloads:
        payload["topic_fa"] = titles.get(payload["topic_key"], "")
        cite_pool: list[tuple[dict[str, Any], str]] = pools.get(payload["topic_key"]) or []
        if not cite_pool:
            continue
        index = taken.get(payload["topic_key"], 0)
        taken[payload["topic_key"]] = index + 1
        cite, sentence = cite_pool[index % len(cite_pool)]
        payload["source_url"] = cite["url"]
        payload["source_platform"] = cite["platform"]
        payload["source_title"] = cite["title"]
        payload["source_quote"] = sentence
        payload["source_published_at"] = cite["published_at"]
        cited += bool(cite["url"].startswith("http"))
        quoted += bool(sentence)
        dated += bool(cite["published_at"])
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

    def readable(idea: dict[str, Any]) -> bool:
        """A hook the model wrote, not a Persian frame around an English quote.

        When the model is rate-limited the fallback hook still names the story,
        but it reads as a quoted headline. Those belong in the topic list, not
        in the three picks that most readers see first — so within one topic the
        readable angle wins the slot, while the topic order (score) is untouched.
        """
        return "«" not in str(idea.get("hook") or "")

    def best_idea(row: dict[str, Any]) -> dict[str, Any] | None:
        ideas = sorted(row.get("ideas", []), key=lambda idea: not readable(idea))
        for idea in ideas:
            if idea["platform"] not in used_platforms:
                return idea
        return None

    for row in in_niche:
        if len(picks) >= wanted_picks:
            break
        chosen = best_idea(row)
        if chosen:
            add_pick(chosen)
    # Still short? Repeat in-niche topics with a second platform before giving a
    # slot to an exploratory topic.
    for row in in_niche:
        if len(picks) >= wanted_picks:
            break
        if any(pick["topic_key"] == row["key"] for pick in picks):
            continue
        chosen = best_idea(row)
        if chosen:
            add_pick(chosen)
    for row in exploratory + in_niche:
        if len(picks) >= wanted_picks:
            break
        chosen = best_idea(row)
        if chosen:
            add_pick(chosen)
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
            "titles_from_model": named_by_model,
            "ideas": len(idea_payloads),
            "citations": {
                "ideas": len(idea_payloads),
                "with_url": cited,
                "with_quote": quoted,
                "with_date": dated,
                "distinct_quotes": len(
                    {p.get("source_quote") for p in idea_payloads if p.get("source_quote")}
                ),
                "topics_multi_platform": sum(1 for t in topics if len(t.platforms) >= 2),
            },
        },
        "sources": database.source_health(conn),
        "freshness": database.freshness_summary(conn),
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
    log(f"analyze: {len(topics)} topics, {len(idea_payloads)} ideas")
    return digest


def persist(cfg: Config, conn, digest: dict[str, Any]) -> None:
    database.save_digest(conn, digest["date"], digest)
    path = cfg.digests_dir / f"{digest['date']}.json"
    path.write_text(json.dumps(digest, ensure_ascii=False, indent=2), encoding="utf-8")
