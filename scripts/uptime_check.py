"""Six-hourly uptime probe for the published app.

The daily workflow only looks at the app right after a deploy. This probe runs
on its own schedule and answers three questions with one exit code:

1. Do /, /report and /data/digest.json answer 200?
2. Does the digest carry a date that is at most one day old?
3. Are the security headers still on the HTML response?

Latency is reported (median of three samples) but never used as a pass/fail
threshold: a slow CDN edge is not an outage, and an arbitrary number here would
be exactly the kind of invented metric this project avoids.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

DEFAULT_URL = "https://trendpilot-eight.vercel.app"
TEHRAN = ZoneInfo("Asia/Tehran")
REQUIRED_HEADERS = {
    "content-security-policy": "CSP",
    "strict-transport-security": "HSTS",
    "x-content-type-options": "nosniff",
    "x-frame-options": "X-Frame-Options",
    "cross-origin-opener-policy": "COOP",
    "cross-origin-resource-policy": "CORP",
}


def fetch(url: str, *, timeout: float = 20.0) -> tuple[int, dict[str, str], bytes, float]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TrendPilot-Uptime/1.0",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            headers = {key.lower(): value for key, value in response.headers.items()}
            return int(response.status), headers, body, (time.perf_counter() - started) * 1000
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp else b""
        headers = {key.lower(): value for key, value in exc.headers.items()} if exc.headers else {}
        return int(exc.code), headers, body, (time.perf_counter() - started) * 1000


def probe(base: str) -> tuple[dict[str, object], list[str]]:
    problems: list[str] = []
    result: dict[str, object] = {"base": base, "paths": {}}
    paths = result["paths"]
    assert isinstance(paths, dict)

    latency: list[float] = []
    for path in ("/", "/report", "/data/digest.json"):
        samples: list[float] = []
        last: tuple[int, dict[str, str], bytes, float] | None = None
        for _ in range(3):
            last = fetch(base.rstrip("/") + path)
            samples.append(last[3])
            if last[0] == 200:
                break
            time.sleep(1.0)
        assert last is not None
        status, headers, body, _ = last
        median = round(statistics.median(samples))
        latency.append(median)
        entries: dict[str, object] = {
            "status": status,
            "ms_median": median,
            "bytes": len(body),
        }
        if path == "/data/digest.json":
            try:
                digest = json.loads(body)
            except json.JSONDecodeError as exc:
                problems.append(f"{path}: not JSON ({exc})")
                digest = {}
            stamp = str(digest.get("date") or "")
            entries["digest_date"] = stamp
            ideas = digest.get("ideas") or []
            citations = (digest.get("stats") or {}).get("citations") or {}
            entries["ideas"] = len(ideas)
            if ideas:
                linked = int(citations.get("with_url") or 0)
                entries["cited"] = linked
                if citations and linked < len(ideas):
                    problems.append(f"{path}: {len(ideas) - linked} idea(s) have no source URL")
            try:
                published = date.fromisoformat(stamp)
                age = (datetime.now(TEHRAN).date() - published).days
                entries["age_days"] = age
                if age > 1:
                    problems.append(f"{path}: digest is {age} days old ({stamp})")
            except ValueError:
                problems.append(f"{path}: unparseable date {stamp!r}")
        paths[path] = entries
        if status != 200:
            problems.append(f"{path}: HTTP {status}")

    _, html_headers, _, _ = fetch(base.rstrip("/") + "/")
    missing = [label for key, label in REQUIRED_HEADERS.items() if not html_headers.get(key)]
    result["security_headers"] = {
        label: (label not in missing) for label in REQUIRED_HEADERS.values()
    }
    if missing:
        problems.append("missing headers: " + ", ".join(missing))
    result["cdn"] = html_headers.get("server") or html_headers.get("x-vercel-cache") or "unknown"
    result["median_ms"] = round(statistics.median(latency))
    result["checked_at"] = datetime.now(TEHRAN).isoformat(timespec="seconds")
    return result, problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    try:
        result, problems = probe(args.url)
    except Exception as exc:  # noqa: BLE001 - any transport failure is an outage
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    result["ok"] = not problems
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if problems:
        print("problems:")
        for problem in problems:
            print(" -", problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
