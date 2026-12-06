"""The composer: what it says when the model is there, and when it is not.

The promise of this module is narrow and testable: the model may shape text but
must never invent a fact, and a provider outage costs quality, not correctness.
Both halves had no test, so a prompt edit could quietly drop the ban on inventing
numbers and nothing would notice.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from trendpilot import config
from trendpilot.engine import compose, llm

PAYLOAD = {
    "platform": "x",
    "tone": "analytic",
    "length": "short",
    "quote": "A new model ships with a 200k context window.",
    "author": "OpenAI",
    "source": "X",
    "url": "https://x.com/openai/status/1",
    "hook": "زمینه‌ی ۲۰۰ هزار توکنی تازه‌ی امروز نیست",
    "angle": "پنجره‌ی بزرگ فقط وقتی به کار می‌آید که ورودی را هم مدیریت کنی. بیشتر تیم‌ها نصف آن را هدر می‌دهند. سقف مصرف را از روز اول بگذار.",
    "why": "دو مدل رقیب این هفته همین عدد را اعلام کردند.",
}


def _cfg(**overrides) -> config.Config:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.toml"
        body = '[llm]\nenabled = true\nprovider = "pollinations"\n'
        if overrides.get("disabled"):
            body = "[llm]\nenabled = false\n"
        path.write_text(body, encoding="utf-8")
        return config.load(path)


class LocalComposerTests(unittest.TestCase):
    def test_x_gets_thread_separators_and_the_link(self):
        text = compose._local(PAYLOAD)
        self.assertIn("——", text)
        self.assertIn("https://x.com/openai/status/1", text)
        self.assertTrue(text.startswith("زمینه‌ی"))

    def test_telegram_gets_a_channel_shape(self):
        text = compose._local({**PAYLOAD, "platform": "telegram"})
        self.assertIn("📌", text)
        self.assertIn("🔗", text)

    def test_instagram_is_numbered_slides(self):
        text = compose._local({**PAYLOAD, "platform": "instagram"})
        for number in ("۱ —", "۲ —", "۳ —"):
            self.assertIn(number, text)
        self.assertNotIn("۵ — \n", text)

    def test_no_number_appears_that_the_source_did_not_have(self):
        # The drop-in hook has ۲۰۰ and the source has 200; nothing else may show.
        text = compose._local(PAYLOAD)
        digits = [part for part in ("۳", "۴", "۵", "۷", "۸", "۹") if part in text]
        self.assertEqual(digits, [])

    def test_empty_angle_still_produces_a_post(self):
        text = compose._local({"platform": "linkedin", "hook": "قلاب"})
        self.assertIn("قلاب", text)


class ComposeTests(unittest.TestCase):
    def test_local_only_never_calls_the_model(self):
        with patch.object(llm, "_chat", side_effect=AssertionError("must not call")):
            result = compose.compose(_cfg(), {**PAYLOAD, "local_only": True})
        self.assertEqual(result["source"], "local")
        self.assertTrue(result["text"])

    def test_a_provider_failure_falls_back_with_the_reason(self):
        with patch.object(llm, "_chat", side_effect=TimeoutError("slow provider")):
            with patch.object(llm, "available", return_value=True):
                result = compose.compose(_cfg(), PAYLOAD)
        self.assertEqual(result["source"], "local")
        self.assertIn("TimeoutError", result["note"])
        self.assertIn("TimeoutError", llm.LAST_ERROR)

    def test_fenced_json_from_the_model_becomes_plain_text(self):
        raw = '```json\n{"text": "متن نهایی مدل"}\n```'
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", return_value=raw):
                result = compose.compose(_cfg(), PAYLOAD)
        self.assertEqual(result["source"], "llm")
        self.assertEqual(result["text"], "متن نهایی مدل")

    def test_an_empty_model_answer_is_not_published(self):
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", return_value="   "):
                result = compose.compose(_cfg(), PAYLOAD)
        self.assertEqual(result["source"], "local")
        self.assertTrue(result["text"])

    def test_the_prompt_carries_the_source_and_the_ban_on_inventing(self):
        prompt = compose._prompt(PAYLOAD)
        self.assertIn("200k context window", prompt)
        self.assertIn("هیچ عدد، تاریخ، نقل‌قول یا ادعای تازه‌ای", prompt)
        self.assertIn("سقف ۲۸۰ نویسه", prompt)
        self.assertNotIn("نسخه‌ی قبلی", prompt)

    def test_a_reseed_asks_for_a_different_version(self):
        prompt = compose._prompt({**PAYLOAD, "seed": 2})
        self.assertIn("نسخه‌ی قبلی", prompt)

    def test_limits_follow_the_platform_and_the_length(self):
        self.assertEqual(compose.limits_for("x", "short"), 280)
        self.assertEqual(compose.limits_for("x", "long"), 280)
        self.assertEqual(compose.limits_for("linkedin", "long"), 3000)
        self.assertEqual(compose.limits_for("unknown", "mid"), 3000)


class TranslateTests(unittest.TestCase):
    def test_empty_text_is_refused_before_the_model(self):
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", side_effect=AssertionError("no call")):
                result = compose.translate(_cfg(), "   ")
        self.assertEqual(result, {"ok": False, "fa": "", "note": "empty text"})

    def test_a_disabled_model_says_so(self):
        with patch.object(llm, "available", return_value=False):
            result = compose.translate(_cfg(), "a real post")
        self.assertEqual(result["note"], "model disabled")

    def test_an_echo_is_not_a_translation(self):
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", return_value='{"fa": "unchanged post"}'):
                result = compose.translate(_cfg(), "unchanged post")
        self.assertFalse(result["ok"])
        self.assertIn("nothing usable", result["note"])

    def test_html_entities_are_decoded(self):
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", return_value='{"fa": "هوش &amp; داده"}'):
                result = compose.translate(_cfg(), "ai and data")
        self.assertTrue(result["ok"])
        self.assertEqual(result["fa"], "هوش & داده")

    def test_a_provider_error_is_a_note_not_an_exception(self):
        with patch.object(llm, "available", return_value=True):
            with patch.object(llm, "_chat", side_effect=RuntimeError("402 payment")):
                result = compose.translate(_cfg(), "a real post")
        self.assertFalse(result["ok"])
        self.assertIn("402 payment", result["note"])


class DumpTests(unittest.TestCase):
    def test_dump_is_bounded(self):
        self.assertLessEqual(len(compose.dump({"text": "x" * 5000})), 400)


if __name__ == "__main__":
    unittest.main()
