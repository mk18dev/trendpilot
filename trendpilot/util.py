"""Small shared helpers: dates, text, ids."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import UTC, datetime


def parse_iso(value: str | None) -> int:
    """Parse ISO-8601 (with or without Z / offsets) to epoch seconds."""
    if not value:
        return 0
    cleaned = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        return 0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp())


def now_epoch() -> int:
    return int(datetime.now(tz=UTC).timestamp())


_JALALI_MONTHS = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)


def to_jalali(year: int, month: int, day: int) -> tuple[int, int, int]:
    """Convert a Gregorian date to the Solar Hijri calendar (no dependency).

    Uses the arithmetic jalaali algorithm: a 33-year cycle with the leap-year
    breaks that match the official Iranian calendar for 1178-3178.
    """
    month_days = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = year + 1 if month > 2 else year
    days = (
        355666
        + 365 * year
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + day
        + month_days[month - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def jalali_label(iso_date: str) -> str:
    """'2026-11-30' -> '۹ آذر ۱۴۰۵'. Empty string when the input is not a date."""
    try:
        year, month, day = (int(part) for part in str(iso_date).strip()[:10].split("-"))
        jy, jm, jd = to_jalali(year, month, day)
    except (TypeError, ValueError):
        return ""
    if not (1 <= jm <= 12 and 1 <= jd <= 31):
        return ""
    return f"{jd} {_JALALI_MONTHS[jm - 1]} {jy}"


def short_hash(value: str, length: int = 12) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:length]


def normalize_text(value: str) -> str:
    """Unicode-normalize, drop HTML entities, collapse whitespace."""
    value = unicodedata.normalize("NFKC", value or "")
    value = re.sub(r"&(#\d+|#x[0-9a-fA-F]+|\w+);", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def truncate(value: str, limit: int = 160) -> str:
    """Cut at a word boundary and mark the cut, never mid-word."""
    value = normalize_text(value)
    if len(value) <= limit:
        return value
    cut = value[: limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:،؛-–—") + "…"


def text_key(value: str) -> str:
    """Cache key for a translation: the text itself, not its URL.

    Two Google Trends entries share one RSS URL; keying by URL gave every trend
    the first trend's translation. Whitespace and Unicode forms are normalized
    so the same sentence hits the same cache row.
    """
    return short_hash(normalize_text(value).lower(), 24)


_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def to_fa_digits(value: object) -> str:
    """Persian numerals for text this project writes itself.

    Stats, multipliers and counts are ours; product names and versions are not,
    so callers must not run this over a headline ("Qwen4" must stay "Qwen4").
    """
    return str(value).translate(_FA_DIGITS)
