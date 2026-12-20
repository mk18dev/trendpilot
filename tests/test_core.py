"""Stdlib unittest suite: python -m unittest discover -s tests -v"""

from __future__ import annotations

import io
import json
import os
import re
import time
import unittest
import urllib.error
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from trendpilot import db as database
from trendpilot import pipeline
from trendpilot.config import Config, load
from trendpilot.delivery import digest as renderer
from trendpilot.delivery.telegram import chunks
from trendpilot.engine import cluster as cluster_mod
from trendpilot.engine import ideas as ideas_mod
from trendpilot.engine import llm as llm_mod
from trendpilot.engine import trend as trend_mod
from trendpilot.engine.topics import tokenize
from trendpilot.models import RawItem, Topic


def make_item(**kwargs):
    base = {
        "platform": "reddit",
        "external_id": str(time.time()),
        "source_key": "reddit",
        "text": "",
        "created_at": int(time.time()) - 3600,
        "engagement": {},
    }
    base.update(kwargs)
    return base


class TokenizeTests(unittest.TestCase):
    def test_drops_stopwords_and_short_tokens(self):
        tokens = tokenize("The AI agent is on the GPU and the model")
        self.assertIn("agent", tokens)
        self.assertIn("gpu", tokens)
        self.assertNotIn("the", tokens)
        self.assertNotIn("ai", tokens)  # 2 chars is too short to be signal

    def test_keeps_hashtags_and_persian(self):
        tokens = tokenize("growth loop #buildinpublic هوش مصنوعی")
        self.assertIn("buildinpublic", tokens)
        self.assertIn("هوش", tokens)

    def test_removes_urls(self):
        tokens = tokenize("read https://example.com/a/b about rust")
        self.assertNotIn("example", tokens)
        self.assertIn("rust", tokens)


class ClusterTests(unittest.TestCase):
    def test_groups_items_sharing_rare_terms(self):
        now = int(time.time())
        items = [
            make_item(external_id="1", text="rust compiler borrow checker", created_at=now - 600),
            make_item(external_id="2", text="rust compiler speed release", created_at=now - 900),
            make_item(external_id="3", text="ramen recipe noodles broth", created_at=now - 800),
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24)
        self.assertEqual(len(clusters), 1)
        labels = clusters[0].label()
        self.assertIn("rust", labels)

    def test_single_shared_term_does_not_chain_clusters(self):
        now = int(time.time())
        base = [
            make_item(
                external_id=f"f{i}", text=f"filler{i} unique{i} term{i}", created_at=now - 300
            )
            for i in range(40)
        ]
        base.append(make_item(external_id="a", text="alpha beta", created_at=now - 300))
        base.append(make_item(external_id="b", text="beta gamma", created_at=now - 300))
        base.append(make_item(external_id="c", text="gamma delta", created_at=now - 300))
        clusters = cluster_mod.build_clusters(
            base, now=now, window_hours=24, max_df_ratio=1.0, max_term_items=12
        )
        for cluster in clusters:
            ids = {item["external_id"] for item in cluster.items}
            self.assertFalse({"a", "c"} <= ids, "alpha and delta must not be in one cluster")

    def test_ignores_old_items(self):
        now = int(time.time())
        items = [
            make_item(external_id="1", text="rust compiler", created_at=now - 400000),
            make_item(external_id="2", text="rust compiler", created_at=now - 400000),
        ]
        self.assertEqual(cluster_mod.build_clusters(items, now=now, window_hours=24), [])

    def test_crossposted_duplicate_is_counted_once(self):
        """One post crossposted to two subreddits is one data point, not two."""
        now = int(time.time())
        text = "i built a social rewards website and want to turn it into an app"
        items = [
            make_item(external_id="p1", text=text, created_at=now - 300),
            make_item(external_id="p2", text=text, created_at=now - 300),
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24)
        self.assertEqual(clusters, [])

    def test_two_step_chain_does_not_merge_unrelated_posts(self):
        """A-B share two words, B-C share two others: A and C are not a topic."""
        now = int(time.time())
        items = [
            make_item(
                external_id=f"f{i}", text=f"filler{i} unique{i} term{i}", created_at=now - 300
            )
            for i in range(40)
        ]
        items.append(make_item(external_id="a", text="alpha beta gamma", created_at=now - 300))
        items.append(
            make_item(external_id="b", text="alpha beta delta epsilon", created_at=now - 300)
        )
        items.append(make_item(external_id="c", text="delta epsilon zeta", created_at=now - 300))
        clusters = cluster_mod.build_clusters(
            items, now=now, window_hours=24, max_df_ratio=1.0, max_term_items=12
        )
        for cluster in clusters:
            ids = {item["external_id"] for item in cluster.items}
            self.assertFalse({"a", "c"} <= ids, "alpha/beta drift must not pull in delta/epsilon")

    def test_label_prefers_headline_over_body_filler(self):
        now = int(time.time())
        padding = "note " * 45
        items = [
            make_item(
                external_id=f"h{i}",
                text=f"openai gpt model architecture unique{i} {padding} ago please interesting",
                created_at=now - 300,
            )
            for i in range(2)
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24)
        self.assertEqual(len(clusters), 1)
        label = clusters[0].label()
        self.assertIn("openai", label)
        self.assertNotIn("ago", label)
        self.assertNotIn("please", label)

    def test_conversational_filler_does_not_merge_unrelated_posts(self):
        """A Llama thread and an arXiv robotics paper shared only forum filler."""
        now = int(time.time())
        items = [
            make_item(
                external_id="llama",
                platform="reddit",
                text=(
                    "i told you the thing i missed most was collecting my own "
                    "fine tuning data and i heard him say llama mistral personal models"
                ),
                created_at=now - 600,
            ),
            make_item(
                external_id="resoar",
                platform="arxiv",
                text=(
                    "we told the reviewers we were collecting trajectories and i heard "
                    "him explain resoar self correction for robotic manipulation"
                ),
                created_at=now - 700,
            ),
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24)
        self.assertEqual(clusters, [])

    def test_two_rare_terms_in_long_posts_are_not_enough(self):
        """Shared words must cover a real fraction of the shorter post."""
        now = int(time.time())
        long_a = " ".join(f"alpha{i}" for i in range(60)) + " quantum latency"
        long_b = " ".join(f"beta{i}" for i in range(60)) + " quantum latency"
        items = [
            make_item(external_id="a", text=long_a, created_at=now - 300),
            make_item(external_id="b", text=long_b, created_at=now - 300),
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24)
        self.assertEqual(clusters, [])


class TrendTests(unittest.TestCase):
    def test_hot_cluster_beats_cold_cluster(self):
        now = int(time.time())
        cfg = load()
        items = [
            make_item(
                external_id="h1",
                platform="telegram",
                text="agent tool calling llm",
                created_at=now - 600,
                engagement={"views": 90000},
            ),
            make_item(
                external_id="h2",
                platform="x",
                text="agent tool calling llm",
                created_at=now - 1200,
                engagement={"likes": 800},
            ),
            make_item(
                external_id="c1",
                platform="reddit",
                text="noodles broth recipe",
                created_at=now - 6000,
                engagement={"votes": 3},
            ),
            make_item(
                external_id="c2",
                platform="reddit",
                text="noodles broth recipe",
                created_at=now - 7000,
                engagement={"votes": 2},
            ),
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=48, max_df_ratio=1.0)
        topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
        self.assertGreaterEqual(len(topics), 2)
        self.assertGreater(topics[0].score, topics[-1].score)
        self.assertGreaterEqual(topics[0].score, 0.0)
        self.assertLessEqual(topics[0].score, 100.0)

    def test_platform_weights_favour_social(self):
        """Same posts, same timing: the social cluster must outrank the wire one."""
        now = int(time.time())
        cfg = Config(
            {
                "ranking": {
                    "platform_weights": {"x": 1.6, "google_news": 0.6},
                }
            }
        )

        def score_for(platform: str) -> float:
            items = [
                make_item(
                    external_id=f"{platform}-{i}",
                    platform=platform,
                    source_key=platform,
                    text="AGI safety regulation draft",
                    created_at=now - 3600 - i * 60,
                    engagement={"likes": 100 - i},
                )
                for i in range(3)
            ]
            clusters = cluster_mod.build_clusters(items, now=now, window_hours=48, max_df_ratio=1.0)
            topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
            self.assertTrue(topics)
            return topics[0].score

        self.assertGreater(score_for("x"), score_for("google_news"))

    def test_score_is_bounded(self):
        now = int(time.time())
        cfg = load()
        items = [
            make_item(
                external_id=f"x{i}",
                text="same topic words here",
                created_at=now - 300,
                engagement={"views": 10**7},
            )
            for i in range(4)
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24, max_df_ratio=1.0)
        topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
        for topic in topics:
            self.assertLessEqual(topic.score, 100.0)


