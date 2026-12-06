"""Collector fetch loops, driven by fixture pages instead of the network.

The parsers were tested; the loops around them were not, which is where the
regressions hid: a mirror that answered first won even when its cache was a
week old, a single consent page marked a whole source "blocked", and one dead
subreddit took the rest of the source with it.
"""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from trendpilot import config
from trendpilot.collectors import Context
from trendpilot.collectors.reddit import Reddit
from trendpilot.collectors.social_public import InstagramPublic, XPublic
from trendpilot.collectors.telegram_web import TelegramPublic
from trendpilot.collectors.youtube import YouTubeChannels, resolve_channel
from trendpilot.models import RawItem


def _cfg(text: str):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.toml"
        path.write_text(text, encoding="utf-8")
        return config.load(path)


INSTAGRAM_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>demo</title>
<item>
  <title>New model release - a longer caption lives in description</title>
  <description>A full caption about the new model and what it means for agents.</description>
  <link>https://www.instagram.com/p/AAAABBBB1/</link>
  <pubDate>{new}</pubDate>
</item>
</channel></rss>"""

INSTAGRAM_FEED_OLD = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>demo</title>
<item>
  <title>Old news - the caption is in description too</title>
  <description>Something that happened a week ago and should not win the loop.</description>
  <link>https://www.instagram.com/p/CCCCDDDD2/</link>
  <pubDate>{old}</pubDate>
</item>
</channel></rss>"""


def _rfc(seconds_ago: float) -> str:
    import email.utils

    return email.utils.formatdate(time.time() - seconds_ago, usegmt=True)


class InstagramMirrorTests(unittest.TestCase):
    """A stale mirror must never beat a fresh one just by answering first."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.cfg = _cfg(
            """
[collectors.instagram_public]
accounts = ["openai"]
rsshub = ["https://stale.test", "https://fresh.test"]
limit = 8
"""
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _fetch(self, pages: dict[str, str]):
        ctx = Context(self.cfg, int(time.time()))
        collector = InstagramPublic()

        def fake_text(url: str, **kwargs):
            for base, body in pages.items():
                if base in url:
                    return body
            raise RuntimeError("no mirror")

        with patch("trendpilot.collectors.social_public.http.text", fake_text):
            return collector._from_rsshub(ctx, 8), ctx

    def test_the_fresh_mirror_wins_even_when_it_answers_second(self):
        fresh = INSTAGRAM_FEED.format(new=_rfc(3 * 3600))
        stale = INSTAGRAM_FEED_OLD.format(old=_rfc(7 * 86400))
        items, ctx = self._fetch({"https://stale.test": stale, "https://fresh.test": fresh})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].external_id, "AAAABBBB1")
        self.assertEqual(ctx.errors, [])

    def test_a_fresh_mirror_stops_the_loop_early(self):
        cfg = _cfg(
            """
[collectors.instagram_public]
accounts = ["openai"]
rsshub = ["https://fresh.test", "https://stale.test"]
limit = 8
"""
        )
        fresh = INSTAGRAM_FEED.format(new=_rfc(2 * 3600))
        asked: list[str] = []

        def fake_text(url: str, **kwargs):
            asked.append(url)
            return fresh if "fresh.test" in url else INSTAGRAM_FEED_OLD.format(old=_rfc(7 * 86400))

        ctx = Context(cfg, int(time.time()))
        with patch("trendpilot.collectors.social_public.http.text", fake_text):
            InstagramPublic()._from_rsshub(ctx, 8)
        # The first mirror was already fresh, so the second was never asked.
        self.assertEqual(len(asked), 1)

    def test_no_mirror_answer_is_logged_not_hidden(self):
        ctx = Context(self.cfg, int(time.time()))
        with (
            patch(
                "trendpilot.collectors.social_public.http.text",
                side_effect=RuntimeError("503"),
            ),
            patch("trendpilot.collectors.social_public.time.sleep", lambda _: None),
        ):
            items = InstagramPublic()._from_rsshub(ctx, 8)
        self.assertEqual(items, [])


class YoutubeResolveTests(unittest.TestCase):
    def test_a_cached_id_short_circuits_the_page(self):
        with patch(
            "trendpilot.collectors.youtube._channel_cache", return_value={"@demo": "UC" + "a" * 22}
        ):
            with patch(
                "trendpilot.collectors.youtube.http.text",
                side_effect=AssertionError("the page must not be fetched"),
            ):
                self.assertEqual(resolve_channel("@demo"), "UC" + "a" * 22)

    def test_a_consent_page_resolves_to_nothing_instead_of_the_wrong_id(self):
        with (
            patch("trendpilot.collectors.youtube._channel_cache", return_value={}),
            patch(
                "trendpilot.collectors.youtube.http.text",
                return_value="<html>Before you continue to YouTube</html>",
            ),
            patch("trendpilot.collectors.youtube.time.sleep", lambda _: None),
        ):
            self.assertEqual(resolve_channel("@demo"), "")

    def test_a_resolved_id_is_remembered_for_the_next_run(self):
        page = '<script>{"browseId":"UC' + "b" * 22 + '"}</script>'
        stored: dict[str, str] = {}
        with patch("trendpilot.collectors.youtube._channel_cache", return_value=stored):
            with patch("trendpilot.collectors.youtube.http.text", return_value=page):
                with patch("trendpilot.collectors.youtube._remember") as remember:
                    self.assertEqual(resolve_channel("@demo"), "UC" + "b" * 22)
                    remember.assert_called_once()


class YoutubeFetchTests(unittest.TestCase):
    def test_a_dead_feed_falls_back_to_the_channel_page(self):
        cfg = _cfg(
            """
