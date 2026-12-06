"""Idea generation.

Two backends with the same output shape:
  * templates: deterministic, offline, always available, confidence=low
  * llm: optional, any OpenAI-compatible endpoint, only when a key is configured

Templates are intentionally concrete. "Post something about AI" is not an idea;
"why X tripled in 48h, with the two numbers and the counter-argument" is.

Honesty rule: a template hook never claims numbers it does not have. When the
topic has no engagement signal, the hook says how many sources covered it
instead of inventing a multiplier.
"""

from __future__ import annotations

import random
import re
from typing import Any

from ..config import Config
from ..models import Idea, Topic
from ..util import to_fa_digits

# A Persian sentence may quote a Latin product name ("Qwen4"), but it must not
# become half English: the fallback composer used to paste the whole cluster
# headline into every hook, and a live pick then read "باور رایج درباره The
# Datasette advent calendar is now live on the در عمل شکست می‌خورد."
ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF]")

FORMATS: dict[str, list[tuple[str, str, str]]] = {
    # (format, persian angle, english angle)
    "x": [
        (
            "thread",
            "ترد ۵ توییتی: قلاب، سه نکته، یک مثال عددی، جمع‌بندی",
            "5-tweet thread: hook, three points, one numeric example, close",
        ),
        (
            "contrarian",
            "نظر خلاف جریان با یک شاهد از داده‌ها",
            "contrarian take backed by one piece of evidence",
        ),
        (
            "teardown",
            "تشریح یک نمونه واقعی و چیزی که اکثر آدم‌ها نمی‌بینند",
            "teardown of a real example and the part most people miss",
        ),
        (
            "checklist",
            "چک‌لیست عملی که امروز قابل اجراست",
            "actionable checklist someone can run today",
        ),
        (
            "prediction",
            "پیش‌بینی با بازه زمانی مشخص و معیار سنجش",
            "prediction with a deadline and a grading metric",
        ),
    ],
    "linkedin": [
        (
            "story",
            "داستان کوتاه با یک تصمیم و درسی که هزینه داشت",
            "short story: one decision, one costly lesson",
        ),
        (
            "list",
            "فهرست ۵ موردی با یک خط توضیح برای هر کدام",
            "five-item list, one line of explanation each",
        ),
        (
            "casestudy",
            "مطالعه موردی: وضعیت قبل، اقدام، نتیجه عددی",
            "case study: before, action, numeric result",
        ),
        (
            "myth",
            "یک باور رایج و چرا در عمل شکست می‌خورد",
            "a common belief and why it breaks in practice",
        ),
    ],
    "instagram": [
        (
            "carousel",
            "کاروسل ۷ اسلایدی: مسئله، سه راه‌حل، جمع‌بندی",
            "7-slide carousel: problem, three moves, close",
        ),
        ("reel", "ریل ۲۰ ثانیه‌ای با قلاب سه‌ثانیه اول", "20-second reel with a three-second hook"),
        ("quote", "یک جمله قابل نقل با یک عدد پشتش", "one quotable line with a number behind it"),
    ],
    "telegram": [
        ("analysis", "تحلیل کوتاه با دو لینک منبع", "short analysis with two source links"),
        (
            "roundup",
            "جمع‌بندی سه خبر مهم امروز با نظر شخصی",
            "three-item roundup with a personal take",
        ),
    ],
    "generic": [
        ("post", "پست کوتاه با قلاب و یک سؤال از مخاطب", "short post with a hook and one question"),
        ("thread", "رشته‌ی توضیحی در چهار بخش", "explainer thread in four parts"),
    ],
}

