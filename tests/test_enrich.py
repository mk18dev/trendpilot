"""A headline is not a story: the collector's thin rows get the article's prose."""

from __future__ import annotations

import unittest
from dataclasses import dataclass

from trendpilot import enrich
from trendpilot.pipeline import quote_sentences


@dataclass
class Row:
    url: str
    platform: str = "google_news"
    title: str = ""
    excerpt: str = ""


@dataclass
class Topic:
    key: str
    evidence: list


ARTICLE = """
<html><head><style>.x{color:red}</style></head><body>
<nav>Home · Tech · Subscribe</nav>
<article>
<h1>Anthropic CEO on AI risk</h1>
<p>Anthropic's chief executive said the technology is unpredictable and that
industry leaders need to be deeply concerned about the pace of change.</p>
<p>He argued that safety work has to happen before deployment, not after a
failure makes the case for it in public.</p>
<script>window.track = 1;</script>
</article><footer>© 2026</footer></body></html>
"""


class BodyTextTests(unittest.TestCase):
    def test_paragraphs_only_no_nav_script_or_css(self):
        text = enrich.body_text(ARTICLE)
        self.assertIn("unpredictable", text)
        self.assertIn("before deployment", text)
        self.assertNotIn("Home · Tech", text)
        self.assertNotIn("window.track", text)
        self.assertNotIn("color:red", text)

    def test_a_truncated_page_keeps_what_it_has(self):
        self.assertIn(
            "unpredictable",
            enrich.body_text("<p>Anthropic said the technology is unpredictable and leaders"),
        )

    def test_empty_markup_returns_empty(self):
        self.assertEqual("", enrich.body_text(""))


class EnrichTests(unittest.TestCase):
    def test_a_headline_row_gains_the_articles_sentences(self):
        row = Row(url="https://example.com/a", excerpt="Anthropic CEO says AI is unpredictable")
        topic = Topic(key="t", evidence=[row])
        calls: list[str] = []

        def fetch(url: str) -> str:
            calls.append(url)
            return ARTICLE

        filled = enrich.enrich([topic], fetch=fetch)
        self.assertEqual(1, filled)
        self.assertEqual(["https://example.com/a"], calls)
        sentences = quote_sentences(row.excerpt)
        self.assertGreaterEqual(len(sentences), 2)
        self.assertTrue(row.excerpt.startswith("Anthropic CEO says AI is unpredictable"))

    def test_a_blocked_host_is_never_fetched(self):
        row = Row(url="https://www.reddit.com/r/x/comments/1", excerpt="A short headline")
        topic = Topic(key="t", evidence=[row])

        def fetch(url: str) -> str:  # pragma: no cover - must not run
            raise AssertionError("fetched a login wall")

        self.assertEqual(0, enrich.enrich([topic], fetch=fetch))

    def test_a_failing_fetch_keeps_the_headline(self):
        row = Row(url="https://example.com/b", excerpt="A headline worth one card")
        topic = Topic(key="t", evidence=[row])

        def fetch(url: str) -> str:
            raise OSError("blocked")

        self.assertEqual(0, enrich.enrich([topic], fetch=fetch))
        self.assertEqual("A headline worth one card", row.excerpt)

    def test_a_page_with_no_prose_does_not_pad_the_row(self):
        row = Row(url="https://example.com/c", excerpt="Short headline")
        topic = Topic(key="t", evidence=[row])
        self.assertEqual(0, enrich.enrich([topic], fetch=lambda url: "<p>short</p>"))
        self.assertEqual("Short headline", row.excerpt)

    def test_the_thinnest_topic_is_served_first_and_the_budget_holds(self):
        thin = Topic(key="thin", evidence=[Row(url="https://example.com/1", excerpt="One line")])
        rich = Topic(
            key="rich",
            evidence=[
                Row(
                    url="https://example.com/2",
                    excerpt=(
                        "Anthropic's chief executive said the technology is unpredictable and that "
                        "industry leaders need to be deeply concerned about the pace of change. "
                        "He argued that safety work has to happen before deployment, not after."
                    ),
                )
            ],
        )
        calls: list[str] = []

        def fetch(url: str) -> str:
            calls.append(url)
            return ARTICLE

        enrich.enrich([rich, thin], fetch=fetch, limit=1)
        self.assertEqual(["https://example.com/1"], calls)