class IdeaTests(unittest.TestCase):
    def test_every_topic_gets_an_idea(self):
        now = int(time.time())
        cfg = load()
        items = [
            make_item(
                external_id=f"i{i}",
                text="vector database latency benchmark",
                created_at=now - 1000,
                engagement={"views": 5000},
            )
            for i in range(3)
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24, max_df_ratio=1.0)
        topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
        ideas = ideas_mod.all_template_ideas(topics, cfg, "2026-01-01")
        self.assertTrue(ideas)
        self.assertTrue(ideas[0].hook)
        self.assertIn(ideas[0].confidence, ("low", "medium"))

    def test_ideas_are_stable_for_same_day(self):
        now = int(time.time())
        cfg = load()
        items = [
            make_item(
                external_id=f"s{i}",
                text="growth funnel retention",
                created_at=now - 500,
                engagement={"views": 1000},
            )
            for i in range(3)
        ]
        clusters = cluster_mod.build_clusters(items, now=now, window_hours=24, max_df_ratio=1.0)
        topics = trend_mod.score_clusters(clusters, items, cfg, now=now)
        first = [i.hook for i in ideas_mod.all_template_ideas(topics, cfg, "2026-02-02")]
        second = [i.hook for i in ideas_mod.all_template_ideas(topics, cfg, "2026-02-02")]
        self.assertEqual(first, second)

    def test_a_persian_hook_does_not_swallow_an_english_headline(self):
        """The fallback composer must stay Persian even when the model is down.

        A live pick read "باور رایج درباره The Datasette advent calendar is now
        live on the در عمل شکست می‌خورد" because the template pasted the raw
        cluster label into a Persian sentence.
        """
        topic = SimpleNamespace(
            key="k",
            label="The Datasette advent calendar is now live on the official blog today",
            keywords=["datasette", "advent"],
            platforms=["x"],
            post_count=3,
            lift=4.5,
            score=46.0,
        )
        cfg = SimpleNamespace(get=lambda key, default=None: "fa")
        ideas = ideas_mod.template_ideas(topic, cfg, "2026-03-03", count=1)
        hook = ideas[0].hook
        persian = len(ideas_mod.ARABIC_SCRIPT.findall(hook))
        latin = len(re.findall(r"[A-Za-z]", hook))
        self.assertGreater(persian, latin / 2)
        # Quoted, and cut on a word boundary.
        self.assertIn("«The Datasette advent", hook)
        self.assertNotIn("live on the در", hook)

    def test_a_dot_inside_a_version_number_does_not_end_the_heading(self):
        from trendpilot.pipeline import persian_headline

        headline = persian_headline(
            "دو سال پیش درباره Kvark-Sparkle-2.0-35B-A3B تصمیم اشتباهی گرفتم. هزینه‌اش این بود",
            "",
        )
        self.assertTrue(headline.endswith("گرفتم"), headline)
        # The full version token survives; the heading did not stop at "2.".
        self.assertIn("Kvark-Sparkle-2.0-35B-A3B", headline)

    def test_a_half_english_model_title_is_dropped_not_truncated(self):
        """The exact label that turned the 2026-12-06 publish red."""
        from trendpilot.pipeline import persian_headline

        headline = persian_headline(
            "دربارهٔ آیندهٔ مدل‌ها چه می‌دانیم",
            "? ???? ?? ?????? «Google rushed to replace the P-256 key",
        )
        self.assertTrue(headline)
        self.assertNotIn("Google", headline)
        self.assertEqual(headline.count("«"), headline.count("»"), headline)

    def test_a_persian_title_is_kept_whole(self):
        from trendpilot.pipeline import persian_headline

        title = "رزومهٔ درخشان، تجربهٔ صنعتی صفر"
        self.assertEqual(persian_headline("قلاب", title), title)

    def test_a_hook_that_opens_a_quote_is_closed_at_a_word_boundary(self):
        from trendpilot.pipeline import persian_headline

        headline = persian_headline(
            "چرا کروم کلیدش را عوض کرد؟ «Google rushed to replace the P-256 key in Chrome",
            "",
        )
        self.assertTrue(headline)
        self.assertEqual(headline.count("«"), headline.count("»"), headline)
        self.assertLessEqual(len(headline), 68)

    def test_a_template_scaffold_is_not_a_heading(self):
        """`اگر می‌خواهی از موج «X» استفاده کنی…` is scaffolding, not a title."""
        from trendpilot.pipeline import persian_headline

        self.assertEqual(
            persian_headline(
                "اگر می‌خواهی از موج «AI boom is pricing us out of local AI» استفاده کنی، "
                "این ۵ کار را به همین ترتیب انجام بده:"
            ),
            "",
        )


class EvidenceTests(unittest.TestCase):
    def test_evidence_keeps_the_source_sentence_and_its_date(self):
        """A title finds the post; the sentence and timestamp let a reader check it."""
        now = int(time.time())
        text = "Gemini now edits an image in place instead of regenerating the whole scene."
        evidence = trend_mod._evidence(
            [(10.0, make_item(external_id="q1", platform="x", text=text, created_at=now - 7200))],
            now,
        )
        data = evidence[0].as_dict()
        self.assertEqual(data["excerpt"], text)
        self.assertTrue(data["published_at"].endswith("+00:00"), data["published_at"])
        self.assertAlmostEqual(data["age_hours"], 2.0, places=1)

    def test_same_story_from_many_outlets_is_one_evidence_row(self):
        """Six outlets covering one launch are one story, not six citations."""
        now = int(time.time())
        candidates = [
            (
                100.0,
                make_item(external_id=f"n{i}", platform="rss", text=story, created_at=now - 1200),
            )
            for i, story in enumerate(
                [
                    "OpenAI launches new agent SDK for tool calling",
                    "OpenAI agent SDK launch brings tool calling",
                    "New agent SDK from OpenAI adds tool calling",
                    "Rust 1.99 ships faster incremental builds",
                ]
            )
        ]
        evidence = trend_mod._evidence(candidates, now, limit=4)
        titles = [row.title for row in evidence]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertTrue(any("Rust" in title for title in titles))
        agent_rows = [title for title in titles if "agent" in title.lower()]
        self.assertEqual(len(agent_rows), 1)

    def test_one_per_platform_beats_three_posts_from_the_same_feed(self):
        """Corroboration means another platform saw it, not the same feed again."""
        now = int(time.time())
        candidates = [
            (
                90.0,
                make_item(
                    external_id="r1",
                    platform="reddit",
                    text="Half-Life 3 leak points to a 2027 release window",
                    created_at=now - 600,
                ),
            ),
            (
                80.0,
                make_item(
                    external_id="r2",
                    platform="reddit",
                    text="Valve leak suggests Half-Life 3 ships in 2027",
                    created_at=now - 900,
                ),
            ),
            (
                70.0,
                make_item(
                    external_id="r3",
                    platform="reddit",
                    text="Half-Life 3 in 2027 per a new Valve leak",
                    created_at=now - 1200,
                ),
            ),
            (
                60.0,
                make_item(
                    external_id="x1",
                    platform="x",
                    text="Valve insiders say the Half-Life franchise returns",
                    created_at=now - 1500,
                ),
            ),
            (
                50.0,
                make_item(
                    external_id="n1",
                    platform="rss",
                    text="Report: Valve prepares a Half-Life announcement",
                    created_at=now - 1800,
                ),
            ),
        ]
        evidence = trend_mod._evidence(candidates, now, limit=3)
        self.assertEqual(len(evidence), 3)
        self.assertEqual({row.platform for row in evidence}, {"reddit", "x", "rss"})

    def test_a_single_platform_still_fills_the_evidence_list(self):
        now = int(time.time())
        candidates = [
            (
                float(velocity),
                make_item(
                    external_id=f"r{velocity}",
                    platform="reddit",
                    text=text,
                    created_at=now - 600,
                ),
            )
            for velocity, text in [
                (90.0, "Framework laptop recall hits the 13 inch model"),
                (80.0, "Rust 1.99 ships faster incremental builds"),
                (70.0, "Homebrew 5 drops Intel macOS support"),
            ]
        ]
        evidence = trend_mod._evidence(candidates, now, limit=3)
        self.assertEqual(len(evidence), 3)
        self.assertEqual({row.platform for row in evidence}, {"reddit"})

    def test_distinct_wording_of_one_event_dedupes_and_offtopic_drops(self):
        now = int(time.time())
        candidates = [
            (
                10.0,
                make_item(
                    external_id="a",
                    platform="rss",
                    text="Anthropic denies Claude was trained to sabotage work",
                ),
            ),
            (
                9.0,
                make_item(
                    external_id="b",
                    platform="google_news",
                    text="Anthropic seen by users as sabotaging work",
                ),
            ),
            (
                8.0,
                make_item(
                    external_id="c",
                    platform="rss",
                    text="OpenAI says heavy ChatGPT users may hit limits sooner",
                ),
            ),
        ]
        evidence = trend_mod._evidence(
            candidates, now, rare_stems={"sabot"}, require={"anthropic", "sabotage"}
        )
        self.assertEqual(len(evidence), 1)
        self.assertIn("Anthropic", evidence[0].title)

    def test_evidence_must_share_two_terms_not_one_loose_word(self):
        """2026-12-19: a Paul Graham tweet and an arXiv tabletop paper shared "tidy"."""
        now = int(time.time())
        candidates = [
            (
                20.0,
                make_item(
                    external_id="tweet",
                    platform="x",
                    text="When I was a teenager I thought my father was weak for needing his office to be tidy",
                    created_at=now - 600,
                ),
            ),
            (
                5.0,
                make_item(
                    external_id="paper",
                    platform="rss",
                    text="OrganizeIt: Compiling Generated Images into Tidy Tabletop Arrangements",
                    created_at=now - 600,
                ),
            ),
        ]
        evidence = trend_mod._evidence(
            candidates, now, rare_stems={"tidy"}, require={"tidy", "father", "office"}
        )
        self.assertEqual([row.title for row in evidence], [candidates[0][1]["text"]])

    def test_evidence_ignores_two_generic_ai_tags_shared_by_different_repos(self):
        """Two repos sharing only "ai-agents" and "claude-code" are not one story."""
        now = int(time.time())
        candidates = [
            (
                20.0,
                make_item(
                    external_id="hermes",
                    platform="github",
                    text="NousResearch/hermes-agent: The agent that grows with you ai ai-agent ai-agents claude claude-code",
                    created_at=now - 600,
                ),
            ),
            (
                10.0,
                make_item(
                    external_id="ecc",
                    platform="github",
                    text="affaan-m/ECC: skills memory security ai-agents claude-code",
                    created_at=now - 600,
                ),
            ),
        ]
        evidence = trend_mod._evidence(candidates, now, require={"ai-agents", "claude-code"})
        self.assertEqual(len(evidence), 1)
        self.assertIn("hermes-agent", evidence[0].title)

    def test_evidence_keeps_two_posts_that_share_specific_terms(self):
        now = int(time.time())
        candidates = [
            (
                20.0,
                make_item(
                    external_id="x1",
                    platform="x",
                    text="Gemini Titanium rolls out to Fairwind security partners today",
                    created_at=now - 600,
                ),
            ),
            (
                10.0,
                make_item(
                    external_id="x2",
                    platform="x",
                    text="Titanium is available through Fairwind Beacon for approved teams",
                    created_at=now - 600,
                ),
            ),
        ]
        evidence = trend_mod._evidence(candidates, now, require={"titanium", "fairwind"})
        self.assertEqual(len(evidence), 2)