HOOKS_FA = {
    "thread": "{topic} در چند منبع همزمان بالا آمد ({signal}). سه نکته‌ای که در تایم‌لاین کسی نگفت:",
    "contrarian": "همه می‌گویند {topic} مهم است. داده می‌گوید بخش مهمش چیز دیگری است:",
    "teardown": "یک مورد واقعی از {topic} را باز کردم. چیزی که باعث شد خوب کار کند، آن چیزی نبود که فکر می‌کردم:",
    "checklist": "اگر می‌خواهی از موج {topic} استفاده کنی، این ۵ کار را به همین ترتیب انجام بده:",
    "prediction": "{topic} الان بالا است. پیش‌بینی من برای دو هفته آینده، با معیاری که خودم را محک بزنم:",
    "story": "دو سال پیش درباره {topic} تصمیم اشتباهی گرفتم. هزینه‌اش این بود و درسش این:",
    "list": "۵ چیزی که درباره {topic} یاد گرفتم و کاش زودتر می‌دانستم:",
    "casestudy": "{topic}: از وضعیت اولیه تا نتیجه، با اعداد واقعی:",
    "myth": "باور رایج درباره {topic} در عمل شکست می‌خورد. دلیلش این است:",
    "carousel": "۷ اسلاید درباره {topic}: از مسئله تا کاری که فردا می‌توانی بکنی",
    "reel": "سه ثانیه اول: یک عدد درباره {topic} که غافلگیرت می‌کند",
    "quote": "«{topic} را نمی‌شود با سرعت ساخت، می‌شود با تکرار ساخت.»",
    "analysis": "امروز {topic} در {signal} دیده شد. تحلیل کوتاه:",
    "roundup": "سه چیز مهم امروز، و نظر من درباره {topic}:",
    "post": "سؤال واقعی من درباره {topic}: {question}",
}

HOOKS_EN = {
    "thread": "{topic} is showing up across sources ({signal}). Three things nobody on the timeline mentioned:",
    "contrarian": "Everyone says {topic} matters. The data says the important part is something else:",
    "teardown": "I pulled apart a real {topic} case. What made it work was not what I expected:",
    "checklist": "If you want to ride the {topic} wave, do these five things in this order:",
    "prediction": "{topic} is hot right now. My two-week call, plus the metric I will grade myself on:",
    "story": "I made a wrong call on {topic} two years ago. Here is what it cost and what I learned:",
    "list": "Five things I learned about {topic} that I wish I knew sooner:",
    "casestudy": "{topic}: from baseline to result, with the actual numbers:",
    "myth": "The popular belief about {topic} breaks in practice. Here is why:",
    "carousel": "Seven slides on {topic}: problem, three moves, what to do tomorrow",
    "reel": "First three seconds: one number about {topic} that surprises people",
    "quote": "You do not build {topic} fast. You build it repeatedly.",
    "analysis": "{topic} appeared in {signal} today. Short analysis:",
    "roundup": "Three things today, plus my take on {topic}:",
    "post": "A real question about {topic}: {question}",
}

QUESTIONS_FA = [
    "کدام بخشش واقعاً قابل تکرار است و کدام فقط شانس بود؟",
    "اگر بودجه‌ات نصف می‌شد، کدام قسمت را اول حذف می‌کردی؟",
    "چه کسی از این موج ضرر می‌کند و چرا کسی درباره‌اش حرف نمی‌زند؟",
]
QUESTIONS_EN = [
    "Which part of it is actually repeatable, and which was luck?",
    "If your budget were halved, what would you cut first?",
    "Who loses from this wave, and why is nobody saying it?",
]

# Which platform angle to try first, then fallbacks.
PLATFORM_PREFERENCE = {
    "telegram": ["telegram", "x", "generic"],
    "youtube": ["x", "instagram", "generic"],
    "reddit": ["x", "linkedin", "generic"],
    "hackernews": ["x", "linkedin", "generic"],
    "github": ["x", "linkedin", "generic"],
    "google_trends": ["x", "instagram", "telegram"],
    "google_news": ["linkedin", "x", "telegram"],
    "rss": ["x", "telegram", "generic"],
}


def _candidates(topic: Topic) -> list[str]:
    safe = ["x", "linkedin", "telegram", "instagram"]
    for platform in topic.platforms:
        if platform in PLATFORM_PREFERENCE:
            real = [name for name in PLATFORM_PREFERENCE[platform] if name != "generic"]
            # RSS maps to only two named platforms; the studio promises three
            # angles per topic, so top up from a safe order instead of silently
            # returning two ideas.
            for name in safe:
                if len(real) >= 3:
                    break
                if name not in real:
                    real.append(name)
            if real:
                return real[:3]
    return ["x", "linkedin", "telegram"]


def _pick_platforms(topic: Topic, rng: random.Random, count: int) -> list[str]:
    """Distinct platforms, best first: two options for the same topic should not
    be the same post twice. A topic covered by Google News can yield one X thread
    and one LinkedIn story instead of two LinkedIn posts."""
    pool = _candidates(topic)
    weights = [0.6, 0.3, 0.1][: len(pool)]
    chosen: list[str] = []
    while pool and len(chosen) < count:
        pick = rng.choices(pool, weights=weights, k=1)[0]
        index = pool.index(pick)
        pool.pop(index)
        weights.pop(index)
        chosen.append(pick)
    return chosen or ["generic"]


