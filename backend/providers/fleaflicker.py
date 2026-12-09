"""FleaFlicker official public JSON API provider adapter."""

from concurrent.futures import ThreadPoolExecutor
import re
from typing import Any

from sleeper_client import SleeperAPIError
from .base import FantasyProvider, provider_get_json, rank_and_index_teams

FLEAFLICKER_BASE_URL = "https://www.fleaflicker.com/api"


class FleaFlickerProvider(FantasyProvider):
    id = "fleaflicker"
    label = "FleaFlicker"
    description = "Official open JSON API — works immediately for public leagues with League ID + Season."
    requires_season = True
    auth_fields = []

    def _validate_league_id(self, league_id: str) -> str:
        cleaned = (league_id or "").strip()
        if not re.fullmatch(r"\d+", cleaned):
            raise SleeperAPIError("Invalid FleaFlicker league_id; expected a numeric league ID", 400)
        return cleaned

    def _fetch_standings_raw(self, league_id: str, season: int) -> dict[str, Any]:
        lid = self._validate_league_id(league_id)
        data = provider_get_json(
            f"{FLEAFLICKER_BASE_URL}/FetchLeagueStandings",
            provider_label="FleaFlicker",
            params={"sport": "NFL", "league_id": lid, "season": season},
        )
        if not isinstance(data, dict):
            raise SleeperAPIError("Unexpected standings payload from FleaFlicker", 502)
        return data

    def _parse_standings(self, data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        profiles: list[dict[str, Any]] = []
        for div in data.get("divisions") or []:
            if not isinstance(div, dict):
                continue
            for team in div.get("teams") or []:
                if not isinstance(team, dict) or team.get("id") is None:
                    continue
                rid = int(team["id"])
                rec = team.get("recordOverall") or {}
                owners = team.get("owners") or []
                owner = owners[0] if owners and isinstance(owners[0], dict) else {}
                pf = (team.get("pointsFor") or {}).get("value")
                pa = (team.get("pointsAgainst") or {}).get("value")
                profiles.append({
                    "roster_id": rid,
                    "owner_id": str(owner.get("id") or rid),
                    "team_name": team.get("name") or f"Team {rid}",
                    "display_name": owner.get("displayName") or team.get("name") or f"Manager {rid}",
                    "username": owner.get("displayName"),
                    "avatar_url": team.get("logoUrl"),
                    "wins": int(rec.get("wins") or 0),
                    "losses": int(rec.get("losses") or 0),
                    "ties": int(rec.get("ties") or 0),
                    "fpts": round(float(pf or 0.0), 2),
                    "fpts_against": round(float(pa or 0.0), 2),
                    "waiver_position": (team.get("waiverPosition") or None),
                    "streak": None,
                    "record": None,
                })
        return rank_and_index_teams(profiles)

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        data = self._fetch_standings_raw(league_id, season)
        standings, _ = self._parse_standings(data)
        league_info = data.get("league") or {}
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
        summary = {
            "league_id": str(league_info.get("id") or league_id),
            "name": league_info.get("name") or f"FleaFlicker League {league_id}",
            "season": str(data.get("season") or season),
            "status": "complete" if games_played >= 14 else "in_season",
            "sport": "nfl",
            "league_type": "redraft",
            "provider": self.id,
            "total_rosters": len(standings),
            "avatar_url": None,
            "playoff_week_start": 15,
            "playoff_teams": min(6, max(2, len(standings) // 2)) if standings else 4,
            "taxi_slots": 0,
            "leg": max(1, min(18, games_played or 1)),
            "previous_league_id": None,
            "roster_positions": [],
            "nfl_state": {"week": max(1, min(18, games_played or 1)), "season": str(season), "season_type": "regular"},
        }
        raw_compat = {
            "status": summary["status"],
            "settings": {
                "playoff_week_start": summary["playoff_week_start"],
                "playoff_teams": summary["playoff_teams"],
                "leg": summary["leg"],
            },
        }
        return summary, raw_compat

    def get_standings(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        return self._parse_standings(self._fetch_standings_raw(league_id, season))

    def _fetch_scoreboard_safe(self, league_id: str, week: int, season: int) -> tuple[int, dict[str, Any]]:
        try:
            lid = self._validate_league_id(league_id)
            data = provider_get_json(
                f"{FLEAFLICKER_BASE_URL}/FetchLeagueScoreboard",
                provider_label="FleaFlicker",
                params={"sport": "NFL", "league_id": lid, "season": season, "scoring_period": week},
            )
            return week, data if isinstance(data, dict) else {}
        except SleeperAPIError:
            return week, {}

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        _, teams_by_roster = self.get_standings(league_id, season)
        lid = self._validate_league_id(league_id)
        data = provider_get_json(
            f"{FLEAFLICKER_BASE_URL}/FetchLeagueScoreboard",
            provider_label="FleaFlicker",
            params={"sport": "NFL", "league_id": lid, "season": season, "scoring_period": week},
        )
        matchups = []
        for idx, game in enumerate(data.get("games") or [], start=1):
            if not isinstance(game, dict):
                continue
            sides = []
            for side_key, score_key in (("home", "homeScore"), ("away", "awayScore")):
                team_raw = game.get(side_key)
                if not isinstance(team_raw, dict) or team_raw.get("id") is None:
                    continue
                rid = int(team_raw["id"])
                team = teams_by_roster.get(rid, {})
                score_obj = game.get(score_key) or {}
                pts = round(float((score_obj.get("score") or {}).get("value") or 0.0), 2)
                games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
                proj = round(team["fpts"] / games, 2) if games > 0 and team.get("fpts", 0) > 0 else None
                sides.append({
                    "roster_id": rid,
                    "matchup_id": idx,
                    "points": pts,
                    "projected_points": proj,
                    "projection_source": "team_avg" if proj is not None else None,
                    "team_name": team.get("team_name") or team_raw.get("name") or f"Team {rid}",
                    "display_name": team.get("display_name") or f"Team {rid}",
                    "avatar_url": team.get("avatar_url"),
                    "rank": team.get("rank"),
                    "wins": team.get("wins"),
                    "losses": team.get("losses"),
                    "ties": team.get("ties"),
                })
            if len(sides) >= 2:
                sides.sort(key=lambda s: (s["points"], s.get("projected_points") or 0.0), reverse=True)
                proj_vals = [s["projected_points"] for s in sides if s.get("projected_points") is not None]
                matchups.append({
                    "matchup_id": idx,
                    "projected_total": round(sum(proj_vals), 2) if len(proj_vals) == len(sides) else None,
                    "projected_margin": round(abs(proj_vals[0] - proj_vals[1]), 2) if len(proj_vals) >= 2 else None,
                    "teams": sides,
                })

        return {"league_id": str(league_id), "week": week, "matchups": matchups, "byes": []}

    def get_all_weekly_matchups(
        self, league_id: str, max_week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[int, list[dict[str, Any]]]:
        weeks = list(range(1, max(1, max_week) + 1))
        weekly: dict[int, list[dict[str, Any]]] = {w: [] for w in weeks}
        with ThreadPoolExecutor(max_workers=6) as executor:
            for wk, data in executor.map(
                lambda w: self._fetch_scoreboard_safe(league_id, w, season), weeks
            ):
                for idx, game in enumerate(data.get("games") or [], start=1):
                    if not isinstance(game, dict):
                        continue
                    for side_key, score_key in (("home", "homeScore"), ("away", "awayScore")):
                        team_raw = game.get(side_key)
                        if not isinstance(team_raw, dict) or team_raw.get("id") is None:
                            continue
                        score_obj = game.get(score_key) or {}
                        pts = round(float((score_obj.get("score") or {}).get("value") or 0.0), 2)
                        weekly[wk].append({
                            "roster_id": int(team_raw["id"]),
                            "matchup_id": idx,
                            "points": pts,
                        })
        return weekly
