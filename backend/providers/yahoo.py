"""Yahoo Fantasy Sports v2 API provider adapter (Bearer OAuth 2.0 token)."""

from concurrent.futures import ThreadPoolExecutor
import os
import re
from typing import Any

from sleeper_client import SleeperAPIError
from .base import FantasyProvider, provider_get_json, rank_and_index_teams

YAHOO_BASE_URL = "https://fantasysports.yahooapis.com/fantasy/v2"


def _flatten_yahoo_list(items: Any) -> dict[str, Any]:
    """Merge Yahoo's nested list-of-dicts format into a flat dict."""
    merged: dict[str, Any] = {}
    if isinstance(items, dict):
        return items
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                merged.update(item)
            elif isinstance(item, list):
                merged.update(_flatten_yahoo_list(item))
    return merged


class YahooProvider(FantasyProvider):
    id = "yahoo"
    label = "Yahoo"
    description = "Official Yahoo Fantasy API — requires a Yahoo OAuth 2.0 Bearer access token."
    requires_season = False
    auth_fields = [
        {
            "key": "yahoo_token",
            "label": "Yahoo OAuth Access Token",
            "secret": True,
            "required": True,
        }
    ]

    def _build_league_key(self, league_id: str) -> str:
        cleaned = (league_id or "").strip()
        if re.fullmatch(r"[A-Za-z0-9_]+\.l\.\d+", cleaned):
            return cleaned
        if re.fullmatch(r"\d+", cleaned):
            return f"nfl.l.{cleaned}"
        raise SleeperAPIError(
            "Invalid Yahoo league_id; expected a numeric ID (e.g. 123456) or league key (e.g. nfl.l.123456)",
            400,
        )

    def _headers(self, auth: dict[str, str] | None) -> dict[str, str]:
        token = (auth or {}).get("yahoo_token") or os.getenv("YAHOO_ACCESS_TOKEN") or ""
        token = token.strip()
        if not token:
            raise SleeperAPIError(
                "Yahoo Fantasy requires an OAuth 2.0 Bearer access token. "
                "Provide your token in the Auth panel (or set YAHOO_ACCESS_TOKEN on the server).",
                401,
            )
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def _yahoo_get(self, path: str, auth: dict[str, str] | None) -> dict[str, Any]:
        data = provider_get_json(
            f"{YAHOO_BASE_URL}/{path}",
            provider_label="Yahoo Fantasy",
            params={"format": "json"},
            headers=self._headers(auth),
        )
        if not isinstance(data, dict) or "fantasy_content" not in data:
            raise SleeperAPIError("Unexpected payload from Yahoo Fantasy API", 502)
        return data["fantasy_content"]

    def _extract_league_node(self, content: dict[str, Any]) -> tuple[dict[str, Any], list[Any]]:
        league_raw = content.get("league")
        if isinstance(league_raw, list) and league_raw:
            meta = league_raw[0] if isinstance(league_raw[0], dict) else {}
            return meta, league_raw[1:]
        if isinstance(league_raw, dict):
            return league_raw, []
        return {}, []

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        key = self._build_league_key(league_id)
        content = self._yahoo_get(f"league/{key}/settings", auth)
        meta, rest = self._extract_league_node(content)
        settings_node = {}
        for item in rest:
            if isinstance(item, dict) and "settings" in item:
                settings_node = _flatten_yahoo_list(item["settings"])
        playoff_start = int(settings_node.get("playoff_start_week") or 15)
        playoff_teams = int(settings_node.get("num_playoff_teams") or 6)
        current_week = int(meta.get("current_week") or 1)
        is_finished = bool(meta.get("is_finished"))
        summary = {
            "league_id": str(meta.get("league_key") or key),
            "name": meta.get("name") or f"Yahoo League {league_id}",
            "season": str(meta.get("season") or season),
            "status": "complete" if is_finished else "in_season",
            "sport": "nfl",
            "league_type": "redraft",
            "provider": self.id,
            "total_rosters": int(meta.get("num_teams") or 0),
            "avatar_url": meta.get("logo_url"),
            "playoff_week_start": playoff_start,
            "playoff_teams": playoff_teams,
            "taxi_slots": 0,
            "leg": min(18, max(1, current_week)),
            "previous_league_id": None,
            "roster_positions": [],
            "nfl_state": {"week": min(18, max(1, current_week)), "season": str(meta.get("season") or season), "season_type": "regular"},
        }
        raw_compat = {
            "status": summary["status"],
            "settings": {
                "playoff_week_start": playoff_start,
                "playoff_teams": playoff_teams,
                "leg": summary["leg"],
            },
        }
        return summary, raw_compat

    def get_standings(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        key = self._build_league_key(league_id)
        content = self._yahoo_get(f"league/{key}/standings", auth)
        _, rest = self._extract_league_node(content)
        teams_dict: dict[str, Any] = {}
        for item in rest:
            if isinstance(item, dict) and "standings" in item:
                st = item["standings"]
                if isinstance(st, list) and st and isinstance(st[0], dict):
                    teams_dict = st[0].get("teams") or {}

        profiles: list[dict[str, Any]] = []
        for k, entry in teams_dict.items():
            if k == "count" or not isinstance(entry, dict) or "team" not in entry:
                continue
            team_parts = entry["team"]
            info = _flatten_yahoo_list(team_parts[0] if isinstance(team_parts, list) and team_parts else {})
            extra = _flatten_yahoo_list(team_parts[1:] if isinstance(team_parts, list) else [])
            st_obj = extra.get("team_standings") or {}
            outcomes = st_obj.get("outcome_totals") or {}
            managers = info.get("managers") or []
            mgr_name = None
            if isinstance(managers, list) and managers:
                first_mgr = managers[0].get("manager") if isinstance(managers[0], dict) else {}
                if isinstance(first_mgr, dict):
                    mgr_name = first_mgr.get("nickname")
            logos = info.get("team_logos") or []
            logo_url = None
            if isinstance(logos, list) and logos and isinstance(logos[0], dict):
                logo_url = (logos[0].get("team_logo") or {}).get("url")
            rid = int(info.get("team_id") or 0)
            profiles.append({
                "roster_id": rid,
                "owner_id": str(rid),
                "team_name": info.get("name") or f"Team {rid}",
                "display_name": mgr_name or info.get("name") or f"Manager {rid}",
                "username": mgr_name,
                "avatar_url": logo_url,
                "wins": int(outcomes.get("wins") or 0),
                "losses": int(outcomes.get("losses") or 0),
                "ties": int(outcomes.get("ties") or 0),
                "fpts": round(float(st_obj.get("points_for") or 0.0), 2),
                "fpts_against": round(float(st_obj.get("points_against") or 0.0), 2),
                "waiver_position": info.get("waiver_priority"),
                "streak": None,
                "record": None,
            })
        return rank_and_index_teams(profiles)

    def _parse_scoreboard_week(self, content: dict[str, Any]) -> list[list[dict[str, Any]]]:
        _, rest = self._extract_league_node(content)
        matchups_dict: dict[str, Any] = {}
        for item in rest:
            if isinstance(item, dict) and "scoreboard" in item:
                sb = item["scoreboard"]
                if isinstance(sb, dict):
                    inner = sb.get("0") or sb
                    if isinstance(inner, dict):
                        matchups_dict = inner.get("matchups") or {}
        pairs: list[list[dict[str, Any]]] = []
        for k, entry in matchups_dict.items():
            if k == "count" or not isinstance(entry, dict) or "matchup" not in entry:
                continue
            m = entry["matchup"]
            teams_container = (m.get("0") or m).get("teams") if isinstance(m, dict) else {}
            if not isinstance(teams_container, dict):
                continue
            sides = []
            for tk, t_entry in teams_container.items():
                if tk == "count" or not isinstance(t_entry, dict) or "team" not in t_entry:
                    continue
                t_parts = t_entry["team"]
                info = _flatten_yahoo_list(t_parts[0] if isinstance(t_parts, list) and t_parts else {})
                extra = _flatten_yahoo_list(t_parts[1:] if isinstance(t_parts, list) else [])
                pts = round(float((extra.get("team_points") or {}).get("total") or 0.0), 2)
                proj_raw = (extra.get("team_projected_points") or {}).get("total")
                proj = round(float(proj_raw), 2) if proj_raw is not None else None
                sides.append({
                    "roster_id": int(info.get("team_id") or 0),
                    "team_name": info.get("name"),
                    "points": pts,
                    "projected_points": proj,
                })
            if sides:
                pairs.append(sides)
        return pairs

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        key = self._build_league_key(league_id)
        _, teams_by_roster = self.get_standings(league_id, season, auth=auth)
        content = self._yahoo_get(f"league/{key}/scoreboard;week={week}", auth)
        pairs = self._parse_scoreboard_week(content)
        matchups = []
        for idx, pair in enumerate(pairs, start=1):
            sides = []
            for s in pair:
                rid = s["roster_id"]
                team = teams_by_roster.get(rid, {})
                proj = s["projected_points"]
                if proj is None:
                    games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
                    proj = round(team["fpts"] / games, 2) if games > 0 and team.get("fpts", 0) > 0 else None
                sides.append({
                    "roster_id": rid,
                    "matchup_id": idx,
                    "points": s["points"],
                    "projected_points": proj,
                    "projection_source": "yahoo" if s["projected_points"] is not None else "team_avg",
                    "team_name": team.get("team_name") or s.get("team_name") or f"Team {rid}",
                    "display_name": team.get("display_name") or f"Team {rid}",
                    "avatar_url": team.get("avatar_url"),
                    "rank": team.get("rank"),
                    "wins": team.get("wins"),
                    "losses": team.get("losses"),
                    "ties": team.get("ties"),
                })
            if len(sides) >= 2:
                sides.sort(key=lambda x: (x["points"], x.get("projected_points") or 0.0), reverse=True)
                proj_vals = [x["projected_points"] for x in sides if x.get("projected_points") is not None]
                matchups.append({
                    "matchup_id": idx,
                    "projected_total": round(sum(proj_vals), 2) if len(proj_vals) == len(sides) else None,
                    "projected_margin": round(abs(proj_vals[0] - proj_vals[1]), 2) if len(proj_vals) >= 2 else None,
                    "teams": sides,
                })
        return {"league_id": str(key), "week": week, "matchups": matchups, "byes": []}

    def get_all_weekly_matchups(
        self, league_id: str, max_week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[int, list[dict[str, Any]]]:
        key = self._build_league_key(league_id)
        weeks = list(range(1, max(1, max_week) + 1))
        weekly: dict[int, list[dict[str, Any]]] = {w: [] for w in weeks}

        def _fetch_one(w: int) -> tuple[int, list[list[dict[str, Any]]]]:
            try:
                return w, self._parse_scoreboard_week(self._yahoo_get(f"league/{key}/scoreboard;week={w}", auth))
            except SleeperAPIError:
                return w, []

        with ThreadPoolExecutor(max_workers=4) as executor:
            for wk, pairs in executor.map(_fetch_one, weeks):
                for idx, pair in enumerate(pairs, start=1):
                    for s in pair:
                        weekly[wk].append({
                            "roster_id": s["roster_id"],
                            "matchup_id": idx,
                            "points": s["points"],
                        })
        return weekly