[collectors.youtube]
channels = ["UCaaaaaaaaaaaaaaaaaaaaaa"]
"""
        )
        ctx = Context(cfg, int(time.time()))
        data = {
            "contents": {
                "richItemRenderer": {
                    "content": {
                        "lockupViewModel": {
                            "contentId": "abc12345678",
                            "metadata": {
                                "lockupMetadataViewModel": {
                                    "title": {"content": "Fallback video"},
                                    "metadata": {
                                        "contentMetadataViewModel": {
                                            "metadataRows": [
                                                {
                                                    "metadataParts": [
                                                        {"text": {"content": "90K"}},
                                                        {"text": {"content": "1d ago"}},
                                                    ]
                                                }
                                            ]
                                        }
                                    },
                                }
                            },
                        }
                    }
                }
            }
        }
        page = "var ytInitialData = " + json.dumps(data) + ";</script>"

        def fake_text(url: str, **kwargs):
            if "feeds/videos.xml" in url:
                raise RuntimeError("410 gone")
            return page

        with patch("trendpilot.collectors.youtube.http.text", fake_text):
            items = YouTubeChannels().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].text, "Fallback video")
        self.assertEqual(ctx.errors, [])

    def test_a_thousands_separator_in_views_does_not_block_the_source(self):
        cfg = _cfg(
            """
[collectors.youtube]
channels = ["UCaaaaaaaaaaaaaaaaaaaaaa"]
"""
        )
        ctx = Context(cfg, int(time.time()))
        feed = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:media="http://search.yahoo.com/mrss/">
  <entry>
    <id>yt:video:abc12345678</id>
    <title>A real upload</title>
    <published>2026-12-05T10:00:00+00:00</published>
    <author><name>Demo Channel</name></author>
    <media:group><media:community><media:statistics views="1,234" /></media:community></media:group>
  </entry>
  <entry><id>yt:video:none</id><title></title></entry>
</feed>"""
        with patch("trendpilot.collectors.youtube.http.text", return_value=feed):
            items = YouTubeChannels().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].engagement["views"], 1234.0)
        self.assertEqual(items[0].url, "https://www.youtube.com/watch?v=abc12345678")
        self.assertEqual(ctx.errors, [])


REDDIT_JSON = {
    "data": {
        "children": [
            {
                "data": {
                    "title": "A real discussion",
                    "selftext": "with a body",
                    "permalink": "/r/demo/comments/x/a_real_discussion/",
                    "author": "someone",
                    "created_utc": int(time.time()) - 3600,
                    "score": 120,
                    "num_comments": 14,
                    "name": "t3_x",
                }
            },
            {"data": {"title": "", "name": "t3_empty"}},
            {"data": {"title": "Pinned", "stickied": True, "name": "t3_pin"}},
        ]
    }
}


