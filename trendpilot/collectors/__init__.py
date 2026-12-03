"""Collector registry. Adding a source = adding one class and one line here."""

from __future__ import annotations

from .base import Collector, Context
from .feeds import GoogleNews, GoogleTrends, RssFeed
from .github import GitHubTrending
from .hackernews import HackerNews
from .reddit import Reddit
from .session import InstagramSession, LinkedInSession, XSession
from .social_public import InstagramPublic, LinkedInPublic, XPublic
from .telegram_web import TelegramPublic
from .youtube import YouTubeChannels

COLLECTORS: dict[str, Collector] = {
    c.key: c
    for c in (
        TelegramPublic(),
        YouTubeChannels(),
        Reddit(),
        HackerNews(),
        GitHubTrending(),
        GoogleTrends(),
        GoogleNews(),
        RssFeed(),
        XPublic(),
        LinkedInPublic(),
        InstagramPublic(),
        XSession(),
        InstagramSession(),
        LinkedInSession(),
    )
}


def enabled_collectors(ctx: Context) -> list[Collector]:
    out = []
    for key, collector in COLLECTORS.items():
        if not ctx.cfg.get(f"collectors.{key}.enabled", False):
            continue
        if not collector.configured(ctx):
            continue
        out.append(collector)
    return out


__all__ = ["COLLECTORS", "Collector", "Context", "enabled_collectors"]
