"""Fail the deployment unless the published site is really serving today.

The old pipeline proved that a digest *file* existed on the runner. It never
proved that Pages had it: a green deploy with a stale CDN, a missing artifact,
or a digest written for yesterday all looked identical from the runner.

This script is the post-deploy gate. It talks to the live URL only, so it cannot
pass on a local file, and it compares calendar dates in the app's timezone so a
UTC boundary cannot make yesterday look fresh.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_URL = "https://mk18dev.github.io/trendpilot/"


def _get(url: str, *, timeout: float = 20.0, retries: int = 2) -> tuple[int, bytes]:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "TrendPilot-Smoke/1.0",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (404, 403) and attempt == retries:
                raise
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


def _today(tz: str) -> str:
    return datetime.now(ZoneInfo(tz)).strftime("%Y-%m-%d")


def check(base: str, tz: str, allow_days: int) -> dict:
    base = base.rstrip("/") + "/"
    digest = _json(base + "api/digest")
    date = str(digest.get("date") or "")
    today = _today(tz)
    try:
        age = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(date, "%Y-%m-%d")).days
    except ValueError:
        age = 999

    topics = digest.get("topics") or []
    picks = digest.get("picks") or []
    ideas = digest.get("ideas") or []
    stats = digest.get("stats") or {}

    # The curated layer must never be served for a digest it was not written
    # for; a mismatch here is a silent content bug, not a cosmetic one.
    content = _json(base + "api/content")
    content_ok = str(content.get("digest_date") or "") == date

    # Provenance: a page can be up, fresh and still be the artifact of an older
    # run (a cached CDN, a half-finished upload). The build file binds the bytes
    # on the live URL to the run that produced them.
    provenance: dict = {}
    try:
        provenance = _json(base + "api/build")
    except Exception as exc:  # noqa: BLE001 - older builds predate the file
        provenance = {"error": str(exc)[:160]}

    # The shell must be reachable and be the version that carries the palette.
    css_status, css = _get(base + "style.css")
    accent = ""
    for line in css.decode("utf-8", "replace").splitlines():
        if "--accent:" in line:
            accent = line.split("--accent:", 1)[1].split(";")[0].strip()
            break

    build_age_hours = None
    if provenance.get("built_at"):
        build_age_hours = round(max(0.0, (time.time() - float(provenance["built_at"])) / 3600), 1)

    checks = {
        "digest_date": date,
        "today": today,
        "age_days": age,
        "topics": len(topics),
        "picks": len(picks),
        "ideas": len(ideas),
        "items_window": int(stats.get("items_window") or 0),
        "content_layer_matches": content_ok,
        "css_status": css_status,
        "accent": accent,
        "build_digest_date": provenance.get("digest_date"),
        "build_age_hours": build_age_hours,
        "build_run_id": provenance.get("run_id"),
        "build_sha": (provenance.get("sha") or "")[:7],
    }
    failures: list[str] = []
    if age > allow_days:
        failures.append(f"digest is {age} day(s) old ({date} vs {today})")
    if len(topics) < 5:
        failures.append(f"only {len(topics)} topics")
    if len(picks) < 3:
        failures.append(f"only {len(picks)} picks")
    if not all(str(pick.get("hook") or "").strip() for pick in picks):
        failures.append("a pick has no hook")
    if int(stats.get("items_window") or 0) < 100:
        failures.append("the item window is nearly empty")
    if not content_ok:
        failures.append("the curated layer has the wrong date")
    if css_status != 200 or not accent:
        failures.append("style.css is missing or has no accent")
    if provenance.get("error"):
        failures.append(f"no build provenance on the live site ({provenance['error']})")
    elif str(provenance.get("digest_date") or "") != date:
        failures.append("the artifact on the live site was built for another digest")
    elif build_age_hours is None or build_age_hours > 48:
        failures.append(f"the live artifact is {build_age_hours}h old")
    checks["failures"] = failures
    checks["ok"] = not failures
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="verify the published digest")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timezone", default="Asia/Tehran")
    parser.add_argument("--allow-days", type=int, default=0)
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
                print(f"::error::published digest is not publishable: {result['failures']}")
                return 1
        except Exception as exc:  # noqa: BLE001 - report and retry
            last = exc
            print(json.dumps({"attempt": attempt, "ok": False, "error": str(exc)[:300]}))
            if time.time() >= deadline:
                print(f"::error::published site is unreachable: {exc}")
                return 1
        time.sleep(min(15, max(3, args.wait / 6)))
        if time.time() >= deadline and last is not None:
            print(f"::error::published site never became ready: {last}")
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
