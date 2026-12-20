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
        from_cfg
        or os.environ.get("LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("OPENROUTER_API_KEY")
        or ""
    )


def _base_url(cfg: Config) -> str:
    return str(
        os.environ.get("LLM_BASE_URL") or cfg.get("llm.base_url", "https://api.openai.com/v1")
    ).rstrip("/")


def _model_name(cfg: Config) -> str:
    return str(os.environ.get("LLM_MODEL") or cfg.get("llm.model", "gpt-4o-mini"))


def _payload(cfg: Config, messages: list[dict[str, str]]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": _model_name(cfg),
        "messages": messages,
        "temperature": 0.7,
    }
    # NVIDIA NIM answers 200 with a null message when response_format is sent
    # (tested on 2026-12-20 against two of its models), while both endpoints
    # already follow the system prompt's "JSON object only" instruction. Keep
    # JSON mode for OpenAI-compatible hosts that honour it. Reasoning models
    # also default to thinking, which made a digest run sit for minutes until
    # its 120s timeout; the web expand path already disables thinking for the
    # same reason, so the Python layer must do it too.
    if "nvidia" in _base_url(cfg).lower():
        body["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        body["response_format"] = {"type": "json_object"}
    return body


def anonymous(cfg: Config) -> bool:
    """A keyless endpoint is only used when the operator says it is allowed."""
    return bool(cfg.get("llm.allow_anonymous", False))


def available(cfg: Config) -> bool:
    return bool(cfg.get("llm.enabled", False) and (_key(cfg) or anonymous(cfg)))


def _chat(cfg: Config, messages: list[dict[str, str]], attempts: int = 3) -> str:
    base = _base_url(cfg)
    body = json.dumps(_payload(cfg, messages)).encode("utf-8")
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


ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF]")
LATIN_SCRIPT = re.compile(r"[A-Za-z]")
FA_DIGITS = "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
AR_DIGITS = "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"


def _latin_digits(text: str) -> str:
    out = []
    for char in text:
        if char in FA_DIGITS:
            out.append(str(FA_DIGITS.index(char)))
        elif char in AR_DIGITS:
            out.append(str(AR_DIGITS.index(char)))
        else:
            out.append(char)
    return "".join(out)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", _latin_digits(text or "")))


def _usable_title(title: str, evidence: str) -> bool:
    """A heading names a story: Persian, short, and no number the sources lack."""
    if not 8 <= len(title) <= 80:
        return False
    if len(ARABIC_SCRIPT.findall(title)) < 8:
        return False
    # A heading may name a product ("Hojo-TTS-Light V2") but must not become the
    # English headline it is replacing.
    latin_letters = len(LATIN_SCRIPT.findall(title))
    if latin_letters > 20 or latin_letters > len(ARABIC_SCRIPT.findall(title)):
        return False
    if any(bad in title for bad in ("{", "}", "\u00ab", "\u00bb", "[object")):
        return False
    return not (_numbers(title) - _numbers(evidence))


def persian_title(topic: Topic, cfg: Config) -> str:
    """One Persian heading for a topic the idea layer could not name.

    A topic whose every card came back in English gets dropped by the pipeline,
    which on 2026-12-16 removed three of eight stories before the digest was
    built. The story is real and its sources are real; only the heading was
    missing, so it is asked for directly and checked like any other claim.
    """
    if not available(cfg):
        return ""
    headlines = [row.title for row in (topic.evidence or [])[:4] if row.title]
    evidence_text = " ".join(
        f"{row.title or ''} {getattr(row, 'excerpt', '') or ''}"
        for row in (topic.evidence or [])[:4]
    )
    prompt = (
        "You are a Persian news editor. Give ONE headline for this story, in Persian only.\n"
        "It is a heading, not a sentence: at most 9 words, no quotes, no English word, no colon.\n"
        "Never invent a number: use one only if it appears in the evidence headlines.\n"
        'Return one JSON object: {"title":"..."}\n'
        f"Working label: {topic.label}\n"
        "Evidence headlines:\n" + "\n".join(f"- {title}" for title in headlines)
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
        _fail(f"title call failed: {type(exc).__name__}: {exc}")
        return ""
    parsed = _first_object(raw)
    if not isinstance(parsed, dict):
        return ""
    title = _clean(str(parsed.get("title") or ""))
    return title if _usable_title(title, evidence_text) else ""


def llm_ideas(topics: list[Topic], cfg: Config, day: str, per_topic: int = 2) -> list[Idea]:
    """One model request per topic.

    Batching four topics into one answer saved calls but trusted the model's
    own numbering: when it slipped, an idea appeared under the previous topic
    and the digest recommended a post about the wrong story. One topic per
    request makes the association structural — there is nothing to mis-map.
    """
    if not available(cfg) or not topics:
        return []
    ideas: list[Idea] = []
    for topic in topics:
        ideas.extend(_ideas_for(topic, cfg, per_topic))
        if LAST_ERROR and not ideas:
            # Provider is down; the template layer fills every topic anyway.
            break
    if not ideas and not LAST_ERROR:
        _fail("model returned no idea")
    return ideas


def _ideas_for(topic: Topic, cfg: Config, per_topic: int) -> list[Idea]:
    """Ask for one topic and attach every usable row to that topic."""
    language = cfg.get("app.output_language", "fa")
    material = {
        "topic": topic.label,
        "keywords": topic.keywords[:6],
        "platforms": topic.platforms,
        "score": round(topic.score, 1),
        "posts": topic.post_count,
        "sample": topic.evidence[0].title[:160] if topic.evidence else "",
    }
    prompt = (
        f"You are a senior creator strategist. Output language: {language}.\n"
        f"Below is ONE trending topic with real evidence. Propose exactly {per_topic} "
        "post ideas that could earn high impressions, each for a DIFFERENT platform. "
        "Be specific and concrete, never generic. Quote no number that is not in the "
        "data. Keep every string under 25 words.\n"
        f"Allowed formats: {', '.join(FORMATS)}.\n"
        f"Allowed platforms: {', '.join(PLATFORMS)}.\n"
        'Return one JSON object: {"ideas":[{"title":"short Persian headline, max 8 words",'
        '"platform":"x","format":"thread","hook":"first line of the post",'
        '"angle":"one sentence","why":"one sentence"}]}\n'
        f"Topic:\n{json.dumps(material, ensure_ascii=False)}"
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

    out: list[Idea] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("hook"):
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
                title=_clean(str(row.get("title") or ""))[:90],
            )
        )
    if not out:
        return _fail(f"no usable row: {raw[:200]}")
    # Models overshoot now and then; the digest budget is per_topic, so a fourth
    # row would push every later topic's idea out of the pick list.
    return out[:per_topic]