class RankerTests(unittest.TestCase):
    def _idea(self, platform="x", fmt="thread"):
        from trendpilot.models import Idea

        return Idea(
            topic_key="t1",
            topic_label="rust",
            platform=platform,
            format=fmt,
            hook="h",
            angle="a",
            why="w",
            score=50.0,
            confidence="low",
        )

    def test_no_feedback_keeps_scores_and_low_confidence(self):
        from trendpilot.engine import ranker

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            calibration = ranker.calibrate(conn)
            self.assertEqual(calibration["samples"], 0)
            idea = ranker.apply([self._idea()], calibration)[0]
            self.assertEqual(idea.score, 50.0)
            self.assertEqual(idea.confidence, "low")
            conn.close()

    def test_platform_with_real_lift_rises_over_median(self):
        from trendpilot.engine import ranker

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                ids = database.insert_ideas(conn, "run1", [{"format": "thread"}] * 6)
                now = int(time.time())
                # x did 3x the median; linkedin did the median.
                for idea_id in ids[:3]:
                    conn.execute(
                        "INSERT INTO feedback(idea_id, platform, posted_at, impressions) VALUES(?,?,?,?)",
                        (idea_id, "x", now, 30000),
                    )
                for idea_id in ids[3:]:
                    conn.execute(
                        "INSERT INTO feedback(idea_id, platform, posted_at, impressions) VALUES(?,?,?,?)",
                        (idea_id, "linkedin", now, 10000),
                    )
                calibration = ranker.calibrate(conn)
                self.assertEqual(calibration["samples"], 6)
                self.assertGreater(calibration["platforms"]["x"]["lift"], 1.0)
                self.assertLess(calibration["platforms"]["linkedin"]["lift"], 1.0)
                ideas = ranker.apply([self._idea("x"), self._idea("linkedin")], calibration)
                self.assertEqual(ideas[0].platform, "x")
                self.assertEqual(ideas[0].confidence, "medium")
            finally:
                conn.close()

    def test_single_post_never_moves_a_score(self):
        from trendpilot.engine import ranker

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            try:
                idea_id = database.insert_ideas(conn, "run2", [{"format": "carousel"}])[0]
                conn.execute(
                    "INSERT INTO feedback(idea_id, platform, posted_at, impressions) VALUES(?,?,?,?)",
                    (idea_id, "youtube", int(time.time()), 900000),
                )
                calibration = ranker.calibrate(conn)
                self.assertEqual(calibration["platforms"]["youtube"]["n"], 1)
                moved = ranker.apply([self._idea("youtube", "carousel")], calibration)[0]
                self.assertEqual(moved.score, 50.0)
                self.assertEqual(moved.confidence, "low")
            finally:
                conn.close()


