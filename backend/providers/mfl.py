"""MyFantasyLeague (MFL) official JSON API provider adapter."""

from concurrent.futures import ThreadPoolExecutor
import re
from typing import Any

from sleeper_client import SleeperAPIError
from .base import FantasyProvider, provider_get_json, rank_and_index_teams

MFL_BASE_URL = "https://api.myfantasyleague.com"


def _as_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _parse_fid(raw_id: Any) -> int:
    digits = re.sub(r"\D+", "", str(raw_id or ""))
    return int(digits) if digits else 0


class MflProvider(FantasyProvider):
    id = "mfl"
    label = "MyFantasyLeague"
    description = "Official JSON API — open for public leagues; optional API Key for private leagues."
    requires_season = True
    auth_fields = [
        {"key": "mfl_api_key", "label": "MFL API Key (private leagues)", "secret": True, "required": False},
    ]

    def _validate_league_id(self, league_id: str) -> str:
        cleaned = (league_id or "").strip()
        if not re.fullmatch(r"\d+", cleaned):
            raise SleeperAPIError("Invalid MFL league_id; expected a numeric league ID", 400)
        return cleaned

    def _export(
        self,
        export_type: str,
        league_id: str,
        season: int,
        auth: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        lid = self._validate_league_id(league_id)
        params: dict[str, Any] = {"TYPE": export_type, "L": lid, "JSON": 1}
        if extra:
            params.update(extra)
        if auth and auth.get("mfl_api_key"):
            params["APIKEY"] = auth["mfl_api_key"].strip()
        data = provider_get_json(
            f"{MFL_BASE_URL}/{season}/export",
            provider_label="MyFantasyLeague",
            params=params,
        )
        if not isinstance(data, dict):
            raise SleeperAPIError("Unexpected payload from MyFantasyLeague", 502)
        if data.get("error"):
            msg = data["error"].get("$t") if isinstance(data["error"], dict) else str(data["error"])
            raise SleeperAPIError(f"MyFantasyLeague error: {msg}", 400)
        return data

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        data = self._export("league", league_id, season, auth=auth)
        league_obj = data.get("league") or {}
        franchises = _as_list((league_obj.get("franchises") or {}).get("franchise"))
        last_reg_week = int(league_obj.get("lastRegularSeasonWeek") or 14)
        end_week = int(league_obj.get("endWeek") or 17)
        summary = {
            "league_id": str(league_obj.get("id") or league_id),
            "name": league_obj.get("name") or f"MFL League {league_id}",
            "season": str(season),
            "status": "in_season",
            "sport": "nfl",
            "league_type": "redraft",
            "provider": self.id,
            "total_rosters": len(franchises),
            "avatar_url": None,
            "playoff_week_start": last_reg_week + 1,
            "playoff_teams": min(6, max(2, len(franchises) // 2)) if franchises else 4,
            "taxi_slots": int(league_obj.get("taxiSquad") or 0),
            "leg": min(18, max(1, last_reg_week)),
            "previous_league_id": None,
            "roster_positions": [],
            "nfl_state": {"week": min(18, max(1, end_week)), "season": str(season), "season_type": "regular"},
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
        league_data = self._export("league", league_id, season, auth=auth)
        standings_data = self._export("leagueStandings", league_id, season, auth=auth)
        franchise_meta = {
            _parse_fid(f.get("id")): f
            for f in _as_list(((league_data.get("league") or {}).get("franchises") or {}).get("franchise"))
            if isinstance(f, dict)
        }
        profiles: list[dict[str, Any]] = []
        for row in _as_list((standings_data.get("leagueStandings") or {}).get("franchise")):
            if not isinstance(row, dict):
                continue
            rid = _parse_fid(row.get("id"))
            meta = franchise_meta.get(rid, {})
            profiles.append({
                "roster_id": rid,
                "owner_id": str(rid),
                "team_name": meta.get("name") or f"Franchise {rid}",
                "display_name": meta.get("owner_name") or meta.get("name") or f"Owner {rid}",
                "username": meta.get("owner_name"),
                "avatar_url": meta.get("icon") or meta.get("logo"),
                "wins": int(row.get("h2hw") or 0),
                "losses": int(row.get("h2hl") or 0),
                "ties": int(row.get("h2ht") or 0),
                "fpts": round(float(row.get("pf") or 0.0), 2),
                "fpts_against": round(float(row.get("pa") or 0.0), 2),
                "waiver_position": None,
                "streak": row.get("strk"),
                "record": None,
            })
        return rank_and_index_teams(profiles)

    def _fetch_week_safe(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None
    ) -> tuple[int, list[dict[str, Any]]]:
        try:
            data = self._export("weeklyResults", league_id, season, auth=auth, extra={"W": week})
            raw_matchups = _as_list((data.get("weeklyResults") or {}).get("matchup"))
            return week, raw_matchups
        except SleeperAPIError:
            return week, []

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        _, teams_by_roster = self.get_standings(league_id, season, auth=auth)
        _, raw_matchups = self._fetch_week_safe(league_id, week, season, auth)
        matchups = []
        for idx, m in enumerate(raw_matchups, start=1):
            if not isinstance(m, dict):
                continue
            sides = []
            for f in _as_list(m.get("franchise")):
                if not isinstance(f, dict):
                    continue
                rid = _parse_fid(f.get("id"))
                team = teams_by_roster.get(rid, {})
                pts = round(float(f.get("score") or 0.0), 2)
                games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
                proj = round(team["fpts"] / games, 2) if games > 0 and team.get("fpts", 0) > 0 else None
                sides.append({
                    "roster_id": rid,
                    "matchup_id": idx,
                    "points": pts,
                    "projected_points": proj,
                    "projection_source": "team_avg" if proj is not None else None,
                    "team_name": team.get("team_name") or f"Franchise {rid}",
                    "display_name": team.get("display_name") or f"Owner {rid}",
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
            for wk, raw_matchups in executor.map(
                lambda w: self._fetch_week_safe(league_id, w, season, auth), weeks
            ):
                for idx, m in enumerate(raw_matchups, start=1):
                    if not isinstance(m, dict):
                        continue
                    for f in _as_list(m.get("franchise")):
                        if not isinstance(f, dict):
                            continue
                        weekly[wk].append({
                            "roster_id": _parse_fid(f.get("id")),
                            "matchup_id": idx,
                            "points": round(float(f.get("score") or 0.0), 2),
                        })
        return weekly
