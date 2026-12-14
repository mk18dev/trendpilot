"""Should a run do anything, or is today's digest already live?

GitHub's scheduler is best-effort and three cron entries exist because of it. The
first one to fire builds the day; the others must not collect and publish the
same day again.

The database does not survive between runners, so `latest_digest` was always
empty in CI and the gate always answered "run". On 2026-12-14 that turned every
manual dispatch into a third and fourth publish of the same day (94 topics, then
80, then 32), so the number a reader saw changed while the day did not. The
committed snapshot (`web/public/data/digest.json`) is the state that survives, and
that is what this reads now, with the database as the local source when present.

A manual dispatch is gated the same way: only `reason=force` bypasses it, which
is how a deliberate rebuild is asked for. This script prints GitHub Actions
outputs (`skip=true|false`) and never fails the job: an error means "run", which
is the safe direction.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trendpilot import config  # noqa: E402
from trendpilot import db as database  # noqa: E402

MIN_ITEMS = 50
MAX_AGE_HOURS = 18
SNAPSHOT = ROOT / "web" / "public" / "data" / "digest.json"


def decide(payload: dict | None, today: str, now: int | None = None) -> tuple[bool, str]:
    now = int(now or time.time())
    if not payload:
        return False, "no digest in the database or snapshot"
    if str(payload.get("date")) != today:
        return False, f"latest digest is {payload.get('date')}, today is {today}"
    items = int((payload.get("stats") or {}).get("items_window") or 0)
    if items < MIN_ITEMS:
        return False, f"only {items} items in the window"
    generated = int(payload.get("generated_at") or 0)
    if generated and now - generated > MAX_AGE_HOURS * 3600:
        return False, "today's digest is older than the cutoff"
    return True, f"today's digest already has {items} items"


def snapshot_payload(path: Path = SNAPSHOT) -> dict | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    args = parser.parse_args(argv)
    payload: dict | None = None
    try:
        cfg = config.load()
        tz = ZoneInfo(str(cfg.get("app.timezone", "Asia/Tehran")))
        today = datetime.now(tz).date().isoformat()
        conn = database.init(cfg.db_path)
        try:
            payload = database.latest_digest(conn)
        finally:
            conn.close()
    except Exception as exc:  # a broken gate must not stop the daily job
        print("skip=false")
        print(f"reason=gate error: {exc}")
        return 0
    source = "database"
    if not payload:
        payload = snapshot_payload(args.snapshot)
        source = "snapshot"
    skip, reason = decide(payload, today)
    print(f"skip={'true' if skip else 'false'}")
    print(f"reason={reason} (read from {source})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
