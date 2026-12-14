"""Give a headline-only evidence row the article's own sentences.

RSS and Reddit hand the collector a title and nothing else: the item text is the
headline, so a topic built on such a row had exactly one quotable sentence and
published exactly one card. On 2026-12-14 the lead story of the day ("Anthropic
CEO says AI is unpredictable") shipped as a single card for that reason -- the
card was honest, the topic was empty.

This module fetches the linked page for rows whose excerpt is too thin and
appends the paragraph text to `excerpt`. It never writes an idea, never invents
a sentence and never edits the post: whatever it adds is markup the publisher
already serves. A failed fetch is silent by design -- the row keeps the headline
and the digest stays thin rather than failing the run.

X, Reddit, GitHub and Trend rows are skipped: their pages are a login wall, a
thread shell or a repository header, and the result would be worse than the
headline.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from collections.abc import Callable, Iterable
from html.parser import HTMLParser
from typing import Any

from . import http
from .pipeline import quote_sentences

#: Budget per run. Each fetch is one more chance for a blocked host to burn the
#: job's 30 minutes, and the thin topics are a handful, not a hundred.
MAX_FETCHES = 12
#: The excerpt cap the engine already uses for a post body.
MAX_CHARS = 1200

SKIP_HOSTS = (
    "x.com",
    "twitter.com",
    "reddit.com",
    "github.com",
    "youtube.com",
    "t.me",
    "trends.google.com",
    "news.google.com",
)

BLOCK_TAGS = {"p", "li", "blockquote", "h2", "h3"}


class _Paragraphs(HTMLParser):
    """Collect text inside paragraph-like tags, ignoring chrome."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._depth = 0
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "nav", "footer", "aside", "form"}:
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "nav", "footer", "aside", "form"}:
            self._skip = max(0, self._skip - 1)
        elif tag in BLOCK_TAGS:
            self._depth = max(0, self._depth - 1)

    def handle_data(self, data: str) -> None:
        if self._depth and not self._skip:
            text = " ".join(data.split())
            if text:
                self.parts.append(text)


def _navigation(text: str) -> bool:
    """A menu is a paragraph tag's worth of capitalized links, not a sentence.

    BBC renders its section menu as one run -- "Home News US & Canada UK UK
    Politics England N. Ireland ..." -- that is long, has no stop-word share and
    would otherwise be quoted as the article's opening line.
    """
    words = text.split()
    if len(words) < 8:
        return True
    capitals = sum(1 for word in words if word[:1].isupper())
    return capitals / len(words) > 0.45


def body_text(markup: str) -> str:
    """Paragraph text of a page, whitespace-collapsed and capped."""
    parser = _Paragraphs()
    try:
        parser.feed(markup or "")
        parser.close()
    except Exception:  # a truncated or hostile page must not break the run
        pass
    kept = [part for part in parser.parts if not _navigation(part)]
    text = " ".join(kept)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_CHARS]


def _fetchable(url: str) -> bool:
    if not url.startswith("http"):
        return False
    host = urllib.parse.urlsplit(url).netloc.lower()
    return not any(host == skip or host.endswith("." + skip) for skip in SKIP_HOSTS)


def _thin(rows: Iterable[Any]) -> list[Any]:
    return [
        row
        for row in rows
        if _fetchable(getattr(row, "url", "") or "")
        and len(quote_sentences(getattr(row, "excerpt", "") or "")) < 2
    ]


def enrich(
    topics: Iterable[Any],
    *,
    fetch: Callable[[str], str] = http.text,
    limit: int = MAX_FETCHES,
    log: Callable[[str], None] | None = None,
) -> int:
    """Append article prose to thin evidence rows. Returns the rows filled.

    Topics with the smallest quote pools go first: a topic with one sentence is
    the one that cannot publish, while a topic with six gains nothing.
    """
    order = sorted(
        topics,
        key=lambda topic: sum(
            len(quote_sentences(getattr(row, "excerpt", "") or ""))
            for row in (getattr(topic, "evidence", None) or [])
        ),
    )
    done: set[str] = set()
    filled = 0
    for topic in order:
        for row in _thin(getattr(topic, "evidence", None) or []):
            if filled >= limit:
                return filled
            url = getattr(row, "url", "") or ""
            if url in done:
                continue
            done.add(url)
            try:
                text = body_text(fetch(url))
            except Exception:
                continue
            if len(quote_sentences(text)) < 2:
                continue
            old = (getattr(row, "excerpt", "") or "").strip()
            row.excerpt = (f"{old} {text}".strip())[:MAX_CHARS]
            filled += 1
            if log:
                log(f"enriched {url} ({len(quote_sentences(text))} sentences)")
    return filled
