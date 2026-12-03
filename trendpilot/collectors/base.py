"""Collector contract.

A collector is a class with a key, a platform label and `fetch()`. It must only
read its own config, must be safe to run when a remote endpoint is down, and
must return RawItem objects. Nothing else in the system knows about HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..config import Config
from ..models import RawItem


@dataclass
class Context:
    cfg: Config
    now: int
    logger: Any = None
    conn: Any = None
    errors: list[str] = field(default_factory=list)

    def log(self, message: str) -> None:
        if self.logger:
            self.logger(message)

    def error(self, message: str) -> None:
        """A per-target failure: the source is degraded, not silently healthy."""
        self.errors.append(message[:300])
        self.log(message)


class Collector:
    key: str = ""
    kind: str = ""
    platform: str = ""
    label: str = ""
    # collectors that only work from a residential IP with a logged-in session
    needs_session: bool = False

    def configured(self, ctx: Context) -> bool:
        return bool(self.targets(ctx))

    def targets(self, ctx: Context) -> list[str]:
        return []

    def fetch(self, ctx: Context) -> list[RawItem]:
        raise NotImplementedError
