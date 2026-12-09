"""Base interface and shared HTTP helpers for multi-platform fantasy football providers."""

from typing import Any

from sleeper_client import SleeperAPIError, http_session, REQUEST_TIMEOUT


class FantasyProvider:
    """Abstract adapter normalizing a fantasy platform into the dashboard's canonical schema."""

    id: str = "base"
    label: str = "Base"
    description: str = ""
    requires_season: bool = True
    auth_fields: list[dict[str, Any]] = []
    supported_tabs: list[str] = [
        "standings",
        "matchups",
        "playoffs",
        "history",
        "analytics",
        "faq",
    ]

    def metadata(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "requires_season": self.requires_season,
            "auth_fields": self.auth_fields,
            "supported_tabs": self.supported_tabs,
        }

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raise NotImplementedError

    def get_standings(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        raise NotImplementedError

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        raise NotImplementedError

    def get_all_weekly_matchups(
        self, league_id: str, max_week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[int, list[dict[str, Any]]]:
        raise NotImplementedError


def provider_get_json(
    url: str,
    *,
    provider_label: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
) -> Any:
    """Perform a pooled GET request for an external fantasy provider with consistent error mapping."""
    import requests

    try:
        response = http_session.get(
            url,
            params=params,
            headers=headers,
            cookies=cookies,
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 401 or response.status_code == 403:
            raise SleeperAPIError(
                f"{provider_label} rejected access (HTTP {response.status_code}). "
                "If this is a private league, provide valid credentials.",
                401,
            )
        if response.status_code == 404:
            raise SleeperAPIError(f"League or resource not found on {provider_label}", 404)
        response.raise_for_status()
        data = response.json()
        if data is None:
            raise SleeperAPIError(f"Empty response from {provider_label}", 502)
        return data
    except SleeperAPIError:
        raise
    except requests.Timeout as exc:
        raise SleeperAPIError(f"{provider_label} API request timed out; please try again", 504) from exc
    except requests.ConnectionError as exc:
        raise SleeperAPIError(
            f"Could not connect to {provider_label} API (network or DNS error)", 503
        ) from exc
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status == 429:
            raise SleeperAPIError(
                f"{provider_label} API rate limit exceeded; please try again shortly", 429
            ) from exc
        detail = f" (HTTP {status})" if status is not None else ""
        raise SleeperAPIError(f"{provider_label} API error{detail}", 502) from exc
    except requests.RequestException as exc:
        raise SleeperAPIError(f"Unexpected network error contacting {provider_label}", 502) from exc
    except ValueError as exc:
        raise SleeperAPIError(f"Invalid JSON response from {provider_label}", 502) from exc


def rank_and_index_teams(profiles: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """Sort team profiles by standard Wins -> Ties -> PF and attach 1-based rank + lookup dict."""
    profiles.sort(key=lambda t: (t["wins"], t["ties"], t["fpts"]), reverse=True)
    ranked = [{"rank": idx, **team} for idx, team in enumerate(profiles, start=1)]
    by_roster = {
        int(team["roster_id"]): team
        for team in ranked
        if team.get("roster_id") is not None
    }
    return ranked, by_roster