def _pick_platform(topic: Topic, rng: random.Random) -> str:
    return _pick_platforms(topic, rng, 1)[0]


def _safe_name(label: str, fa: bool, limit: int = 60) -> str:
    """The topic name as it may appear inside a Persian sentence.

    A cluster label is a real headline from the source, so in an English corpus
    it is English. Dropping it would lose the story; pasting it unquoted makes
    the sentence look machine-mangled. So: a Persian label is used as is, and a
    Latin one is quoted as a headline and cut on a word boundary — never on a
    dot, because ``Kvark-Sparkle-2.0`` and ``x.com`` both contain one.
    """
    text = " ".join((label or "").split())
    if not text:
        return "" if not fa else "این موضوع"
    if not fa:
        return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]
    if len(ARABIC_SCRIPT.findall(text)) >= 3:
        return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]
    words = text.split()
    short = " ".join(words[:7]).rstrip(" ,.;:،؛-–—").replace('"', "")
    if len(short) > limit:
        short = short[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:،؛-–—")
    return f"«{short}{'…' if len(words) > 7 else ''}»"


def _signal(topic: Topic, language: str) -> str:
    if topic.lift >= 1.2:
        if language != "fa":
            return f"{topic.lift:.1f}x"
        return f"{to_fa_digits(f'{topic.lift:.1f}')} برابر نرخ معمول"
    sources = len(topic.platforms)
    if language == "fa":
        return f"{to_fa_digits(topic.post_count)} پست از {to_fa_digits(sources)} منبع"
    return f"{topic.post_count} posts from {sources} sources"


def template_ideas(topic: Topic, cfg: Config, day: str, count: int = 2) -> list[Idea]:
    language = cfg.get("app.output_language", "fa")
    fa = language == "fa"
    hooks = HOOKS_FA if fa else HOOKS_EN
    questions = QUESTIONS_FA if fa else QUESTIONS_EN
    rng = random.Random(f"{topic.key}:{day}")
    platforms = _pick_platforms(topic, random.Random(f"{topic.key}:{day}:platform"), count)
    signal = _signal(topic, language)
    # "slot · pcie · x16" is a fine label for a table, not for a sentence.
    name = _safe_name(topic.label.replace(" · ", "، " if fa else ", "), fa)
    ideas: list[Idea] = []
    for index in range(min(count, len(platforms))):
        platform = platforms[index]
        pool = FORMATS.get(platform, FORMATS["generic"])
        fmt, angle_fa, angle_en = rng.choice(pool)
        hook = hooks.get(fmt, hooks["post"]).format(
            topic=name,
            signal=signal,
            question=rng.choice(questions),
        )
        why = (
            f"{to_fa_digits(topic.post_count)} پست · {to_fa_digits(len(topic.platforms))} پلتفرم · "
            f"{to_fa_digits(f'{topic.lift:.1f}')} برابر نرخ معمول · "
            f"امتیاز {to_fa_digits(round(topic.score))}"
            if fa
            else f"{topic.post_count} posts · {len(topic.platforms)} platforms · "
            f"lift {topic.lift:.1f} · score {topic.score:.0f}"
        )
        ideas.append(
            Idea(
                topic_key=topic.key,
                topic_label=topic.label,
                platform=platform,
                format=fmt,
                hook=hook,
                angle=angle_fa if fa else angle_en,
                why=why,
                score=topic.score * (0.9 + 0.1 * len(topic.platforms)),
                # no feedback data has been recorded yet, so no calibrated claim
                confidence="low",
                language=language,
            )
        )
    return ideas


def all_template_ideas(topics: list[Topic], cfg: Config, day: str) -> list[Idea]:
    per_topic = int(cfg.get("digest.ideas_per_topic", 2))
    ideas: list[Idea] = []
    for topic in topics:
        ideas.extend(template_ideas(topic, cfg, day, per_topic))
    ideas.sort(key=lambda idea: idea.score, reverse=True)
    return ideas


def rank_ideas(ideas: list[Idea], feedback_count: int) -> list[Idea]:
    """Confidence is upgraded only once real post performance exists."""
    if feedback_count >= 5:
        for idea in ideas:
            if idea.confidence == "low":
                idea.confidence = "medium"
    return ideas


def as_dicts(ideas: list[Idea]) -> list[dict[str, Any]]:
    return [idea.as_dict() for idea in ideas]
