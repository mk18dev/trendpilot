"""Should a scheduled run do anything, or is today's digest already live?

GitHub's scheduler is best-effort and three cron entries exist because of it. The
first one to fire builds the day; the others must not collect and publish the same
day again. This script prints GitHub Actions outputs (`skip=true|false`) and never
fails the job: an error means "run", which is the safe direction.
"""

from __future__ import annotations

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


def decide(payload: dict | None, today: str, now: int | None = None) -> tuple[bool, str]:
    now = int(now or time.time())
    if not payload:
        return False, "no digest in the database"
    if str(payload.get("date")) != today:
        return False, f"latest digest is {payload.get('date')}, today is {today}"
    items = int((payload.get("stats") or {}).get("items_window") or 0)
    if items < MIN_ITEMS:
        return False, f"only {items} items in the window"
    generated = int(payload.get("generated_at") or 0)
    if generated and now - generated > MAX_AGE_HOURS * 3600:
        return False, "today's digest is older than the cutoff"
    return True, f"today's digest already has {items} items"


def main() -> int:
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
    skip, reason = decide(payload, today)
    print(f"skip={'true' if skip else 'false'}")
    print(f"reason={reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
