"""Turn the hand-written Persian layer into what the app serves.

`design/ai_content.json` holds the curated angles and post translations that
were written against one digest. This script joins them with that digest's
topic labels and writes `trendpilot/api/web/content.json`, which the server
serves at `/api/content` and which the app matches by topic key first, then by
label, so a new run that re-keys a topic still finds its title.

Run once after editing the curated file: python scripts/build_content.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "design" / "ai_content.json"
MOCK = ROOT / "design" / "mock.js"
OUT = ROOT / "trendpilot" / "api" / "web" / "content.json"


def mock_digest() -> dict:
    raw = MOCK.read_text(encoding="utf-8")
    start = raw.index("window.MOCK = ") + len("window.MOCK = ")
    return json.loads(raw[start:].strip().rstrip(";"))


def main() -> int:
    curated = json.loads(SOURCE.read_text(encoding="utf-8"))
    digest = mock_digest()["digest"]
    by_key = {t["key"]: t for t in digest.get("topics", [])}

    topics = []
    for topic in curated.get("topics", []):
        meta = by_key.get(topic.get("key", ""))
        if not meta:
            continue
        label = str(meta.get("label", ""))
        # A digest label is "word · word · word"; it is the only keyword list
        # this curated file has, so derive one for the app's fallback match.
        keywords = meta.get("keywords") or [
            part for part in label.split(" · ") if len(part.strip()) > 2
        ]
        topics.append(
            {
                "key": topic["key"],
                "label": label,
                "fa": meta.get("fa", ""),
                "keywords": keywords,
                "angles": topic.get("angles", []),
            }
        )

    payload = {
        "generated_at": int(time.time()),
        "digest_date": digest.get("date", ""),
        "topics": topics,
        "translations": curated.get("translations", {}),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(topics)} topics, "
        f"{len(payload['translations'])} translations"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
