"""Public readers for X, LinkedIn and Instagram: no cookie, no account.

The three session-gated platforms have a second, weaker door that is always
open: the pages a logged-out browser gets.

* **X** renders the profile timeline for anonymous visitors as schema.org
  microdata. Each post is an ``<article itemid=".../status/<id>">`` with the
  text, the timestamp and the interaction counters (likes, replies, reposts).
  Through the reader bridge it survives a filtered network.
* **LinkedIn** puts a JSON-LD graph on every profile whose ``Article`` nodes are
  that person's own long-form posts: headline, ``datePublished`` and a
  ``LikeAction`` counter. One request per person.
* **Instagram** publishes captions through its public oEmbed endpoint. The
  permalink is the hard part; Instagram answers Google's proxy with 400 and its
  viewers with 403/429, so this collector mines post links out of the corpus and
  optionally asks a search engine (see ``InstagramPublic``).

What this door cannot give is the full feed and the private metrics: reach,
impressions, saves. Those stay with the home runner. Missing numbers are left
at zero, never guessed: the digest is supposed to be honest about that.
"""

from __future__ import annotations

import html
import json
import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import quote, unquote

from .. import http
from ..models import RawItem
from .base import Collector, Context
from .feeds import parse_feed

X_ARTICLE = re.compile(r"<article\b.*?</article>", re.S)
X_STATUS = re.compile(r'itemid="https://x\.com/([^/"]+)/status/(\d+)"')
LD_JSON = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
IG_CODE = re.compile(r"instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]{6,20})")
OEMBED = "https://www.instagram.com/api/v1/oembed/?url={url}"
# A public RSSHub mirror: no key, no account, one request per profile.
RSSHUB = "https://rsshub.liumingye.cn"
# Fallback viewer, reached through the reader bridge when the host itself does
# not answer (the bridge rewrites the host to *.translate.goog).
VIEWER = "www.pixnoy.com"


def _iso(value: str | None) -> int:
    """ISO-8601 to epoch seconds. Unparseable dates become 0 (unknown)."""
    text = (value or "").strip()
    if not text:
        return 0
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def _meta(block: str, prop: str) -> str:
    """Read a microdata property regardless of attribute order."""
    for pattern in (
        rf'itemprop="{prop}"[^>]*content="([^"]*)"',
        rf'content="([^"]*)"[^>]*itemprop="{prop}"',
    ):
        match = re.search(pattern, block)
        if match:
            return html.unescape(match.group(1))
    return ""


def _interactions(block: str) -> dict[str, float]:
    """Map schema.org InteractionCounter blocks onto our engagement keys.

    The author's own follower counters sit in the same article, so the type has
    to be read, not the position: FollowAction means the account's audience,
    not how the post performed.
    """
    counts: dict[str, float] = {}
    for chunk in block.split('itemprop="interactionStatistic"')[1:]:
        window = chunk[:700]
        kind = re.search(r"content=\"https?://schema\.org/(\w+)\"", window)
        number = re.search(
            r'content="(\d+)"[^>]*itemprop="userInteractionCount"', window
        ) or re.search(r'itemprop="userInteractionCount"[^>]*content="(\d+)"', window)
        if not kind or not number:
            continue
        value = float(number.group(1))
        name = kind.group(1)
        if "Like" in name:
            counts["likes"] = value
        elif "Share" in name or "Retweet" in name:
            counts["shares"] = value
        elif "Comment" in name or "Reply" in name:
            counts["comments"] = value
        elif "View" in name:
            counts["views"] = value
    replies = _meta(block, "commentCount")
    if replies.isdigit() and not counts.get("comments"):
        counts["comments"] = float(replies)
    return counts


