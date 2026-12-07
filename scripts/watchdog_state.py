"""Decide whether the published digest is late, as one testable function.

The watchdog used to make this decision inside a bash heredoc, where "late" meant
a UTC hour and a calendar subtraction. Tehran is UTC+3:30, so at 21:00 UTC the
site was still serving what the app already called "امروز" from the wrong day,
and the two disagreed for three and a half hours every night.

It prints JSON: the caller decides what to do, this decides what is true.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

DEFAULT_URL = "https://trendpilot-eight.vercel.app/data/digest.json"


def _get(url: str, timeout: float = 20.0) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "TrendPilot-Watchdog/1.0", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def age_days(published: str, now: datetime, tz: str) -> int | None:
    """Whole calendar days between the digest date and today in ``tz``."""
    try:
        day = datetime.strptime(published, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return (now.astimezone(ZoneInfo(tz)).date() - day).days


def state(published: str, now: datetime, tz: str, *, deadline_hour: int = 9) -> dict:
    """``stale`` is true once today's digest should already be live.

    One day old is late only after the local deadline; two days old is always
    late, because that means a whole publish cycle was missed.
    """
    age = age_days(published, now, tz)
    local = now.astimezone(ZoneInfo(tz))
    if age is None:
        stale, reason = True, "unreadable date"
    elif age >= 2:
        stale, reason = True, f"{age} days behind"
    elif age == 1 and local.hour >= deadline_hour:
        stale, reason = True, f"{age} day behind after {deadline_hour}:00 local"
    elif age == 1:
        stale, reason = False, "yesterday, before the deadline"
    else:
        stale, reason = False, "today"
    return {
        "date": published,
        "local_date": local.strftime("%Y-%m-%d"),
        "local_time": local.strftime("%H:%M"),
        "age_days": age,
        "stale": stale,
        "reason": reason,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="is the published digest late?")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timezone", default="Asia/Tehran")
    parser.add_argument("--deadline-hour", type=int, default=9)
    parser.add_argument("--wait", type=int, default=0)
    args = parser.parse_args(argv)

    deadline = time.time() + max(0, args.wait)
    attempt = 0
    while True:
        attempt += 1
        try:
            digest = _get(args.url)
            result = {
                "reachable": True,
                "date": str(digest.get("date") or ""),
                "topics": len(digest.get("topics") or []),
                "items": int((digest.get("stats") or {}).get("items_window") or 0),
                **state(
                    str(digest.get("date") or ""),
                    datetime.now(UTC),
                    args.timezone,
                    deadline_hour=args.deadline_hour,
                ),
            }
            print(json.dumps(result, ensure_ascii=False))
            return 0
        except Exception as exc:  # noqa: BLE001 - a dead site is a report, not a crash
            if time.time() >= deadline or args.wait <= 0:
                print(
                    json.dumps(
                        {"reachable": False, "reason": f"{type(exc).__name__}: {str(exc)[:200]}"},
                        ensure_ascii=False,
                    )
                )
                return 1
            if attempt > 3:
                return 1
            time.sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())
