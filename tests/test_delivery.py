"""Collectors and delivery pieces that shipped without a test.

Each class here exists because a real path had no coverage: the Google News
publisher split, the Hacker News API/fallback pair, the session job queue, and
the Telegram sender. None of them are cosmetic: each one decides what text or
which request actually leaves the machine.
"""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from trendpilot import config
from trendpilot import db as database
from trendpilot.collectors import hackernews as hn
from trendpilot.collectors import session as session_mod
from trendpilot.collectors.base import Context
from trendpilot.collectors.feeds import GoogleNews, GoogleTrends, RssFeed, _parse_date, parse_feed
from trendpilot.delivery import telegram


def _cfg(body: str = "") -> config.Config:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.toml"
        path.write_text(body or '[app]\noutput_language = "fa"\n', encoding="utf-8")
        return config.load(path)


ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>An atom entry</title>
    <link href="https://example.test/atom" rel="alternate"/>
    <summary>Summary text</summary>
    <published>2026-11-30T10:00:00Z</published>
    <author><name>someone@example.test (Someone)</name></author>
    <id>tag:example.test,2026:1</id>
  </entry>
</feed>
"""

RSS = """<?xml version="1.0"?><rss version="2.0" xmlns:ht="https://trends.google.com/trending/rss">
<channel>
  <item>
    <title>RSS item</title>
    <link>https://example.test/rss</link>
    <description>Body text</description>
    <pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate>
    <ht:approx_traffic>200,000+</ht:approx_traffic>
  </item>
  <item><description>no title, no identity</description></item>