def parse_x_profile(
    page: str, handle: str, now: int, limit: int = 15, max_age_days: int = 21
) -> list[RawItem]:
    """Posts written by ``handle`` on a logged-out X profile page."""
    wanted = handle.lower().lstrip("@")
    out: list[RawItem] = []
    seen: set[str] = set()
    for block in X_ARTICLE.findall(page):
        match = X_STATUS.search(block)
        if not match or match.group(1).lower() != wanted:
            continue
        post_id = match.group(2)
        if post_id in seen:
            continue
        text = _meta(block, "text").strip()
        if not text:
            continue
        # A reply opens with @handle and carries no standalone idea; it used to
        # become a cluster label ("Thank you for raising this..."). Quotes and
        # link-only stubs are noise for a trend radar too.
        if text.startswith("@"):
            continue
        if len(text) < 40 and "http" in text:
            continue
        # schema.org marks a reply's parent in isBasedOn; the post is then a
        # conversation fragment, not something to build a trend on.
        if 'itemprop="isBasedOn"' in block:
            continue
        created = _iso(_meta(block, "datePublished"))
        if created and now - created > max_age_days * 86400:
            continue
        seen.add(post_id)
        out.append(
            RawItem(
                platform="x",
                external_id=post_id,
                source_key="x_public",
                text=text[:1500],
                url=f"https://x.com/{wanted}/status/{post_id}",
                author=_meta(block, "name") or wanted,
                created_at=created or now,
                engagement=_interactions(block),
                meta={"via": "public-profile", "handle": wanted},
            )
        )
        if len(out) >= limit:
            break
    return out


def _ld_nodes(page: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for raw in LD_JSON.findall(page):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict):
            graph = data.get("@graph")
            if isinstance(graph, list):
                nodes.extend(node for node in graph if isinstance(node, dict))
            else:
                nodes.append(data)
        elif isinstance(data, list):
            nodes.extend(node for node in data if isinstance(node, dict))
    return nodes


def _like_count(node: dict[str, Any]) -> float:
    stat = node.get("interactionStatistic")
    rows = stat if isinstance(stat, list) else [stat] if isinstance(stat, dict) else []
    for row in rows:
        kind = str(row.get("interactionType", ""))
        count = row.get("userInteractionCount")
        if "Like" in kind and isinstance(count, (int, float)):
            return float(count)
        if isinstance(count, (int, float)) and not kind:
            return float(count)
    return 0.0


def parse_linkedin_profile(page: str, person: str, now: int, limit: int = 10) -> list[RawItem]:
    """Long-form posts from a logged-out LinkedIn profile (JSON-LD graph)."""
    handle = person.strip("/").split("/")[-1].lower()
    out: list[RawItem] = []
    seen: set[str] = set()
    for node in _ld_nodes(page):
        if node.get("@type") not in ("Article", "BlogPosting", "SocialMediaPosting"):
            continue
        headline = str(node.get("headline") or "").strip()
        url = str(node.get("url") or "").strip()
        if not headline or url in seen:
            continue
        created = _iso(str(node.get("datePublished") or ""))
        if created and now - created > 90 * 86400:
            continue
        author = node.get("author")
        if isinstance(author, dict):
            author = author.get("name")
        activity = re.search(r"activity[:-](\d{15,25})", url)
        seen.add(url)
        out.append(
            RawItem(
                platform="linkedin",
                external_id=activity.group(1) if activity else url,
                source_key="linkedin_public",
                text=headline[:1500],
                url=url,
                author=str(author or handle),
                created_at=created or now,
                engagement={"likes": _like_count(node)},
                meta={"via": "public-profile", "handle": handle},
            )
        )
        if len(out) >= limit:
            break
    return out


def parse_instagram_codes(page: str, limit: int = 10) -> list[str]:
    """Ordered, de-duplicated post shortcodes from a search result page."""
    out: list[str] = []
    # DuckDuckGo wraps links in ?uddg=<percent-encoded>, Bing RSS keeps them raw.
    for text in (html.unescape(page), unquote(html.unescape(page))):
        for code in IG_CODE.findall(text):
            if code not in out:
                out.append(code)
    return out[:limit]


VIEWER_POST = re.compile(r'/post/(\d{10,25})/"')
VIEWER_ALT = re.compile(r'alt="([^"]{0,4000})"')


