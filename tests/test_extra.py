"""Tests for the feedback loop, the scheduler gate and the publish guard.

These cover the parts that were only documented before: the ranker measured raw
impressions (so the biggest audience always won), a thumb had nowhere to go, and
a scheduled run could publish a window that `collect` never refreshed.
"""

from __future__ import annotations

import importlib.util
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from trendpilot import db as database
from trendpilot.config import Config
from trendpilot.engine import ranker
from trendpilot.models import Idea

ROOT = Path(__file__).resolve().parent.parent


def _load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class RankerRateTests(unittest.TestCase):
    def _idea(self, platform="x", fmt="thread", score=50.0) -> Idea:
        return Idea(
            topic_key="t",
            topic_label="topic",
            platform=platform,
            format=fmt,
            hook="h",
            angle="a",
            why="w",
            score=score,
            confidence="low",
        )

    def _insert(self, conn, platform, impressions, likes, comments=0, shares=0, fmt="thread"):
        idea_id = database.insert_ideas(conn, "r", [{"format": fmt}])[0]
        conn.execute(
            """INSERT INTO feedback(idea_id, platform, posted_at, impressions, likes,
               comments, shares) VALUES(?,?,?,?,?,?,?)""",
            (idea_id, platform, int(time.time()), impressions, likes, comments, shares),
        )

    def test_engagement_rate_beats_raw_reach(self):
        """The bigger account must not win when it engages worse."""
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                # big account: 100k impressions, 20 likes -> 0.0002
                for _ in range(3):
                    self._insert(conn, "youtube", 100_000, 20)
                # small account: 10k impressions, 300 likes -> 0.03
                for _ in range(3):
                    self._insert(conn, "x", 10_000, 300)
                calibration = ranker.calibrate(conn)
                self.assertEqual(calibration["samples"], 6)
                self.assertEqual(calibration["metric"], "engagement_rate")
                self.assertGreater(calibration["platforms"]["x"]["rate_lift"], 1.0)
                self.assertLess(calibration["platforms"]["youtube"]["rate_lift"], 1.0)
                self.assertGreater(
                    calibration["platforms"]["youtube"]["median_reach"],
                    calibration["platforms"]["x"]["median_reach"],
                )
            finally:
                conn.close()

    def test_apply_sets_a_prediction_with_its_sample_size(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                for _ in range(3):
                    self._insert(conn, "x", 10_000, 300)
                calibration = ranker.calibrate(conn)
                idea = ranker.apply([self._idea("x")], calibration)[0]
                self.assertIsNotNone(idea.predicted)
                assert idea.predicted is not None
                self.assertEqual(idea.predicted["source"], "own_posts")
                self.assertEqual(idea.predicted["samples"], 3)
                self.assertGreater(idea.predicted["reach"], 0)
                self.assertIn("rate", idea.predicted)
            finally:
                conn.close()

    def test_impressions_only_falls_back_to_reach(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                for _ in range(3):
                    self._insert(conn, "x", 30_000, 0)
                for _ in range(3):
                    self._insert(conn, "linkedin", 10_000, 0)
                calibration = ranker.calibrate(conn)
                self.assertEqual(calibration["metric"], "reach")
                self.assertGreater(calibration["platforms"]["x"]["lift"], 1.0)
            finally:
                conn.close()


class RatingTests(unittest.TestCase):
    def test_summary_shrinks_one_thumb_and_grows_with_more(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                database.add_rating(conn, topic_key="a", platform="x", fmt="thread", verdict=1)
                one = database.rating_summary(conn)
                self.assertEqual(one["total"], 1)
                self.assertEqual(one["liked"], 1)
                self.assertLess(one["formats"]["thread"]["preference"], 0.2)
                for _ in range(9):
                    database.add_rating(conn, topic_key="a", platform="x", fmt="thread", verdict=1)
                ten = database.rating_summary(conn)
                self.assertGreater(
                    ten["formats"]["thread"]["preference"],
                    one["formats"]["thread"]["preference"],
                )
                self.assertLessEqual(ten["formats"]["thread"]["preference"], 1.0)
            finally:
                conn.close()

    def test_a_dislike_is_stored_as_minus_one(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                database.add_rating(conn, topic_key="a", verdict=-5)
                row = conn.execute("SELECT verdict FROM ratings").fetchone()
                self.assertEqual(row["verdict"], -1)
            finally:
                conn.close()

    def test_four_likes_move_the_score_but_one_does_not(self):
        idea = Idea(
            topic_key="t",
            topic_label="topic",
            platform="x",
            format="thread",
            hook="h",
            angle="a",
            why="w",
            score=50.0,
            confidence="low",
        )
        weak = ranker.apply(
            [idea], {"samples": 0}, {"formats": {"thread": {"n": 1, "preference": 1.0}}}
        )
        self.assertAlmostEqual(weak[0].score, 50.0)
        strong = ranker.apply(
            [
                Idea(
                    topic_key="t",
                    topic_label="topic",
                    platform="x",
                    format="thread",
                    hook="h",
                    angle="a",
                    why="w",
                    score=50.0,
                    confidence="low",
                )
            ],
            {"samples": 0},
            {"formats": {"thread": {"n": 8, "preference": 1.0}}},
        )
        self.assertGreater(strong[0].score, 50.0)
        self.assertLessEqual(strong[0].score, 55.001)


class FeedbackImportTests(unittest.TestCase):
    def test_import_is_idempotent_for_performance_rows(self):
        from trendpilot import cli

        with TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.toml"
            config_path.write_text(
                f'[app]\ndata_dir = "{tmp.replace(chr(92), "/")}/data"\n', encoding="utf-8"
            )
            previous = os.environ.get("TRENDPILOT_CONFIG")
            os.environ["TRENDPILOT_CONFIG"] = str(config_path)
            export = Path(tmp) / "export.json"
            export.write_text(
                json.dumps(
                    {
                        "performance": [
                            {
                                "platform": "x",
                                "posted_at": 1_760_000_000,
                                "impressions": 5000,
                                "likes": 120,
                                "comments": 4,
                                "shares": 2,
                            }
                        ],
                        "ratings": [
                            {
                                "idea_id": 7,
                                "topic_key": "k",
                                "platform": "x",
                                "format": "thread",
                                "verdict": 1,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            try:
                self.assertEqual(cli.main(["feedback", "--file", str(export)]), 0)
                self.assertEqual(cli.main(["feedback", "--file", str(export)]), 0)
                cfg = Config({"app": {"data_dir": str(Path(tmp) / "data")}})
                conn = database.init(cfg.db_path)
                try:
                    feedback = conn.execute("SELECT COUNT(*) n FROM feedback").fetchone()["n"]
                    ratings = conn.execute("SELECT COUNT(*) n FROM ratings").fetchone()["n"]
                finally:
                    conn.close()
                self.assertEqual(feedback, 1)
                self.assertEqual(ratings, 1)
            finally:
                if previous is None:
                    os.environ.pop("TRENDPILOT_CONFIG", None)
                else:
                    os.environ["TRENDPILOT_CONFIG"] = previous

    def test_missing_platform_without_file_is_a_usage_error(self):
        from trendpilot import cli

        with TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.toml"
            config_path.write_text(
                f'[app]\ndata_dir = "{tmp.replace(chr(92), "/")}/data"\n', encoding="utf-8"
            )
            previous = os.environ.get("TRENDPILOT_CONFIG")
            os.environ["TRENDPILOT_CONFIG"] = str(config_path)
            try:
                self.assertEqual(cli.main(["feedback"]), 2)
            finally:
                if previous is None:
                    os.environ.pop("TRENDPILOT_CONFIG", None)
                else:
                    os.environ["TRENDPILOT_CONFIG"] = previous


class PublishGuardTests(unittest.TestCase):
    def _payload(self, day: str, now: int, for_ratio: float = 1.0) -> dict:
        topics = [
            {
                "key": f"k{i}",
                "fa": "برچسب",
                "post_count": 2,
                "platforms": ["x"],
                "evidence": [{"platform": "x", "url": f"https://example.com/{i}", "title": "شاهد"}],
            }
            for i in range(8)
        ]
        picks = [
            {"id": i, "topic_key": f"k{i}", "hook": "قلاب", "platform": p}
            for i, p in enumerate(["x", "linkedin", "instagram"])
        ]
        return {
            "date": day,
            "generated_at": now,
            "stats": {"topics": 8, "items_window": int(200 * for_ratio)},
            "sources": [
                {"key": f"s{i}", "status": "healthy", "last_ok": now, "newest_age_hours": 1.0}
                for i in range(5)
            ],
            "topics": topics,
            "picks": picks,
        }

    def test_a_fully_fetched_digest_passes(self):
        module = _load_script("check_digest")
        now = int(time.time())
        self.assertEqual(module.problems(self._payload("2026-12-05", now), "2026-12-05"), [])

    def test_stale_sources_block_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        for source in payload["sources"]:
            source["last_ok"] = now - 30 * 3600
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("sources fetched" in item for item in found))

    def test_yesterdays_digest_is_rejected(self):
        module = _load_script("check_digest")
        now = int(time.time())
        found = module.problems(self._payload("2026-12-04", now), "2026-12-05")
        self.assertTrue(any("is not 2026-12-05" in item for item in found))

    def test_a_truncated_english_label_blocks_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        # The exact shape that reached the live page once: a Persian prefix and
        # a chopped English headline with an unclosed guillemet.
        payload["topics"][0]["fa"] = "امروز «I will not promote | Have a…"
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("unbalanced quotes" in item for item in found), found)

    def test_a_mostly_latin_label_blocks_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        payload["topics"][1]["fa"] = "هوش مصنوعی and the future of agents"
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("mostly Latin" in item for item in found), found)

    def test_a_placeholder_label_blocks_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        payload["topics"][0]["fa"] = "موضوع داغ امروز · ۱"
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("placeholder" in item for item in found), found)

    def test_a_topic_without_a_witness_blocks_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        payload["topics"][2]["evidence"] = []
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("no evidence" in item for item in found), found)

    def test_three_picks_from_one_platform_block_the_publish(self):
        module = _load_script("check_digest")
        now = int(time.time())
        payload = self._payload("2026-12-05", now)
        for pick in payload["picks"]:
            pick["platform"] = "x"
        found = module.problems(payload, "2026-12-05")
        self.assertTrue(any("repeat a platform" in item for item in found), found)


class NeedsRunTests(unittest.TestCase):
    def _payload(self, day: str, generated_at: int, items: int = 400) -> dict:
        return {"date": day, "generated_at": generated_at, "stats": {"items_window": items}}

    def test_today_and_fresh_skips(self):
        module = _load_script("needs_run")
        now = int(time.time())
        skip, _ = module.decide(self._payload("2026-12-05", now), "2026-12-05", now)
        self.assertTrue(skip)

    def test_another_day_runs(self):
        module = _load_script("needs_run")
        now = int(time.time())
        skip, reason = module.decide(self._payload("2026-12-04", now), "2026-12-05", now)
        self.assertFalse(skip)
        self.assertIn("2026-12-04", reason)

    def test_a_thin_or_old_digest_runs(self):
        module = _load_script("needs_run")
        now = int(time.time())
        self.assertFalse(module.decide(self._payload("2026-12-05", now, 3), "2026-12-05", now)[0])
        old = now - 30 * 3600
        self.assertFalse(module.decide(self._payload("2026-12-05", old), "2026-12-05", now)[0])

    def test_the_snapshot_is_read_when_the_database_is_empty(self):
        # The CI database is fresh every run, so `latest_digest` is always None
        # there and the gate used to answer "run" three times a day.
        module = _load_script("needs_run")
        now = int(time.time())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "digest.json"
            path.write_text(json.dumps(self._payload("2026-12-05", now)), encoding="utf-8")
            payload = module.snapshot_payload(path)
        self.assertIsNotNone(payload)
        skip, reason = module.decide(payload, "2026-12-05", now)
        self.assertTrue(skip, reason)

    def test_a_missing_snapshot_means_run(self):
        module = _load_script("needs_run")
        with TemporaryDirectory() as tmp:
            self.assertIsNone(module.snapshot_payload(Path(tmp) / "nope.json"))


class RateEndpointTests(unittest.TestCase):
    def _start(self, tmp: str):
        from trendpilot.api import server as api_server

        cfg = Config({"app": {"data_dir": tmp}, "server": {"token": "s3cret"}})
        app = api_server.App(cfg)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.make_handler(app))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return api_server, app, httpd, f"http://127.0.0.1:{httpd.server_address[1]}"

    def _post(self, url: str, body: dict, origin: str | None) -> urllib.request.Request:
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        return urllib.request.Request(url, data=data, headers=headers, method="POST")

    def test_our_page_may_rate_without_the_token(self):
        with TemporaryDirectory() as tmp:
            _, app, httpd, base = self._start(tmp)
            try:
                request = self._post(
                    base + "/api/rate",
                    {
                        "idea_id": 3,
                        "topic_key": "k",
                        "platform": "x",
                        "format": "thread",
                        "verdict": 1,
                    },
                    origin=base,
                )
                with urllib.request.urlopen(request) as res:
                    payload = json.loads(res.read().decode("utf-8"))
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["total"], 1)
                self.assertEqual(payload["liked"], 1)
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()

    def test_a_foreign_origin_is_refused(self):
        with TemporaryDirectory() as tmp:
            _, app, httpd, base = self._start(tmp)
            try:
                request = self._post(
                    base + "/api/rate", {"verdict": 1}, origin="https://evil.example"
                )
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(request)
                self.assertEqual(caught.exception.code, 401)
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()

    def test_a_zero_verdict_is_a_bad_request(self):
        with TemporaryDirectory() as tmp:
            _, app, httpd, base = self._start(tmp)
            try:
                request = self._post(base + "/api/rate", {"verdict": 0}, origin=base)
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(request)
                self.assertEqual(caught.exception.code, 400)
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()

    def test_the_shell_sends_security_headers(self):
        with TemporaryDirectory() as tmp:
            _, app, httpd, base = self._start(tmp)
            try:
                with urllib.request.urlopen(base + "/") as res:
                    self.assertEqual(res.headers["X-Frame-Options"], "DENY")
                    self.assertIn("default-src 'self'", res.headers["Content-Security-Policy"])
                    self.assertEqual(res.headers["Referrer-Policy"], "same-origin")
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()


class SourceVisibilityTests(unittest.TestCase):
    def test_a_disabled_connector_is_not_published_as_unknown(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                database.register_source(conn, "x", "social", "X session", enabled=False)
                database.register_source(conn, "rss", "feed", "RSS", enabled=True)
                published = database.source_health(conn)
                self.assertEqual([row["key"] for row in published], ["rss"])
                everything = database.source_health(conn, enabled_only=False)
                self.assertEqual({row["key"] for row in everything}, {"x", "rss"})
            finally:
                conn.close()

    def test_registering_again_updates_enabled(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                database.register_source(conn, "youtube", "video", "YouTube", enabled=False)
                database.register_source(conn, "youtube", "video", "YouTube", enabled=True)
                row = conn.execute("SELECT enabled FROM sources WHERE key='youtube'").fetchone()
                self.assertEqual(row["enabled"], 1)
            finally:
                conn.close()


class IdeaSupplyTests(unittest.TestCase):
    def _topic(self):
        from trendpilot.models import Topic

        return Topic(
            key="k",
            label="agents · llm",
            keywords=["agents"],
            platforms=["x"],
            post_count=4,
            sources=2,
            velocity=1.0,
            baseline=1.0,
            score=42.0,
            niche="ai",
            evidence=[],
            first_seen=0,
            last_seen=0,
        )

    def test_model_rows_are_capped_to_the_per_topic_budget(self):
        from trendpilot.engine import llm as llm_mod

        rows = [
            {
                "platform": "x",
                "format": "thread",
                "hook": f"hook {i}",
                "angle": "a",
                "why": "w",
            }
            for i in range(4)
        ]
        original = llm_mod._chat
        llm_mod._chat = lambda cfg, messages: json.dumps({"ideas": rows})
        try:
            ideas = llm_mod.llm_ideas(
                [self._topic()],
                Config({"llm": {"enabled": True, "allow_anonymous": True}}),
                "2026-12-05",
                2,
            )
        finally:
            llm_mod._chat = original
        self.assertEqual(len(ideas), 2)

    def test_the_structural_layer_can_fill_three_angles(self):
        from trendpilot.engine import ideas as ideas_mod

        found = ideas_mod.template_ideas(self._topic(), Config({}), "2026-12-05", 3)
        self.assertEqual(len(found), 3)
        self.assertEqual(len({idea.platform for idea in found}), 3)
        self.assertEqual(len({idea.hook for idea in found}), 3)

    def test_an_rss_topic_still_fills_three_angles(self):
        from dataclasses import replace

        from trendpilot.engine import ideas as ideas_mod

        found = ideas_mod.template_ideas(
            replace(self._topic(), platforms=["rss"]), Config({}), "2026-12-05", 3
        )
        self.assertEqual(len(found), 3)
        self.assertEqual(len({idea.platform for idea in found}), 3)


if __name__ == "__main__":
    unittest.main()
