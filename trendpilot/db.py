"""SQLite persistence. One file, WAL mode, no server to run."""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .models import RawItem

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    key         TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    label       TEXT NOT NULL,
    enabled     INTEGER NOT NULL DEFAULT 1,
    status      TEXT NOT NULL DEFAULT 'unknown',
    last_ok     INTEGER,
    last_error  TEXT,
    failures    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    platform    TEXT NOT NULL,
    external_id TEXT NOT NULL,
    source_key  TEXT NOT NULL,
    author      TEXT,
    text        TEXT NOT NULL,
    url         TEXT,
    created_at  INTEGER NOT NULL,
    engagement  TEXT NOT NULL DEFAULT '{}',
    meta        TEXT NOT NULL DEFAULT '{}',
    fetched_at  INTEGER NOT NULL,
    UNIQUE(platform, external_id)
);
CREATE INDEX IF NOT EXISTS idx_items_created ON items(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_platform ON items(platform);

CREATE TABLE IF NOT EXISTS topic_snapshots (
    run_id      TEXT NOT NULL,
    topic_key   TEXT NOT NULL,
    payload     TEXT NOT NULL,
    PRIMARY KEY (run_id, topic_key)
);

CREATE TABLE IF NOT EXISTS digests (
    day         TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ideas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    topic_key   TEXT NOT NULL,
    payload     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new',
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    idea_id     INTEGER,
    platform    TEXT NOT NULL,
    posted_at   INTEGER NOT NULL,
    impressions INTEGER NOT NULL DEFAULT 0,
    likes       INTEGER NOT NULL DEFAULT 0,
    comments    INTEGER NOT NULL DEFAULT 0,
    shares      INTEGER NOT NULL DEFAULT 0,
    note        TEXT
);

CREATE TABLE IF NOT EXISTS ratings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    idea_id     INTEGER,
    topic_key   TEXT NOT NULL DEFAULT '',
    platform    TEXT NOT NULL DEFAULT '',
    format      TEXT NOT NULL DEFAULT '',
    verdict     INTEGER NOT NULL,
    created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ratings_created ON ratings(created_at DESC);

CREATE TABLE IF NOT EXISTS published (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    idea_id     INTEGER,
    platform    TEXT NOT NULL,
    url         TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    posted_at   INTEGER NOT NULL,
    created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_published_posted ON published(posted_at DESC);

CREATE TABLE IF NOT EXISTS translations (
    key         TEXT PRIMARY KEY,
    fa          TEXT NOT NULL,
    model       TEXT NOT NULL DEFAULT '',
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    platform    TEXT NOT NULL,
    target      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',
    runner      TEXT,
    payload     TEXT NOT NULL DEFAULT '{}',
    result      TEXT,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, platform);

CREATE TABLE IF NOT EXISTS runs (
    id          TEXT PRIMARY KEY,
    started     INTEGER NOT NULL,
    finished    INTEGER,
    ok          INTEGER,
    stats       TEXT NOT NULL DEFAULT '{}',
    errors      TEXT NOT NULL DEFAULT '[]'
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the HTTP server answers each request on its own
    # thread. Every call still uses its own cursor, and WAL + busy_timeout keep
    # a concurrent scheduler run from corrupting anything.
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _migrate_youtube_ids(conn: sqlite3.Connection) -> None:
    """Repair rows written before the feed id prefix was understood.

    YouTube's Atom feed identifies a video as ``yt:video:<11 chars>``, and the
    parser passed that whole string to ``watch?v=`` — every item from the primary
    path had a 404 link. Rows already in the corpus kept the bad identity, so a
    new run would have inserted the same video again under the short id. Rewrite
    the old rows and drop a duplicate if the good row already exists.
    """
    rows = conn.execute(
        "SELECT id, external_id FROM items WHERE platform='youtube' "
        "AND external_id LIKE 'yt:video:%'"
    ).fetchall()
    for row in rows:
        short = str(row["external_id"]).split("yt:video:", 1)[1][:11]
        if not short:
            continue
        clash = conn.execute(
            "SELECT 1 FROM items WHERE platform='youtube' AND external_id=? AND id<>?",
            (short, row["id"]),
        ).fetchone()
        if clash:
            conn.execute("DELETE FROM items WHERE id=?", (row["id"],))
            continue
        conn.execute(
            "UPDATE items SET external_id=?, url=? WHERE id=?",
            (
                short,
                f"https://www.youtube.com/watch?v={short}",
                row["id"],
            ),
        )
    conn.execute(
        "UPDATE items SET url='https://www.youtube.com/watch?v=' || external_id "
        "WHERE platform='youtube' AND url LIKE '%v=yt:video:%'"
    )


def init(path: Path) -> sqlite3.Connection:
    conn = connect(path)
    conn.executescript(SCHEMA)
    _migrate_translations(conn)
    _migrate_trend_urls(conn)
    _migrate_youtube_ids(conn)
    return conn


def _migrate_trend_urls(conn: sqlite3.Connection) -> None:
    """Give cached Google Trends rows their own Explore link.

    Older rows still carry the shared RSS URL, and a hand-written translation
    for that URL was applied to every one of them — nine different headlines
    showed the same Persian sentence. Repair the rows so the shared identity
    cannot come back through the cache.
    """
    rows = conn.execute(
        "SELECT id, text, meta FROM items "
        "WHERE platform='google_trends' AND url LIKE '%trending/rss%'"
    ).fetchall()
    if not rows:
        return
    with transaction(conn):
        for row in rows:
            meta = json.loads(row["meta"] or "{}")
            geo = str(meta.get("geo") or "US")
            text = str(row["text"] or "").strip()
            conn.execute(
                "UPDATE items SET url=? WHERE id=?",
                (
                    f"https://trends.google.com/trends/explore?geo={geo}&q={quote(text)}",
                    row["id"],
                ),
            )


def _migrate_translations(conn: sqlite3.Connection) -> None:
    """Move the translation cache from URL keys to text keys.

    An older database has a `url` column; the cache is disposable, so dropping
    it is cheaper and safer than rewriting rows keyed by the wrong identity.
    """
    columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(translations)")}
    if "key" in columns:
        return
    conn.execute("DROP TABLE IF EXISTS translations")
    conn.execute(
        """CREATE TABLE translations (
               key        TEXT PRIMARY KEY,
               fa         TEXT NOT NULL,
               model      TEXT NOT NULL DEFAULT '',
               created_at INTEGER NOT NULL
           )"""
    )


@contextmanager
def transaction(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def register_source(
    conn: sqlite3.Connection, key: str, kind: str, label: str, enabled: bool = True
) -> None:
    conn.execute(
        """INSERT INTO sources(key, kind, label, enabled) VALUES(?,?,?,?)
           ON CONFLICT(key) DO UPDATE SET kind=excluded.kind, label=excluded.label,
           enabled=excluded.enabled""",
        (key, kind, label, 1 if enabled else 0),
    )


def mark_source(
    conn: sqlite3.Connection, key: str, status: str, detail: str = "", delivered: bool = False
) -> None:
    """status: healthy | degraded | blocked | empty.

    'healthy' with zero items used to hide a network block; each status is now
    derived from what actually happened and is shown in the digest.

    ``delivered`` says rows arrived even though one feed inside the source
    failed (eight RSS feeds, one dead). The status stays ``degraded`` so the
    failure is visible, but ``last_ok`` moves: otherwise the UI showed a 20-hour
    old timestamp for data that was fetched two minutes ago.
    """
    now = int(time.time())
    if status == "healthy":
        conn.execute(
            """UPDATE sources SET status='healthy', last_ok=?, last_error=NULL,
               failures=0 WHERE key=?""",
            (now, key),
        )
    else:
        conn.execute(
            """UPDATE sources SET status=?, last_error=?,
               last_ok=CASE WHEN ? THEN ? ELSE last_ok END,
               failures=CASE WHEN ?='blocked' THEN failures+1 ELSE failures END
               WHERE key=?""",
            (status, detail[:400], int(delivered), now, status, key),
        )


def insert_items(conn: sqlite3.Connection, items: Iterable[RawItem]) -> int:
    """Insert with dedupe on (platform, external_id). Returns rows inserted."""
    now = int(time.time())
    inserted = 0
    with transaction(conn):
        for item in items:
            cur = conn.execute(
                """INSERT OR IGNORE INTO items
                   (platform, external_id, source_key, author, text, url,
                    created_at, engagement, meta, fetched_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    item.platform,
                    item.external_id,
                    item.source_key,
                    item.author,
                    item.text,
                    item.url,
                    item.created_at or now,
                    json.dumps(item.engagement, ensure_ascii=False),
                    json.dumps(item.meta, ensure_ascii=False),
                    now,
                ),
            )
            inserted += cur.rowcount
            if cur.rowcount == 0:
                # Refresh a known item: engagement moves, text improves, and a
                # collector may now know a better timestamp. GitHub used to
                # store a repo's creation date; re-seeing the same repo kept
                # that old date forever and the feed looked months stale.
                conn.execute(
                    """UPDATE items SET engagement=?, fetched_at=?, text=?,
                       url=CASE WHEN ?='' THEN url ELSE ? END,
                       created_at=CASE WHEN ?>0 THEN ? ELSE created_at END
                       WHERE platform=? AND external_id=?""",
                    (
                        json.dumps(item.engagement, ensure_ascii=False),
                        now,
                        item.text or "",
                        item.url or "",
                        item.url or "",
                        item.created_at or 0,
                        item.created_at or 0,
                        item.platform,
                        item.external_id,
                    ),
                )
    return inserted


def recent_items(conn: sqlite3.Connection, hours: int = 168) -> list[dict[str, Any]]:
    since = int(time.time()) - hours * 3600
    rows = conn.execute(
        """SELECT id, platform, external_id, source_key, author, text, url,
                  created_at, engagement, meta
           FROM items WHERE created_at >= ? ORDER BY created_at DESC""",
        (since,),
    ).fetchall()
    out = []
    for row in rows:
        record = dict(row)
        record["engagement"] = json.loads(record["engagement"] or "{}")
        record["meta"] = json.loads(record["meta"] or "{}")
        out.append(record)
    return out


def insert_ideas(
    conn: sqlite3.Connection, run_id: str, payloads: list[dict[str, Any]]
) -> list[int]:
    """Persist ideas so feedback rows can point at the exact idea id."""
    now = int(time.time())
    ids: list[int] = []
    with transaction(conn):
        for payload in payloads:
            cur = conn.execute(
                """INSERT INTO ideas(run_id, topic_key, payload, created_at)
                   VALUES(?,?,?,?)""",
                (
                    run_id,
                    payload.get("topic_key", ""),
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
            ids.append(int(cur.lastrowid or 0))
    return ids


def save_digest(conn: sqlite3.Connection, day: str, payload: dict[str, Any]) -> None:
    conn.execute(
        """INSERT INTO digests(day, payload, created_at) VALUES(?,?,?)
           ON CONFLICT(day) DO UPDATE SET payload=excluded.payload,
           created_at=excluded.created_at""",
        (day, json.dumps(payload, ensure_ascii=False), int(time.time())),
    )


def get_digest(conn: sqlite3.Connection, day: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT payload FROM digests WHERE day=?", (day,)).fetchone()
    return json.loads(row["payload"]) if row else None


def latest_digest(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute("SELECT payload FROM digests ORDER BY day DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else None


def platform_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Items per platform; the feeds screen shows one number per source."""
    rows = conn.execute("SELECT platform, COUNT(*) AS n FROM items GROUP BY platform").fetchall()
    return {str(row["platform"]): int(row["n"]) for row in rows}


def recent_for_platform(
    conn: sqlite3.Connection, platforms: list[str], limit: int = 40
) -> list[dict[str, Any]]:
    """Newest items for one feed. Deliberately bounded: the app never pages."""
    if not platforms:
        return []
    marks = ",".join("?" for _ in platforms)
    rows = conn.execute(
        f"""SELECT platform, author, text, url, created_at, engagement, meta
            FROM items WHERE platform IN ({marks}) OR source_key IN ({marks})
            ORDER BY created_at DESC LIMIT ?""",
        (*platforms, *platforms, limit),
    ).fetchall()
    out = []
    for row in rows:
        record = dict(row)
        record["engagement"] = json.loads(record["engagement"] or "{}")
        record["meta"] = json.loads(record["meta"] or "{}")
        out.append(record)
    return out


def get_translations(conn: sqlite3.Connection, keys: list[str]) -> dict[str, str]:
    """Cached Persian text by content key, one query for the whole screen."""
    wanted = [key for key in keys if key]
    if not wanted:
        return {}
    marks = ",".join("?" for _ in wanted)
    rows = conn.execute(
        f"SELECT key, fa FROM translations WHERE key IN ({marks})", wanted
    ).fetchall()
    return {str(row["key"]): str(row["fa"]) for row in rows}


def save_translation(conn: sqlite3.Connection, key: str, fa: str, model: str = "") -> None:
    if not key or not fa:
        return
    conn.execute(
        """INSERT INTO translations(key, fa, model, created_at) VALUES(?,?,?,?)
           ON CONFLICT(key) DO UPDATE SET fa=excluded.fa, model=excluded.model,
           created_at=excluded.created_at""",
        (key, fa, model, int(time.time())),
    )


STALE_AFTER_HOURS = 48.0


def add_rating(
    conn: sqlite3.Connection,
    *,
    idea_id: int | None = None,
    topic_key: str = "",
    platform: str = "",
    fmt: str = "",
    verdict: int = 1,
    created_at: int | None = None,
) -> int:
    """One tap on an idea: verdict 1 = useful, -1 = weak.

    Ratings are a cheap qualitative signal, not post performance. They are kept
    in their own table so `feedback` stays the record of what a published post
    actually did.
    """
    cur = conn.execute(
        """INSERT INTO ratings(idea_id, topic_key, platform, format, verdict, created_at)
           VALUES(?,?,?,?,?,?)""",
        (
            idea_id,
            topic_key,
            platform,
            fmt,
            -1 if int(verdict) < 0 else 1,
            int(created_at or time.time()),
        ),
    )
    return int(cur.lastrowid or 0)


def rating_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Counts and a per-format preference in [-1, 1], shrunk toward zero.

    One like on one format must not reorder the digest, so the preference is
    divided by n + SHRINK and only applied by the ranker when n is large enough.
    """
    total = int(conn.execute("SELECT COUNT(*) AS n FROM ratings").fetchone()["n"])
    liked = int(conn.execute("SELECT COUNT(*) AS n FROM ratings WHERE verdict > 0").fetchone()["n"])
    by_format: dict[str, dict[str, Any]] = {}
    rows = conn.execute(
        """SELECT format, COUNT(*) AS n,
                  SUM(CASE WHEN verdict > 0 THEN 1 ELSE 0 END) AS liked
           FROM ratings WHERE format <> '' GROUP BY format"""
    ).fetchall()
    for row in rows:
        n = int(row["n"])
        yes = int(row["liked"] or 0)
        by_format[str(row["format"])] = {
            "n": n,
            "liked": yes,
            "preference": round((2.0 * yes - n) / (n + 5.0), 3),
        }
    return {"total": total, "liked": liked, "formats": by_format}


def source_health(conn: sqlite3.Connection, enabled_only: bool = True) -> list[dict[str, Any]]:
    """Fetch status plus how old the newest item is.

    "healthy" used to mean only that the request returned 200, so a feed whose
    newest post was 112 days old still showed as healthy. Freshness is a separate
    fact and the UI must be able to say "stale" without contradicting it.

    A collector that is off in the config is not a source of the digest: a
    session-only X/Instagram/LinkedIn connector used to appear as `unknown` and
    made the health block look half broken. `enabled_only` keeps them out.
    """
    where = "WHERE enabled=1" if enabled_only else ""
    rows = conn.execute(
        f"""SELECT key, kind, label, enabled, status, last_ok, last_error, failures,
                   (SELECT MAX(created_at) FROM items WHERE items.source_key = sources.key)
                       AS newest
            FROM sources {where} ORDER BY kind, key"""
    ).fetchall()
    now = int(time.time())
    out: list[dict[str, Any]] = []
    for row in rows:
        record = dict(row)
        newest = record.pop("newest", None)
        if newest:
            age = max(0.0, (now - int(newest)) / 3600.0)
            record["newest_age_hours"] = round(age, 1)
            record["fresh"] = age <= STALE_AFTER_HOURS
        else:
            record["newest_age_hours"] = None
            record["fresh"] = False
        out.append(record)
    return out


def freshness_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """One honest line about the corpus the digest was built from.

    Counting "sources" was not enough: eleven sources can be all reachable and
    all stale. This separates reachability from freshness and exposes the newest
    and oldest post actually used, so the digest can state its own age.
    """
    rows = source_health(conn)
    ages = [r["newest_age_hours"] for r in rows if r.get("newest_age_hours") is not None]
    fresh = sum(1 for r in rows if r.get("fresh"))
    # Two axes that used to be summed as if they were one: a source can be
    # reachable but stale, and it can be fresh while one request in the run
    # failed. The markdown line read "10/11 fresh · degraded: 2" — twelve
    # sources out of eleven. `stale` is the other half of the freshness axis,
    # so fresh + stale = sources, always.
    return {
        "sources": len(rows),
        "fresh": fresh,
        "stale": len(rows) - fresh,
        "degraded": sum(1 for r in rows if r.get("status") == "degraded"),
        "blocked": sum(1 for r in rows if r.get("status") == "blocked"),
        "newest_age_hours": round(min(ages), 1) if ages else None,
        "oldest_age_hours": round(max(ages), 1) if ages else None,
    }


def record_publish(
    conn: sqlite3.Connection,
    *,
    platform: str,
    url: str = "",
    note: str = "",
    idea_id: int | None = None,
    posted_at: int | None = None,
) -> int:
    """Log that an idea actually went out.

    Without this row, a performance export cannot be tied back to the idea (and
    its format) that produced it, so calibration would learn nothing.
    """
    now = int(time.time())
    cursor = conn.execute(
        """INSERT INTO published(idea_id, platform, url, note, posted_at, created_at)
           VALUES(?,?,?,?,?,?)""",
        (idea_id, platform[:40], url[:400], note[:400], int(posted_at or now), now),
    )
    return int(cursor.lastrowid or 0)


def list_published(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT p.id, p.idea_id, p.platform, p.url, p.note, p.posted_at,
                  i.topic_key AS topic_key
           FROM published p LEFT JOIN ideas i ON i.id = p.idea_id
           ORDER BY p.posted_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def feedback_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    """How much real signal exists, and whether calibration may act on it.

    The ranker refuses to move a score on fewer than four samples; printing that
    threshold next to the count stops "calibrated" from being a wish.
    """
    total = int(conn.execute("SELECT COUNT(*) AS n FROM feedback").fetchone()["n"])
    with_metrics = int(
        conn.execute(
            "SELECT COUNT(*) AS n FROM feedback WHERE impressions > 0 OR likes > 0"
        ).fetchone()["n"]
    )
    by_platform = {
        str(row["platform"]): int(row["n"])
        for row in conn.execute(
            "SELECT platform, COUNT(*) AS n FROM feedback GROUP BY platform"
        ).fetchall()
    }
    published = int(conn.execute("SELECT COUNT(*) AS n FROM published").fetchone()["n"])
    ratings = int(conn.execute("SELECT COUNT(*) AS n FROM ratings").fetchone()["n"])
    return {
        "samples": total,
        "with_metrics": with_metrics,
        "published": published,
        "ratings": ratings,
        "by_platform": by_platform,
        "calibration_min": 4,
        "ready": total >= 4 and with_metrics >= 4,
    }
