"""Optional LLM layer.

Any OpenAI-compatible endpoint works (OpenAI, OpenRouter, a local llama.cpp
server, or a keyless public one such as Pollinations). It is off by default: the
product must be useful with zero keys, and the template engine is what ships
when the model is unavailable.

Two things make a keyless provider safe to use on a schedule:

* the whole digest is one request, not one request per topic, so a provider
  that allows one reply per 45 seconds is never hit twice in a run;
* a rate-limit answer carries the wait in its message and the call retries once
  after that wait instead of dropping the run.

Trust boundary: the model only rewrites hooks from data we already computed. It
never decides what is trending, so a hallucination cannot invent a trend.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from ..config import Config
from ..models import Idea, Topic

RETRY_AFTER = re.compile(r"retry after (\d+)\s*s", re.I)


def _key(cfg: Config | None = None) -> str:
    from_cfg = ""
    if cfg is not None:
        from_cfg = str(cfg.get("llm.api_key", "") or "")
    return (
        from_cfg or os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or ""
    )


def anonymous(cfg: Config) -> bool:
    """A keyless endpoint is only used when the operator says it is allowed."""
    return bool(cfg.get("llm.allow_anonymous", False))


def available(cfg: Config) -> bool:
    return bool(cfg.get("llm.enabled", False) and (_key(cfg) or anonymous(cfg)))


def _chat(cfg: Config, messages: list[dict[str, str]], attempts: int = 3) -> str:
    base = cfg.get("llm.base_url", "https://api.openai.com/v1").rstrip("/")
    body = json.dumps(
        {
            "model": cfg.get("llm.model", "gpt-4o-mini"),
            "messages": messages,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
        }
    ).encode("utf-8")
    last: Exception | None = None
    for attempt in range(attempts):
        headers = {"Content-Type": "application/json"}
        key = _key(cfg)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        request = urllib.request.Request(f"{base}/chat/completions", data=body, headers=headers)
        try:
            with urllib.request.urlopen(
                request, timeout=float(cfg.get("llm.timeout", 120))
            ) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            return payload["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (402, 429) and attempt + 1 < attempts:
                wait = _wait_from(exc) or float(cfg.get("llm.retry_after", 50))
                time.sleep(min(wait + 3.0, 120.0))
                continue
            raise
    raise last or RuntimeError("llm: no attempt made")


def _wait_from(exc: urllib.error.HTTPError) -> float:
    """Read the wait out of a rate-limit answer.

    Free providers disagree on where they put it: a Retry-After header, or a
    sentence in the JSON error. Both are read; anything else means "use the
    configured default".
    """
    header = exc.headers.get("Retry-After") if exc.headers else None
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    try:
        text = exc.read().decode("utf-8", "replace")
    except Exception:
        return 0.0
    match = RETRY_AFTER.search(text)
    return float(match.group(1)) if match else 0.0


FORMATS = (
    "thread",
    "contrarian",
    "teardown",
    "checklist",
    "prediction",
    "story",
    "list",
    "casestudy",
    "myth",
    "carousel",
    "reel",
    "analysis",
    "roundup",
    "post",
)
PLATFORMS = ("x", "linkedin", "instagram", "telegram")

LAST_ERROR = ""


def _clean(text: str) -> str:
    """Strip what a model occasionally leaks into Persian prose.

    Seen in real output: a stray Hebrew word inside a Persian sentence, control
    characters, and zero-width marks that break the shape of a line. Rewriting
    is cheap, so the guard lives here rather than in every renderer.
    """
    out: list[str] = []
    for char in text:
        code = ord(char)
        if 0x0590 <= code <= 0x05FF:  # Hebrew block: never part of Persian hooks
            continue
        if code < 32 and char not in "\n\t":
            continue
        if code in (0x200B, 0x200E, 0x200F, 0xFEFF):
            continue
        out.append(char)
    return " ".join("".join(out).split())


def _fail(reason: str) -> list[Idea]:
    """Record why the model layer produced nothing, so a run is diagnosable.

    A silent empty list looked like "the model had no ideas" when it was really
    "the provider answered rate-limited JSON"; the digest now carries a reason.
    """
    global LAST_ERROR
    LAST_ERROR = reason[:400]
    return []


def _first_object(raw: str) -> Any:
    """The first complete JSON object inside a possibly chatty answer."""
    start = raw.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(raw)):
        char = raw[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(raw[start : index + 1])
                except ValueError:
                    return None
    return None


def llm_ideas(topics: list[Topic], cfg: Config, day: str, per_topic: int = 2) -> list[Idea]:
    if not available(cfg) or not topics:
        return []
    size = max(1, int(cfg.get("llm.topics_per_call", 4)))
    ideas: list[Idea] = []
    for start in range(0, len(topics), size):
        chunk = topics[start : start + size]
        ideas.extend(_ideas_for(chunk, cfg, per_topic, start))
        if not ideas and LAST_ERROR:
            break
    if not ideas and not LAST_ERROR:
        _fail("model returned no idea")
    return ideas


def _ideas_for(topics: list[Topic], cfg: Config, per_topic: int, offset: int) -> list[Idea]:
    """One request per small batch.

    Free providers cap the answer at 1500 tokens; sixteen ideas in Persian cut
    off mid-string and the whole run silently fell back to templates. Four
    topics per request keep the JSON complete, and the retry inside `_chat`
    absorbs the provider's per-request cooldown.
    """
    language = cfg.get("app.output_language", "fa")
    material = [
        {
            "id": index,
            "topic": topic.label,
            "keywords": topic.keywords[:6],
            "platforms": topic.platforms,
            "score": round(topic.score, 1),
            "posts": topic.post_count,
            "sample": topic.evidence[0].title[:160] if topic.evidence else "",
        }
        for index, topic in enumerate(topics, start=1)
    ]
    prompt = (
        f"You are a senior creator strategist. Output language: {language}.\n"
        f"Below are {len(topics)} trending topics with real evidence. For EACH topic propose "
        f"exactly {per_topic} post ideas that could earn high impressions, each for a DIFFERENT "
        "platform. Be specific and concrete, never generic. Quote no number that is not in the "
        "data. Keep every string under 25 words.\n"
        f"Allowed formats: {', '.join(FORMATS)}.\n"
        f"Allowed platforms: {', '.join(PLATFORMS)}.\n"
        'Return one JSON object: {"ideas":[{"id":1,"platform":"x","format":"thread",'
        '"hook":"first line of the post","angle":"one sentence","why":"one sentence"}]}\n'
        f"Topics:\n{json.dumps(material, ensure_ascii=False)}"
    )
    try:
        raw = _chat(
            cfg,
            [
                {"role": "system", "content": "Reply with a single JSON object. No markdown."},
                {"role": "user", "content": prompt},
            ],
        )
    except Exception as exc:
        return _fail(f"call failed: {type(exc).__name__}: {exc}")
    cleaned = raw.strip().strip("`")
    if cleaned.startswith("json"):
        cleaned = cleaned[4:]
    try:
        parsed = json.loads(cleaned.strip())
        rows = parsed.get("ideas", [])
    except (ValueError, AttributeError):
        # Some models narrate before the object ("We need produce ...") or wrap
        # it in a fence; the object itself is still usable.
        parsed = _first_object(raw)
        rows = parsed.get("ideas", []) if isinstance(parsed, dict) else []
    if not isinstance(rows, list) or not rows:
        return _fail(f"bad json: {raw[:200]}")

    by_label = {topic.label: topic for topic in topics}
    by_index = dict(enumerate(topics, start=1))
    out: list[Idea] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("hook"):
            continue
        topic = None
        try:
            topic = by_index.get(int(row.get("id") or 0))
        except (TypeError, ValueError):
            topic = None
        if topic is None:
            topic = by_label.get(str(row.get("topic", "")).strip())
        if topic is None:
            continue
        platform = str(row.get("platform") or "x").lower().strip()
        if platform not in PLATFORMS:
            platform = "x"
        fmt = str(row.get("format") or "post").lower().strip()
        if fmt not in FORMATS:
            fmt = "post"
        out.append(
            Idea(
                topic_key=topic.key,
                topic_label=topic.label,
                platform=platform,
                format=fmt,
                hook=_clean(str(row["hook"]))[:400],
                angle=_clean(str(row.get("angle") or ""))[:300],
                why=_clean(str(row.get("why") or ""))[:300],
                score=topic.score,
                confidence="medium",
                language=language,
            )
        )
    if not out:
        return _fail(f"no usable row: {raw[:200]}")
    return out