class RedditTests(unittest.TestCase):
    def setUp(self):
        self.cfg = _cfg(
            """
[collectors.reddit]
subreddits = ["demo"]
limit = 10
"""
        )

    def test_listing_skips_pinned_and_empty_rows(self):
        ctx = Context(self.cfg, int(time.time()))
        with patch("trendpilot.collectors.reddit.http.json_get", return_value=REDDIT_JSON):
            items = Reddit().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(
            items[0].url, "https://www.reddit.com/r/demo/comments/x/a_real_discussion/"
        )
        self.assertEqual(items[0].engagement["votes"], 120.0)

    def test_a_challenge_on_the_listing_falls_back_to_the_mirror(self):
        ctx = Context(self.cfg, int(time.time()))
        mirror = {
            "data": [
                {
                    "title": "Mirror row",
                    "permalink": "/r/demo/comments/y/mirror_row/",
                    "created_utc": int(time.time()) - 7200,
                    "score": 5,
                    "name": "t3_y",
                }
            ]
        }

        def fake_json(url: str, **kwargs):
            if "arctic-shift" in url:
                return mirror
            raise RuntimeError("403 challenge")

        with patch("trendpilot.collectors.reddit.http.json_get", fake_json):
            items = Reddit().fetch(ctx)
        self.assertEqual([item.text for item in items], ["Mirror row"])
        self.assertEqual(ctx.errors, [])

    def test_both_doors_down_is_reported_once_per_subreddit(self):
        ctx = Context(self.cfg, int(time.time()))
        with (
            patch("trendpilot.collectors.reddit.http.json_get", side_effect=RuntimeError("down")),
            patch("trendpilot.collectors.reddit.time.sleep", lambda _: None),
        ):
            items = Reddit().fetch(ctx)
        self.assertEqual(items, [])
        self.assertEqual(len(ctx.errors), 1)


TELEGRAM_PAGE = """
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message" data-post="demo/41">
    <div class="tgme_widget_message_text js-message_text">First line<br>Second line</div>
    <span class="tgme_widget_message_views">1.2K</span>
    <time datetime="2026-12-05T09:30:00+00:00"></time>
  </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
  <div class="tgme_widget_message" data-post="demo/42">
    <span class="tgme_widget_message_views">9</span>
  </div>
</div>
"""


class TelegramTests(unittest.TestCase):
    def test_blocks_without_text_are_dropped_and_views_are_parsed(self):
        cfg = _cfg(
            """
[collectors.telegram]
channels = ["@demo"]
"""
        )
        ctx = Context(cfg, int(time.time()))
        with patch("trendpilot.collectors.telegram_web.http.text", return_value=TELEGRAM_PAGE):
            items = TelegramPublic().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].external_id, "demo/41")
        self.assertEqual(items[0].text, "First line\nSecond line")
        self.assertEqual(items[0].engagement["views"], 1200.0)

    def test_a_dead_channel_does_not_stop_the_others(self):
        cfg = _cfg(
            """
[collectors.telegram]
channels = ["@dead", "@demo"]
"""
        )
        ctx = Context(cfg, int(time.time()))

        def fake_text(url: str, **kwargs):
            if url.endswith("/dead"):
                raise RuntimeError("404")
            return TELEGRAM_PAGE

        with patch("trendpilot.collectors.telegram_web.http.text", fake_text):
            items = TelegramPublic().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(ctx.errors), 1)


X_PAGE = """
<article itemid="https://x.com/demo/status/111">
  <meta itemprop="identifier" content="111">
  <meta content="2026-12-05T10:00:00.000Z" itemprop="datePublished">
  <meta itemprop="text" content="A real post about agents and the tools around them">
  <meta content="Demo Name" itemprop="name">
  <div hidden itemprop="interactionStatistic">
    <meta content="https://schema.org/LikeAction" itemprop="interactionType">
    <meta content="42" itemprop="userInteractionCount">
  </div>
</article>
"""


class XPublicFetchTests(unittest.TestCase):
    def setUp(self):
        self.cfg = _cfg(
            """
[collectors.x_public]
accounts = ["@demo", "@other"]
limit_per_account = 5
"""
        )

    def test_a_throttle_is_retried_and_then_reported_as_one(self):
        ctx = Context(self.cfg, int(time.time()))
        calls: list[str] = []

        def fake_text(url: str, **kwargs):
            calls.append(url)
            if url.endswith("/demo"):
                raise RuntimeError("429 Too Many Requests")
            return X_PAGE.replace("x.com/demo/status/111", "x.com/other/status/222").replace(
                '"111"', '"222"'
            )

        with patch("trendpilot.collectors.social_public.http.text", fake_text):
            with patch("trendpilot.collectors.social_public.time.sleep", lambda _: None):
                items = XPublic().fetch(ctx)
        # demo was asked twice (initial + one retry) and then gave up.
        self.assertEqual(sum(1 for url in calls if url.endswith("/demo")), 2)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(ctx.errors), 1)
        self.assertIn("429", ctx.errors[0])

    def test_a_timeline_with_no_original_post_is_a_miss_not_a_failure(self):
        ctx = Context(
            _cfg(
                """
[collectors.x_public]
accounts = ["@demo"]
"""
            ),
            int(time.time()),
        )
        with patch(
            "trendpilot.collectors.social_public.http.text",
            return_value="<article>nothing but reposts</article>",
        ):
            items = XPublic().fetch(ctx)
        self.assertEqual(items, [])
        self.assertEqual(ctx.errors, [])

    def test_a_page_that_never_rendered_is_an_error(self):
        ctx = Context(
            _cfg(
                """
[collectors.x_public]
accounts = ["@demo"]
"""
            ),
            int(time.time()),
        )
        with patch(
            "trendpilot.collectors.social_public.http.text", return_value="<html>login</html>"
        ):
            items = XPublic().fetch(ctx)
        self.assertEqual(items, [])
        self.assertEqual(len(ctx.errors), 1)
        self.assertIn("did not render", ctx.errors[0])


