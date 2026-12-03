"""Configuration loading.

Everything is optional: a missing file or a missing key falls back to a sane
default, so `python -m trendpilot digest` works on a fresh clone.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent

DEFAULTS: dict[str, Any] = {
    "app": {
        "data_dir": "data",
        "timezone": "Asia/Tehran",
        "output_language": "fa",
        # "jalali" shows ۹ آذر ۱۴۰۵ in Persian digests; "gregorian" keeps ISO.
        "calendar": "jalali",
        "niche_exploration": 0.15,
        "min_cluster_size": 2,
        "cluster_window_hours": 96,
        "topic_window_hours": 72,
    },
    "ranking": {
        "velocity_exponent": 0.6,
        "platform_bonus": 1.0,
        "recency_half_life_hours": 18.0,
        "niche_floor": 0.5,
    },
    "digest": {
        "topics": 8,
        "ideas_per_topic": 2,
        "picks": 3,
    },
    "llm": {
        "enabled": False,
        # Any OpenAI-compatible base URL. A keyless public endpoint works too:
        # https://text.pollinations.ai/v1 with allow_anonymous = true.
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "",
        "allow_anonymous": False,
        "timeout": 120,
        "retry_after": 50,
    },
    # Weights steer ranking; 0 removes a niche, 1.0 is a primary interest.
    "niches": {
        "ai": 1.0,
        "engineering": 0.8,
        "startups": 0.8,
        "science": 0.6,
        "product": 0.6,
        "security": 0.6,
        "design": 0.4,
    },
    "niche_keywords": {
        "ai": [
            "ai",
            "llm",
            "agent",
            "agentic",
            "model",
            "inference",
            "gpu",
            "prompt",
            "rag",
            "transformer",
            "openai",
            "anthropic",
            "هوش",
        ],
        "engineering": [
            "rust",
            "python",
            "compiler",
            "database",
            "distributed",
            "kubernetes",
            "latency",
            "architecture",
            "api",
            "backend",
        ],
        "startups": [
            "startup",
            "funding",
            "seed",
            "series",
            "founder",
            "revenue",
            "churn",
            "growth",
            "pricing",
        ],
        "science": ["research", "paper", "study", "physics", "biology", "climate", "space"],
        "product": ["product", "onboarding", "retention", "funnel", "ux", "feature", "roadmap"],
        "security": ["breach", "vulnerability", "cve", "exploit", "ransomware", "phishing"],
        "design": ["design", "typography", "figma", "interface", "branding", "motion"],
    },
}


class Config:
    """Dotted access over the merged TOML + defaults tree."""

    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def section(self, name: str) -> dict[str, Any]:
        value = self._data.get(name)
        return dict(value) if isinstance(value, dict) else {}

    @property
    def data_dir(self) -> Path:
        raw = self.get("app.data_dir", "data")
        path = Path(raw)
        if not path.is_absolute():
            path = APP_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "trendpilot.db"

    @property
    def digests_dir(self) -> Path:
        path = self.data_dir / "digests"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def token(self) -> str:
        return os.environ.get("TRENDPILOT_TOKEN", self.get("server.token", "") or "")

    @property
    def raw(self) -> dict[str, Any]:
        return self._data


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load(path: str | os.PathLike[str] | None = None) -> Config:
    """Load config.toml (or TRENDPILOT_CONFIG) on top of DEFAULTS."""
    candidate = Path(path or os.environ.get("TRENDPILOT_CONFIG") or (APP_DIR / "config.toml"))
    data = dict(DEFAULTS)
    if candidate.is_file():
        with candidate.open("rb") as fh:
            data = _deep_merge(data, tomllib.load(fh))
    return Config(data)
