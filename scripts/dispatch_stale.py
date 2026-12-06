"""Publish today's digest when GitHub's scheduler misses its cron.

GitHub's `schedule` trigger is best-effort and this repo has already missed
whole days (one scheduled run in the repo's lifetime). `daily.yml` documents
three crons, but if none fires nobody notices until the site is a day old.

This runs from an independent timer (OpenBot automation on the user's machine)
and asks the API to dispatch `daily.yml`, but only when the live site does not
serve today's digest. The token comes from the environment (`GITHUB_TOKEN`);
nothing is stored in this file.

The token must belong to an account with write access to the repo: a read-only
token gets HTTP 403 on the dispatch endpoint, which this script reports as
`"action": "failed"` and exits 1.

    GITHUB_TOKEN=... python scripts/dispatch_stale.py
    python scripts/dispatch_stale.py --check-only   # never dispatches
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import UTC, datetime

REPO = "mk18dev/trendpilot"
WORKFLOW = "daily.yml"
SITE = "https://mk18dev.github.io/trendpilot/"
API = "https://api.github.com"
TIMEOUT = 30.0


def _get_json(url: str, token: str | None = None) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("User-Agent", "trendpilot-watchdog")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload if isinstance(payload, dict) else {}


def live_digest_date() -> str | None:
    """The date the published site claims, or None if it cannot be read."""
    try:
        value = _get_json(f"{SITE}api/build").get("digest_date")
    except (urllib.error.URLError, ValueError, TimeoutError):
        return None
    return value if isinstance(value, str) else None


def latest_run(token: str) -> dict:
    try:
        runs = _get_json(f"{API}/repos/{REPO}/actions/workflows/{WORKFLOW}/runs?per_page=1", token)
    except (urllib.error.URLError, ValueError, TimeoutError):
        return {}
    items = runs.get("runs") or []
    first = items[0] if items else None
    return first if isinstance(first, dict) else {}


def dispatch(token: str, reason: str) -> tuple[bool, str]:
    body = json.dumps({"ref": "main", "inputs": {"reason": reason}}).encode("utf-8")
    url = f"{API}/repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches"
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "trendpilot-watchdog")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status in (201, 204), ""
    except urllib.error.HTTPError as exc:
        detail = "no write access" if exc.code == 403 else f"HTTP {exc.code}"
        return False, detail
    except (urllib.error.URLError, TimeoutError) as exc:
        return False, str(exc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="report, never dispatch")
    parser.add_argument("--date", default=None, help="expected digest date, UTC today by default")
    args = parser.parse_args(argv)

    today = args.date or datetime.now(UTC).strftime("%Y-%m-%d")
    published = live_digest_date()
    report: dict[str, object] = {"today": today, "live_digest_date": published}

    if published == today:
        report["action"] = "none"
        report["reason"] = "today's digest is already live"
        print(json.dumps(report))
        return 0

    if args.check_only:
        report["action"] = "would-dispatch"
        print(json.dumps(report))
        return 0

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        report["action"] = "blocked"
        report["reason"] = "GITHUB_TOKEN is not set"
        print(json.dumps(report))
        return 2

    running = latest_run(token)
    if running.get("status") in {"queued", "in_progress"}:
        report["action"] = "none"
        report["reason"] = "a daily run is already queued or running"
        report["run"] = running.get("html_url")
        print(json.dumps(report))
        return 0

    ok, detail = dispatch(token, f"watchdog: site served {published or 'nothing'} on {today}")
    report["action"] = "dispatched" if ok else "failed"
    if detail:
        report["reason"] = detail
    print(json.dumps(report))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
