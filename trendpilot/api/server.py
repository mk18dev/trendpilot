"""HTTP API and the installable web app, standard library only.

Endpoints
    GET  /                      the app (mobile-first PWA shell)
    GET  /app.css, /app.js, /sw.js, /manifest.webmanifest, /icons/*   shell assets
    GET  /api/health            liveness + data counts
    GET  /api/digest[?day=]     stored digest
    GET  /api/topics            topics from the latest digest
    GET  /api/feeds             per-source item counts
    GET  /api/feeds/<key>       newest items of one feed, bilingual where cached
    GET  /api/content           curated Persian titles and angles
    POST /api/compose           one angle -> one post (model, local fallback)
    POST /api/translate         one post -> Persian (cached)
    GET  /api/jobs/next?platform=x   home runner pulls work
    POST /api/jobs/<id>/result  home runner pushes rows
    POST /api/jobs/<id>/fail
    POST /api/run               trigger collection + digest (auth)
    POST /api/feedback          record real post performance (auth)
"""

from __future__ import annotations

import json
import re
import socket
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .. import __version__, pipeline
from .. import db as database
from ..collectors import session as session_mod
from ..config import Config
from ..engine import compose as compose_mod
from ..util import jalali_label, text_key

# Per-client write timestamps; the dashboard is reachable from the internet when
# a tunnel is used, so writes are capped instead of trusted.
_WRITES: dict[str, list[float]] = {}
_WRITES_LOCK = threading.Lock()

WEB_ROOT = Path(__file__).resolve().parent / "web"
_STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
_STATIC_FILES = {
    "/app.js",
    "/style.css",
    "/content.json",
    "/sw.js",
    "/manifest.webmanifest",
    "/favicon.ico",
}
_STATIC_DIRS = ("/icons/", "/fonts/")

# One feed key can be fed by two collectors: the logged-in session and the
# public page. The app speaks one key, the database keeps both.
FEED_ALIASES = {
    "x": ["x", "x_public"],
    "linkedin": ["linkedin", "linkedin_public"],
    "instagram": ["instagram", "instagram_public"],
}
FEEDS = [
    "x",
    "linkedin",
    "instagram",
    "telegram",
    "youtube",
    "reddit",
    "hackernews",
    "github",
    "rss",
    "google_news",
    "google_trends",
]


