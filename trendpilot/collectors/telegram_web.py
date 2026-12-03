"""Public Telegram channels via the t.me/s/ web preview.

No API key, no phone number, no MTProto session. The preview page exposes the
last ~20 posts of any public channel, which is enough for trend detection.
"""

from __future__ import annotations

import html
import re

from .. import http
from ..models import RawItem
from ..util import parse_iso
from .base import Collector, Context

BLOCK = re.compile(
    r'<div class="tgme_widget_message_wrap[^"]*"(.*?)(?=<div class="tgme_widget_message_wrap|$)',
    re.S,
)
POST_ID = re.compile(r'data-post="([^"/]+)/(\d+)"')
WHEN = re.compile(r'<time[^>]*datetime="([^"]+)"')
VIEWS = re.compile(r'tgme_widget_message_views">([^<]+)<')
TEXT = re.compile(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S)
TAG = re.compile(r"<[^>]+>")


def _clean(value: str) -> str:
    value = re.sub(r"<br\s*/?>", "\n", value)
    value = TAG.sub("", value)
    value = html.unescape(value)
    return re.sub(r"\n{3,}", "\n\n", value).strip()


def _count(value: str) -> float:
    value = (value or "").strip().upper().replace(",", "")
    mult = 1.0
    if value.endswith("K"):
        mult, value = 1_000.0, value[:-1]
    elif value.endswith("M"):
        mult, value = 1_000_000.0, value[:-1]
    try:
        return float(value) * mult
    except ValueError:
        return 0.0


class TelegramPublic(Collector):
    key = "telegram"
    kind = "social"
    platform = "telegram"
    label = "Telegram public channels (t.me/s preview)"

    def targets(self, ctx: Context) -> list[str]:
        return [c.lstrip("@") for c in ctx.cfg.get("collectors.telegram.channels", [])]

    def fetch(self, ctx: Context) -> list[RawItem]:
        out: list[RawItem] = []
        for channel in self.targets(ctx):
            url = f"https://t.me/s/{channel}"
            try:
                page = http.text(url)
            except Exception as exc:
                ctx.error(f"telegram: {channel}: {exc}")
                continue
            for match in BLOCK.finditer(page):
                block = match.group(1)
                ident = POST_ID.search(block)
                if not ident:
                    continue
                name, post_id = ident.group(1), ident.group(2)
                body = TEXT.search(block)
                text = _clean(body.group(1)) if body else ""
                if not text:
                    continue
                stamp = WHEN.search(block)
                views = VIEWS.search(block)
                out.append(
                    RawItem(
                        platform=self.platform,
                        external_id=f"{name}/{post_id}",
                        source_key=self.key,
                        text=text,
                        url=f"https://t.me/{name}/{post_id}",
                        author=name,
                        created_at=parse_iso(stamp.group(1) if stamp else "") or ctx.now,
                        engagement={"views": _count(views.group(1)) if views else 0.0},
                        meta={"channel": name, "published": stamp.group(1) if stamp else ""},
                    )
                )
        return out
