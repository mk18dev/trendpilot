"""Small HTTP helper built on urllib, with retries and gzip support."""

from __future__ import annotations

import gzip
import http.cookiejar
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 TrendPilot/0.1"
)

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,fa;q=0.8",
    "Accept-Encoding": "gzip",
}


class FetchError(RuntimeError):
    def __init__(self, url: str, status: int | None, reason: str) -> None:
        super().__init__(f"{url} -> {status or 'error'}: {reason}")
        self.url = url
        self.status = status
        self.reason = reason


def _read(resp) -> bytes:
    raw = resp.read()
    if resp.headers.get("Content-Encoding") == "gzip":
        raw = gzip.decompress(raw)
    return raw


# Optional outbound proxy. Needed where a national network blocks t.me,
# youtube.com or reddit.com, and on the runner machine behind the same network.
_PROXY: str | None = None
_OPENER: urllib.request.OpenerDirector | None = None
_TIMEOUT = 15.0
_RETRIES = 1
_BRIDGE = True
_BRIDGE_OPENER: urllib.request.OpenerDirector | None = None
_BLOCKED_HOSTS: dict[str, float] = {}
_BLOCK_TTL = 1800.0


def _is_blocked(host: str) -> bool:
    expiry = _BLOCKED_HOSTS.get(host)
    return bool(expiry and expiry > time.time())


def _mark_blocked(url: str) -> None:
    host = urllib.parse.urlsplit(url).netloc.lower()
    if host and "translate.goog" not in host:
        _BLOCKED_HOSTS[host] = time.time() + _BLOCK_TTL


def configure(
    proxy: str | None = None,
    timeout: float | None = None,
    retries: int | None = None,
    bridge: bool | None = None,
) -> None:
    global _PROXY, _OPENER, _TIMEOUT, _RETRIES, _BRIDGE, _BRIDGE_OPENER
    if proxy is not None and proxy != _PROXY:
        _PROXY = proxy or None
        _OPENER = None
        _BRIDGE_OPENER = None
    if timeout:
        _TIMEOUT = float(timeout)
    if retries is not None:
        _RETRIES = int(retries)
    if bridge is not None:
        _BRIDGE = bool(bridge)
        if not bridge:
            _BLOCKED_HOSTS.clear()
            _BRIDGE_OPENER = None


def _open(request: urllib.request.Request, timeout: float):
    global _OPENER
    if _PROXY:
        if _OPENER is None:
            _OPENER = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": _PROXY, "https": _PROXY})
            )
        return _OPENER.open(request, timeout=timeout)
    if _OPENER is None:
        # A cookie jar keeps the anti-bot cookie some search endpoints set on
        # the first hit; without it the second query is answered with a block
        # page instead of results.
        _OPENER = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
    return _OPENER.open(request, timeout=timeout)


def bridged(url: str) -> str:
    """Rewrite a URL through Google's translate.goog reader.

    It fetches the page from Google's own network, which is reachable where a
    national ISP blocks t.me, youtube.com or reddit.com. No key, no account.
    """
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc.replace(".", "-")
    if not host.endswith(".translate.goog"):
        host += ".translate.goog"
    query = parts.query
    if query:
        query += "&"
    query += "_x_tr_sl=auto&_x_tr_tl=en&_x_tr_hl=en"
    return urllib.parse.urlunsplit(("https", host, parts.path or "/", query, ""))


def _open_bridge(request: urllib.request.Request, timeout: float):
    global _BRIDGE_OPENER
    if _BRIDGE_OPENER is None:
        handlers: list = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
        if _PROXY:
            handlers.append(urllib.request.ProxyHandler({"http": _PROXY, "https": _PROXY}))
        _BRIDGE_OPENER = urllib.request.build_opener(*handlers)
    return _BRIDGE_OPENER.open(request, timeout=timeout)


def fetch(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
    retries: int | None = None,
    backoff: float = 1.0,
) -> bytes:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    timeout = _TIMEOUT if timeout is None else timeout
    retries = _RETRIES if retries is None else retries
    host = urllib.parse.urlsplit(url).netloc.lower()
    last: Exception | None = None
    bridgeable = False
    if _BRIDGE and "://" in url and "translate.goog" not in url and _is_blocked(host):
        try:
            req = urllib.request.Request(bridged(url), headers=merged)
            with _open_bridge(req, timeout) as resp:
                return _read(resp)
        except Exception as exc:
            # The host is already known to be unreachable directly; spending the
            # timeout on it again turns one dead source into a 20s stall per call.
            raise FetchError(url, None, f"bridge: {exc}") from exc
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=merged)
            with _open(req, timeout) as resp:
                return _read(resp)
        except urllib.error.HTTPError as exc:
            last = FetchError(url, exc.code, exc.reason or "")
            # 999 is LinkedIn's "you look like a bot" answer: the bridge is the
            # only thing that gets past it.
            bridgeable = exc.code in (400, 403, 429, 451, 999)
            if exc.code == 451:
                _mark_blocked(url)
            if exc.code in (400, 401, 403, 404, 410, 429, 999):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = FetchError(url, None, str(getattr(exc, "reason", exc)))
            bridgeable = True
            _mark_blocked(url)
            if "refused" in str(last).lower():
                break  # deterministic: retrying a closed port wastes the run
        if attempt < retries:
            time.sleep(backoff * (attempt + 1))
    if bridgeable and _BRIDGE and "://" in url and "translate.goog" not in url:
        for attempt in range(2):
            try:
                req = urllib.request.Request(bridged(url), headers=merged)
                with _open_bridge(req, timeout) as resp:
                    return _read(resp)
            except urllib.error.HTTPError as exc:
                last = FetchError(url, None, f"bridge: HTTP Error {exc.code}: {exc.reason}")
                # The reader is shared and throttles bursts; one short wait is
                # usually enough and is much cheaper than losing the source.
                if exc.code in (429, 503) and attempt == 0:
                    time.sleep(6)
                    continue
                break
            except Exception as exc:
                last = FetchError(url, None, f"bridge: {exc}")
                break
    raise last if isinstance(last, Exception) else FetchError(url, None, "unknown")


def text(url: str, **kwargs) -> str:
    return fetch(url, **kwargs).decode("utf-8", errors="replace")


def json_get(url: str, **kwargs) -> Any:
    return json.loads(text(url, **kwargs))


def quote(value: str) -> str:
    return urllib.parse.quote(value, safe="")