def _load_content() -> dict[str, Any]:
    """Curated Persian layer. Missing or broken file means English only."""
    try:
        data = json.loads((WEB_ROOT / "content.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"topics": [], "translations": {}}
    if not isinstance(data, dict):
        return {"topics": [], "translations": {}}
    data.setdefault("topics", [])
    data.setdefault("translations", {})
    return data


def _curated_translations(app: App) -> dict[str, str]:
    raw = app.content.get("translations") or {}
    out: dict[str, str] = {}
    if isinstance(raw, dict):
        for url, row in raw.items():
            if isinstance(row, dict) and isinstance(row.get("fa"), str):
                out[str(url)] = row["fa"]
            elif isinstance(row, str):
                out[str(url)] = row
    return out


class App:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.conn = database.init(cfg.db_path)
        self.lock = threading.Lock()
        self.running = False
        self.last_run: dict[str, Any] = {}
        self.content = _load_content()

    def run_daily(self) -> dict[str, Any]:
        with self.lock:
            if self.running:
                return {"ok": False, "reason": "run already in progress"}
            self.running = True
        try:
            started = time.time()
            stats = pipeline.collect(self.cfg, self.conn, print)
            digest = pipeline.analyze(self.cfg, self.conn, log=print)
            pipeline.persist(self.cfg, self.conn, digest)
            from ..delivery import digest as renderer
            from ..delivery import telegram

            markdown = renderer.render(digest, self.cfg)
            path = renderer.write(markdown, self.cfg, digest["date"])
            sent = telegram.send(self.cfg, markdown)
            self.last_run = {
                "ok": True,
                "seconds": round(time.time() - started, 1),
                "stats": stats,
                "digest": digest["date"],
                "path": str(path),
                "telegram": sent,
                "finished": int(time.time()),
            }
            return self.last_run
        except Exception as exc:
            self.last_run = {
                "ok": False,
                "error": str(exc),
                "trace": traceback.format_exc()[-1500:],
            }
            return self.last_run
        finally:
            self.running = False


def _with_date_label(payload: dict[str, Any], cfg: Config) -> dict[str, Any]:
    """Copy the digest and add a human date; `date` stays ISO for machines."""
    label = str(payload.get("date", "") or "")
    calendar = str(cfg.get("app.calendar", "jalali") or "").strip().lower()
    if calendar in {"jalali", "shamsi", "persian"}:
        label = jalali_label(label) or label
    out = dict(payload)
    out["date_label"] = label
    return out


def _feed_items(app: App, key: str, limit: int = 40) -> dict[str, Any]:
    """Newest items of one feed, with the best Persian text we already have."""
    if key not in FEEDS:
        return {"ok": False, "error": "unknown feed"}
    names = FEED_ALIASES.get(key, [key])
    rows = database.recent_for_platform(app.conn, names, limit)
    keys = [text_key(str(row.get("text") or "")) for row in rows]
    cached = database.get_translations(app.conn, keys)
    curated = _curated_translations(app)
    now = int(time.time())
    items = []
    for row, key in zip(rows, keys, strict=True):
        url = str(row.get("url") or "")
        # Text first: many Trends entries share one RSS URL, and a URL-keyed
        # cache gave all of them the same translation. Curated JSON stays
        # URL-keyed because a human wrote those entries.
        tr = cached.get(key) or curated.get(url) or ""
        text = str(row.get("text") or "")
        items.append(
            {
                "author": str(row.get("author") or ""),
                "text": text,
                "url": url,
                "age": round(max(0, now - int(row.get("created_at") or now)) / 3600, 1),
                "metrics": row.get("engagement") or {},
                "tr": tr,
                # A post the collector already stored in Persian needs no chip.
                "fa": bool(text) and not re.search(r"[A-Za-z]{4,}", text[:200]),
            }
        )
    return {
        "ok": True,
        "key": key,
        "count": database.platform_counts(app.conn).get(key, len(items)),
        "items": items,
    }


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "TrendPilot/0.1"

        def log_message(self, fmt: str, *args) -> None:  # quieter logs
            if app.cfg.get("server.verbose", False):
                super().log_message(fmt, *args)

        # ---------- helpers ----------
        def _send(self, code: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; font-src 'self'; connect-src 'self' https:; "
                "manifest-src 'self'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def _static(self, name: str) -> bool:
            """Serve one file from web/ and report whether it existed."""
            target = (WEB_ROOT / name).resolve()
            if target != WEB_ROOT and WEB_ROOT not in target.parents:
                return False
            if not target.is_file():
                return False
            ctype = _STATIC_TYPES.get(target.suffix.lower(), "application/octet-stream")
            # The shell must revalidate so a new version is picked up; the
            # service worker is what makes it work offline.
            self._send(200, target.read_bytes(), ctype, cache="no-cache")
            return True

        def _json(self, code: int, payload: Any) -> None:
            self._send(
                code,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def _auth(self) -> bool:
            """Writes: bearer token, or a direct loopback caller with no token set.

            The second rule is for local-only installs. It is not a way out of
            authentication on a public deployment: a request that arrived
            through a proxy or tunnel always carries the client's address in a
            forwarding header, and such a request needs the token even when it
            arrives from 127.0.0.1.
            """
            token = app.cfg.token
            forwarded = bool(
                self.headers.get("cf-connecting-ip")
                or self.headers.get("x-forwarded-for")
                or self.headers.get("x-real-ip")
            )
            if not token:
                return not forwarded and self.client_address[0] in ("127.0.0.1", "::1")
            header = self.headers.get("Authorization", "")
            return header == f"Bearer {token}" or header == token

        def _rate_limited(self) -> bool:
            """Cap writes per client so a public page cannot be hammered."""
            limit = int(app.cfg.get("server.writes_per_minute", 30))
            if limit <= 0:
                return False
            client = (
                self.headers.get("cf-connecting-ip")
                or self.headers.get("x-forwarded-for", "").split(",")[0].strip()
                or self.client_address[0]
            )
            now = time.monotonic()
            with _WRITES_LOCK:
                window = _WRITES.setdefault(client, [])
                while window and now - window[0] > 60:
                    window.pop(0)
                if len(window) >= limit:
                    return True
                window.append(now)
            return False

        def _same_origin(self) -> bool:
            """The page we served may call the model; another site may not.

            Compose and translate spend provider quota but change no data, so
            they do not need the operator token. They do need proof that the
            caller is our own page: a browser always sends Origin on POST, and
            only our origin can match the Host header.
            """
            origin = self.headers.get("Origin") or ""
            host = self.headers.get("Host") or ""
            if not origin or not host:
                return False
            return urlparse(origin).netloc.lower() == host.lower()

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            raw = self.rfile.read(length)
            try:
                value = json.loads(raw.decode("utf-8"))
                return value if isinstance(value, dict) else {}
            except json.JSONDecodeError:
                return {}

        # ---------- routes ----------
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = parse_qs(parsed.query)
            try:
                if path == "/":
                    if self._static("index.html"):
                        return None
                    return self._json(500, {"ok": False, "error": "app shell missing"})
                if path == "/api/health":
                    counts = {
                        "items": app.conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()[
                            "n"
                        ],
                        "feedback": app.conn.execute(
                            "SELECT COUNT(*) AS n FROM feedback"
                        ).fetchone()["n"],
                        "ratings": app.conn.execute("SELECT COUNT(*) AS n FROM ratings").fetchone()[
                            "n"
                        ],
                        "jobs_queued": app.conn.execute(
                            "SELECT COUNT(*) AS n FROM jobs WHERE status='queued'"
                        ).fetchone()["n"],
                    }
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "version": __version__,
                            "counts": counts,
                            "llm": compose_mod.llm_ready(app.cfg),
                            "run": app.last_run,
                        },
                    )
                if path == "/api/digest":
                    day = (query.get("day") or [""])[0]
                    payload = (
                        database.get_digest(app.conn, day)
                        if day
                        else database.latest_digest(app.conn)
                    )
                    if payload is None:
                        return self._json(404, {"ok": False, "error": "no digest yet"})
                    return self._json(200, _with_date_label(payload, app.cfg))
                if path == "/api/topics":
                    payload = database.latest_digest(app.conn) or {}
                    return self._json(200, {"topics": payload.get("topics", [])})
                if path == "/api/feeds":
                    counts = database.platform_counts(app.conn)
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "counts": counts,
                            "feeds": [{"key": key, "count": counts.get(key, 0)} for key in FEEDS],
                        },
                    )
                # `/api/feed/<key>` is the static-friendly alias: Pages cannot
                # serve both `api/feeds` (a file) and `api/feeds/<key>`.
                if path.startswith(("/api/feeds/", "/api/feed/")):
                    key = path.split("/")[3]
                    limit = int((query.get("limit") or ["40"])[0] or 40)
                    if key not in FEEDS:
                        return self._json(404, {"ok": False, "error": "unknown feed"})
                    return self._json(200, _feed_items(app, key, max(1, min(limit, 120))))
                if path == "/api/content":
                    return self._json(200, app.content)
                if path == "/api/jobs/next":
                    platform = (query.get("platform") or [""])[0]
                    # a runner that died mid-job must not park the queue forever
                    app.conn.execute(
                        """UPDATE jobs SET status='queued', updated_at=?
                           WHERE status='running' AND updated_at < ?""",
                        (int(time.time()), int(time.time()) - 900),
                    )
                    row = app.conn.execute(
                        """SELECT id, platform, target, payload FROM jobs
                           WHERE status='queued' AND (?='' OR platform=?)
                           ORDER BY created_at LIMIT 1""",
                        (platform, platform),
                    ).fetchone()
                    if not row:
                        return self._json(200, {"job": None})
                    app.conn.execute(
                        "UPDATE jobs SET status='running', updated_at=? WHERE id=?",
                        (int(time.time()), row["id"]),
                    )
                    return self._json(
                        200,
                        {
                            "job": {
                                "id": row["id"],
                                "platform": row["platform"],
                                "target": row["target"],
                                "payload": json.loads(row["payload"] or "{}"),
                            }
                        },
                    )
                if (path in _STATIC_FILES or path.startswith(_STATIC_DIRS)) and self._static(
                    path.lstrip("/")
                ):
                    return None
                return self._json(404, {"ok": False, "error": "not found"})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": str(exc)})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            try:
                if self._rate_limited():
                    return self._json(429, {"ok": False, "error": "too many writes"})
                # compose/translate spend model quota but touch no data. rate
                # writes one thumb per tap. Both are safe for the served page
                # without the operator token, but only from our own origin.
                spend = path in ("/api/compose", "/api/translate", "/api/rate")
                if not self._auth() and not (spend and self._same_origin()):
                    return self._json(401, {"ok": False, "error": "unauthorized"})
                if path == "/api/compose":
                    body = self._body()
                    if not (body.get("hook") or body.get("quote") or body.get("angle")):
                        return self._json(400, {"ok": False, "error": "nothing to write"})
                    return self._json(200, compose_mod.compose(app.cfg, body))
                if path == "/api/translate":
                    body = self._body()
                    text = str(body.get("text") or "")
                    if not text.strip():
                        return self._json(400, {"ok": False, "error": "empty text"})
                    result = compose_mod.translate(app.cfg, text, str(body.get("source") or ""))
                    if result.get("ok"):
                        database.save_translation(
                            app.conn,
                            text_key(text),
                            str(result["fa"]),
                            str(app.cfg.get("llm.model", "")),
                        )
                    return self._json(200, result)
                if path.startswith("/api/jobs/") and path.endswith("/result"):
                    job_id = path.split("/")[3]
                    body = self._body()
                    rows = body.get("rows") or []
                    job = app.conn.execute(
                        "SELECT platform FROM jobs WHERE id=?", (job_id,)
                    ).fetchone()
                    if not job:
                        return self._json(404, {"ok": False, "error": "no job"})
                    items = session_mod.rows_to_items(job["platform"], job["platform"], rows)
                    inserted = database.insert_items(app.conn, items) if items else 0
                    app.conn.execute(
                        "UPDATE jobs SET status='done', result=?, updated_at=? WHERE id=?",
                        (
                            json.dumps({"rows": len(rows)}, ensure_ascii=False),
                            int(time.time()),
                            job_id,
                        ),
                    )
                    return self._json(200, {"ok": True, "inserted": inserted})
                if path.startswith("/api/jobs/") and path.endswith("/fail"):
                    job_id = path.split("/")[3]
                    body = self._body()
                    app.conn.execute(
                        "UPDATE jobs SET status='failed', result=?, updated_at=? WHERE id=?",
                        (str(body.get("error", ""))[:800], int(time.time()), job_id),
                    )
                    return self._json(200, {"ok": True})
                if path == "/api/run":
                    if app.running:
                        return self._json(409, {"ok": False, "error": "already running"})
                    threading.Thread(target=app.run_daily, daemon=True).start()
                    return self._json(202, {"ok": True, "started": True})
                if path == "/api/rate":
                    body = self._body()
                    verdict = int(body.get("verdict") or 0)
                    if verdict == 0:
                        return self._json(400, {"ok": False, "error": "verdict must be 1 or -1"})
                    idea_id = body.get("idea_id")
                    database.add_rating(
                        app.conn,
                        idea_id=int(idea_id) if idea_id is not None else None,
                        topic_key=str(body.get("topic_key") or "")[:80],
                        platform=str(body.get("platform") or "")[:40],
                        fmt=str(body.get("format") or "")[:40],
                        verdict=verdict,
                    )
                    return self._json(200, {"ok": True, **database.rating_summary(app.conn)})
                if path == "/api/feedback":
                    body = self._body()
                    app.conn.execute(
                        """INSERT INTO feedback(idea_id, platform, posted_at, impressions,
                           likes, comments, shares, note) VALUES(?,?,?,?,?,?,?,?)""",
                        (
                            body.get("idea_id"),
                            body.get("platform", "unknown"),
                            int(body.get("posted_at") or time.time()),
                            int(body.get("impressions") or 0),
                            int(body.get("likes") or 0),
                            int(body.get("comments") or 0),
                            int(body.get("shares") or 0),
                            str(body.get("note") or "")[:500],
                        ),
                    )
                    return self._json(200, {"ok": True})
                return self._json(404, {"ok": False, "error": "not found"})
            except Exception as exc:
                return self._json(500, {"ok": False, "error": str(exc)})

    return Handler


class QuietServer(ThreadingHTTPServer):
    """A closed tab is not a server error."""

    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def _lan_ip() -> str:
    """The address the phone should use; no packet is sent to pick it."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return str(probe.getsockname()[0])
    except OSError:
        return ""


def serve(cfg: Config, host: str = "127.0.0.1", port: int = 8080) -> None:
    app = App(cfg)
    server = QuietServer((host, port), make_handler(app))
    print(f"TrendPilot on http://{host}:{port}  (db: {cfg.db_path})")
    if host in {"0.0.0.0", "::"}:
        address = _lan_ip()
        if address:
            print(f"phone, same Wi-Fi: http://{address}:{port}")
        print("install on the phone needs HTTPS: deploy/tunnel/start-tunnel.ps1")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
