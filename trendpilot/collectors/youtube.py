"""YouTube channel uploads without an API key.

Primary route is the public Atom feed. Where youtube.com is blocked, the feed
endpoint is not reachable through the translate.goog bridge (Google refuses the
XML content type), so the channel page itself is parsed instead: ytInitialData
carries the same title, view count and publish age.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any

from .. import http
from ..models import RawItem
from ..util import parse_iso
from .base import Collector, Context

ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CHANNEL_ID = re.compile(
    r'"externalId":"(UC[\w-]{22})"|"channelId":"(UC[\w-]{22})"|channel/(UC[\w-]{22})'
)
VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
INITIAL = re.compile(r"var ytInitialData = (\{.*?\});</script>", re.S)
AGE = re.compile(
    r"(\d+)\s*(second|minute|hour|day|week|month|year|mo|s|m|h|d|w|y)s?\s+ago",
    re.I,
)
UNIT_HOURS = {
    "second": 1 / 3600,
    "minute": 1 / 60,
    "hour": 1,
    "day": 24,
    "week": 24 * 7,
    "month": 24 * 30,
    "year": 24 * 365,
    "s": 1 / 3600,
    "m": 1 / 60,
    "h": 1,
    "d": 24,
    "w": 24 * 7,
    "mo": 24 * 30,
    "y": 24 * 365,
}


def _count(value: str) -> float:
    text = (value or "").strip().upper().replace(",", "")
    match = re.search(r"([\d.]+)\s*([KMB]?)", text)
    if not match:
        return 0.0
    number = float(match.group(1))
    return number * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[match.group(2)]


def _age_seconds(value: str) -> int:
    match = AGE.search(value or "")
    if not match:
        return 0
    return int(float(match.group(1)) * UNIT_HOURS[match.group(2).lower()] * 3600)


def _text(node: Any) -> str:
    if not isinstance(node, dict):
        return str(node or "")
    if isinstance(node.get("content"), str):
        return node["content"]
    if isinstance(node.get("simpleText"), str):
        return node["simpleText"]
    runs = node.get("runs")
    if isinstance(runs, list):
        return "".join(str(run.get("text") or "") for run in runs if isinstance(run, dict))
    return ""


def _find(node: Any, key: str, out: list[dict[str, Any]], cap: int = 60) -> None:
    if len(out) >= cap:
        return
    if isinstance(node, dict):
        value = node.get(key)
        if isinstance(value, dict):
            out.append(value)
        for child in node.values():
            _find(child, key, out, cap)
    elif isinstance(node, list):
        for child in node:
            _find(child, key, out, cap)


def _metadata_parts(lockup: dict[str, Any]) -> list[str]:
    parts: list[str] = []
    rows = (
        lockup.get("metadata", {})
        .get("lockupMetadataViewModel", {})
        .get("metadata", {})
        .get("contentMetadataViewModel", {})
        .get("metadataRows", [])
    )
    if not isinstance(rows, list):
        return parts
    for row in rows:
        for part in row.get("metadataParts", []) if isinstance(row, dict) else []:
            if isinstance(part, dict):
                value = _text(part.get("text"))
                if value:
                    parts.append(value)
    return parts


def parse_channel_page(page: str, now: int, author: str) -> list[RawItem]:
    match = INITIAL.search(page)
    if not match:
        return []
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return []
    out: list[RawItem] = []
    seen: set[str] = set()

    lockups: list[dict[str, Any]] = []
    _find(data, "lockupViewModel", lockups)
    for lockup in lockups:
        video_id = str(lockup.get("contentId") or "")
        title = _text(lockup.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title"))
        if not video_id or not title or video_id in seen:
            continue
        seen.add(video_id)
        parts = _metadata_parts(lockup)
        views = _count(parts[0]) if parts else 0.0
        age = _age_seconds(parts[1]) if len(parts) > 1 else 0
        out.append(
            RawItem(
                platform="youtube",
                external_id=video_id,
                source_key="youtube",
                text=title,
                url=f"https://www.youtube.com/watch?v={video_id}",
                author=author,
                created_at=now - age,
                engagement={"views": views},
                meta={"via": "ytInitialData"},
            )
        )

    classic: list[dict[str, Any]] = []
    _find(data, "videoRenderer", classic)
    for video in classic:
        video_id = str(video.get("videoId") or "")
        title = _text(video.get("title"))
        if not video_id or not title or video_id in seen:
            continue
        seen.add(video_id)
        views = _count(_text(video.get("viewCountText")))
        age = _age_seconds(_text(video.get("publishedTimeText")))
        out.append(
            RawItem(
                platform="youtube",
                external_id=video_id,
                source_key="youtube",
                text=title,
                url=f"https://www.youtube.com/watch?v={video_id}",
                author=author,
                created_at=now - age,
                engagement={"views": views},
                meta={"via": "ytInitialData"},
            )
        )
    return out


def resolve_channel(target: str) -> str:
    """Accept a channel id, a handle (@name) or a URL, return UC... id."""
    if target.startswith("UC") and len(target) == 24:
        return target
    if "channel/" in target:
        found = re.search(r"channel/(UC[\w-]{22})", target)
        if found:
            return found.group(1)
    handle = target
    if "youtube.com/" in target:
        handle = target.split("youtube.com/", 1)[1].split("/")[0].split("?")[0]
    if not handle.startswith("@") and not handle.startswith("user/"):
        handle = "@" + handle
    page = http.text(f"https://www.youtube.com/{handle}")
    found = CHANNEL_ID.search(page)
    return next((group for group in found.groups() if group), "") if found else ""


class YouTubeChannels(Collector):
    key = "youtube"
    kind = "video"
    platform = "youtube"
    label = "YouTube channel uploads (RSS, HTML fallback)"

    def targets(self, ctx: Context) -> list[str]:
        return list(ctx.cfg.get("collectors.youtube.channels", []))

    def fetch(self, ctx: Context) -> list[RawItem]:
        out: list[RawItem] = []
        for target in self.targets(ctx):
            try:
                channel_id = resolve_channel(target) if not target.startswith("UC") else target
            except Exception as exc:
                ctx.error(f"youtube: resolve {target}: {exc}")
                continue
            if not channel_id:
                ctx.error(f"youtube: cannot resolve {target}")
                continue
            items: list[RawItem] = []
            try:
                xml_text = http.text(
                    f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
                )
                root = ET.fromstring(xml_text)
            except Exception as feed_exc:
                try:
                    page = http.text(f"https://www.youtube.com/channel/{channel_id}/videos")
                    items = parse_channel_page(page, ctx.now, target)
                except Exception as page_exc:
                    ctx.error(f"youtube: {target}: {feed_exc} / {page_exc}")
                    continue
                if not items:
                    ctx.error(f"youtube: {target}: empty page fallback ({feed_exc})")
                out.extend(items)
                continue
            for entry in root.findall(f"{ATOM}entry"):
                video_id = entry.findtext(f"{ATOM}id") or ""
                match = VIDEO_ID.search(video_id)
                title = entry.findtext(f"{ATOM}title") or ""
                if not title:
                    continue
                published = entry.findtext(f"{ATOM}published") or ""
                views = 0.0
                stats = entry.find(f"{MEDIA}group/{MEDIA}community/{MEDIA}statistics")
                if stats is not None:
                    views = float(stats.get("views") or 0)
                items.append(
                    RawItem(
                        platform=self.platform,
                        external_id=match.group(1) if match else video_id,
                        source_key=self.key,
                        text=title,
                        url=f"https://www.youtube.com/watch?v={match.group(1) if match else video_id}",
                        author=entry.findtext(f"{ATOM}author/{ATOM}name") or target,
                        created_at=parse_iso(published) or ctx.now,
                        engagement={"views": views},
                        meta={"channel_id": channel_id, "published": published},
                    )
                )
            out.extend(items)
        return out