def parse_viewer_profile(page: str) -> list[tuple[str, str]]:
    """(post id, caption) pairs from a Pixnoy profile page.

    The page renders the last dozen posts as a grid: one anchor to
    ``/post/<id>/`` followed by the cover image whose ``alt`` carries the whole
    caption. Order is newest first, so the reader keeps it.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    anchors = list(VIEWER_POST.finditer(page))
    for index, anchor in enumerate(anchors):
        post_id = anchor.group(1)
        if post_id in seen:
            continue
        end = anchors[index + 1].start() if index + 1 < len(anchors) else len(page)
        caption = VIEWER_ALT.search(page, anchor.end(), end)
        if not caption:
            continue
        text = " ".join(html.unescape(caption.group(1)).split())
        if len(text) < 20:  # an empty alt means a video or a broken cover
            continue
        seen.add(post_id)
        out.append((post_id, text))
    return out


class XPublic(Collector):
    key = "x_public"
    kind = "social"
    platform = "x"
    label = "X / Twitter (public profile)"

    def targets(self, ctx: Context) -> list[str]:
        return [str(a) for a in ctx.cfg.get("collectors.x_public.accounts", [])]

    def fetch(self, ctx: Context) -> list[RawItem]:
        limit = int(ctx.cfg.get("collectors.x_public.limit_per_account", 15))
        items: list[RawItem] = []
        for index, account in enumerate(self.targets(ctx)):
            handle = account.lstrip("@")
            # The reader bridge rate-limits a burst: a two-second gap keeps five
            # profiles inside the budget, an instant burst does not.
            if index:
                time.sleep(2.0)
            page = ""
            reason = ""
            for attempt in range(2):
                try:
                    page = http.text(f"https://x.com/{handle}")
                    break
                except Exception as exc:
                    reason = str(exc)[:200]
                    if "429" in reason and attempt == 0:
                        time.sleep(6.0)  # back off, then one retry
                        continue
                    ctx.log(f"  x @{handle}: {exc}")
                    break
            if not page:
                # Carry the reason: a 429 is a throttle that clears in a minute,
                # not a block, and the digest status must say which.
                ctx.error(f"x @{handle}: unreachable ({reason})")
                continue
            posts = parse_x_profile(page, handle, ctx.now, limit)
            if not posts:
                # A rendered timeline with no original post simply means the
                # account only reposted: a miss, not a broken source.
                if "<article" not in page:
                    ctx.error(f"x @{handle}: timeline did not render")
                else:
                    ctx.log(f"  x @{handle}: no original post in 21 days")
                continue
            items.extend(posts)
            ctx.log(f"  x @{handle}: {len(posts)} posts")
        return items


class LinkedInPublic(Collector):
    key = "linkedin_public"
    kind = "social"
    platform = "linkedin"
    label = "LinkedIn (public profile)"

    def targets(self, ctx: Context) -> list[str]:
        return [str(p) for p in ctx.cfg.get("collectors.linkedin_public.people", [])]

    def fetch(self, ctx: Context) -> list[RawItem]:
        limit = int(ctx.cfg.get("collectors.linkedin_public.limit_per_person", 10))
        items: list[RawItem] = []
        for index, person in enumerate(self.targets(ctx)):
            handle = person.strip("/").split("/")[-1]
            if index:
                time.sleep(2.0)  # 999 arrives in bursts, not per profile
            try:
                page = http.text(f"https://www.linkedin.com/in/{handle}")
            except Exception as exc:
                ctx.error(f"linkedin {handle}: {exc}")
                continue
            posts = parse_linkedin_profile(page, handle, ctx.now, limit)
            if not posts:
                ctx.error(f"linkedin {handle}: no posts in the public page")
                continue
            items.extend(posts)
            ctx.log(f"  linkedin {handle}: {len(posts)} posts")
        return items


def parse_instagram_feed(xml_text: str, account: str, now: int, limit: int = 8) -> list[RawItem]:
    """Real captions from an RSSHub Instagram feed.

    The `description` carries the whole caption; the `title` is truncated with
    an ellipsis, so it is not used. A row without a post permalink cannot be
    linked back to the platform and is dropped.
    """
    out: list[RawItem] = []
    for entry in parse_feed(xml_text)[:limit]:
        caption = html.unescape(re.sub(r"<[^>]+>", " ", entry.get("summary") or ""))
        caption = " ".join(caption.split())
        codes = IG_CODE.findall(str(entry.get("link") or ""))
        if not caption or len(caption) < 20 or not codes:
            continue
        code = codes[0]
        out.append(
            RawItem(
                platform="instagram",
                external_id=code,
                source_key="instagram_public",
                text=caption[:1500],
                url=f"https://www.instagram.com/p/{code}/",
                author=account,
                created_at=int(entry.get("created_at") or now),
                meta={"via": "rsshub", "published_at": "feed"},
            )
        )
    return out


class InstagramPublic(Collector):
    """Instagram captions from the doors that still answer anonymously.

    Instagram itself refuses this network (the filter matches the URL text, not
    the host), answers Google's translation proxy on post pages with 429, and
    sends profile pages to a login wall. Three doors remain:

    1. **A public RSSHub mirror** publishes a profile's last ~20 posts as RSS
       with the full caption, the permalink and the publish date. This is the
       primary path: one request per account, no key.
    2. **oEmbed through the reader bridge** returns the caption and author for
       any post permalink, for the links mined out of the corpus.
    3. **Public viewers** render a profile's last dozen posts as HTML with the
       caption in the image `alt` text; used only when the mirror is down.

    None of them returns likes, saves or impressions: those stay with the home
    runner. Missing numbers are left at zero, never guessed.
    """

    key = "instagram_public"
    kind = "social"
    platform = "instagram"
    label = "Instagram (public captions)"

    def targets(self, ctx: Context) -> list[str]:
        accounts = ctx.cfg.get("collectors.instagram_public.accounts", []) or ctx.cfg.get(
            "collectors.instagram_public.viewers", []
        )
        return [str(a).strip().lstrip("@").strip("/") for a in accounts]

    def _from_corpus(self, ctx: Context, limit: int) -> list[str]:
        conn = getattr(ctx, "conn", None)
        if conn is None:
            return []
        since = ctx.now - 7 * 86400
        rows = conn.execute(
            """SELECT text, url FROM items
               WHERE created_at >= ? AND (text LIKE '%instagram.com/%' OR url LIKE '%instagram.com/%')""",
            (since,),
        ).fetchall()
        codes: list[str] = []
        for text, url in rows:
            for code in IG_CODE.findall(f"{url or ''} {text or ''}"):
                if code not in codes:
                    codes.append(code)
        return codes[:limit]

    def _from_search(self, ctx: Context, topic: str, limit: int) -> list[str]:
        query = quote(f'site:instagram.com/p "{topic}"')
        for url in (
            f"https://lite.duckduckgo.com/lite/?q={query}&kl=us-en",
            f"https://www.bing.com/search?q={query}&format=rss",
        ):
            try:
                codes = parse_instagram_codes(http.text(url), limit)
            except Exception:
                continue
            if codes:
                return codes
        return []

    def _from_rsshub(self, ctx: Context, limit: int) -> list[RawItem]:
        """Captions from a public RSSHub mirror, preferring the freshest one.

        A mirror that answers with a 6-day-old cache used to win the loop simply
        by answering first, so Instagram looked permanently stale. Every mirror
        is now scored by the age of its newest post and the best one is kept;
        the loop stops early once a mirror is fresh enough.
        """
        bases = list(ctx.cfg.get("collectors.instagram_public.rsshub", []) or [RSSHUB])
        items: list[RawItem] = []
        for account in self.targets(ctx):
            best: list[RawItem] = []
            best_age: float | None = None
            chosen = ""
            for base in bases:
                url = f"{str(base).rstrip('/')}/instagram/user/{quote(account)}"
                xml_text = ""
                for attempt in range(2):
                    try:
                        xml_text = http.text(url)
                        break
                    except Exception as exc:
                        # The mirror answers 503 while it warms its own cache.
                        if attempt:
                            ctx.log(f"  instagram rsshub {base} {account}: {exc}")
                        else:
                            time.sleep(3)
                if not xml_text:
                    continue
                found = parse_instagram_feed(xml_text, account, ctx.now, limit)
                if not found:
                    continue
                newest = max(int(item.created_at or 0) for item in found)
                age = max(0.0, (ctx.now - newest) / 3600.0)
                if best_age is None or age < best_age:
                    best, best_age, chosen = found, age, str(base)
                if age <= 24:
                    break
            if best:
                items.extend(best)
                ctx.log(
                    f"  instagram {account}: {len(best)} captions from {chosen} "
                    f"(newest {best_age:.0f}h)"
                )
            else:
                ctx.log(f"  instagram {account}: no mirror answered")
        return items

    def _enrich(self, codes: list[str], now: int) -> list[RawItem]:
        items: list[RawItem] = []
        for code in codes:
            url = f"https://www.instagram.com/p/{code}/"
            payload: Any = None
            for request_url in (
                OEMBED.format(url=quote(url, safe="")),
                http.bridged(OEMBED.format(url=quote(url, safe=""))),
            ):
                try:
                    payload = http.json_get(request_url)
                except Exception:
                    continue
                if isinstance(payload, dict) and payload.get("title"):
                    break
                payload = None
            if not isinstance(payload, dict):
                continue  # one dead embed is a miss, not a broken source
            caption = str(payload.get("title") or "").strip()
            if not caption:
                continue
            items.append(
                RawItem(
                    platform="instagram",
                    external_id=code,
                    source_key="instagram_public",
                    text=caption[:1500],
                    url=url,
                    author=str(payload.get("author_name") or ""),
                    created_at=now,
                    meta={"via": "public-oembed", "published_at": "unknown"},
                )
            )
        return items

    def _from_viewers(self, ctx: Context, limit: int) -> list[RawItem]:
        hosts = ctx.cfg.get("collectors.instagram_public.viewer_hosts", []) or [VIEWER]
        items: list[RawItem] = []
        for account in self.targets(ctx):
            for host in hosts:
                page_url = f"https://{str(host).rstrip('/')}/profile/{account}/"
                try:
                    page = http.text(page_url)
                except Exception:
                    try:
                        page = http.text(http.bridged(page_url))
                    except Exception as exc:
                        ctx.log(f"  instagram viewer {account} @{host}: {exc}")
                        continue
                found = 0
                for post_id, caption in parse_viewer_profile(page)[:limit]:
                    items.append(
                        RawItem(
                            platform="instagram",
                            external_id=post_id,
                            source_key="instagram_public",
                            text=caption[:1500],
                            url=f"https://{host}/post/{post_id}/",
                            author=account,
                            created_at=ctx.now,
                            meta={"via": "public-viewer", "published_at": "unknown"},
                        )
                    )
                    found += 1
                if found:
                    ctx.log(f"  instagram viewer {account}: {found} posts")
                    break
        return items

    def fetch(self, ctx: Context) -> list[RawItem]:
        limit = int(ctx.cfg.get("collectors.instagram_public.limit", 8))
        discover = bool(ctx.cfg.get("collectors.instagram_public.discover", False))
        items = self._from_rsshub(ctx, limit)
        if not items:
            items = self._from_viewers(ctx, limit)
        codes = self._from_corpus(ctx, limit)
        if not codes and discover:
            for topic in ctx.cfg.get("collectors.instagram_public.topics", []):
                codes = self._from_search(ctx, str(topic), limit)
                if codes:
                    ctx.log(f"  instagram: {len(codes)} posts found for '{topic}'")
                    break
        known = {item.external_id for item in items}
        items.extend(item for item in self._enrich(codes, ctx.now) if item.external_id not in known)
        if items:
            ctx.log(f"  instagram: {len(items)} captions")
        else:
            ctx.log("  instagram: no public caption available")
        return items
