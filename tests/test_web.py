"""Static checks for the shipped web shell.

These are not browser tests. They pin the invariants that broke in production
and that no Python unit test could see: a translation parser without the `fa`
key, sub-12px copy, a meta CSP directive browsers ignore, and a scorecard whose
weights do not add up.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "trendpilot" / "api" / "web"

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _number(value: str) -> float:
    return float(value.translate(PERSIAN_DIGITS))


class TranslationParserTests(unittest.TestCase):
    def test_parser_accepts_a_key_list(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function parseComposed(raw, keys = COMPOSED_KEYS)", source)

    def test_static_hosting_skips_the_missing_translate_route(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        start = source.index("async function translatePost")
        block = source[start : start + 1200]
        self.assertIn("if (!isStatic())", block)

    def test_static_hosting_skips_the_missing_compose_route(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        start = source.index('api("/api/compose"')
        block = source[max(0, start - 400) : start]
        self.assertIn("if (!isStatic())", block)

    def test_translation_uses_the_fa_keys(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        start = source.index("async function translateDirect")
        block = source[start : start + 900]
        self.assertIn('["fa"', block)


class StylesheetTests(unittest.TestCase):
    def test_no_type_below_twelve_pixels(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        small = [m for m in re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", css) if float(m) < 12]
        self.assertEqual(small, [])

    def test_motion_is_optional(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)

    def test_old_orange_accent_is_gone(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertNotIn("#e23e1f", css.lower())
        self.assertNotIn("#ff6a45", css.lower())
        # The icons are generated from the same palette; the old vermilion
        # survived there for a whole pass after the CSS was fixed.
        maker = (ROOT / "scripts" / "make_icons.py").read_text(encoding="utf-8")
        self.assertNotIn("(226, 62, 31)", maker)
        self.assertIn("(14, 124, 107)", maker)
        manifest = (WEB / "manifest.webmanifest").read_text(encoding="utf-8")
        self.assertNotIn("#f4f1ea", manifest.lower())


class ShellTests(unittest.TestCase):
    def test_meta_csp_does_not_pretend_to_set_frame_ancestors(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        meta = html[
            html.index("Content-Security-Policy") : html.index("Content-Security-Policy") + 600
        ]
        self.assertNotIn("frame-ancestors", meta)

    def test_static_hosts_get_real_headers(self):
        headers = (WEB / "_headers").read_text(encoding="utf-8")
        self.assertIn("X-Frame-Options: DENY", headers)
        self.assertIn("Referrer-Policy", headers)

    def test_theme_control_is_a_full_touch_target(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn(".icobtn { width: 44px; height: 44px;", css)

    def test_service_worker_cache_was_bumped(self):
        sw = (WEB / "sw.js").read_text(encoding="utf-8")
        self.assertIn('CACHE = "tp-shell-v9"', sw)
        self.assertNotIn('"./content.json"', sw)

    def test_the_precache_uses_the_versions_the_page_asks_for(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        sw = (WEB / "sw.js").read_text(encoding="utf-8")
        asked = re.findall(r'(?:src|href)="(\./[^"]+\?v=\d+)"', html)
        self.assertGreaterEqual(len(asked), 2)
        for asset in asked:
            self.assertIn(f'"{asset}"', sw)

    def test_a_shared_link_has_a_preview(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for tag in ["og:title", "og:description", "og:image", "twitter:card", "canonical"]:
            self.assertIn(tag, html)

    def test_settings_counts_stale_sources_as_not_healthy(self):
        source = (WEB / "app.js").read_text(encoding="utf-8")
        start = source.index("function renderSettings")
        block = source[start : start + 700]
        self.assertIn("r.fresh !== false", block)


class ScorecardTests(unittest.TestCase):
    # Only the weighted table is the score. Later sections also have a numeric
    # column (the gap table, for one); summing every row in the file counted
    # those weights too and failed the gate for the wrong reason.
    def _weighted_table(self) -> tuple[str, list[tuple[str, str, str]]]:
        text = (ROOT / "SCORECARD.md").read_text(encoding="utf-8")
        start = text.index("## جدول وزنی")
        end = text.index("\n## ", start + 1)
        rows = re.findall(
            r"^\|\s*([^|]+?)\s*\|\s*([0-9۰-۹]+)\s*\|\s*([0-9۰-۹.]+)\s*\|",
            text[start:end],
            re.M,
        )
        return text, rows

    def _published(self) -> float:
        text, _ = self._weighted_table()
        match = re.search(r"نمرهٔ محصول:\s*([0-9۰-۹]+(?:[.][0-9۰-۹]+)?)\s*از\s*۱۰۰", text)
        self.assertIsNotNone(match, "the headline score is missing")
        assert match is not None
        return _number(match.group(1))

    def test_weights_sum_to_one_hundred(self):
        _, rows = self._weighted_table()
        weights = [_number(row[1]) for row in rows]
        self.assertGreaterEqual(len(weights), 10)
        self.assertEqual(sum(weights), 100.0)

    def test_weighted_average_matches_the_published_number(self):
        _, rows = self._weighted_table()
        total = sum(_number(weight) * _number(score) for _, weight, score in rows)
        # Each axis is scored out of ten and the weights already sum to 100,
        # so the weighted average is total / 10 on the published 0-100 scale.
        self.assertAlmostEqual(total / 10, self._published(), delta=0.15)


class DigestCitationTests(unittest.TestCase):
    """Every shipped idea must say where it came from, and point at it.

    Before this, 24 of 109 ideas had no `source` field at all and no idea
    carried its own citation: the card borrowed its topic's links, so a reader
    could not check one hook without reading the whole topic.
    """

    def _digest(self) -> dict:
        import json

        path = ROOT / "web" / "public" / "data" / "digest.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_each_idea_declares_its_origin(self):
        ideas = self._digest().get("ideas") or []
        self.assertGreater(len(ideas), 0)
        missing = [idea.get("id") for idea in ideas if not (idea.get("source") or "").strip()]
        self.assertEqual(missing, [], f"{len(missing)} idea(s) ship without a source label")

    def test_each_idea_cites_a_real_topic_source(self):
        digest = self._digest()
        allowed: dict[str, set[str]] = {}
        for topic in digest.get("topics") or []:
            allowed[topic.get("key", "")] = {
                row["url"] for row in topic.get("evidence") or [] if row.get("url")
            }
        for idea in digest.get("ideas") or []:
            url = (idea.get("source_url") or "").strip()
            self.assertTrue(url.startswith("http"), f"idea {idea.get('id')} has no source_url")
            self.assertIn(
                url,
                allowed.get(idea.get("topic_key", ""), set()),
                f"idea {idea.get('id')} cites {url}, which its topic never published",
            )

    def test_each_idea_can_be_checked_without_leaving_the_card(self):
        """URL only locates the post; the quote proves what it said.

        The gate is data-aware: a source whose post is shorter than a sentence
        cannot supply an excerpt, and the publisher allows the same 10% slack as
        scripts/expand-ideas.mjs. Every provided quote must appear in the
        evidence of the idea's own topic, so a model cannot paraphrase a quote.
        """

        digest = self._digest()
        stats = (digest.get("stats") or {}).get("citations") or {}
        if not stats:
            self.skipTest("published snapshot predates the citation schema")
        ideas = digest.get("ideas") or []
        excerpts: dict[str, list[str]] = {}
        dates: dict[str, bool] = {}
        for topic in digest.get("topics") or []:
            rows = topic.get("evidence") or []
            excerpts[topic.get("key", "")] = [
                " ".join((row.get("excerpt") or "").split()) for row in rows
            ]
            dates[topic.get("key", "")] = any(row.get("published_at") for row in rows)
        # Only an idea whose own topic carries a citable sentence can be asked
        # for one; a stale cache is not the idea's fault.
        quotable = [
            i for i in ideas if any(len(x) >= 40 for x in excerpts.get(i.get("topic_key", ""), []))
        ]
        without_quote = [
            idea.get("id")
            for idea in quotable
            if len((idea.get("source_quote") or "").strip()) < 40
        ]
        self.assertLessEqual(len(without_quote), max(2, round(len(ideas) * 0.1)))
        dated = [idea for idea in ideas if dates.get(idea.get("topic_key", ""))]
        without_date = [idea.get("id") for idea in dated if not idea.get("source_published_at")]
        self.assertEqual(without_date, [], f"{len(without_date)} idea(s) cite no timestamp")
        for idea in ideas:
            quote = " ".join((idea.get("source_quote") or "").split())
            if not quote:
                continue
            # A half-quote looks checkable and says nothing. The app's citation
            # test and the publish gate read the same 40-character bar; letting
            # "gio lopez" through here let 13 cards ship as cited.
            self.assertGreaterEqual(
                len(quote),
                40,
                f"idea {idea.get('id')} quotes {len(quote)} characters, which is not a sentence",
            )
            pool = " ".join(excerpts.get(idea.get("topic_key", ""), []))
            self.assertIn(
                quote[:80],
                pool,
                f"idea {idea.get('id')} quotes text its topic never published",
            )