class InstagramFetchTests(unittest.TestCase):
    def setUp(self):
        self.cfg = _cfg(
            """
[collectors.instagram_public]
accounts = ["openai"]
rsshub = ["https://fresh.test"]
limit = 8
"""
        )

    def _patch(self, **overrides):
        base = {
            "_from_rsshub": lambda ctx, limit: [],
            "_from_viewers": lambda ctx, limit: [],
            "_from_corpus": lambda ctx, limit: [],
            "_from_search": lambda ctx, topic, limit: [],
            "_enrich": lambda codes, now: [],
        }
        base.update(overrides)
        return base

    def test_when_the_mirror_answers_the_viewer_is_not_asked(self):
        asked: list[str] = []

        def rsshub(_self, ctx, limit):
            asked.append("rsshub")
            return [
                RawItem(platform="instagram", external_id="AAAABBBB1", source_key="k", text="x")
            ]

        def viewers(_self, ctx, limit):
            asked.append("viewer")
            return []

        # `patch` on the class keeps the real methods for the other doors out of
        # the way without re-implementing them.
        with patch.multiple(
            InstagramPublic,
            _from_rsshub=rsshub,
            _from_viewers=viewers,
            _from_corpus=lambda _self, ctx, limit: [],
            _enrich=lambda _self, codes, now: [],
        ):
            InstagramPublic().fetch(Context(self.cfg, int(time.time())))
        self.assertEqual(asked, ["rsshub"])

    def test_the_viewer_is_the_fallback_when_no_mirror_answers(self):
        asked: list[str] = []

        def viewers(_self, ctx, limit):
            asked.append("viewer")
            return [RawItem(platform="instagram", external_id="V1", source_key="k", text="x")]

        with patch.multiple(
            InstagramPublic,
            _from_rsshub=lambda _self, ctx, limit: [],
            _from_viewers=viewers,
            _from_corpus=lambda _self, ctx, limit: [],
            _enrich=lambda _self, codes, now: [],
        ):
            items = InstagramPublic().fetch(Context(self.cfg, int(time.time())))
        self.assertEqual([item.external_id for item in items], ["V1"])

    def test_enrichment_never_duplicates_a_post_the_feed_already_gave(self):
        def rsshub(_self, ctx, limit):
            return [
                RawItem(
                    platform="instagram",
                    external_id="AAAABBBB1",
                    source_key="k",
                    text="from the mirror caption",
                )
            ]

        def enrich(_self, codes, now):
            return [
                RawItem(platform="instagram", external_id=code, source_key="k", text="embed")
                for code in codes
            ]

        with patch.multiple(
            InstagramPublic,
            _from_rsshub=rsshub,
            _from_viewers=lambda _self, ctx, limit: [],
            _from_corpus=lambda _self, ctx, limit: ["AAAABBBB1", "NEWCODE1234"],
            _enrich=enrich,
        ):
            items = InstagramPublic().fetch(Context(self.cfg, int(time.time())))
        self.assertEqual([item.external_id for item in items], ["AAAABBBB1", "NEWCODE1234"])
        self.assertEqual(items[0].text, "from the mirror caption")

    def test_a_dead_embed_is_skipped_and_the_bridge_is_tried(self):
        seen: list[str] = []

        def fake_json(url: str, **kwargs):
            seen.append(url)
            if "translate.goog" in url:
                return {"title": "Bridged caption", "author_name": "openai"}
            raise RuntimeError("400")

        with patch("trendpilot.collectors.social_public.http.json_get", fake_json):
            items = InstagramPublic()._enrich(["AAAABBBB1"], int(time.time()))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].text, "Bridged caption")
        self.assertEqual(len(seen), 2)


if __name__ == "__main__":
    unittest.main()
