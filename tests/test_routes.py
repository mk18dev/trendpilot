"""Route coverage for the API the app actually calls.

The static site freezes these shapes into files, so a regression here breaks the
phone app quietly. Each test starts the real handler on port 0.
"""

from __future__ import annotations

import json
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
from trendpilot.models import RawItem


def _digest_payload() -> dict:
    now = int(time.time())
    return {
        "date": "2026-12-05",
        "generated_at": now,
        "run_id": "r1",
        "language": "fa",
        "stats": {"items_window": 240, "clusters": 20, "topics": 1, "ideas": 2},
        "sources": [
            {"key": "x_public", "status": "healthy", "last_ok": now, "newest_age_hours": 1.0}
        ],
        "topics": [
            {
                "key": "k1",
                "label": "agents · llm",
                "fa": "ایجنٹ‌ها",
                "keywords": ["agents"],
                "platforms": ["x"],
                "post_count": 3,
                "sources": 1,
                "velocity": 10.0,
                "baseline": 1.0,
                "lift": 2.0,
                "score": 60.0,
                "niche": "ai",
                "evidence": [],
                "first_seen": now,
                "last_seen": now,
                "ideas": [],
            }
        ],
        "ideas": [
            {
                "id": 1,
                "topic_key": "k1",
                "platform": "x",
                "format": "thread",
                "hook": "قلاب",
                "angle": "زاویه",
                "why": "چرا",
                "score": 50.0,
                "confidence": "low",
            }
        ],
        "picks": [{"id": 1, "topic_key": "k1", "hook": "قلاب", "platform": "x"}],
        "engine": {
            "ideas_backend": "templates",
            "feedback_samples": 0,
            "confidence": "low",
            "calibration": {"samples": 0, "platforms": {}, "formats": {}},
            "ratings": {"total": 0, "liked": 0, "formats": {}},
        },
    }


class RouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        from trendpilot.api import server as api_server

        self.cfg = Config({"app": {"data_dir": self._tmp.name}, "server": {"token": "s3cret"}})
        self.app = api_server.App(self.cfg)
        database.save_digest(self.app.conn, "2026-12-05", _digest_payload())
        database.insert_items(
            self.app.conn,
            [
                RawItem(
                    platform="x",
                    external_id="1",
                    source_key="x_public",
                    text="a post about agents",
                    created_at=int(time.time()) - 3600,
                )
            ],
        )
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.make_handler(self.app))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.app.conn.close()
        self._tmp.cleanup()

    def _get(self, path: str) -> tuple[int, dict | str]:
        try:
            with urllib.request.urlopen(self.base + path) as res:
                raw = res.read().decode("utf-8")
                try:
                    return res.status, json.loads(raw)
                except json.JSONDecodeError:
                    return res.status, raw
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _post(self, path: str, body: dict, token: str = "", origin: str = "") -> tuple[int, dict]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if origin:
            headers["Origin"] = origin
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request) as res:
                return res.status, json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_topics_and_digest_and_day_query(self):
        status, payload = self._get("/api/topics")
        self.assertEqual(status, 200)
        self.assertEqual(payload["topics"][0]["key"], "k1")
        status, payload = self._get("/api/digest?day=2026-12-05")
        self.assertEqual(status, 200)
        self.assertEqual(payload["date"], "2026-12-05")
        self.assertIn("date_label", payload)
        status, payload = self._get("/api/digest?day=1999-01-01")
        self.assertEqual(status, 404)

    def test_one_feed_returns_items_and_unknown_key_is_empty(self):
        status, payload = self._get("/api/feed/x")
        self.assertEqual(status, 200)
        self.assertTrue(payload["items"])
        status, payload = self._get("/api/feed/nope?limit=5")
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_not_found_is_json(self):
        status, payload = self._get("/api/nope")
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_feedback_needs_the_token_and_then_lands(self):
        status, payload = self._post("/api/feedback", {"platform": "x", "impressions": 10})
        self.assertEqual(status, 401)
        status, payload = self._post(
            "/api/feedback", {"platform": "x", "impressions": 10}, token="s3cret"
        )
        self.assertEqual(status, 200)
        row = self.app.conn.execute("SELECT COUNT(*) n FROM feedback").fetchone()
        self.assertEqual(row["n"], 1)

    def test_job_queue_next_result_and_fail(self):
        now = int(time.time())
        self.app.conn.execute(
            """INSERT INTO jobs(platform, target, payload, created_at, updated_at)
               VALUES('x','home',?,?,?)""",
            (json.dumps({"author": "someone"}), now, now),
        )
        status, payload = self._get("/api/jobs/next?platform=x")
        self.assertEqual(status, 200)
        job = payload["job"]
        self.assertIsNotNone(job)
        status, payload = self._post(
            f"/api/jobs/{job['id']}/result",
            {"rows": [{"text": "hello", "author": "a", "url": "https://x.example/1"}]},
            token="s3cret",
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["inserted"], 1)
        self.app.conn.execute(
            """INSERT INTO jobs(platform, target, payload, created_at, updated_at)
               VALUES('x','home','{}',?,?)""",
            (now, now),
        )
        status, payload = self._get("/api/jobs/next?platform=x")
        status, payload = self._post(
            f"/api/jobs/{payload['job']['id']}/fail", {"error": "boom"}, token="s3cret"
        )
        self.assertEqual(status, 200)

    def test_run_starts_thread_only_when_idle(self):
        calls: list[str] = []
        self.app.running = True
        status, _ = self._post("/api/run", {}, token="s3cret")
        self.assertEqual(status, 409)
        self.app.running = False
        self.app.run_daily = lambda: calls.append("ran")  # type: ignore[method-assign]
        status, payload = self._post("/api/run", {}, token="s3cret")
        self.assertEqual(status, 202)
        self.assertTrue(payload["started"])

    def test_compose_from_our_origin_returns_a_draft(self):
        status, payload = self._post(
            "/api/compose",
            {"hook": "قلاب", "platform": "x", "format": "thread"},
            origin=self.base,
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload.get("text"))
        self.assertIn(payload.get("source"), {"model", "local"})

    def test_translate_refuses_empty_text(self):
        status, payload = self._post("/api/translate", {"text": "  "}, origin=self.base)
        self.assertEqual(status, 400)


