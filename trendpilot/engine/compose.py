"""Turn one topic angle into a platform-native post, or a post into Persian.

Two calls live here because they share one property: the model is allowed to
shape text, never to invent a fact. The prompt carries the quoted source and the
angle we already computed, and the fallback composer uses those same strings, so
a provider outage costs quality, not correctness.

`compose()` returns a dict, never raises: the HTTP layer has to answer even when
the model is rate-limited, and a silent exception would look like a broken app.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from ..config import Config
from . import llm

# One model call is worth a few seconds; the server caps calls per client, and a
# compose that takes longer than this is a hung provider, not a slow one.
LIMITS = {"x": 280, "linkedin": 3000, "instagram": 2200, "telegram": 4096}

TONE_LABEL = {
    "analytic": "تحلیلی و مستند",
    "story": "روایی و شخصی",
    "check": "عملی و چک‌لیستی",
    "ask": "پرسشی و گفت‌وگوطلب",
}
LENGTH_LABEL = {"short": "کوتاه", "mid": "متوسط", "long": "بلند"}
PLATFORM_LABEL = {
    "x": "X (توییتر)",
    "linkedin": "LinkedIn",
    "instagram": "Instagram",
    "telegram": "Telegram",
}

PLATFORM_RULES = {
    "x": (
        "یک توییت مستقل یا رشته‌ی کوتاه. هر توییت حداکثر ۲۸۰ نویسه. "
        "توییت اول باید به‌تنهایی ارزش خواندن داشته باشد؛ بین توییت‌ها خط «——» بگذار."
    ),
    "linkedin": (
        "خط اول قلاب، بعد یک خط خالی، بعد پاراگراف‌های دو-سه خطی. "
        "دو یا سه نکته‌ی عملی concret بدون بولت‌های تزئینی. "
        "هشتگ فقط اگر واقعاً به دیده‌شدن کمک می‌کند، حداکثر سه‌تا."
    ),
    "instagram": (
        "کاروسل شماره‌دار: هر اسلاید با «۱ —» شروع شود، حداکثر ۶ اسلاید، "
        "اسلاید آخر دعوت به ذخیره یا پاسخ. متن هر اسلاید یک نفس باشد."
    ),
    "telegram": (
        "پست کانالی با خطوط کوتاه. حداکثر یک ایموجی در ابتدای هر بخش، "
        "منبع را در انتها بیاور، بدون تیترهای مارک‌داون."
    ),
}

SYSTEM = (
    "تو بهترین کاپی‌رایتر فارسی‌زبان در حوزه‌ی فناوری و کسب‌وکار هستی. "
    "فقط JSON برمی‌گردانی، بدون مقدمه و بدون بلوک کد."
)


def _clean(text: str) -> str:
    return " ".join(str(text or "").replace("\r", " ").split())


_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa_num(value: object) -> str:
    """Persian digits for anything the model reads as a style example.

    The prompt is the only style guide the model gets: a limit written "280"
    next to a rule written "۲۸۰" invites the model to answer in Latin digits,
    and the digest then mixes two numeral systems on one screen.
    """
    return str(value).translate(_FA_DIGITS)


def llm_ready(cfg: Config) -> bool:
    """Whether compose/translate will try the model at all."""
    return llm.available(cfg)


def limits_for(platform: str, length: str) -> int:
    base = LIMITS.get(platform, 3000)
    if platform == "x":
        return 280 if length == "short" else base
    return base


def _prompt(payload: dict[str, Any]) -> str:
    platform = str(payload.get("platform") or "x")
    tone = str(payload.get("tone") or "analytic")
    length = str(payload.get("length") or "long")
    seed = int(payload.get("seed") or 0)
    quote = _clean(payload.get("quote") or "")[:600]
    author = _clean(payload.get("author") or "")
    source = _clean(payload.get("source") or "")
    url = _clean(payload.get("url") or "")
    hook = _clean(payload.get("hook") or "")
    angle = _clean(payload.get("angle") or "")
    why = _clean(payload.get("why") or "")
    limit = limits_for(platform, length)
    variation = (
        "\nاین نسخه باید با نسخه‌ی قبلی متفاوت باشد: قلاب و ترتیب جمله‌ها را عوض کن." if seed else ""
    )
    return (
        f"یک پست برای {PLATFORM_LABEL.get(platform, platform)} بنویس.\n"
        f"لحن: {TONE_LABEL.get(tone, tone)}. طول: {LENGTH_LABEL.get(length, length)} "
        f"(سقف {_fa_num(limit)} نویسه).\n"
        f"قاعده‌ی این پلتفرم: {PLATFORM_RULES.get(platform, PLATFORM_RULES['x'])}\n\n"
        "منبع واقعی (تنها چیزی که مجاز به استناد به آن هستی):\n"
        f"- عنوان/متن: {quote}\n"
        f"- نویسنده/کانال: {author} | منبع: {source} | لینک: {url}\n\n"
        f"زاویه‌ی انتخاب‌شده: {hook}\n"
        f"توضیح زاویه: {angle}\n"
        f"چرا الان: {why}\n\n"
        "قواعد سخت:\n"
        "1. جمله‌ی اول باید کشش بسازد یا وعده‌ی مشخصی بدهد؛ با «امروز می‌خواهم درباره…» "
        "یا «در دنیای امروز» شروع نکن.\n"
        "2. هر جمله باید از آزمون «خب که چی؟» رد شود؛ جمله‌ی تشریفاتی و پرکننده ننویس.\n"
        "3. هیچ عدد، تاریخ، نقل‌قول یا ادعای تازه‌ای که در منبع نیست نساز. اگر عددی "
        "در منبع نیست، عدد ننویس.\n"
        "4. فارسی طبیعی و محاوره‌ی حرفه‌ای؛ نه اداری، نه کتابی، نه ترجمه‌ای.\n"
        "5. اگر منبع انگلیسی است، ترجمه‌ی تحت‌اللفظی نکن؛ معنا را به فارسی روان برسان.\n"
        "6. اسم برند و محصول را دقیق بنویس.\n"
        f"7. یک فراخوان پایان طبیعی، نه «نظر شما چیست؟» تکراری.{variation}\n\n"
        'خروجی: {"text":"متن نهایی پست"}'
    )


def _parse_text(raw: str) -> str:
    cleaned = str(raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    obj = llm._first_object(cleaned)
    if isinstance(obj, dict):
        for key in ("text", "post", "output", "content"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return cleaned.strip()


def _local(payload: dict[str, Any]) -> str:
    """The fallback: structure from the angle, no invented sentence."""
    platform = str(payload.get("platform") or "x")
    hook = _clean(payload.get("hook") or payload.get("quote") or "")
    angle = _clean(payload.get("angle") or "")
    why = _clean(payload.get("why") or "")
    url = _clean(payload.get("url") or "")
    credit = " · ".join(
        x for x in (_clean(payload.get("author") or ""), _clean(payload.get("source") or "")) if x
    )
    sentences = [s.strip() for s in re.split(r"(?<=[.!؟])\s+", angle) if s.strip()]
    first = sentences[0] if sentences else angle
    second = sentences[1] if len(sentences) > 1 else ""
    third = sentences[2] if len(sentences) > 2 else ""
    cta = "اگر برایت مفید بود، برای کسی بفرست که همین تصمیم را دارد."
    if platform == "x":
        parts = [hook, why or first, second or third, f"{cta}{chr(10) + url if url else ''}"]
        return "\n\n——\n\n".join(part for part in parts if part)
    if platform == "linkedin":
        body = "\n\n".join(part for part in (first, second, third) if part)
        tail = f"\n\nمنبع: {credit}{chr(10) + url if url else ''}" if credit or url else ""
        return f"{hook}\n\n{why}\n\n{body}\n\n{cta}{tail}"
    if platform == "telegram":
        lines = [f"📌 {hook}", why, angle]
        if credit or url:
            lines.append("🔗 " + " · ".join(x for x in (credit, url) if x))
        lines.append(cta)
        return "\n\n".join(part for part in lines if part)
    slides = [f"۱ — {hook}", f"۲ — {why}", f"۳ — {first}", f"۴ — {second or third}", f"۵ — {cta}"]
    return "\n".join(s for s in slides if s and not s.endswith("— "))


def compose(cfg: Config, payload: dict[str, Any]) -> dict[str, Any]:
    """A post for one angle. `source` says whether a model wrote it."""
    if payload.get("local_only"):
        # The screen uses this as an instant draft while the model writes.
        return {"ok": True, "text": _local(payload), "source": "local", "note": ""}
    text = ""
    note = ""
    if llm.available(cfg):
        try:
            raw = llm._chat(
                cfg,
                [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": _prompt(payload)},
                ],
                attempts=1,
            )
            text = _parse_text(raw)
        except Exception as exc:  # provider down, rate-limited, bad JSON
            note = f"{type(exc).__name__}: {str(exc)[:160]}"
            llm.LAST_ERROR = note
    if not text:
        text = _local(payload)
        return {"ok": True, "text": text, "source": "local", "note": note}
    return {"ok": True, "text": text, "source": "llm", "note": ""}


TRANSLATE_SYSTEM = "تو مترجم فارسی حرفه‌ای هستی. فقط JSON برمی‌گردانی، بدون مقدمه و بدون بلوک کد."


def translate(cfg: Config, text: str, source: str = "") -> dict[str, Any]:
    """Persian rendering of one post, or an empty answer when the model is off."""
    body = _clean(text)
    if not body:
        return {"ok": False, "fa": "", "note": "empty text"}
    if not llm.available(cfg):
        return {"ok": False, "fa": "", "note": "model disabled"}
    prompt = (
        "متن زیر را به فارسی روان برگردان. لحن و ریتم نویسنده را نگه دار، "
        "اصطلاح فنی را دقیق ترجمه کن، اسم برند و محصول را انگلیسی نگه دار، "
        "و هیچ توضیح یا جمله‌ای از خودت اضافه نکن.\n"
        f"منبع: {_clean(source)[:80]}\n"
        f"متن:\n{body[:2400]}\n\n"
        'خروجی: {"fa":"ترجمه"}'
    )
    try:
        raw = llm._chat(
            cfg,
            [
                {"role": "system", "content": TRANSLATE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            attempts=1,
        )
    except Exception as exc:
        return {"ok": False, "fa": "", "note": f"{type(exc).__name__}: {str(exc)[:160]}"}
    obj = llm._first_object(str(raw))
    fa_text = ""
    if isinstance(obj, dict):
        value = obj.get("fa") or obj.get("translation") or obj.get("text")
        if isinstance(value, str):
            fa_text = value
    if not fa_text:
        fa_text = _parse_text(str(raw))
    fa_text = html.unescape(fa_text).strip()
    if not fa_text or fa_text == body:
        return {"ok": False, "fa": "", "note": "model returned nothing usable"}
    return {"ok": True, "fa": fa_text, "note": ""}


def dump(payload: dict[str, Any]) -> str:
    """Small helper for logs and tests."""
    return json.dumps(payload, ensure_ascii=False)[:400]
