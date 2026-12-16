"""A topic the idea layer could not name, named by the model instead of dropped.

On 2026-12-16 three of eight topics answered entirely in English, so the digest
dropped them and shipped five stories where eight were real. The heading is a
claim about the story, so it is checked exactly like one: Persian, short, no
English, and no number the sources do not contain.
"""

import json
import unittest
from pathlib import Path

from trendpilot.config import Config, load
from trendpilot.engine import llm as llm_mod
from trendpilot.models import Evidence, Topic


def make_topic(evidence: list[Evidence] | None = None) -> Topic:
    return Topic(
        key="korean-chatgpt",
        label="No lawyer, just ChatGPT: Korean woman beats insurer",
        keywords=["chatgpt", "lawyer"],
        platforms=["x", "linkedin"],
        post_count=3,
        sources=2,
        velocity=1.4,
        baseline=1.0,
        score=61.0,
        niche="ai",
        evidence=evidence
        or [
            Evidence(
                platform="x",
                author="someone",
                url="https://example.com/1",
                title="No lawyer, just ChatGPT: Korean woman beats insurer",
                engagement=10.0,
                age_hours=2.0,
            )
        ],
        first_seen=0,
        last_seen=0,
    )


class PersianTitleTest(unittest.TestCase):
    def _cfg(self, **llm) -> Config:
        data = load(Path("does-not-exist.toml")).raw
        return Config(
            {**data, "llm": {**data["llm"], "enabled": True, "allow_anonymous": True, **llm}}
        )

    def _answer(self, payload) -> None:
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        llm_mod._chat = lambda cfg, messages, attempts=3: raw

    def setUp(self) -> None:
        self._original_chat = llm_mod._chat

    def tearDown(self) -> None:
        llm_mod._chat = self._original_chat

    def test_accepts_a_short_persian_heading(self) -> None:
        self._answer({"title": "زن کره‌ای بدون وکیل بیمه را شکست داد"})
        self.assertEqual(
            llm_mod.persian_title(make_topic(), self._cfg()),
            "زن کره‌ای بدون وکیل بیمه را شکست داد",
        )

    def test_rejects_an_english_heading(self) -> None:
        self._answer({"title": "Korean woman beats insurer without a lawyer"})
        self.assertEqual(llm_mod.persian_title(make_topic(), self._cfg()), "")

    def test_accepts_a_heading_that_names_a_product_in_latin(self) -> None:
        topic = make_topic(
            [
                Evidence(
                    platform="x",
                    author="someone",
                    url="https://example.com/3",
                    title="HojoAI/Hojo-TTS-Light-V2 · Hugging Face # Hojo-TTS-Light V2",
                    engagement=4.0,
                    age_hours=1.0,
                )
            ]
        )
        self._answer({"title": "Hojo-TTS-Light V2 صدا را در لحظه می‌سازد"})
        self.assertTrue(llm_mod.persian_title(topic, self._cfg()))

    def test_rejects_a_heading_with_an_unsourced_number(self) -> None:
        self._answer({"title": "بیمه ۹۲ درصد خسارت را پرداخت کرد"})
        self.assertEqual(llm_mod.persian_title(make_topic(), self._cfg()), "")

    def test_accepts_a_number_the_evidence_contains(self) -> None:
        topic = make_topic(
            [
                Evidence(
                    platform="x",
                    author="someone",
                    url="https://example.com/2",
                    title="Qwen4 35B runs on a single 5090",
                    engagement=5.0,
                    age_hours=3.0,
                )
            ]
        )
        self._answer({"title": "مدل ۳۵ میلیاردی روی ۵۰۹۰ اجرا شد"})
        self.assertTrue(llm_mod.persian_title(topic, self._cfg()))

    def test_rejects_a_heading_that_is_only_quotes(self) -> None:
        self._answer({"title": "«هیچ وکیلی لازم نیست»"})
        self.assertEqual(llm_mod.persian_title(make_topic(), self._cfg()), "")

    def test_returns_empty_when_the_model_is_unavailable(self) -> None:
        self._answer({"title": "زن کره‌ای بدون وکیل بیمه را شکست داد"})
        self.assertEqual(llm_mod.persian_title(make_topic(), self._cfg(enabled=False)), "")

    def test_returns_empty_when_the_call_fails(self) -> None:
        def boom(cfg, messages, attempts=3):
            raise RuntimeError("502")

        llm_mod._chat = boom
        self.assertEqual(llm_mod.persian_title(make_topic(), self._cfg()), "")


if __name__ == "__main__":
    unittest.main()
