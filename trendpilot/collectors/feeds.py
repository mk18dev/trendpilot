"""RSS-family collectors: Google Trends, Google News and any plain feed.

All three share the same parser: they are XML, free, keyless and stable enough
to be the backbone of a zero-budget deployment.
"""

from __future__ import annotations

import email.utils
import re
import xml.etree.ElementTree as ET
from typing import Any

from .. import http
from ..models import RawItem
from .base import Collector, Context

ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
HT = "{https://trends.google.com/trending/rss}"


def _parse_date(value: str | None) -> int:
    """RFC-822 (RSS) or ISO-8601 (Atom) to epoch seconds."""
    if not value:
        return 0
    value = value.strip()
    try:
        return int(email.utils.parsedate_to_datetime(value).timestamp())
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        from datetime import datetime

        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


parse_date = _parse_date


def _numbers(value: str) -> float:
    digits = re.sub(r"[^\d]", "", value or "")
    return float(digits) if digits else 0.0


def _text(node: ET.Element | None) -> str:
    if node is None:
        return ""
    return "".join(node.itertext()).strip()


def parse_feed(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    entries: list[dict[str, Any]] = []
    for node in root.iter():
        tag = node.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        entry: dict[str, Any] = {
            "title": _text(node.find("title")),
            "link": "",
            "summary": _text(node.find("description")) or _text(node.find("summary")),
            "published": "",
            "created_at": 0,
            "author": "",
            "guid": _text(node.find("guid")) or _text(node.find("id")),
            "traffic": 0.0,
        }
        link = node.find("link")
        if link is not None:
            entry["link"] = link.get("href") or _text(link)
        for candidate in ("pubDate", "published", "updated"):
            value = _text(node.find(candidate))
            if value:
                entry["published"] = value
                entry["created_at"] = _parse_date(value)
                break
        author = node.find("author")
        if author is not None:
            entry["author"] = _text(author.find("name")) or _text(author)
        traffic = node.find(f"{HT}approx_traffic")
        if traffic is not None:
            entry["traffic"] = _numbers(traffic.text or "")
        entries.append(entry)
    return entries


class _FeedBase(Collector):
    def feed_url(self, target: str, ctx: Context) -> str:
        return target

    def item_from_entry(
        self, entry: dict[str, Any], target: str, source_key: str
    ) -> RawItem | None:
        if not entry.get("title"):
            return None
        created = entry.get("created_at") or 0
        return RawItem(
            platform=self.platform,
            external_id=entry.get("guid") or entry.get("link") or entry["title"],
            source_key=source_key,
            text=f"{entry['title']}\n{entry.get('summary', '')}".strip(),
            url=entry.get("link", ""),
            author=entry.get("author", "") or target,
            created_at=created,
            engagement={"traffic": entry.get("traffic", 0.0)},
            meta={"target": target},
        )

    def fetch(self, ctx: Context) -> list[RawItem]:
        out: list[RawItem] = []
        for target in self.targets(ctx):
            url = self.feed_url(target, ctx)
            try:
                entries = parse_feed(http.text(url))
            except Exception as exc:  # one dead feed must not kill the run
                ctx.error(f"{self.key}: {target}: {exc}")
                continue
            for entry in entries:
                item = self.item_from_entry(entry, target, self.key)
                if item:
                    if not item.created_at:
                        item.created_at = ctx.now
                    out.append(item)
        return out


class GoogleTrends(_FeedBase):
    key = "google_trends"
    kind = "trend"
    platform = "google_trends"
    label = "Google Trends (daily RSS)"

    def targets(self, ctx: Context) -> list[str]:
        geos = ctx.cfg.get("collectors.google_trends.geos", ["US"])
        return list(geos)

    def feed_url(self, target: str, ctx: Context) -> str:
        return f"https://trends.google.com/trending/rss?geo={target}"

    def item_from_entry(self, entry, target, source_key):
        item = super().item_from_entry(entry, target, source_key)
        if item:
            term = entry["title"].strip()
            item.text = term
            item.author = f"google-trends:{target}"
            # Every entry's <link> is the RSS request itself, so the app's
            # "original source" button opened the feed, not the trend. Point it
            # at the trend's own Explore page.
            item.url = f"https://trends.google.com/trends/explore?geo={target}&q={http.quote(term)}"
            # Google Trends uses the feed URL as <guid> for every entry, so the
            # headline itself is the only stable identity.
            item.external_id = f"{target}:{term.lower()}"
            item.meta["geo"] = target
        return item


class GoogleNews(_FeedBase):
    key = "google_news"
    kind = "news"
    platform = "google_news"
    label = "Google News search (RSS)"

    def targets(self, ctx: Context) -> list[str]:
        return list(ctx.cfg.get("collectors.google_news.queries", []))

    def feed_url(self, target: str, ctx: Context) -> str:
        locale = ctx.cfg.get("collectors.google_news.locale", "en-US")
        hl, _, gl = locale.partition("-")
        return (
            "https://news.google.com/rss/search?q="
            f"{http.quote(target)}&hl={hl or 'en'}&gl={gl or 'US'}&ceid={gl or 'US'}:{hl or 'en'}"
        )

    @staticmethod
    def headline(title: str) -> str:
        """Google News appends a publisher to every headline. Drop it.

        Formats seen in the wild: ' - Publisher', ' – Publisher', ' — Publisher',
        ' | Publisher'. Only strip when the tail looks like a name, never when it
        is part of the sentence itself.
        """
        title = title.strip()
        for separator in (" — ", " – ", " | ", " - "):
            head, sep, tail = title.rpartition(separator)
            if sep and 0 < len(tail) <= 45 and ":" not in tail and len(head) > 15:
                return head.strip()
        return title

    def item_from_entry(self, entry, target, source_key):
        item = super().item_from_entry(entry, target, source_key)
        if item:
            item.text = self.headline(entry["title"])
            item.meta["query"] = target
            item.meta["publisher"] = entry["title"].rpartition(" - ")[2]
        return item


class RssFeed(_FeedBase):
    key = "rss"
    kind = "feed"
    platform = "rss"
    label = "Generic RSS feeds"

    def targets(self, ctx: Context) -> list[str]:
        return list(ctx.cfg.get("collectors.rss.feeds", []))
