"""Telegram rendering: short, scannable HTML instead of a pasted markdown file.

The layout follows news-radar channels: one emoji header, a tight stat line,
three highlighted picks, then one line per hot topic with a single hook.
Telegram's HTML subset is used, so every value is escaped first.
"""

from __future__ import annotations

import html
import unicodedata
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..config import Config
from ..util import jalali_label

SEP = "━━━━━━━━━━━━━━"
# Deliberately under Telegram's 4096-character cap: a message that ends on a
# block boundary looks intentional, and leaves room for the topic counter.
LIMIT = 3600
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_PLATFORM = {
    "x": "X",
    "instagram": "Instagram",
    "linkedin": "LinkedIn",
    "reddit": "Reddit",
    "telegram": "Telegram",
    "youtube": "YouTube",
    "hackernews": "Hacker News",
    "google_news": "Google News",
    "google_trends": "Google Trends",
    "rss": "RSS",
}


def _pf(name: Any) -> str:
    key = str(name).strip().lower()
    return _PLATFORM.get(key, str(name))


_NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣"]
_CNT = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"]


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=False)


def _num(value: Any, fa: bool) -> str:
    text = str(value)
    return text.translate(_FA) if fa else text


def _clip(text: Any, limit: int) -> str:
    flat = " ".join(str(text).split())
    if len(flat) <= limit:
        return flat
    cut = flat[:limit].rsplit(" ", 1)[0].rstrip(" ([:–—-·،,")
    return (cut or flat[:limit].rstrip()) + "…"


def _path(base: str) -> str:
    return base.rstrip("/")


def _clock(digest: dict[str, Any], cfg: Config, fa: bool) -> str:
    """Local posting time, because a radar post is only useful if it is fresh."""
    stamp = digest.get("generated_at")
    if not stamp:
        return ""
    try:
        zone = ZoneInfo(str(cfg.get("app.timezone", "UTC") or "UTC"))
        moment = datetime.fromtimestamp(int(stamp), tz=zone)
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        moment = datetime.now()
    return _num(moment.strftime("%H:%M"), fa)


def _date(digest: dict[str, Any], cfg: Config, fa: bool) -> str:
    """Solar Hijri for a Persian digest when configured; ISO otherwise."""
    raw = str(digest.get("date", "") or "")
    calendar = str(cfg.get("app.calendar", "jalali") or "").strip().lower()
    if fa and calendar in {"jalali", "shamsi", "persian"}:
        converted = jalali_label(raw)
        if converted:
            return _num(converted, fa)
    return _num(raw, fa)


def _header(digest: dict[str, Any], stats: dict[str, Any], cfg: Config, fa: bool) -> list[str]:
    title = "رادار ترند روزانه" if fa else "Daily trend radar"
    items = stats.get("items_window", 0)
    topics = stats.get("topics", 0)
    ideas = stats.get("ideas", 0)
    clock = _clock(digest, cfg, fa)
    out = [
        f"🚨 <b>{title}</b>",
        f"🗓 <b>{_date(digest, cfg, fa)}</b>" + (f" · ⏱ {clock}" if clock else ""),
        "📊 "
        + (
            f"{_num(items, fa)} پست · {_num(topics, fa)} موضوع · {_num(ideas, fa)} ایده"
            if fa
            else f"{_num(items, fa)} posts · {_num(topics, fa)} topics · {_num(ideas, fa)} ideas"
        ),
        "",
    ]
    health = digest.get("sources") or []
    broken = [s["key"] for s in health if s.get("status") in {"blocked", "degraded"}]
    ok = sum(1 for s in health if s.get("status") == "healthy")
    if health:
        line = f"✅ {_num(ok, fa)} منبع سالم" if fa else f"✅ {_num(ok, fa)} sources healthy"
        if broken:
            line += (" · ⚠️ " if fa else " · ⚠️ ") + "، ".join(broken[:3])
        out.append(line)
        out.append("")
    return out


def _picks(digest: dict[str, Any], fa: bool) -> list[str]:
    picks = digest.get("picks") or []
    if not picks:
        return []
    out = [SEP, f"🎯 <b>{'سه انتخاب امروز' if fa else 'three picks today'}</b>", ""]
    for index, idea in enumerate(picks[:3]):
        mark = _NUM[index] if index < len(_NUM) else f"{index + 1}."
        platform = _esc(_pf(idea.get("platform", "")))
        fmt = _esc(idea.get("format", ""))
        # The topic headline is repeated in the hot-topic list below; repeating a
        # clipped English headline here only added noise and a ragged edge.
        out.append(f"{mark} <b>{platform}</b> · {fmt}")
        out.append(f"<blockquote>{_esc(_clip(idea.get('hook', ''), 190))}</blockquote>")
        sources = idea.get("sources") or []
        if sources:
            names = " · ".join(_esc(_pf(name)) for name in sources[:3])
            out.append(f"🔎 <i>{names}</i>")
        out.append("")
    return out


