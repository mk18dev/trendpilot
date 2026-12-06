"""Telegram delivery through a bot. Optional; a file digest is always written.

Plain urllib cannot speak SOCKS, and the network this runs on blocks
api.telegram.org at the IP level, so a ``socks5h://`` proxy is sent through
curl instead. The bot token never appears on a command line: each request is
described in a throwaway curl config file that is deleted right after use.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from ..config import Config

LIMIT = 3800
API = "https://api.telegram.org"


def _token(cfg: Config) -> str:
    return os.environ.get("TELEGRAM_BOT_TOKEN", cfg.get("delivery.telegram.bot_token", "") or "")


def _chat(cfg: Config) -> str:
    return os.environ.get("TELEGRAM_CHAT_ID", str(cfg.get("delivery.telegram.chat_id", "") or ""))


def _proxy(cfg: Config) -> str:
    explicit = os.environ.get("TELEGRAM_PROXY") or cfg.get("delivery.telegram.proxy", "") or ""
    if explicit:
        return str(explicit)
    return str(cfg.get("network.proxy", "") or "")


def configured(cfg: Config) -> bool:
    return bool(cfg.get("delivery.telegram.enabled", False) and _token(cfg) and _chat(cfg))


def chunks(text: str, limit: int = LIMIT) -> list[str]:
    out, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit:
            out.append(current)
            current = ""
        if len(line) > limit:
            while len(line) > limit:
                out.append(line[:limit])
                line = line[limit:]
        current += line
    if current.strip():
        out.append(current)
    return out or [text[:limit]]


def _via_curl(url: str, body: bytes, proxy: str, timeout: int = 30) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="trendpilot-tg-"))
    payload = tmp / "body.json"
    conf = tmp / "curl.conf"
    payload.write_bytes(body)
    lines = [
        f'proxy = "{proxy}"',
        f'url = "{url}"',
        "silent",
        "show-error",
        f"max-time = {timeout}",
        'request = "POST"',
        'header = "Content-Type: application/json"',
        f'data-binary = "@{payload.as_posix()}"',
    ]
    conf.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # The binary is `curl` everywhere except Windows, where it is `curl.exe`.
    # Hard-coding the Windows name made the proxy path a Windows-only feature.
    curl = shutil.which("curl.exe") or shutil.which("curl") or "curl"
    try:
        out = subprocess.run(
            [curl, "--config", conf.as_posix()],
            capture_output=True,
            text=True,
            timeout=timeout + 15,
        )
    finally:
        for path in (payload, conf):
            path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            tmp.rmdir()
    if not out.stdout.strip():
        raise RuntimeError((out.stderr or "curl returned nothing").strip()[:200])
    return json.loads(out.stdout)


def _via_urllib(url: str, body: bytes, proxy: str) -> dict:
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    if proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        )
        response = opener.open(request, timeout=25)
    else:
        response = urllib.request.urlopen(request, timeout=25)
    with response as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(cfg: Config, text: str, parse_mode: str | None = None) -> dict:
    if not configured(cfg):
        return {"ok": False, "reason": "not configured"}
    proxy = _proxy(cfg)
    parts = chunks(text)
    sent: list[bool] = []
    for index, part in enumerate(parts):
        payload = {"chat_id": _chat(cfg), "text": part, "disable_web_page_preview": True}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        url = f"{API}/bot{_token(cfg)}/sendMessage"
        try:
            data = (
                _via_curl(url, body, proxy)
                if proxy.startswith("socks")
                else _via_urllib(url, body, proxy)
            )
            sent.append(bool(data.get("ok")))
            if not data.get("ok"):
                return {"ok": False, "reason": str(data.get("description", ""))[:200], "sent": sent}
        except Exception as exc:  # noqa: BLE001 - reported verbatim to the caller
            return {"ok": False, "reason": str(exc)[:200], "sent": sent}
        if index + 1 < len(parts):
            time.sleep(1.2)
    return {"ok": all(sent), "parts": len(sent)}
