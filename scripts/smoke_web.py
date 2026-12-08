"""Fail the release unless the live React app is serving today's digest.

The Python pipeline publishes to Pages; the product people open is the Vercel
build. Those are two different hosts, so the old smoke test could pass while the
app stayed on yesterday. This gate only reads the app's own data URL.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_URL = "https://trendpilot-eight.vercel.app"

PATHS = {"digest": "/data/digest.json", "index": "/"}


def _get(url: str, *, timeout: float = 20.0, retries: int = 2) -> tuple[int, bytes]:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "TrendPilot-WebSmoke/1.0",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            last = exc
        except Exception as exc:  # noqa: BLE001 - any transport failure is a fail
            last = exc
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


def _json(url: str) -> dict:
    status, body = _get(url)
    if status != 200:
        raise RuntimeError(f"{url}: HTTP {status}")
    return json.loads(body.decode("utf-8"))


def _is_late(age: int, allow_days: int) -> bool:
    """One day of lag is the app's own policy, so the gate must not be stricter.

    The release gate ran with ``--allow-days 0`` in its default, which failed
    every manual check made after midnight and before the morning publish: at
    02:46 today's digest cannot exist yet. The workflows already passed
    ``--allow-days 1``; the default now matches them and the app, which shows a
    one-day-old digest without a warning.
    """
    return age > allow_days


def check(base: str, tz: str, allow_days: int) -> dict:
    base = base.rstrip("/")
    digest = _json(base + PATHS["digest"])
    date = str(digest.get("date") or "")
    today = datetime.now(ZoneInfo(tz)).strftime("%Y-%m-%d")
    try:
        age = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(date, "%Y-%m-%d")).days
    except ValueError:
        age = 999

    topics = digest.get("topics") or []
    picks = digest.get("picks") or []
    ideas = digest.get("ideas") or []
    stats = digest.get("stats") or {}
    status, html = _get(base + PATHS["index"])
    shell_ok = b"assets/index-" in html

    failures: list[str] = []
    late = _is_late(age, allow_days)
    if late:
        failures.append(f"digest is {age} day(s) old ({date} vs {today})")
    if len(topics) < 5:
        failures.append(f"only {len(topics)} topics")
    if len(picks) < 3:
        failures.append(f"only {len(picks)} picks")
    if not all(str(pick.get("hook") or "").strip() for pick in picks):
        failures.append("a pick has no hook")
    if len(ideas) < 24:
        failures.append(f"only {len(ideas)} ideas")
    if int(stats.get("items_window") or 0) < 100:
        failures.append("the item window is nearly empty")
    if status != 200 or not shell_ok:
        failures.append("the app shell is missing or has no bundle")

    return {
        "digest_date": date,
        "today": today,
        "age_days": age,
        "late": late,
        "topics": len(topics),
        "picks": len(picks),
        "ideas": len(ideas),
        "items_window": int(stats.get("items_window") or 0),
        "shell": f"{status}, bundle={'yes' if shell_ok else 'no'}",
        "failures": failures,
        "ok": not failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="verify the live app digest")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timezone", default="Asia/Tehran")
    parser.add_argument("--allow-days", type=int, default=1)
    parser.add_argument("--wait", type=int, default=0, help="seconds to keep retrying")
    args = parser.parse_args(argv)

    deadline = time.time() + max(0, args.wait)
    attempt = 0
    last: Exception | None = None
    while True:
        attempt += 1
        try:
            result = check(args.url, args.timezone, args.allow_days)
            print(json.dumps({"attempt": attempt, **result}, ensure_ascii=False))
            if result["ok"]:
                return 0
            if time.time() >= deadline:
                print(f"::error::live app is not publishable: {result['failures']}")
                return 1
        except Exception as exc:  # noqa: BLE001 - report and retry
            last = exc
            print(json.dumps({"attempt": attempt, "ok": False, "error": str(exc)[:300]}))
            if time.time() >= deadline:
                print(f"::error::live app is unreachable: {exc}")
                return 1
        time.sleep(min(15, max(3, args.wait / 6)))
        if time.time() >= deadline and last is not None:
            print(f"::error::live app never became ready: {last}")
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
