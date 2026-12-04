"""Markdown rendering for the daily digest."""

from __future__ import annotations

import time
from typing import Any

from ..config import Config


def _age(epoch: int, now: int) -> str:
    hours = max(0.0, (now - epoch) / 3600.0)
    if hours < 1:
        return f"{int(hours * 60)}m"
    if hours < 48:
        return f"{hours:.0f}h"
    return f"{hours / 24:.0f}d"


def render(digest: dict[str, Any], cfg: Config) -> str:
    now = int(time.time())
    fa = digest.get("language", "fa") == "fa"
    stats = digest.get("stats", {})
    lines: list[str] = []
    title = "رادار ترند روزانه" if fa else "Daily trend radar"
    lines.append(f"# {title} - {digest['date']}")
    lines.append("")
    lines.append(
        f"{'پست‌های تحلیل‌شده' if fa else 'Items analysed'}: {stats.get('items_window', 0)} · "
        f"{'موضوع' if fa else 'topics'}: {stats.get('topics', 0)} · "
        f"{'ایده' if fa else 'ideas'}: {stats.get('ideas', 0)} · "
        f"{'سطح اطمینان' if fa else 'confidence'}: {digest.get('engine', {}).get('confidence')}"
    )
    lines.append("")

    health = digest.get("sources", [])
    if health:

        def names(status: str) -> str:
            return ", ".join(s["key"] for s in health if s.get("status") == status) or "-"

        lines.append("## " + ("وضعیت منابع" if fa else "Source health"))
        lines.append("")
        lines.append(f"- {'سالم' if fa else 'healthy'}: {names('healthy')}")
        lines.append(f"- {'ناقص' if fa else 'degraded'}: {names('degraded')}")
        lines.append(f"- {'مسدود' if fa else 'blocked'}: {names('blocked')}")
        lines.append(f"- {'خالی' if fa else 'empty'}: {names('empty')}")
        lines.append("")

    picks = digest.get("picks") or []
    if picks:
        lines.append("## " + ("سه انتخاب امروز" if fa else "Today's three picks"))
        lines.append("")
        for index, idea in enumerate(picks, start=1):
            name = (idea.get("topic_fa") or idea["topic"]) if fa else idea["topic"]
            lines.append(
                f"**{index}. {idea['platform']} / {idea['format']}** - {name}"
                f" · #{idea.get('id', '-')}"
            )
            lines.append(f"> {idea['hook']}")
            lines.append(f"- {('چرا' if fa else 'why')}: {idea['why']} ({idea['confidence']})")
            sources = idea.get("sources") or []
            if sources:
                joined = " · ".join(sources[:4])
                lines.append(f"- {('منبع ترند' if fa else 'trend source')}: {joined}")
            lines.append("")

    lines.append("## " + ("موضوع‌های داغ" if fa else "Hot topics"))
    for topic in digest.get("topics", []):
        lines.append("")
        ideas = topic.get("ideas") or []
        # `fa` is the Persian label derived from the idea; `label` is the raw
        # English headline from the source. A Persian digest must not fall back
        # to English just because the model gave no title.
        title = (topic.get("fa") if fa else "") or topic["label"]
        if fa and title == topic["label"] and ideas:
            title = ideas[0].get("hook") or title
        lines.append(f"### {title}  ·  {topic['score']:.0f}/100")
        platforms = ", ".join(topic["platforms"])
        lift = topic.get("lift", 1.0)
        shown = min(lift, 25.0)
        signal = (
            f"lift {shown:.1f}x{'+' if lift > 25 else ''}"
            if lift >= 1.2
            else ("coverage" if not fa else "پوشش خبری")
        )
        lines.append(
            f"- {topic['post_count']} {'پست' if fa else 'posts'} · "
            f"{len(topic['platforms'])} {'پلتفرم' if fa else 'platforms'} ({platforms}) · "
            f"{signal} · "
            f"niche: {topic['niche']}"
        )
        if topic.get("evidence"):
            lines.append("- " + ("شاهد" if fa else "evidence") + ":")
            for item in topic["evidence"][:3]:
                age = _age(now - int(item["age_hours"] * 3600), now)
                # A headline with [remove] or [D] in it would break the markdown
                # link; brackets inside link text must be neutralised.
                label = item["title"].replace("\n", " ").replace("[", "(").replace("]", ")")[:90]
                link = item["url"]
                lines.append(f"  - [{label}]({link}) - {item['platform']}, {age}")
        for idea in topic.get("ideas", []):
            lines.append("")
            lines.append(f"  **{idea['platform']} · {idea['format']}** · #{idea.get('id', '-')}")
            lines.append(f"  {idea['hook']}")
            lines.append(f"  _{idea['angle']}_")
    lines.append("")
    lines.append("---")
    samples = int((digest.get("engine", {}).get("calibration") or {}).get("samples", 0))
    if samples <= 0:
        lines.append(
            "_confidence: low = heuristic only, no feedback data yet_"
            if not fa
            else "_اطمینان: low یعنی فقط heuristic است و هنوز داده بازخورد نداری._"
        )
    elif fa:
        lines.append(
            f"_اطمینان بر پایه {samples} پست واقعی کالیبره شده است؛ "
            "برای ثبت بازدید هر ایده از شناسه #id استفاده کن._"
        )
    else:
        lines.append(
            f"_confidence is calibrated on {samples} real posts; "
            "use the #id of an idea when recording impressions._"
        )
    return "\n".join(lines)


def write(markdown: str, cfg: Config, day: str):
    path = cfg.digests_dir / f"{day}.md"
    path.write_text(markdown, encoding="utf-8")
    return path