</channel></rss>
"""


class FeedParsingTests(unittest.TestCase):
    def test_atom_and_rss_share_one_parser(self):
        atom = parse_feed(ATOM)
        self.assertEqual(len(atom), 1)
        self.assertEqual(atom[0]["link"], "https://example.test/atom")
        self.assertEqual(atom[0]["summary"], "Summary text")
        self.assertGreater(atom[0]["created_at"], 0)
        self.assertEqual(atom[0]["author"], "someone@example.test (Someone)")

        rss = parse_feed(RSS)
        self.assertEqual(len(rss), 2)
        self.assertEqual(rss[0]["traffic"], 200000.0)
        self.assertGreater(rss[0]["created_at"], 0)
        # An entry without a title is still parsed; the collector drops it.
        self.assertEqual(rss[1]["title"], "")

    def test_a_garbage_date_is_zero_not_an_exception(self):
        self.assertEqual(_parse_date("not a date"), 0)
        self.assertEqual(_parse_date(""), 0)

    def test_a_feed_without_dates_is_stamped_now(self):
        cfg = _cfg('[collectors.rss]\nenabled = true\nfeeds = ["https://example.test/feed"]\n')
        ctx = Context(cfg, int(time.time()))
        undated = (
            '<?xml version="1.0"?><rss><channel><item>'
            "<title>An undated item with a long enough title</title>"
            "<link>https://example.test/undated</link>"
            "</item></channel></rss>"
        )
        with patch("trendpilot.collectors.feeds.http.text", return_value=undated):
            items = RssFeed().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].created_at, ctx.now)
        self.assertEqual(items[0].url, "https://example.test/undated")

    def test_one_dead_feed_does_not_stop_the_next(self):
        cfg = _cfg(
            "[collectors.rss]\nenabled = true\n"
            'feeds = ["https://dead.test/feed", "https://live.test/feed"]\n'
        )
        ctx = Context(cfg, int(time.time()))

        def fake_text(url: str, **kwargs):
            if "dead" in url:
                raise RuntimeError("503 Service Unavailable")
            return RSS

        with patch("trendpilot.collectors.feeds.http.text", fake_text):
            items = RssFeed().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(ctx.errors), 1)
        self.assertIn("dead.test", ctx.errors[0])


class GoogleNewsTests(unittest.TestCase):
    def test_an_em_dash_publisher_is_split_like_a_hyphen_one(self):
        headline, publisher = GoogleNews.split_headline(
            "A long enough headline about chips — The Verge"
        )
        self.assertEqual(headline, "A long enough headline about chips")
        self.assertEqual(publisher, "The Verge")

    def test_a_colon_in_the_tail_is_part_of_the_headline(self):
        headline, publisher = GoogleNews.split_headline(
            "Anthropic ships a tool: what it means - Reuters"
        )
        self.assertEqual(publisher, "Reuters")
        self.assertIn("what it means", headline)

    def test_short_headlines_keep_their_dash(self):
        headline, publisher = GoogleNews.split_headline("AI - ML")
        self.assertEqual(headline, "AI - ML")
        self.assertEqual(publisher, "")

    def test_the_item_uses_the_same_split_as_its_meta(self):
        item = GoogleNews().item_from_entry(
            {"title": "A long enough headline about chips — The Verge", "created_at": 0},
            "query",
            "google_news",
        )
        assert item is not None
        self.assertEqual(item.text, "A long enough headline about chips")
        self.assertEqual(item.meta["publisher"], "The Verge")

    def test_trends_identity_survives_a_shared_guid(self):
        first = GoogleTrends().item_from_entry(
            {"title": "hawaii", "created_at": 0, "link": "https://feed"}, "US", "google_trends"
        )
        second = GoogleTrends().item_from_entry(
            {"title": "other", "created_at": 0, "link": "https://feed"}, "US", "google_trends"
        )
        assert first and second
        self.assertNotEqual(first.external_id, second.external_id)


class HackerNewsTests(unittest.TestCase):
    def test_the_api_path_reads_scores_and_keeps_hn_links(self):
        cfg = _cfg()
        ctx = Context(cfg, int(time.time()))
        payloads = {
            "https://hacker-news.firebaseio.com/v0/topstories.json": [1],
            "https://hacker-news.firebaseio.com/v0/item/1.json": {
                "title": "A story",
                "url": "https://example.test/story",
                "by": "pg",
                "time": 1_796_000_000,
                "score": 120,
                "descendants": 30,
            },
        }
        with patch(
            "trendpilot.collectors.hackernews.http.json_get",
            side_effect=lambda url, **kw: payloads[url],
        ):
            items = hn.HackerNews().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].engagement["votes"], 120.0)
        self.assertEqual(items[0].meta["hn_url"], "https://news.ycombinator.com/item?id=1")

    def test_a_dead_api_falls_back_to_rss(self):
        cfg = _cfg()
        ctx = Context(cfg, int(time.time()))
        with patch(
            "trendpilot.collectors.hackernews.http.json_get",
            side_effect=RuntimeError("connection reset"),
        ):
            with patch(
                "trendpilot.collectors.hackernews.http.text",
                return_value=(
                    '<?xml version="1.0"?><rss><channel><item>'
                    "<title>Fallback story on Hacker News</title>"
                    "<link>https://e.test/a</link><guid>https://e.test/a</guid>"
                    "<description>Points: 5 # Comments: 2</description>"
                    "<pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate>"
                    "</item></channel></rss>"
                ),
            ):
                items = hn.HackerNews().fetch(ctx)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].meta["via"], "rss")
        self.assertEqual(items[0].engagement["votes"], 5.0)


class SessionQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.conn = database.init(Path(self.tmp.name) / "jobs.db")
        self.cfg = _cfg('[collectors.x]\nenabled = true\ntargets = ["@demo"]\n')

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _ctx(self) -> Context:
        ctx = Context(self.cfg, int(time.time()))
        ctx.conn = self.conn
        return ctx

    def test_a_job_is_queued_once_per_window(self):
        collector = session_mod.XSession()
        first = collector.fetch(self._ctx())
        second = collector.fetch(self._ctx())
        self.assertEqual(first, [])
        self.assertEqual(second, [])
        rows = self.conn.execute("SELECT target, status FROM jobs").fetchall()
        self.assertEqual([(row["target"], row["status"]) for row in rows], [("@demo", "queued")])

    def test_a_finished_job_is_still_not_requeued_too_soon(self):
        collector = session_mod.XSession()
        collector.fetch(self._ctx())
        self.conn.execute("UPDATE jobs SET status='done'")
        collector.fetch(self._ctx())
        count = self.conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        self.assertEqual(count, 1)

    def test_a_collector_without_a_connection_says_nothing(self):
        ctx = Context(self.cfg, int(time.time()))
        self.assertEqual(session_mod.XSession().fetch(ctx), [])

    def test_runner_rows_without_an_id_still_get_a_stable_identity(self):
        rows = [
            {"text": "a post with no id at all", "author": "@demo"},
            {"text": "another post with no id", "author": "@demo"},
            {"text": "   "},
        ]
        items = session_mod.rows_to_items("x", "x", rows)
        self.assertEqual(len(items), 2)
        self.assertNotEqual(items[0].external_id, items[1].external_id)
        self.assertEqual(
            items[0].external_id, session_mod.rows_to_items("x", "x", rows)[0].external_id
        )


class TelegramDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.cfg = _cfg('[delivery.telegram]\nenabled = true\nbot_token = "T"\nchat_id = "@c"\n')

    def test_a_long_text_is_split_under_the_limit(self):
        parts = telegram.chunks("x" * 9000, limit=1000)
        self.assertTrue(all(len(part) <= 1000 for part in parts))
        self.assertEqual("".join(parts), "x" * 9000)

    def test_a_single_line_longer_than_the_limit_is_cut(self):
        parts = telegram.chunks("a\n" + "b" * 2500, limit=1000)
        self.assertTrue(all(len(part) <= 1000 for part in parts))
        self.assertEqual("".join(parts), "a\n" + "b" * 2500)

    def test_not_configured_is_a_no_op(self):
        cfg = _cfg("[delivery.telegram]\nenabled = false\n")
        self.assertFalse(telegram.configured(cfg))
        self.assertEqual(telegram.send(cfg, "hello"), {"ok": False, "reason": "not configured"})

    def test_a_server_error_is_returned_with_sent_count(self):
        with patch.object(
            telegram, "_via_urllib", return_value={"ok": False, "description": "chat not found"}
        ):
            result = telegram.send(self.cfg, "hello")
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "chat not found")
        self.assertEqual(result["sent"], [False])

    def test_a_multi_part_message_reports_every_part(self):
        calls: list[str] = []

        def fake(url, body, proxy):
            calls.append(body.decode("utf-8"))
            return {"ok": True}

        with patch.object(telegram, "_via_urllib", fake):
            with patch.object(telegram, "chunks", return_value=["one", "two"]):
                with patch.object(telegram.time, "sleep", lambda _: None):
                    result = telegram.send(self.cfg, "ignored")
        self.assertEqual(result, {"ok": True, "parts": 2})
        self.assertEqual(len(calls), 2)
        self.assertEqual(json.loads(calls[0])["chat_id"], "@c")

    def test_a_socks_proxy_uses_curl_even_on_linux(self):
        cfg = _cfg(
            '[delivery.telegram]\nenabled = true\nbot_token = "T"\nchat_id = "@c"\n'
            'proxy = "socks5h://127.0.0.1:1080"\n'
        )
        with patch.object(telegram, "_via_curl", return_value={"ok": True}) as curl:
            with patch.object(telegram, "_via_urllib", side_effect=AssertionError("no urllib")):
                result = telegram.send(cfg, "hello")
        self.assertTrue(result["ok"])
        curl.assert_called_once()


if __name__ == "__main__":
    unittest.main()
