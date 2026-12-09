"""Registry of supported fantasy football data sources."""

from typing import Any

from sleeper_client import SleeperAPIError
from .archive import ArchiveProvider, get_archive_summary
from .base import FantasyProvider
from .espn import EspnProvider
from .fleaflicker import FleaFlickerProvider
from .mfl import MflProvider
from .yahoo import YahooProvider

PROVIDERS: dict[str, FantasyProvider] = {
    "espn": EspnProvider(),
    "yahoo": YahooProvider(),
    "fleaflicker": FleaFlickerProvider(),
    "mfl": MflProvider(),
    "archive": ArchiveProvider(),
}

SLEEPER_METADATA: dict[str, Any] = {
    "id": "sleeper",
    "label": "Sleeper",
    "description": "Full dashboard support (Redraft, Dynasty, Draft Grades, Trades, Waivers, Rivalries, Start/Sit).",
    "requires_season": False,
    "auth_fields": [],
    "supported_tabs": [
        "standings",
        "matchups",
        "playoffs",
        "history",
        "players",
        "analytics",
        "draft",
        "trades",
        "advisor",
        "rivalries",
        "dynasty",
        "faq",
    ],
}


def get_provider(source: str | None) -> FantasyProvider | None:
    """Return the provider adapter for non-Sleeper sources, or None for default Sleeper."""
    key = (source or "sleeper").strip().lower()
    if key in ("", "sleeper"):
        return None
    provider = PROVIDERS.get(key)
    if provider is None:
        valid = ", ".join(["sleeper", *PROVIDERS.keys()])
        raise SleeperAPIError(f"Unsupported fantasy source '{key}'. Choose from: {valid}", 400)
    return provider


def list_providers() -> list[dict[str, Any]]:
    """Return UI metadata for all supported fantasy football platforms."""
    return [SLEEPER_METADATA, *(p.metadata() for p in PROVIDERS.values())]
