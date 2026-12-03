"""Home runner.

Runs on the machine with a residential IP and a logged-in browser. It never
writes to the database directly: it asks the server for a queued job, scrapes
with a persistent Chromium profile, and POSTs rows back.

    python -m trendpilot runner --server http://vps:8080 --token XXX --login x
    python -m trendpilot runner --server http://vps:8080 --token XXX

Playwright is the only optional dependency in the whole project.
"""

from __future__ import annotations

import contextlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _post(server: str, token: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        server.rstrip("/") + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get(server: str, token: str, path: str) -> dict[str, Any]:
    request = urllib.request.Request(
        server.rstrip("/") + path,
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


JS_X = """
() => Array.from(document.querySelectorAll('article')).slice(0, 25).map(a => {
  const text = (a.innerText || '').replace(/\\n+/g, '\\n').trim();
  const link = a.querySelector('a[href*="/status/"]');
  const time = a.querySelector('time');
  const num = (sel) => {
    const n = a.querySelector(sel);
    if (!n) return 0;
    const v = (n.getAttribute('aria-label') || n.innerText || '').replace(/[^\\d.KM]/g, '');
    const mult = v.endsWith('K') ? 1e3 : v.endsWith('M') ? 1e6 : 1;
    return parseFloat(v) * mult || 0;
  };
  return {
    id: link ? link.href.split('/').pop() : text.slice(0, 40),
    text, url: link ? link.href : '',
    created_at: time ? Math.floor(new Date(time.getAttribute('datetime')).getTime()/1000) : 0,
    likes: num('[data-testid="like"]'), comments: num('[data-testid="reply"]'),
    shares: num('[data-testid="retweet"]'), views: num('[aria-label*="view"]')
  };
}).filter(r => r.text.length > 20)
"""

JS_IG = """
() => Array.from(document.querySelectorAll('article')).slice(0, 24).map(a => {
  const img = a.querySelector('img[alt]');
  const link = a.querySelector('a[href*="/p/"], a[href*="/reel/"]');
  return {
    id: link ? link.getAttribute('href') : (img ? img.alt.slice(0, 40) : ''),
    text: img ? img.alt : (a.innerText || '').slice(0, 500),
    url: link ? 'https://www.instagram.com' + link.getAttribute('href') : '',
    created_at: 0, likes: 0, comments: 0, shares: 0, views: 0
  };
}).filter(r => r.text && r.text.length > 20)
"""

JS_LI = """
() => Array.from(document.querySelectorAll('.feed-shared-update-v2, li.profile-creator-shared-feed-update__container'))
  .slice(0, 20).map(a => {
    const text = (a.innerText || '').replace(/\\n+/g, '\\n').trim();
    const link = a.querySelector('a[href*="/feed/update/"], a[href*="urn:li:activity"]');
    return {
      id: link ? link.href.slice(-40) : text.slice(0, 40),
      text: text.slice(0, 1500), url: link ? link.href : '',
      created_at: 0, likes: 0, comments: 0, shares: 0, views: 0
    };
  }).filter(r => r.text.length > 60)
"""

TARGETS = {
    "x": ("https://x.com/{target}", JS_X),
    "instagram": ("https://www.instagram.com/{target}/", JS_IG),
    "linkedin": ("https://www.linkedin.com/in/{target}/recent-activity/all/", JS_LI),
}


def _playwright(profile: Path, headless: bool = True):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is not installed on the runner machine. "
            "Run: pip install playwright && playwright install chromium"
        ) from exc
    return sync_playwright().start(), profile


def login(platform: str, profile: Path) -> None:
    """Open a visible browser so the user can sign in once; the profile persists."""
    p, _ = _playwright(profile, headless=False)
    url = TARGETS.get(platform, ("https://x.com", ""))[0].format(target="")
    context = p.chromium.launch_persistent_context(str(profile), headless=False)
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url)
    print(f"Sign in to {platform} in the opened window, then press Enter here.")
    input()
    context.close()
    p.stop()


def scrape(platform: str, target: str, profile: Path) -> list[dict[str, Any]]:
    if platform not in TARGETS:
        raise RuntimeError(f"unsupported platform for session scraping: {platform}")
    template, script = TARGETS[platform]
    p, _ = _playwright(profile)
    context = p.chromium.launch_persistent_context(str(profile), headless=True)
    try:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(template.format(target=target), wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3500)
        rows = page.evaluate(script)
        for row in rows:
            row["author"] = target
        return rows or []
    finally:
        context.close()
        p.stop()


def run(
    server: str,
    token: str,
    platforms: list[str],
    profile: Path,
    *,
    interval: int = 60,
    once: bool = False,
) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    print(f"runner: server={server} platforms={','.join(platforms)} profile={profile}")
    while True:
        did_work = False
        for platform in platforms:
            try:
                job = _get(server, token, f"/api/jobs/next?platform={platform}").get("job")
            except urllib.error.URLError as exc:
                print(f"runner: server unreachable ({exc}); retrying")
                break
            if not job:
                continue
            did_work = True
            job_id = job["id"]
            try:
                rows = scrape(platform, job["target"], profile)
                result = _post(server, token, f"/api/jobs/{job_id}/result", {"rows": rows})
                print(
                    f"runner: {platform}/{job['target']} -> {len(rows)} rows, inserted={result.get('inserted')}"
                )
            except Exception as exc:
                print(f"runner: {platform}/{job['target']} FAILED {exc}")
                with contextlib.suppress(Exception):
                    _post(server, token, f"/api/jobs/{job_id}/fail", {"error": str(exc)})
        if once:
            return
        if not did_work:
            time.sleep(interval)


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps({"hint": "use: python -m trendpilot runner ..."}), file=sys.stderr)
