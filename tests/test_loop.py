"""Tests for the loop that turns publishing into calibration.

These cover the three pieces that had no test before: the freshness summary the
digest claims, the publish log that makes a metric attributable, and the CSV
import that is the only realistic way the owner will feed this database.
"""

from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from trendpilot import cli
from trendpilot import db as database
from trendpilot.models import RawItem

ROOT = Path(__file__).resolve().parent.parent


def _idea(platform: str):
    """The minimum a ranker needs to score an idea."""
    from trendpilot.models import Idea

    return Idea(
        topic_key="ai",
        topic_label="هوش مصنوعی",
        platform=platform,
        format="thread",
        hook="h",
        angle="a",
        why="w",
        score=50.0,
        confidence="low",
    )


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = database.init(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_summary_counts_fresh_separately_from_reachable(self):
        database.register_source(self.conn, "fresh_x", "social", "fresh", True)
        database.register_source(self.conn, "old_rss", "feed", "old", True)
        now = int(time.time())
        database.insert_items(
            self.conn,
            [
                RawItem(
                    platform="x",
                    external_id="a",
                    source_key="fresh_x",
                    text="a",
                    created_at=now - 3600,
                ),
                RawItem(
                    platform="rss",
                    external_id="b",
                    source_key="old_rss",
                    text="b",
                    created_at=now - 200 * 3600,
                ),
            ],
        )
        database.mark_source(self.conn, "fresh_x", "healthy")
        database.mark_source(self.conn, "old_rss", "healthy")

        summary = database.freshness_summary(self.conn)
        self.assertEqual(summary["sources"], 2)
        # Both are reachable; only one is fresh. The old code could not say this.
        self.assertEqual(summary["fresh"], 1)
        self.assertLess(summary["newest_age_hours"], 2)
        self.assertGreater(summary["oldest_age_hours"], 190)

    def test_disabled_sources_are_not_counted(self):
        database.register_source(self.conn, "off", "social", "off", False)
        summary = database.freshness_summary(self.conn)
        self.assertEqual(summary["sources"], 0)

    def test_fresh_and_stale_add_up_even_when_a_source_is_degraded(self):
        """`fresh` and `degraded` are two axes, not two halves of one count.

        The markdown line once printed "10/11 fresh · degraded: 2" — twelve
        sources out of eleven — because a degraded-but-fresh source was counted
        on both sides.
        """
        database.register_source(self.conn, "fresh_x", "social", "fresh", True)
        database.register_source(self.conn, "degraded_rss", "feed", "degraded", True)
        database.register_source(self.conn, "old_ig", "social", "old", True)
        now = int(time.time())
        database.insert_items(
            self.conn,
            [
                RawItem("x", "a", "fresh_x", "a", created_at=now - 600),
                RawItem("rss", "b", "degraded_rss", "b", created_at=now - 900),
                RawItem("instagram", "c", "old_ig", "c", created_at=now - 200 * 3600),
            ],
        )
        database.mark_source(self.conn, "fresh_x", "healthy")
        database.mark_source(self.conn, "degraded_rss", "degraded")
        database.mark_source(self.conn, "old_ig", "healthy")

        summary = database.freshness_summary(self.conn)
        self.assertEqual(summary["sources"], 3)
        self.assertEqual(summary["fresh"], 2)
        self.assertEqual(summary["stale"], 1)
        self.assertEqual(summary["degraded"], 1)
        self.assertEqual(summary["fresh"] + summary["stale"], summary["sources"])

    def test_partial_delivery_moves_last_ok_but_keeps_the_warning(self):
        """Eight feeds, one dead: the source is degraded, not stale.

        `mark_source(..., "degraded")` used to leave `last_ok` at the previous
        all-green run, so the UI showed a 20-hour-old age for rows fetched two
        minutes ago. The status must still say degraded, and the timestamp must
        follow the data that did arrive.
        """
        database.register_source(self.conn, "rss", "feed", "RSS", True)
        old = int(time.time()) - 20 * 3600
        self.conn.execute("UPDATE sources SET last_ok=? WHERE key='rss'", (old,))

        database.mark_source(self.conn, "rss", "degraded", "one feed 503", delivered=False)
        row = next(r for r in database.source_health(self.conn) if r["key"] == "rss")
        self.assertEqual(row["status"], "degraded")
        self.assertEqual(int(row["last_ok"]), old)

        database.mark_source(self.conn, "rss", "degraded", "one feed 503", delivered=True)
        row = next(r for r in database.source_health(self.conn) if r["key"] == "rss")
        self.assertEqual(row["status"], "degraded")
        self.assertGreater(int(row["last_ok"]), old)
        self.assertIn("one feed", row["last_error"])


class YoutubeIdMigrationTests(unittest.TestCase):
    """Rows written with the raw Atom id are repaired on the next open."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "migrate.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_yt_video_prefix_is_cut_from_the_id_and_the_link(self):
        conn = database.init(self.path)
        conn.execute(
            "INSERT INTO items(platform, external_id, source_key, text, url, created_at, "
            "fetched_at) VALUES('youtube','yt:video:abc12345678','youtube','v',"
            "'https://www.youtube.com/watch?v=yt:video:abc12345678',0,0)"
        )
        conn.close()

        conn = database.init(self.path)
        row = conn.execute("SELECT external_id, url FROM items WHERE platform='youtube'").fetchone()
        conn.close()
        self.assertEqual(row["external_id"], "abc12345678")
        self.assertEqual(row["url"], "https://www.youtube.com/watch?v=abc12345678")

    def test_a_duplicate_of_the_repaired_row_is_dropped_not_kept_twice(self):
        conn = database.init(self.path)
        for external_id in ("yt:video:abc12345678", "abc12345678"):
            conn.execute(
                "INSERT INTO items(platform, external_id, source_key, text, created_at, "
                "fetched_at) VALUES('youtube',?,'youtube','v',0,0)",
                (external_id,),
            )
        conn.close()

        conn = database.init(self.path)
        ids = [row["external_id"] for row in conn.execute("SELECT external_id FROM items")]
        conn.close()
        self.assertEqual(ids, ["abc12345678"])


class PublishLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = database.init(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_publish_is_attributable_to_an_idea(self):
        ids = database.insert_ideas(
            self.conn, "run-1", [{"topic_key": "ai", "platform": "x", "format": "thread"}]
        )
        publish_id = database.record_publish(
            self.conn,
            platform="x",
            url="https://x.com/i/status/1",
            idea_id=ids[0],
            note="morning thread",
        )
        self.assertGreater(publish_id, 0)
        rows = database.list_published(self.conn)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["idea_id"], ids[0])
        self.assertEqual(rows[0]["topic_key"], "ai")
        self.assertEqual(rows[0]["platform"], "x")

    def test_stats_say_when_calibration_is_still_a_wish(self):
        stats = database.feedback_stats(self.conn)
        self.assertFalse(stats["ready"])
        self.assertEqual(stats["samples"], 0)
        self.assertEqual(stats["calibration_min"], 4)

        now = int(time.time())
        for index in range(4):
            self.conn.execute(
                """INSERT INTO feedback(platform, posted_at, impressions, likes)
                   VALUES(?,?,?,?)""",
                ("x", now - index * 60, 1000 + index, 10 + index),
            )
        stats = database.feedback_stats(self.conn)
        self.assertTrue(stats["ready"])
        self.assertEqual(stats["with_metrics"], 4)
        self.assertEqual(stats["by_platform"], {"x": 4})


class CsvImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = database.init(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _csv(self, body: str) -> Path:
        path = Path(self.tmp.name) / "metrics.csv"
        path.write_text(body, encoding="utf-8")
        return path

    def test_export_columns_are_matched_loosely(self):
        path = self._csv(
            "network,date,views,reactions,replies,reposts,permalink\n"
            "x,2026-12-05,1200,44,7,3,https://x.com/i/status/9\n"
        )
        self.assertEqual(cli._import_csv(self.conn, path), 0)
        row = self.conn.execute("SELECT * FROM feedback").fetchone()
        self.assertEqual(row["platform"], "x")
        self.assertEqual(row["impressions"], 1200)
        self.assertEqual(row["likes"], 44)
        self.assertEqual(row["comments"], 7)
        self.assertEqual(row["shares"], 3)
        self.assertEqual(row["note"], "https://x.com/i/status/9")
        # 2026-12-05 in local time, not "now".
        self.assertEqual(
            datetime.fromtimestamp(row["posted_at"]).strftime("%Y-%m-%d"), "2026-12-05"
        )

    def test_reimport_is_idempotent(self):
        body = "platform,posted_at,impressions,likes\ninstagram,2026-12-04,800,20\n"
        path = self._csv(body)
        cli._import_csv(self.conn, path)
        cli._import_csv(self.conn, path)
        count = self.conn.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"]
        self.assertEqual(count, 1)

    def test_epoch_accepts_milliseconds_and_slash_dates(self):
        self.assertEqual(cli._epoch("1796332800"), 1796332800)
        self.assertEqual(cli._epoch("1796332800000"), 1796332800)
        self.assertEqual(
            datetime.fromtimestamp(cli._epoch("05/12/2026")).strftime("%Y-%m-%d"),
            "2026-12-05",
        )


class LiveSmokeTests(unittest.TestCase):
    """The post-deploy gate must fail on yesterday and on a wrong content layer."""

    def setUp(self):
        self.module = _load("smoke_live", ROOT / "scripts" / "smoke_live.py")

    def _fake(self, digest_date: str, *, content_date: str | None = None, topics: int = 8):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        digest = {
            "date": digest_date,
            "topics": [{"key": f"t{i}"} for i in range(topics)],
            "picks": [{"hook": "حرف", "platform": "x", "format": "thread"}] * 3,
            "ideas": [{}] * 24,
            "stats": {"items_window": 4000},
        }
        content = {"digest_date": content_date if content_date is not None else digest_date}
        today_copy = today

        build = {
            "digest_date": digest_date,
            "built_at": int(time.time()),
            "run_id": "123",
            "sha": "abcdef1234",
        }

        def fake_json(url: str):
            if url.endswith("/api/content"):
                return content
            if url.endswith("/api/build"):
                return build
            return digest

        def fake_get(url: str, **kwargs):
            if url.endswith("style.css"):
                return 200, b":root{--accent: #0e7c6b;}"
            return 200, b"{}"

        self.module._json = fake_json
        self.module._get = fake_get
        self.module._today = lambda tz: today_copy
        return digest_date

    def test_today_passes(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake(today)
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        self.assertTrue(result["ok"], result["failures"])
        self.assertEqual(result["age_days"], 0)

    def test_yesterday_fails_by_default(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake("2026-12-05")
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        if today != "2026-12-05":
            self.assertFalse(result["ok"])
            self.assertIn("old", " ".join(result["failures"]))

    def test_wrong_content_layer_fails(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake(today, content_date="2026-12-02")
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        self.assertFalse(result["ok"])
        self.assertIn("curated layer", " ".join(result["failures"]))

    def test_thin_digest_fails(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake(today, topics=2)
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        self.assertFalse(result["ok"])
        self.assertIn("topics", " ".join(result["failures"]))

    def test_an_artifact_built_for_another_digest_fails(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake(today)
        original = self.module._json

        def shifted(url: str):
            payload = original(url)
            return (
                {**payload, "digest_date": "2026-01-01"} if url.endswith("/api/build") else payload
            )

        self.module._json = shifted
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        self.assertFalse(result["ok"])
        self.assertIn("another digest", " ".join(result["failures"]))

    def test_a_week_old_artifact_fails_even_when_the_date_matches(self):
        today = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")
        self._fake(today)
        original = self.module._json

        def old(url: str):
            payload = original(url)
            if url.endswith("/api/build"):
                return {**payload, "built_at": int(time.time()) - 7 * 86400}
            return payload

        self.module._json = old
        result = self.module.check("https://example.test/", "Asia/Tehran", 0)
        self.assertFalse(result["ok"])
        self.assertIn("artifact is", " ".join(result["failures"]))


class TextPageTests(unittest.TestCase):
    """The no-JavaScript page must carry the same facts, in the same numerals."""

    def setUp(self):
        self.module = _load("site_build", ROOT / "scripts" / "site_build.py")

    def _digest(self, **extra) -> dict:
        return {
            "date": "2026-12-05",
            "stats": {"items_window": 4102, "topics": 8, "ideas": 24},
            "picks": [{"hook": "قلاب", "platform": "x", "format": "thread", "why": "چرا"}],
            "topics": [
                {
                    "key": "k",
                    "label": "label",
                    "fa": "برچسب",
                    "score": 91.4,
                    "post_count": 44,
                    "platforms": ["x", "reddit"],
                    "evidence": [{"url": "https://x.com/a", "title": "شاهد"}],
                }
            ],
            "engine": {"calibration": {"samples": 0}},
            **extra,
        }

    def test_numbers_are_persian_like_the_app(self):
        html = self.module._text_page(self._digest())
        self.assertIn("۴۱۰۲ پست", html)
        self.assertIn("۹۱/۱۰۰", html)
        self.assertNotIn("4102", html)

    def test_freshness_is_derived_when_the_digest_predates_it(self):
        digest = self._digest(
            sources=[
                {"key": "a", "status": "healthy", "fresh": True, "newest_age_hours": 1.0},
                {"key": "b", "status": "blocked", "fresh": False, "newest_age_hours": 60.0},
            ]
        )
        html = self.module._text_page(digest)
        self.assertIn("۱ از ۲ منبع تازه", html)

    def test_calibration_honesty_survives_the_fallback(self):
        self.assertIn("heuristic", self.module._text_page(self._digest()))
        calibrated = self._digest(engine={"calibration": {"samples": 12}})
        self.assertIn("کالیبره‌شده روی ۱۲ پست", self.module._text_page(calibrated))


class ContrastAuditTests(unittest.TestCase):
    def setUp(self):
        self.module = _load("a11y_audit", ROOT / "scripts" / "a11y_audit.py")

    def test_shipped_palette_passes_aa(self):
        rows = self.module.audit(ROOT / "trendpilot" / "api" / "web" / "style.css")
        self.assertEqual(len(rows), 16)
        failures = [row for row in rows if not row["ok"]]
        self.assertEqual(failures, [])

    def test_a_low_contrast_pair_is_caught(self):
        css = ":root{--bg:#ffffff;--ink:#eeeeee;--ink-2:#111;--muted:#111;--faint:#111;--accent:#111;--accent-ink:#fff;--ok:#111;--warn:#111;}"
        with tempfile.NamedTemporaryFile("w", suffix=".css", delete=False, encoding="utf-8") as fh:
            fh.write(css)
            path = Path(fh.name)
        try:
            rows = self.module.audit(path)
            failing = [row for row in rows if not row["ok"]]
            self.assertTrue(failing)
            self.assertEqual(failing[0]["pair"], "ink/bg")
        finally:
            path.unlink()


class EndToEndLoopTests(unittest.TestCase):
    """Export from the browser -> import -> calibrate -> rank differently.

    The fixture is synthetic and says so; what it proves is the *shape* of the
    loop, which was previously three correct pieces that had never met.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = database.init(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _export(self, rows: int, urls: dict[str, str] | None = None) -> Path:
        """The exact JSON `exportFeedback()` writes, with a fake performance."""
        now = int(time.time())
        urls = urls or {}
        payload = {
            "exported_at": "2026-12-06T07:00:00Z",
            "app": "radar-trendpilot",
            "version": "0.1",
            "ratings": [
                {"key": "topic:a", "verdict": 1, "ts": now, "topic_key": "a", "format": "thread"}
            ],
            "performance": [
                {
                    "platform": "x" if index % 2 else "linkedin",
                    "impressions": 1000 + 400 * index,
                    "likes": 10 + 20 * index,
                    "comments": 2,
                    "shares": 1,
                    "posted_at": now - index * 3600,
                    "url": urls.get("x" if index % 2 else "linkedin", ""),
                }
                for index in range(rows)
            ],
        }
        path = Path(self.tmp.name) / "radar-feedback.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_the_export_the_app_writes_is_the_file_the_cli_imports(self):
        path = self._export(6)
        self.assertEqual(cli._import_feedback(self.conn, path), 0)
        stats = database.feedback_stats(self.conn)
        self.assertEqual(stats["samples"], 6)
        self.assertEqual(stats["ratings"], 1)
        self.assertTrue(stats["ready"])

    def test_two_platforms_and_enough_rows_upgrade_confidence(self):
        from trendpilot.engine import ranker

        # Two ideas with one published link each: that is the attribution the
        # publish log exists for, and the only way the format group gets evidence.
        ids = database.insert_ideas(
            self.conn,
            "run-1",
            [
                {"topic_key": "ai", "platform": "x", "format": "thread"},
                {"topic_key": "ai", "platform": "linkedin", "format": "thread"},
            ],
        )
        urls = {"x": "https://x.com/i/status/1", "linkedin": "https://lnkd.in/abc"}
        for platform, idea_id in (("x", ids[0]), ("linkedin", ids[1])):
            database.record_publish(
                self.conn, platform=platform, url=urls[platform], idea_id=idea_id
            )

        cli._import_feedback(self.conn, self._export(24, urls))
        calibration = ranker.calibrate(self.conn)
        self.assertEqual(calibration["samples"], 24)
        ideas = [
            _idea("x"),
            _idea("linkedin"),
        ]
        ranked = ranker.apply(ideas, calibration, database.rating_summary(self.conn))
        self.assertTrue(all(idea.confidence == "high" for idea in ranked))
        # x reaches further here than linkedin, so its idea must not rank below.
        self.assertEqual(ranked[0].platform, "x")

    def test_below_the_floor_confidence_stays_low(self):
        from trendpilot.engine import ranker

        cli._import_feedback(self.conn, self._export(2))
        calibration = ranker.calibrate(self.conn)
        ideas = [_idea("x")]
        ranked = ranker.apply(ideas, calibration, database.rating_summary(self.conn))
        self.assertEqual(ranked[0].confidence, "low")


class CliCommandTests(unittest.TestCase):
    """The commands an operator actually types, answered from a temp database."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "app.db"
        self.args = type("Args", (), {"db_path": self.db_path})()
        self.conn = database.init(self.db_path)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _run(self, function, **kwargs):
        args = type("Args", (), kwargs)()
        with patch.object(cli, "load", lambda: self.args):
            with patch("sys.stdout", new_callable=io.StringIO) as out:
                code = function(args)
        return code, out.getvalue()

    def test_calibrate_says_how_far_it_is_from_confidence(self):
        code, output = self._run(cli.cmd_calibrate, pretty=False)
        self.assertEqual(code, 0)
        payload = json.loads(output)
        self.assertEqual(payload["samples"], 0)
        self.assertEqual(payload["confidence"], "low")
        self.assertEqual(payload["needs_more_for_medium"], 5)
        self.assertEqual(payload["needs_more_for_high"], 20)

    def test_publish_then_stats_shows_the_row(self):
        code, output = self._run(
            cli.cmd_publish,
            list=False,
            limit=20,
            platform="x",
            url="https://x.com/i/status/7",
            note="morning",
            idea_id=None,
            posted_at=0,
        )
        self.assertEqual(code, 0)
        stats = json.loads(output)
        self.assertEqual(stats["published"], 1)

        code, listing = self._run(cli.cmd_publish, list=True, limit=20)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(listing)[0]["url"], "https://x.com/i/status/7")

    def test_feedback_without_a_platform_explains_itself(self):
        code, output = self._run(
            cli.cmd_feedback,
            stats=False,
            csv="",
            file="",
            platform="",
            idea_id=None,
            posted_at=0,
            impressions=0,
            likes=0,
            comments=0,
            shares=0,
            note="",
        )
        self.assertEqual(code, 2)
        self.assertIn("--platform", output)


class WatchdogStateTests(unittest.TestCase):
    """The staleness rule, tested at the hours where UTC and Tehran disagree.

    At 21:00 UTC Tehran is already tomorrow. A digest dated local-today is fresh
    then, but the same digest is late at 06:00 local. A UTC subtraction got this
    wrong for three and a half hours every night.
    """

    def setUp(self):
        self.module = _load("watchdog_state", ROOT / "scripts" / "watchdog_state.py")

    def _at(self, iso_utc: str):
        return datetime.strptime(iso_utc, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)

    def test_today_is_fresh_at_any_hour(self):
        for hour in ("01:00", "12:00", "23:30"):
            result = self.module.state("2026-12-06", self._at(f"2026-12-06 {hour}"), "Asia/Tehran")
            self.assertFalse(result["stale"], (hour, result))

    def test_yesterday_is_late_only_after_the_local_deadline(self):
        before = self.module.state("2026-12-05", self._at("2026-12-06 03:00"), "Asia/Tehran")
        after = self.module.state("2026-12-05", self._at("2026-12-06 07:00"), "Asia/Tehran")
        self.assertFalse(before["stale"])
        self.assertTrue(after["stale"])
        self.assertIn("after 9:00 local", after["reason"])

    def test_the_utc_boundary_does_not_make_tomorrow_look_late(self):
        # 2026-12-06 21:00 UTC is 2026-12-07 00:30 in Tehran.
        result = self.module.state("2026-12-06", self._at("2026-12-06 21:00"), "Asia/Tehran")
        self.assertEqual(result["local_date"], "2026-12-07")
        self.assertEqual(result["age_days"], 1)
        self.assertFalse(result["stale"])

    def test_two_days_behind_is_always_late(self):
        result = self.module.state("2026-12-04", self._at("2026-12-06 01:00"), "Asia/Tehran")
        self.assertTrue(result["stale"])

    def test_an_unreadable_date_is_late_not_crashed(self):
        result = self.module.state("", self._at("2026-12-06 12:00"), "Asia/Tehran")
        self.assertTrue(result["stale"])


if __name__ == "__main__":
    unittest.main()
