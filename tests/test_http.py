"""The HTTP layer: retries, the reader bridge and gzip.

Everything above this module assumes a small set of promises: a blocked host is
tried through the bridge, a 999 from LinkedIn is bridgeable, a 429 is retried
but a 404 is not, and a closed port does not cost the run twenty seconds. None
of that had a test because it needs a fake socket, not a network.
"""

from __future__ import annotations

import gzip
import io
import unittest
import urllib.error
from unittest.mock import patch

from trendpilot import http


class FakeResponse:
    def __init__(self, body: bytes, *, gzipped: bool = False, status: int = 200):
        self.body = gzip.compress(body) if gzipped else body
        self.headers = {"Content-Encoding": "gzip"} if gzipped else {}
        self.status = status

    def read(self) -> bytes:
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FetchTests(unittest.TestCase):
    def setUp(self):
        http.configure(bridge=True, retries=1)
        http._BLOCKED_HOSTS.clear()

    def tearDown(self):
        http.configure(bridge=True, retries=1)
        http._BLOCKED_HOSTS.clear()

    def test_gzip_body_is_decompressed(self):
        with patch.object(http, "_open", return_value=FakeResponse(b"hello", gzipped=True)):
            self.assertEqual(http.fetch("https://example.test/x", retries=0), b"hello")

    def test_a_404_fails_once_and_does_not_retry(self):
        calls: list[str] = []

        def fake_open(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 404, "gone", {}, io.BytesIO(b""))

        with patch.object(http, "_open", fake_open):
            with self.assertRaises(http.FetchError) as caught:
                http.fetch("https://example.test/missing", retries=3)
        self.assertEqual(len(calls), 1)
        self.assertEqual(caught.exception.status, 404)

    def test_a_999_from_linkedin_is_retried_through_the_bridge(self):
        def fake_open(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 999, "bot", {}, io.BytesIO(b""))

        with patch.object(http, "_open", fake_open):
            with patch.object(http, "_open_bridge", return_value=FakeResponse(b"bridged")):
                self.assertEqual(http.fetch("https://www.linkedin.com/in/x", retries=0), b"bridged")

    def test_a_blocked_host_is_bridged_before_the_direct_attempt(self):
        http._mark_blocked("https://blocked.test/page")
        opened: list[str] = []

        def fake_bridge(request, timeout):
            opened.append(request.full_url)
            return FakeResponse(b"via reader")

        with patch.object(http, "_open_bridge", fake_bridge):
            with patch.object(http, "_open", side_effect=AssertionError("direct call")):
                self.assertEqual(http.fetch("https://blocked.test/page", retries=0), b"via reader")
        self.assertTrue(opened and "translate.goog" in opened[0])

    def test_a_closed_port_is_not_retried(self):
        calls: list[int] = []

        def fake_open(request, timeout):
            calls.append(1)
            raise urllib.error.URLError(ConnectionRefusedError("refused"))

        with patch.object(http, "_open", fake_open):
            with patch.object(http, "_open_bridge", side_effect=RuntimeError("no bridge")):
                with self.assertRaises(http.FetchError):
                    http.fetch("https://closed.test/", retries=3)
        self.assertEqual(len(calls), 1)

    def test_a_429_on_the_bridge_is_retried_once(self):
        attempts: list[int] = []

        def fake_bridge(request, timeout):
            attempts.append(1)
            if len(attempts) == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 429, "slow down", {}, io.BytesIO(b"")
                )
            return FakeResponse(b"second try")

        with (
            patch.object(
                http,
                "_open",
                side_effect=urllib.error.HTTPError(
                    "https://x.test/", 403, "no", {}, io.BytesIO(b"")
                ),
            ),
            patch.object(http, "_open_bridge", fake_bridge),
        ):
            with patch.object(http.time, "sleep", lambda _: None):
                self.assertEqual(http.fetch("https://x.test/", retries=0), b"second try")
        self.assertEqual(len(attempts), 2)

    def test_json_and_text_decode_the_same_bytes(self):
        with patch.object(http, "_open", return_value=FakeResponse(b'{"a": 1}')):
            self.assertEqual(http.text("https://example.test/j"), '{"a": 1}')
            self.assertEqual(http.json_get("https://example.test/j"), {"a": 1})


if __name__ == "__main__":
    unittest.main()