class StaticSiteBuildTests(unittest.TestCase):
    def test_build_writes_every_file_the_app_asks_for(self):
        import scripts.site_build as site_build

        with TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.toml"
            data_dir = Path(tmp) / "data"
            cfg_path.write_text(
                f'[app]\ndata_dir = "{str(data_dir).replace(chr(92), "/")}"\n'
                "[llm]\nenabled = false\n",
                encoding="utf-8",
            )
            previous = __import__("os").environ.get("TRENDPILOT_CONFIG")
            __import__("os").environ["TRENDPILOT_CONFIG"] = str(cfg_path)
            try:
                from trendpilot import config as config_mod

                cfg = config_mod.load()
                conn = database.init(cfg.db_path)
                try:
                    database.save_digest(conn, "2026-12-05", _digest_payload())
                finally:
                    conn.close()
                out = Path(tmp) / "_site"
                site_build.build(out)
                for name in (
                    "index.html",
                    "app.js",
                    "style.css",
                    "sw.js",
                    "manifest.webmanifest",
                    "report.html",
                    "api/digest",
                    "api/feeds",
                    "api/feed/x",
                    "api/health",
                ):
                    self.assertTrue((out / name).exists(), name)
                health = json.loads((out / "api/health").read_text(encoding="utf-8"))
                self.assertTrue(health["run"]["static"])
                self.assertIn("ratings", health["counts"])
                # The health file is public: it must not enumerate backend
                # wiring (upstream URL, anonymous-access flag). The studio
                # endpoint belongs in the bundle, not in a fetched JSON.
                self.assertNotIn("base_url", health["llm_config"])
                self.assertNotIn("allow_anonymous", health["llm_config"])
                self.assertIn("studio", health["llm_config"])
                for page_name in ("privacy.html", "terms.html", "contact.html"):
                    # The live site is the Vite build of web/, not this bundle;
                    # assert the file the deployed app serves is on disk.
                    site = Path(__file__).resolve().parents[1] / "web" / "public"
                    self.assertTrue((site / page_name).exists(), page_name)
                page = (out / "index.html").read_text(encoding="utf-8")
                self.assertIn("Content-Security-Policy", page)
            finally:
                if previous is None:
                    __import__("os").environ.pop("TRENDPILOT_CONFIG", None)
                else:
                    __import__("os").environ["TRENDPILOT_CONFIG"] = previous


class DemoPipelineTests(unittest.TestCase):
    def test_demo_builds_a_digest_offline(self):
        import os

        from trendpilot import cli

        with TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.toml"
            cfg_path.write_text(
                f'[app]\ndata_dir = "{str(Path(tmp) / "data").replace(chr(92), "/")}"\n'
                "[llm]\nenabled = false\n"
                "[digest]\ntopics = 5\nideas_per_topic = 2\n",
                encoding="utf-8",
            )
            previous = os.environ.get("TRENDPILOT_CONFIG")
            os.environ["TRENDPILOT_CONFIG"] = str(cfg_path)
            try:
                self.assertEqual(cli.main(["demo"]), 0)
                self.assertEqual(cli.main(["status"]), 0)
                conn = database.init(Path(tmp) / "data" / "trendpilot.db")
                try:
                    payload = database.latest_digest(conn)
                finally:
                    conn.close()
                self.assertIsNotNone(payload)
                assert payload is not None
                self.assertGreaterEqual(len(payload["topics"]), 3)
                self.assertGreaterEqual(len(payload["picks"]), 3)
                self.assertIn("calibration", payload["engine"])
                self.assertIn("ratings", payload["engine"])
                self.assertTrue(all(topic["fa"] for topic in payload["topics"]))
            finally:
                if previous is None:
                    os.environ.pop("TRENDPILOT_CONFIG", None)
                else:
                    os.environ["TRENDPILOT_CONFIG"] = previous


if __name__ == "__main__":
    unittest.main()