class SourceFallbackTests(unittest.TestCase):
    def test_bridge_rewrites_host_and_keeps_query(self):
        from trendpilot import http

        telegram = http.bridged("https://t.me/s/durov")
        self.assertTrue(telegram.startswith("https://t-me.translate.goog/s/durov?"))
        self.assertIn("_x_tr_sl=auto", telegram)
        feed = http.bridged("https://www.youtube.com/feeds/videos.xml?channel_id=UC123")
        self.assertTrue(feed.startswith("https://www-youtube-com.translate.goog/feeds/videos.xml?"))
        self.assertIn("channel_id=UC123&", feed)

    def test_youtube_channel_html_parses_new_lockup_layout(self):

        from trendpilot.collectors.youtube import parse_channel_page

        now = int(time.time())
        data = {
            "contents": {
                "richItemRenderer": {
                    "content": {
                        "lockupViewModel": {
                            "contentId": "abc12345678",
                            "metadata": {
                                "lockupMetadataViewModel": {
                                    "title": {"content": "A useful video"},
                                    "metadata": {
                                        "contentMetadataViewModel": {
                                            "metadataRows": [
                                                {
                                                    "metadataParts": [
                                                        {"text": {"content": "1.4M"}},
                                                        {"text": {"content": "2d ago"}},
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
        items = parse_channel_page(page, now, "@demo")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].external_id, "abc12345678")
        self.assertEqual(items[0].engagement["views"], 1_400_000)
        self.assertEqual(items[0].created_at, now - 2 * 86400)

    def test_reddit_arctic_row_maps_to_raw_item(self):
        from trendpilot.collectors.reddit import _item

        row = {
            "id": "1abc",
            "title": "A post",
            "selftext": "body",
            "author": "someone",
            "created_utc": 1700000000,
            "score": 42,
            "num_comments": 7,
            "permalink": "/r/test/comments/1abc/a_post/",
        }
        item = _item("reddit", "reddit", "test", row)
        self.assertIsNotNone(item)
        self.assertEqual(item.external_id, "1abc")
        self.assertEqual(item.engagement["votes"], 42)
        self.assertTrue(item.url.startswith("https://www.reddit.com/r/test/"))


class PublicSocialTests(unittest.TestCase):
    """The logged-out pages behind X, LinkedIn and Instagram."""

    def test_x_profile_keeps_own_posts_and_skips_follow_counters(self):
        from trendpilot.collectors.social_public import parse_x_profile

        now = 1_796_000_000
        article = """
        <article itemid="https://x.com/demo/status/111">
          <meta itemprop="identifier" content="111">
          <meta itemprop="commentCount" content="93">
          <meta content="2026-11-28T10:00:00.000Z" itemprop="datePublished">
          <meta itemprop="text" content="A real post about &quot;agents&quot;">
          <meta content="Demo Name" itemprop="name">
          <div hidden itemprop="interactionStatistic">
            <meta content="https://schema.org/FollowAction" itemprop="interactionType">
            <meta content="999999" itemprop="userInteractionCount">
          </div>
          <div hidden itemprop="interactionStatistic">
            <meta content="https://schema.org/LikeAction" itemprop="interactionType">
            <meta content="5223" itemprop="userInteractionCount">
          </div>
          <div hidden itemprop="interactionStatistic">
            <meta content="https://schema.org/ShareAction" itemprop="interactionType">
            <meta content="88" itemprop="userInteractionCount">
          </div>
        </article>
        <article itemid="https://x.com/other/status/222">
          <meta itemprop="text" content="Not by the profile owner">
        </article>
        """
        items = parse_x_profile(article, "demo", now)
        self.assertEqual(len(items), 1)
        post = items[0]
        self.assertEqual(post.external_id, "111")
        self.assertEqual(post.text, 'A real post about "agents"')
        self.assertEqual(post.engagement["likes"], 5223)
        self.assertEqual(post.engagement["shares"], 88)
        self.assertEqual(post.engagement["comments"], 93)
        self.assertNotIn("views", post.engagement)
        self.assertEqual(post.created_at, 1_795_860_000)

    def test_x_profile_drops_posts_outside_the_window(self):
        from trendpilot.collectors.social_public import parse_x_profile

        old = """
        <article itemid="https://x.com/demo/status/1">
          <meta content="2020-01-01T00:00:00.000Z" itemprop="datePublished">
          <meta itemprop="text" content="ancient news">
        </article>
        """
        self.assertEqual(parse_x_profile(old, "demo", 1_800_000_000), [])

    def test_instagram_rsshub_feed_keeps_real_captions(self):
        from trendpilot.collectors.social_public import parse_instagram_feed

        feed = """<?xml version="1.0"?>
        <rss version="2.0"><channel><title>Instagram</title>
        <item>
          <title>Truncated caption that should not be used...</title>
          <description>&lt;p&gt;A full caption with &lt;br&gt; a line break and a real sentence.&lt;/p&gt;</description>
          <link>https://www.instagram.com/p/DgSUMPOG-02/</link>
          <pubDate>Sat, 28 Nov 2026 09:02:04 GMT</pubDate>
        </item>
        <item>
          <title>Too short</title>
          <description>hi</description>
          <link>https://www.instagram.com/p/shortcode/</link>
        </item>
        </channel></rss>
        """
        items = parse_instagram_feed(feed, "openai", 1_796_000_000)
        self.assertEqual(len(items), 1)
        post = items[0]
        self.assertEqual(post.external_id, "DgSUMPOG-02")
        self.assertEqual(post.text, "A full caption with a line break and a real sentence.")
        self.assertEqual(post.author, "openai")
        self.assertEqual(post.created_at, 1_795_856_524)
        self.assertNotIn("Truncated", post.text)

    def test_linkedin_profile_reads_jsonld_graph(self):
        from trendpilot.collectors.social_public import parse_linkedin_profile

        now = 1_796_000_000
        graph = {
            "@context": "http://schema.org",
            "@graph": [
                {
                    "@type": "Article",
                    "headline": "How we shipped a compiler",
                    "datePublished": "2026-11-20T10:00:00.000+00:00",
                    "url": "https://www.linkedin.com/pulse/how-we-shipped-compiler-activity-7531156249388843008-vA",
                    "author": {"@type": "Person", "name": "Demo Person"},
                    "interactionStatistic": {
                        "@type": "InteractionCounter",
                        "interactionType": "http://schema.org/LikeAction",
                        "userInteractionCount": 2152,
                    },
                },
                {"@type": "Person", "name": "Demo Person"},
            ],
        }
        page = '<script type="application/ld+json">' + json.dumps(graph) + "</script>"
        items = parse_linkedin_profile(page, "demo", now)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].text, "How we shipped a compiler")
        self.assertEqual(items[0].engagement["likes"], 2152)
        self.assertEqual(items[0].external_id, "7531156249388843008")
        self.assertEqual(items[0].author, "Demo Person")

    def test_instagram_codes_dedupe_and_limit(self):
        from trendpilot.collectors.social_public import parse_instagram_codes

        page = """
        <a href="https://www.instagram.com/p/AAAABBBB1/">one</a>
        <a href="https://www.instagram.com/p/AAAABBBB1/">dup</a>
        <a href="https://www.instagram.com/reel/CCCCDDDD2/">two</a>
        """
        self.assertEqual(parse_instagram_codes(page, 5), ["AAAABBBB1", "CCCCDDDD2"])
        self.assertEqual(len(parse_instagram_codes(page, 1)), 1)

    def test_instagram_viewer_grid_keeps_caption_per_post(self):
        from trendpilot.collectors.social_public import parse_viewer_profile

        page = """
        <a href="https://www.pixnob.com/post/1111111111111/" class="cover_link">
          <img alt="A real caption about agents &amp; tools" class="lazyload"
               data-src="https://img/1.jpg">
        </a>
        <a href="https://www.pixnob.com/post/2222222222222/" class="cover_link">
          <img alt="" class="lazyload" data-src="https://img/2.jpg">
        </a>
        <a href="https://www.pixnob.com/post/3333333333333/" class="cover_link">
          <img alt="Another caption long enough to keep" class="lazyload"
               data-src="https://img/3.jpg">
        </a>
        """
        posts = parse_viewer_profile(page)
        self.assertEqual([pid for pid, _ in posts], ["1111111111111", "3333333333333"])
        self.assertEqual(posts[0][1], "A real caption about agents & tools")


class DeliveryTests(unittest.TestCase):
    def test_digest_renders_markdown(self):
        cfg = load()
        digest = {
            "date": "2026-01-01",
            "generated_at": int(time.time()),
            "language": "fa",
            "stats": {"items_window": 10, "clusters": 2, "topics": 1, "ideas": 1},
            "sources": [{"key": "reddit", "status": "healthy"}],
            "topics": [
                {
                    "label": "rust · compiler",
                    "score": 42.0,
                    "platforms": ["reddit"],
                    "post_count": 3,
                    "velocity": 120.0,
                    "baseline": 40.0,
                    "niche": "engineering",
                    "evidence": [
                        {
                            "title": "t",
                            "url": "https://e.com",
                            "platform": "reddit",
                            "age_hours": 2.0,
                        }
                    ],
                    "ideas": [{"platform": "x", "format": "thread", "hook": "h", "angle": "a"}],
                }
            ],
            "picks": [
                {
                    "platform": "x",
                    "format": "thread",
                    "topic": "rust",
                    "hook": "h",
                    "why": "w",
                    "confidence": "low",
                }
            ],
            "engine": {"confidence": "low"},
        }
        text = renderer.render(digest, cfg)
        self.assertIn("#", text)
        self.assertIn("rust", text)
        self.assertIn("https://e.com", text)

    def test_a_stale_source_is_not_listed_as_healthy(self):
        """Instagram answered, but its newest post was a week old.

        The status list called it سالم because the request succeeded; the
        freshness line above it said 10/11. Two lines, two stories.
        """
        cfg = load()
        digest = {
            "date": "2026-01-01",
            "generated_at": int(time.time()),
            "language": "fa",
            "stats": {"items_window": 1, "clusters": 1, "topics": 0, "ideas": 0},
            "freshness": {"sources": 2, "fresh": 1, "stale": 1, "blocked": 0},
            "sources": [
                {"key": "x_public", "status": "healthy", "fresh": True},
                {"key": "instagram_public", "status": "healthy", "fresh": False},
            ],
            "topics": [],
            "picks": [],
            "engine": {"confidence": "low"},
        }
        text = renderer.render(digest, cfg)
        healthy_line = next(line for line in text.splitlines() if line.startswith("- سالم:"))
        stale_line = next(
            line for line in text.splitlines() if "کهنه" in line and line.startswith("- ")
        )
        self.assertIn("x_public", healthy_line)
        self.assertNotIn("instagram_public", healthy_line)
        self.assertIn("instagram_public", stale_line)

    def test_chunks_respect_limit(self):
        text = "\n".join(f"line {i} " + "x" * 200 for i in range(40))
        parts = chunks(text, 500)
        self.assertTrue(parts)
        self.assertTrue(all(len(p) <= 500 for p in parts))
        self.assertEqual("".join(parts).count("line"), 40)

    def test_socks_proxy_is_routed_through_curl(self):
        from trendpilot.delivery import telegram as tg

        cfg = Config(
            {
                "delivery": {
                    "telegram": {"enabled": True, "bot_token": "t", "chat_id": "c", "proxy": ""}
                },
                "network": {"proxy": ""},
            }
        )
        self.assertEqual(tg._proxy(cfg), "")
        cfg = Config(
            {
                "delivery": {"telegram": {"proxy": "socks5h://127.0.0.1:10808"}},
                "network": {"proxy": ""},
            }
        )
        self.assertEqual(tg._proxy(cfg), "socks5h://127.0.0.1:10808")

        seen: list[str] = []

        def fake_curl(url, body, proxy, timeout=30):
            seen.append(proxy)
            return {"ok": True}

        original = tg._via_curl
        tg._via_curl = fake_curl  # type: ignore[assignment]
        try:
            cfg = Config(
                {
                    "delivery": {
                        "telegram": {
                            "enabled": True,
                            "bot_token": "t",
                            "chat_id": "c",
                            "proxy": "socks5h://127.0.0.1:10808",
                        }
                    },
                    "network": {"proxy": ""},
                }
            )
            result = tg.send(cfg, "hello")
        finally:
            tg._via_curl = original  # type: ignore[assignment]
        self.assertTrue(result["ok"])
        self.assertEqual(seen, ["socks5h://127.0.0.1:10808"])

    def test_send_passes_html_parse_mode(self):
        from trendpilot.delivery import telegram as tg

        captured: dict = {}

        def fake_urllib(url, body, proxy):
            captured.update(json.loads(body))
            return {"ok": True}

        original = tg._via_urllib
        tg._via_urllib = fake_urllib  # type: ignore[assignment]
        try:
            cfg = Config(
                {
                    "delivery": {"telegram": {"enabled": True, "bot_token": "t", "chat_id": "c"}},
                    "network": {"proxy": ""},
                }
            )
            tg.send(cfg, "hi", parse_mode="HTML")
        finally:
            tg._via_urllib = original  # type: ignore[assignment]
        self.assertEqual(captured["parse_mode"], "HTML")

    def test_telegram_format_escapes_and_fits_one_message(self):
        from trendpilot.delivery import telegram_format as tf

        digest = {
            "date": "2026-11-30",
            "generated_at": 1795987000,
            "language": "fa",
            "stats": {"items_window": 956, "topics": 1, "ideas": 2},
            "sources": [{"key": "reddit", "status": "healthy"}],
            "picks": [
                {
                    "platform": "x",
                    "format": "thread",
                    "topic": "A <b> & topic",
                    "hook": "hook <script> & co",
                }
            ],
            "topics": [
                {
                    "label": "Tandem <vLLM> & friends",
                    "score": 76.5,
                    "post_count": 4,
                    "sources": 2,
                    "platforms": ["reddit", "x"],
                    "evidence": [
                        {"platform": "reddit", "url": "https://e.com/a?b=1&c=2", "title": "t"}
                    ],
                    "ideas": [{"id": 593, "hook": "یک قلاب <تست> & پایان"}],
                }
            ],
        }
        cfg = Config(
            {"app": {"timezone": "Asia/Tehran"}, "delivery": {"telegram": {"dashboard_url": ""}}}
        )
        messages = tf.messages(digest, cfg)
        self.assertEqual(len(messages), 1)
        body = messages[0]
        self.assertLessEqual(len(body), tf.LIMIT)
        self.assertIn("&lt;vLLM&gt;", body)
        self.assertIn("&amp;", body)
        self.assertIn("<b>X</b>", body)
        self.assertIn("۷۶/۱۰۰", body)
        self.assertNotIn("<script>", body)

    def test_jalali_calendar_matches_known_dates(self):
        from trendpilot.util import jalali_label

        # Nowruz, a leap-year Esfand day, and the day the digest was posted.
        self.assertEqual(jalali_label("2021-03-21"), "1 فروردین 1400")
        self.assertEqual(jalali_label("2024-03-20"), "1 فروردین 1403")
        self.assertEqual(jalali_label("2026-11-30"), "9 آذر 1405")
        self.assertEqual(jalali_label("not-a-date"), "")

    def test_telegram_digest_date_is_jalali_when_configured(self):
        from trendpilot.delivery import telegram_format as tf

        digest = {
            "date": "2026-11-30",
            "generated_at": 1795987000,
            "language": "fa",
            "stats": {"items_window": 5, "topics": 1, "ideas": 1},
            "sources": [],
            "picks": [],
            "topics": [],
        }
        jalali = tf.messages(digest, Config({"app": {"timezone": "Asia/Tehran"}}))[0]
        self.assertIn("۹ آذر ۱۴۰۵", jalali)
        self.assertNotIn("2026-11-30", jalali)

        gregorian = tf.messages(
            digest, Config({"app": {"timezone": "Asia/Tehran", "calendar": "gregorian"}})
        )[0]
        self.assertIn("۲۰۲۶-۱۱-۳۰", gregorian)

    def test_api_adds_jalali_date_label_without_touching_iso_date(self):
        from trendpilot.api.server import _with_date_label

        out = _with_date_label({"date": "2026-11-30"}, Config({"app": {"calendar": "jalali"}}))
        self.assertEqual(out["date"], "2026-11-30")
        self.assertEqual(out["date_label"], "9 آذر 1405")

    def test_model_clean_drops_hebrew_and_controls(self):
        from trendpilot.engine.llm import _clean

        self.assertEqual(_clean("نه \u05e8\u05e7 نتیجه\nبازی"), "نه نتیجه بازی")


class FeedTests(unittest.TestCase):
    def test_hn_rss_parses_points_and_comments(self):
        from trendpilot.collectors.hackernews import parse_hn_rss

        xml = """<?xml version="1.0"?><rss version="2.0"><channel>
        <item><title>Show HN: a tiny database</title>
        <link>https://e.com/a</link><guid>https://e.com/a</guid>
        <description>&lt;p&gt;Points: 128&lt;/p&gt;&lt;p&gt;# Comments: 42&lt;/p&gt;</description>
        <pubDate>Sun, 29 Nov 2026 08:00:00 +0000</pubDate></item>
        </channel></rss>"""
        items = parse_hn_rss(xml)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].engagement["votes"], 128.0)
        self.assertEqual(items[0].engagement["comments"], 42.0)
        self.assertGreater(items[0].created_at, 0)

    def test_broken_feed_does_not_raise_on_collector(self):
        from trendpilot.collectors.feeds import parse_feed

        with self.assertRaises(Exception):
            parse_feed("not xml at all")

    def test_google_trends_links_to_explore_not_the_feed(self):
        from trendpilot.collectors.feeds import GoogleTrends

        item = GoogleTrends().item_from_entry(
            {
                "title": "hawaii five o actor dies",
                "summary": "",
                "created_at": 0,
                "link": "https://trends.google.com/trending/rss?geo=US",
            },
            "US",
            "google_trends",
        )
        assert item is not None
        self.assertIn("/trends/explore", item.url)
        self.assertIn("hawaii", item.url)
        self.assertNotEqual(item.url, "https://trends.google.com/trending/rss?geo=US")

    def test_github_dates_a_repo_by_its_last_push(self):
        from trendpilot.collectors import github as gh
        from trendpilot.collectors.base import Context

        payload = {
            "items": [
                {
                    "id": 1,
                    "full_name": "owner/repo",
                    "description": "a fresh push",
                    "topics": [],
                    "html_url": "https://github.com/owner/repo",
                    "owner": {"login": "owner"},
                    "created_at": "2019-01-01T00:00:00Z",
                    # Relative to now: a hardcoded date turns this test red once
                    # the calendar moves past its two-day window.
                    "pushed_at": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 3600)
                    ),
                    "updated_at": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 3600)
                    ),
                    "stargazers_count": 120,
                    "forks_count": 4,
                    "language": "Python",
                }
            ]
        }
        original = gh.http.json_get
        gh.http.json_get = lambda *args, **kwargs: payload
        try:
            ctx = Context(load(Path("does-not-exist.toml")), int(time.time()))
            items = gh.GitHubTrending().fetch(ctx)
        finally:
            gh.http.json_get = original
        self.assertEqual(len(items), 1)
        self.assertGreater(items[0].created_at, int(time.time()) - 86400 * 2)


class WebAppTests(unittest.TestCase):
    def test_shell_manifest_and_icons_are_served(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer

        from trendpilot.api import server as api_server

        with TemporaryDirectory() as tmp:
            cfg = Config({"app": {"data_dir": tmp}})
            app = api_server.App(cfg)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.make_handler(app))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            try:
                with urllib.request.urlopen(base + "/") as res:
                    page = res.read().decode("utf-8")
                self.assertEqual(res.headers["Content-Type"], "text/html; charset=utf-8")
                self.assertIn("manifest.webmanifest", page)
                self.assertIn('id="dock"', page)
                self.assertIn("app.js", page)

                with urllib.request.urlopen(base + "/manifest.webmanifest") as res:
                    manifest = json.loads(res.read().decode("utf-8"))
                self.assertEqual(manifest["short_name"], "رادار")
                self.assertEqual(manifest["scope"], "./")
                self.assertTrue(any(i["purpose"] == "maskable" for i in manifest["icons"]))

                for name in ("icon-192.png", "icon-512.png", "maskable-512.png"):
                    with urllib.request.urlopen(f"{base}/icons/{name}") as res:
                        head = res.read(8)
                    self.assertEqual(res.headers["Content-Type"], "image/png")
                    self.assertEqual(head, b"\x89PNG\r\n\x1a\n")

                with urllib.request.urlopen(base + "/style.css") as res:
                    self.assertEqual(res.headers["Content-Type"], "text/css; charset=utf-8")
                with urllib.request.urlopen(base + "/fonts/Vazirmatn-Regular.woff2") as res:
                    self.assertEqual(res.headers["Content-Type"], "font/woff2")
                    self.assertEqual(res.read(4), b"wOF2")

                with urllib.request.urlopen(base + "/sw.js") as res:
                    self.assertEqual(res.headers["Content-Type"], "text/javascript; charset=utf-8")
                    self.assertIn("tp-shell-v", res.read().decode("utf-8"))

                with urllib.request.urlopen(base + "/api/health") as res:
                    health = json.loads(res.read().decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertEqual(health["version"], api_server.__version__)
                self.assertIsInstance(health["llm"], bool)

                with urllib.request.urlopen(base + "/api/feeds") as res:
                    feeds = json.loads(res.read().decode("utf-8"))
                self.assertTrue(feeds["ok"])
                self.assertEqual(len(feeds["feeds"]), len(api_server.FEEDS))

                with urllib.request.urlopen(base + "/api/content") as res:
                    content = json.loads(res.read().decode("utf-8"))
                self.assertIn("topics", content)
                self.assertIn("translations", content)

                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(base + "/icons/../../config.toml")
                self.assertEqual(caught.exception.code, 404)
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()

    def test_compose_needs_our_origin_and_falls_back_without_a_model(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer

        from trendpilot.api import server as api_server

        with TemporaryDirectory() as tmp:
            cfg = Config({"app": {"data_dir": tmp}, "server": {"token": "s3cret"}})
            app = api_server.App(cfg)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), api_server.make_handler(app))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            payload = json.dumps(
                {"hook": "خبر مرگ بافت", "angle": "میراث او انضباط بود.", "platform": "x"}
            ).encode()
            try:
                request = urllib.request.Request(
                    base + "/api/compose",
                    data=payload,
                    headers={"Content-Type": "application/json", "Origin": "http://evil.example"},
                )
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(request)
                self.assertEqual(caught.exception.code, 401)

                request = urllib.request.Request(
                    base + "/api/compose",
                    data=payload,
                    headers={"Content-Type": "application/json", "Origin": base},
                )
                with urllib.request.urlopen(request) as res:
                    out = json.loads(res.read().decode("utf-8"))
                self.assertTrue(out["ok"])
                self.assertEqual(out["source"], "local")
                self.assertIn("بافت", out["text"])
            finally:
                httpd.shutdown()
                httpd.server_close()
                app.conn.close()


class ComposeTests(unittest.TestCase):
    def test_local_post_keeps_the_angle_and_invents_nothing(self):
        from trendpilot.engine import compose as compose_mod

        cfg = Config({"app": {"data_dir": "unused"}})
        out = compose_mod.compose(
            cfg,
            {
                "hook": "سه پرسش درباره ارگو",
                "angle": "سرعت را بسنج. هزینه را بسنج. وزن‌های باز را ببین.",
                "why": "مدل تازه منتشر شده است.",
                "platform": "linkedin",
                "tone": "analytic",
                "length": "long",
                "quote": "Amazon Ergo: a fast, cost-effective open-weights model",
                "author": "someone",
                "source": "هکریوز",
            },
        )
        self.assertEqual(out["source"], "local")
        self.assertIn("سه پرسش درباره ارگو", out["text"])
        self.assertIn("هزینه را بسنج", out["text"])
        self.assertEqual(compose_mod.llm_ready(cfg), False)

    def test_platform_limits(self):
        from trendpilot.engine import compose as compose_mod

        self.assertEqual(compose_mod.limits_for("x", "short"), 280)
        self.assertEqual(compose_mod.limits_for("x", "long"), 280)
        self.assertEqual(compose_mod.limits_for("linkedin", "long"), 3000)


class RunnerContractTests(unittest.TestCase):
    """The home runner against a stand-in server, no Playwright needed.

    This is the only process that touches the user's logged-in browser, and it
    was the one module no test loaded. The contract is small: pull a job, push
    rows, report failures, and keep going when the server is down.
    """

    def test_runner_pulls_a_job_and_pushes_rows(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        from trendpilot.runner import home_runner

        seen: dict[str, str] = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: ARG002 - silence the test log
                return

            def _reply(self, payload):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                seen["get"] = self.path
                self._reply({"job": {"id": "j1", "target": "acme"}})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                seen["post"] = self.path
                seen["body"] = self.rfile.read(length).decode("utf-8")
                self._reply({"ok": True, "inserted": 2})

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        original = home_runner.scrape
        home_runner.scrape = lambda platform, target, profile: [
            {"text": "a post", "url": "https://e.com/1"},
            {"text": "another post", "url": "https://e.com/2"},
        ]
        try:
            with TemporaryDirectory() as tmp:
                home_runner.run(
                    f"http://127.0.0.1:{server.server_port}",
                    "token",
                    ["x"],
                    Path(tmp),
                    once=True,
                )
        finally:
            home_runner.scrape = original
            server.shutdown()
            server.server_close()
        self.assertIn("/api/jobs/next?platform=x", seen["get"])
        self.assertEqual(seen["post"], "/api/jobs/j1/result")
        self.assertIn("a post", seen["body"])
        self.assertEqual(seen["body"].count("https://e.com/"), 2)

    def test_runner_survives_an_unreachable_server(self):
        from trendpilot.runner import home_runner

        with TemporaryDirectory() as tmp:
            # Port 1 on loopback refuses immediately; one pass must return, not raise.
            home_runner.run("http://127.0.0.1:1", "token", ["x"], Path(tmp), once=True)


class TranslationCacheTests(unittest.TestCase):
    def test_cached_translation_comes_back_per_text(self):
        from trendpilot.util import text_key

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            a = text_key("first sentence")
            b = text_key("second sentence")
            database.save_translation(conn, a, "متن فارسی", "test")
            database.save_translation(conn, a, "متن تازه", "test")
            got = database.get_translations(conn, [a, b])
            self.assertEqual(got, {a: "متن تازه"})
            conn.close()

    def test_two_trends_sharing_one_url_do_not_share_a_translation(self):
        from trendpilot.util import text_key

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            first = text_key("hawaii five o actor dies")
            second = text_key("islanders vs flyers")
            database.save_translation(conn, first, "مرگ بازیگر", "test")
            got = database.get_translations(conn, [first, second])
            self.assertEqual(got.get(first), "مرگ بازیگر")
            self.assertNotIn(second, got)
            conn.close()

    def test_feed_items_use_the_cached_translation(self):
        from trendpilot.api import server as api_server
        from trendpilot.util import text_key

        with TemporaryDirectory() as tmp:
            cfg = Config({"app": {"data_dir": tmp}})
            app = api_server.App(cfg)
            text = "A short English post about orbits"
            database.insert_items(
                app.conn,
                [
                    RawItem(
                        platform="x",
                        external_id="1",
                        source_key="x_public",
                        author="Ann",
                        text=text,
                        url="https://x.com/a/1",
                        created_at=int(time.time()) - 7200,
                        engagement={"likes": 12},
                    )
                ],
            )
            database.save_translation(app.conn, text_key(text), "پست کوتاه انگلیسی")
            out = api_server._feed_items(app, "x", 10)
            self.assertTrue(out["ok"])
            self.assertEqual(out["items"][0]["tr"], "پست کوتاه انگلیسی")
            self.assertEqual(out["items"][0]["author"], "Ann")
            self.assertFalse(out["items"][0]["fa"])
            app.conn.close()


class PipelineTests(unittest.TestCase):
    def test_source_status_calls_a_throttle_degraded_not_blocked(self):
        from trendpilot.pipeline import source_status

        self.assertEqual(source_status([]), "empty")
        self.assertEqual(
            source_status(
                ["x @demo: page unreachable", "bridge: HTTP Error 429: Too Many Requests"]
            ),
            "degraded",
        )
        self.assertEqual(source_status(["bridge: timed out"]), "degraded")
        self.assertEqual(source_status(["instagram: connection refused"]), "blocked")

    def test_drops_only_the_topic_it_cannot_name_in_persian(self):
        from types import SimpleNamespace

        from trendpilot.pipeline import MIN_TOPICS, split_unnamed

        topics = [SimpleNamespace(key=f"t{i}") for i in range(MIN_TOPICS + 1)]
        titles = {f"t{i}": "عنوان فارسی روشن" for i in range(MIN_TOPICS)}
        ideas = [SimpleNamespace(topic_key="t0"), SimpleNamespace(topic_key=f"t{MIN_TOPICS}")]
        kept_topics, kept_ideas, dropped = split_unnamed(topics, ideas, titles)
        self.assertEqual(dropped, {f"t{MIN_TOPICS}"})
        self.assertEqual([t.key for t in kept_topics], [f"t{i}" for i in range(MIN_TOPICS)])
        self.assertEqual([i.topic_key for i in kept_ideas], ["t0"])

    def test_keeps_numbered_headings_when_the_run_is_too_thin(self):
        from types import SimpleNamespace

        from trendpilot.pipeline import MIN_TOPICS, split_unnamed

        topics = [SimpleNamespace(key=f"t{i}") for i in range(MIN_TOPICS - 1)]
        kept_topics, _, dropped = split_unnamed(topics, [], {})
        self.assertEqual(dropped, set())
        self.assertEqual(len(kept_topics), MIN_TOPICS - 1)

    def test_drops_only_the_topic_whose_only_evidence_is_a_trend_row(self):
        from types import SimpleNamespace

        from trendpilot.pipeline import MIN_TOPICS, split_uncitable

        post = SimpleNamespace(
            url="https://example.com/post",
            engagement=5,
            excerpt="A full sentence from the post that the idea was written from, long enough.",
        )
        trend = SimpleNamespace(
            url="https://trends.google.com/trends/explore?q=gio", engagement=900, excerpt=""
        )
        topics = [SimpleNamespace(key=f"t{i}", evidence=[post]) for i in range(MIN_TOPICS)] + [
            SimpleNamespace(key="trend", evidence=[trend])
        ]
        ideas = [SimpleNamespace(topic_key="t0"), SimpleNamespace(topic_key="trend")]
        kept, kept_ideas, dropped = split_uncitable(topics, ideas)
        self.assertEqual(dropped, {"trend"})
        self.assertNotIn("trend", [t.key for t in kept])
        self.assertEqual([i.topic_key for i in kept_ideas], ["t0"])

    def test_rejects_a_repository_description_as_a_quote(self):
        from trendpilot.pipeline import is_prose

        tag_list = (
            "NousResearch/hermes-agent: The agent that grows with you ai ai-agent "
            "ai-agents anthropic chatgpt claude claude-code codex hermes hermes-agent llm"
        )
        self.assertFalse(is_prose(tag_list))
        self.assertFalse(is_prose("owner/repo: Fair-code workflow automation platform."))
        self.assertTrue(is_prose("A full sentence from the post that the idea was written from."))

    def test_splits_a_post_into_the_sentences_it_can_cite(self):
        from trendpilot.pipeline import quote_sentences

        text = (
            "House pulls 2019's Untitled Goose Game from Xbox store, donates revenue to BDS movement. "
            "The studio said the decision followed a review."
        )
        sentences = quote_sentences(text)
        self.assertEqual(len(sentences), 2)
        self.assertTrue(all(len(sentence) >= 40 for sentence in sentences))

    def test_a_topic_cannot_publish_more_cards_than_it_has_sentences(self):
        from trendpilot.pipeline import cap_to_quotes

        pool = [({"url": "https://x/1"}, "one"), ({"url": "https://x/2"}, "two")]
        payloads = [{"topic_key": "a", "hook": str(n)} for n in range(13)]
        payloads += [{"topic_key": "b", "hook": "x"}]
        kept = cap_to_quotes(payloads, {"a": pool, "b": pool})
        self.assertEqual([p["hook"] for p in kept if p["topic_key"] == "a"], ["0", "1"])
        self.assertEqual(len([p for p in kept if p["topic_key"] == "b"]), 1)
        # Order is the ranking: the surviving cards are the highest-ranked ones.
        self.assertEqual(kept[0]["hook"], "0")

    def test_a_topic_without_a_pool_is_left_to_the_uncitable_gate(self):
        from trendpilot.pipeline import cap_to_quotes

        payloads = [{"topic_key": "a", "hook": str(n)} for n in range(3)]
        self.assertEqual(len(cap_to_quotes(payloads, {"a": []})), 3)

    def test_keeps_an_uncitable_topic_when_dropping_it_would_leave_too_few(self):
        from types import SimpleNamespace

        from trendpilot.pipeline import MIN_TOPICS, split_uncitable

        trend = SimpleNamespace(
            url="https://trends.google.com/x", engagement=1, excerpt="gio lopez"
        )
        topics = [SimpleNamespace(key=f"t{i}", evidence=[trend]) for i in range(MIN_TOPICS - 1)]
        kept, _, dropped = split_uncitable(topics, [])
        self.assertEqual(dropped, set())
        self.assertEqual(len(kept), MIN_TOPICS - 1)

    def test_analyze_produces_ranked_topics_with_ideas(self):
        from trendpilot import pipeline
        from trendpilot.models import RawItem

        now = int(time.time())
        with TemporaryDirectory() as tmp:
            cfg = load(Path("does-not-exist.toml"))
            cfg.raw["app"]["data_dir"] = tmp
            conn = database.init(Path(tmp) / "t.db")
            rows = [
                RawItem(
                    platform="telegram" if i % 2 else "hackernews",
                    external_id=f"it{i}",
                    source_key="demo",
                    text="vector database latency benchmark p99",
                    created_at=now - 900 * (i + 1),
                    engagement={"views": 5000 - i * 100},
                )
                for i in range(6)
            ]
            rows += [
                RawItem(
                    platform="rss",
                    external_id=f"other{i}",
                    source_key="demo",
                    text=f"unrelated item {i} about gardening soil",
                    created_at=now - 1800,
                )
                for i in range(3)
            ]
            database.insert_items(conn, rows)
            try:
                digest = pipeline.analyze(cfg, conn, "2026-03-03")
                self.assertTrue(digest["topics"])
                self.assertTrue(digest["ideas"])
                self.assertLessEqual(len(digest["picks"]), 3)
                # Three picks are three channels: the same platform twice wastes
                # a slot and the digest promises "one per platform".
                platforms = [pick["platform"] for pick in digest["picks"]]
                self.assertEqual(len(platforms), len(set(platforms)))
                self.assertEqual(digest["engine"]["confidence"], "low")
                for topic in digest["topics"]:
                    self.assertIn("evidence", topic)
                    self.assertIn("lift", topic)
                    self.assertLessEqual(topic["score"], 100.0)
                    # The list under "hot topics" must never show a raw English
                    # headline; a Persian label is derived from the idea hook.
                    self.assertTrue(topic.get("fa"))
                    self.assertNotEqual(topic.get("fa"), topic.get("label"))
                top = digest["topics"][0]
                self.assertIn("vector", top["label"] + " " + " ".join(top["keywords"]))
                self.assertTrue(top["ideas"])
            finally:
                conn.close()

    def test_publish_gate_rejects_a_stale_or_thin_digest(self):
        import importlib.util

        path = Path(__file__).resolve().parent.parent / "scripts" / "check_digest.py"
        spec = importlib.util.spec_from_file_location("check_digest", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        self.assertTrue(module.problems(None, "2026-12-04"))
        thin = {
            "date": "2026-12-03",
            "stats": {"topics": 2, "items_window": 10},
            "topics": [],
            "picks": [],
        }
        found = module.problems(thin, "2026-12-04")
        self.assertTrue(any("not 2026-12-04" in item for item in found))


class DatabaseTests(unittest.TestCase):
    def test_dedupe_and_engagement_refresh(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            item = RawItem(
                platform="reddit",
                external_id="42",
                source_key="reddit",
                text="hello",
                created_at=int(time.time()),
            )
            self.assertEqual(database.insert_items(conn, [item]), 1)
            self.assertEqual(database.insert_items(conn, [item]), 0)
            item.engagement = {"views": 10}
            database.insert_items(conn, [item])
            row = conn.execute("SELECT engagement FROM items WHERE external_id='42'").fetchone()
            self.assertIn("10", row["engagement"])
            conn.close()

    def test_refresh_replaces_a_stale_created_at(self):
        """A repo first stored with its creation date must pick up pushed_at."""

        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            old = int(time.time()) - 100 * 24 * 3600
            fresh = int(time.time()) - 3600
            item = RawItem(
                platform="github",
                external_id="owner/repo",
                source_key="github",
                text="a repo",
                created_at=old,
            )
            database.insert_items(conn, [item])
            item.created_at = fresh
            database.insert_items(conn, [item])
            row = conn.execute(
                "SELECT created_at FROM items WHERE external_id='owner/repo'"
            ).fetchone()
            self.assertEqual(int(row["created_at"]), fresh)
            conn.close()

    def test_source_health_reports_staleness_not_just_reachability(self):
        with TemporaryDirectory() as tmp:
            conn = database.init(Path(tmp) / "t.db")
            database.register_source(conn, "github", "code", "GitHub")
            old = int(time.time()) - 40 * 24 * 3600
            database.insert_items(
                conn,
                [
                    RawItem(
                        platform="github",
                        external_id="old",
                        source_key="github",
                        text="an old push",
                        created_at=old,
                    )
                ],
            )
            row = next(r for r in database.source_health(conn) if r["key"] == "github")
            self.assertFalse(row["fresh"])
            self.assertGreater(row["newest_age_hours"], 48)
            database.insert_items(
                conn,
                [
                    RawItem(
                        platform="github",
                        external_id="new",
                        source_key="github",
                        text="a fresh push",
                        created_at=int(time.time()),
                    )
                ],
            )
            row = next(r for r in database.source_health(conn) if r["key"] == "github")
            self.assertTrue(row["fresh"])
            conn.close()

    def test_old_url_keyed_translation_cache_is_rebuilt(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            conn = database.connect(path)
            conn.execute(
                """CREATE TABLE translations (
                       url TEXT PRIMARY KEY, fa TEXT NOT NULL,
                       model TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL)"""
            )
            conn.close()
            conn = database.init(path)
            columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(translations)")}
            self.assertIn("key", columns)
            self.assertNotIn("url", columns)
            conn.close()

    def test_cached_trend_rows_get_their_own_explore_url(self):
        """The shared RSS URL must not survive in the cache and re-merge entries."""

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.db"
            conn = database.init(path)
            database.insert_items(
                conn,
                [
                    RawItem(
                        platform="google_trends",
                        external_id="US:shelter in place minneapolis",
                        source_key="google_trends",
                        text="shelter in place minneapolis",
                        url="https://trends.google.com/trending/rss?geo=US",
                        created_at=int(time.time()),
                        meta={"geo": "US"},
                    )
                ],
            )
            conn.close()
            conn = database.init(path)
            row = conn.execute("SELECT url FROM items WHERE platform='google_trends'").fetchone()
            self.assertIn("/trends/explore?geo=US&q=", row["url"])
            self.assertIn("shelter%20in%20place", row["url"])
            conn.close()


class ConfigTests(unittest.TestCase):
    def test_defaults_exist_without_file(self):
        cfg = load(Path("does-not-exist.toml"))
        self.assertEqual(cfg.get("digest.topics"), 8)
        self.assertIn("ai", cfg.section("niches"))
        self.assertTrue(cfg.get("app.output_language"))


class LlmTests(unittest.TestCase):
    """The model layer must be testable without a network or a key."""

    def _cfg(self, **llm):
        data = load(Path("does-not-exist.toml")).raw
        data = dict(data)
        data["llm"] = {**data["llm"], "enabled": True, **llm}
        return Config(data)

    def test_unavailable_without_key_or_permission(self):
        self.assertFalse(llm_mod.available(self._cfg()))
        os.environ.pop("OPENAI_API_KEY", None)
        os.environ.pop("OPENROUTER_API_KEY", None)
        self.assertFalse(llm_mod.available(self._cfg(allow_anonymous=False)))

    def test_available_with_anonymous_permission(self):
        self.assertTrue(llm_mod.available(self._cfg(allow_anonymous=True)))

    def test_sends_no_authorization_header_without_key(self):
        seen = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"choices":[{"message":{"content":"{\\"ideas\\":[]}"}}]}'

        def fake_urlopen(request, timeout=0):
            seen["headers"] = {k.lower(): v for k, v in request.header_items()}
            seen["url"] = request.full_url
            return FakeResponse()

        original = llm_mod.urllib.request.urlopen
        llm_mod.urllib.request.urlopen = fake_urlopen
        try:
            llm_mod._chat(self._cfg(allow_anonymous=True, base_url="https://example.test/v1"), [])
        finally:
            llm_mod.urllib.request.urlopen = original
        self.assertNotIn("authorization", seen["headers"])
        self.assertEqual(seen["url"], "https://example.test/v1/chat/completions")

    def test_env_overrides_point_the_python_layer_at_nvidia(self):
        saved = {
            name: os.environ.get(name) for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")
        }
        try:
            os.environ["LLM_BASE_URL"] = "https://integrate.api.nvidia.com/v1"
            os.environ["LLM_MODEL"] = "nvidia/nemotron-3.5-lightning-30b-a3b"
            os.environ["LLM_API_KEY"] = "test-key"
            cfg = self._cfg(allow_anonymous=False, base_url="https://text.pollinations.ai/v1")
            self.assertEqual(llm_mod._base_url(cfg), "https://integrate.api.nvidia.com/v1")
            self.assertEqual(llm_mod._model_name(cfg), "nvidia/nemotron-3.5-lightning-30b-a3b")
            self.assertEqual(llm_mod._key(cfg), "test-key")
            body = llm_mod._payload(cfg, [{"role": "user", "content": "x"}])
            self.assertEqual(body["model"], "nvidia/nemotron-3.5-lightning-30b-a3b")
            self.assertNotIn("response_format", body)
            self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_non_nvidia_endpoint_keeps_json_mode(self):
        saved = os.environ.pop("LLM_BASE_URL", None)
        try:
            body = llm_mod._payload(
                self._cfg(base_url="https://example.test/v1"), [{"role": "user", "content": "x"}]
            )
            self.assertEqual(body["response_format"], {"type": "json_object"})
        finally:
            if saved is not None:
                os.environ["LLM_BASE_URL"] = saved

    def test_first_object_survives_a_preamble(self):
        raw = 'We need produce Persian. Here: {"ideas":[{"id":1,"hook":"x"}]} thanks'
        parsed = llm_mod._first_object(raw)
        self.assertEqual(parsed["ideas"][0]["hook"], "x")

    def test_first_object_ignores_braces_inside_strings(self):
        raw = '{"ideas":[{"hook":"use {braces} here","id":1}]}'
        self.assertEqual(llm_mod._first_object(raw)["ideas"][0]["id"], 1)

    def test_rate_limit_wait_from_body(self):
        error = urllib.error.HTTPError(
            "https://example.test",
            402,
            "Payment Required",
            {},
            io.BytesIO(b'{"error":{"message":"1 reply every 45 seconds. Retry after 41s"}}'),
        )
        self.assertEqual(llm_mod._wait_from(error), 41.0)

    def test_ideas_are_attached_to_the_topic_that_was_asked_for(self):
        """The model's id/label must not be able to move an idea to another topic."""

        def topic(key, label):
            return Topic(
                key=key,
                label=label,
                keywords=[label],
                platforms=["x"],
                post_count=2,
                sources=1,
                velocity=1.0,
                baseline=1.0,
                score=42.0,
                niche="ai",
                evidence=[],
                first_seen=0,
                last_seen=0,
            )

        topics = [topic("a", "alpha model"), topic("b", "beta model")]
        seen = []

        def fake_chat(cfg, messages):
            prompt = messages[-1]["content"]
            seen.append(prompt)
            name = "alpha" if "alpha model" in prompt else "beta"
            return json.dumps(
                {
                    "ideas": [
                        {
                            "id": 2,  # deliberately wrong: must not matter
                            "title": f"تیتر {name}",
                            "platform": "x",
                            "format": "thread",
                            "hook": f"hook about {name}",
                            "angle": "a",
                            "why": "w",
                        }
                    ]
                }
            )

        original = llm_mod._chat
        llm_mod._chat = fake_chat
        try:
            ideas = llm_mod.llm_ideas(topics, self._cfg(allow_anonymous=True), "2026-01-01", 1)
        finally:
            llm_mod._chat = original
        by_topic = {idea.topic_key: idea for idea in ideas}
        self.assertEqual(set(by_topic), {"a", "b"})
        self.assertIn("alpha", by_topic["a"].hook)
        self.assertIn("beta", by_topic["b"].hook)
        self.assertEqual(by_topic["a"].title, "تیتر alpha")

    def test_ideas_are_clamped_to_allowed_platform_and_format(self):
        topic = Topic(
            key="k",
            label="nvidia gpus",
            keywords=["gpu"],
            platforms=["x"],
            post_count=3,
            sources=2,
            velocity=1.0,
            baseline=1.0,
            score=42.0,
            niche="ai",
            evidence=[],
            first_seen=0,
            last_seen=0,
        )
        content = (
            '{"ideas":[{"id":1,"platform":"myspace","format":"poem",'
            '"hook":"One hook","angle":"a","why":"w"}]}'
        )
        original = llm_mod._chat
        llm_mod._chat = lambda cfg, messages: content
        try:
            ideas = llm_mod.llm_ideas([topic], self._cfg(allow_anonymous=True), "2026-01-01", 1)
        finally:
            llm_mod._chat = original
        self.assertEqual(len(ideas), 1)
        self.assertEqual(ideas[0].platform, "x")
        self.assertEqual(ideas[0].format, "post")
        self.assertEqual(ideas[0].topic_key, "k")


class CitationRowTests(unittest.TestCase):
    """A card's cited post must be one that actually carries a sentence."""

    @staticmethod
    def _row(url, excerpt, engagement=0.0):
        return SimpleNamespace(url=url, excerpt=excerpt, engagement=engagement, platform="x")

    def test_skips_a_trend_row_whose_whole_text_is_a_name(self):
        # 2026-12-13: evidence[0] was a Google Trends row reading "gio lopez",
        # so 13 cards published a nine-character "quote" that said nothing.
        topic = SimpleNamespace(
            evidence=[
                self._row("https://trends.example/gio", "gio lopez", 999.0),
                self._row(
                    "https://x.com/someone/1",
                    "The model shipped without a public benchmark, so claims stay unverified.",
                    12.0,
                ),
            ]
        )
        self.assertEqual(pipeline._citation_row(topic).url, "https://x.com/someone/1")

    def test_falls_back_to_the_cited_row_when_no_post_has_text(self):
        topic = SimpleNamespace(
            evidence=[
                self._row("https://trends.example/a", "gio lopez", 1.0),
                self._row("https://trends.example/b", "evo 2", 50.0),
            ]
        )
        self.assertEqual(pipeline._citation_row(topic).url, "https://trends.example/b")

    def test_no_evidence_is_no_citation(self):
        self.assertIsNone(pipeline._citation_row(SimpleNamespace(evidence=[])))
        self.assertIsNone(pipeline._citation_row(SimpleNamespace(evidence=None)))


if __name__ == "__main__":
    unittest.main()