def _label(value: Any, limit: int = 56) -> str:
    """A headline without a leading emoji, clipped at a whole word."""
    flat = " ".join(str(value).split())
    index = 0
    while index < len(flat) and (
        unicodedata.category(flat[index]).startswith("S")
        or flat[index] in "\u200b\u200c\u200e\u200f"
    ):
        index += 1
    return _clip(flat[index:] or flat, limit)


def _topics(digest: dict[str, Any], fa: bool) -> list[str]:
    topics = digest.get("topics") or []
    if not topics:
        return []
    head = "🔥 <b>موضوع‌های داغ</b>" if fa else "🔥 <b>hot topics</b>"
    out = [SEP, head, ""]
    for index, topic in enumerate(topics):
        mark = _CNT[index] if index < len(_CNT) else f"{index + 1}."
        score = f"{topic.get('score', 0):.0f}"
        raw = _label(topic.get("label", ""))
        label = _esc(raw)
        ideas = topic.get("ideas") or []
        # The channel is Persian: the idea's hook already says what the topic is
        # in one sentence. The original headline stays as the link text, so the
        # reader can still see the source wording and jump to the post.
        hook_fa = _esc(_clip(ideas[0].get("hook", ""), 120)) if (fa and ideas) else ""
        if hook_fa:
            label = hook_fa
        out.append(
            f"{mark} <b>{label}</b> — {_num(score, fa)}/۱۰۰"
            if fa
            else f"{mark} <b>{label}</b> — {_num(score, fa)}/100"
        )
        meta = (
            f"   {_num(topic.get('post_count', 0), fa)} پست · {_num(topic.get('sources', 0), fa)} منبع · "
            + "، ".join(_pf(name) for name in topic.get("platforms", [])[:3])
            if fa
            else f"   {_num(topic.get('post_count', 0), fa)} posts · {_num(topic.get('sources', 0), fa)} sources · "
            + ", ".join(_pf(name) for name in topic.get("platforms", [])[:3])
        )
        out.append(meta)
        idea_id = f"<i>#{_num(ideas[0].get('id', '-'), fa)}</i>" if ideas else ""
        if topic.get("evidence"):
            item = topic["evidence"][0]
            source = _esc(_pf(item.get("platform", "link")))
            url = _esc(item.get("url", ""))
            if hook_fa:
                source = f"{_esc(_label(raw, 80))} · {source}"
            out.append(f'🔗 <a href="{url}">{source}</a> {idea_id}'.rstrip())
        elif idea_id:
            out.append(f"💡 {idea_id}")
        out.append("")
    return out


def _footer(digest: dict[str, Any], cfg: Config, fa: bool) -> list[str]:
    out = [SEP]
    url = str(cfg.get("delivery.telegram.dashboard_url", "") or "").strip()
    if url:
        out.append(
            f'📊 <a href="{_esc(_path(url))}">{"داشبورد تحلیلی" if fa else "analysis dashboard"}</a>'
        )
    feedback = (
        "برای اینکه فردا دقیق‌تر شود: <code>feedback --idea-id N</code>"
        if fa
        else "To sharpen tomorrow: <code>feedback --idea-id N</code>"
    )
    out.append(feedback)
    return out


def blocks(digest: dict[str, Any], cfg: Config) -> list[str]:
    """Render the digest as ordered blocks, so a message never splits one."""
    fa = digest.get("language", "fa") == "fa"
    stats = digest.get("stats", {})
    head = _header(digest, stats, cfg, fa)
    picks = _picks(digest, fa)
    topics = _topics(digest, fa)
    foot = _footer(digest, cfg, fa)
    out: list[str] = []
    current = "\n".join(head).rstrip()
    # Picks and topics may not fit in one message; start a fresh one with a
    # short reminder of the date instead of cutting a block in half.
    for block in picks + topics + foot:
        candidate = current + "\n" + block if current else block
        if len(candidate) > LIMIT:
            out.append(current.rstrip())
            current = block
        else:
            current = candidate
    if current.strip():
        out.append(current.rstrip())
    return out


def render(digest: dict[str, Any], cfg: Config) -> str:
    return "\n\n".join(blocks(digest, cfg))


def messages(digest: dict[str, Any], cfg: Config) -> list[str]:
    return blocks(digest, cfg)
