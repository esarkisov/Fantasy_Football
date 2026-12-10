"""Static ESPN historical archive provider for Clown Football for Clowns (2013–2023)."""

# =============================================================================
# FILE OVERVIEW: backend/providers/archive.py
# =============================================================================
# Serves all 11 historical ESPN seasons (2013–2023) of Clown Football for Clowns
# (ESPN League #384444) from the static JSON file backend/data/clown_espn_archive.json.
# Because the data is pre-published as static JSON, visitors can browse:
#   - Full standings & weekly matchups for any season (2013–2023)
#   - Player season totals by position
#   - The 11-year ESPN-Era Head-to-Head Rivalry Matrix & League Awards
# without needing any ESPN login or cookies.
# =============================================================================

import json
import os
from typing import Any

import analytics
from sleeper_client import SleeperAPIError
from .base import FantasyProvider

ARCHIVE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data", "clown_espn_archive.json")
)
_ARCHIVE_CACHE: dict[str, Any] | None = None


def _load_archive() -> dict[str, Any]:
    global _ARCHIVE_CACHE
    if _ARCHIVE_CACHE is None:
        if not os.path.isfile(ARCHIVE_PATH):
            return {"league_id": "384444", "name": "Clown Football for Clowns", "seasons": {}}
        with open(ARCHIVE_PATH, "r", encoding="utf-8") as fh:
            _ARCHIVE_CACHE = json.load(fh)
    return _ARCHIVE_CACHE


def _compact_team(team: dict[str, Any] | None) -> dict[str, Any] | None:
    if not team:
        return None
    return {
        "roster_id": team.get("roster_id"),
        "owner_id": team.get("owner_id"),
        "team_name": team.get("team_name"),
        "display_name": team.get("display_name"),
        "avatar_url": team.get("avatar_url"),
        "rank": team.get("rank"),
        "final_rank": team.get("final_rank"),
        "wins": team.get("wins"),
        "losses": team.get("losses"),
        "ties": team.get("ties"),
        "fpts": team.get("fpts"),
        "fpts_against": team.get("fpts_against"),
    }


def get_archive_summary() -> dict[str, Any]:
    """Return year-by-year champions/standings summary and 2013–2023 career records."""
    archive = _load_archive()
    seasons_map = archive.get("seasons") or {}
    ordered_years = sorted(seasons_map.keys(), key=lambda y: int(y), reverse=True)

    seasons_out = []
    career: dict[str, dict[str, Any]] = {}

    for yr in ordered_years:
        entry = seasons_map[yr]
        summary = entry.get("summary") or {}
        standings = entry.get("standings") or []

        champ = next((t for t in standings if t.get("final_rank") == 1), None) or (
            standings[0] if standings else None
        )
        runner_up = next((t for t in standings if t.get("final_rank") == 2), None)
        third_place = next((t for t in standings if t.get("final_rank") == 3), None)
        reg_leader = standings[0] if standings else None
        top_scorer = max(standings, key=lambda t: t.get("fpts") or 0.0) if standings else None

        seasons_out.append({
            "league_id": "384444",
            "season": str(yr),
            "name": summary.get("name") or f"Clown Football for Clowns ({yr})",
            "status": "complete",
            "total_rosters": len(standings),
            "champion_name": champ.get("team_name") if champ else None,
            "champion": _compact_team(champ),
            "runner_up": _compact_team(runner_up),
            "third_place": _compact_team(third_place),
            "regular_season_leader": _compact_team(reg_leader),
            "top_scorer": _compact_team(top_scorer),
        })

        for t in standings:
            key = str(t.get("owner_id") or t.get("display_name") or t.get("team_name"))
            if key not in career:
                career[key] = {
                    "owner_id": t.get("owner_id"),
                    "team_name": t.get("team_name"),
                    "display_name": t.get("display_name"),
                    "avatar_url": t.get("avatar_url"),
                    "seasons_played": 0,
                    "wins": 0,
                    "losses": 0,
                    "ties": 0,
                    "fpts": 0.0,
                    "fpts_against": 0.0,
                    "championships": 0,
                    "runner_ups": 0,
                    "title_years": [],
                    "team_names": [],
                }
            row = career[key]
            row["seasons_played"] += 1
            row["wins"] += int(t.get("wins") or 0)
            row["losses"] += int(t.get("losses") or 0)
            row["ties"] += int(t.get("ties") or 0)
            row["fpts"] += float(t.get("fpts") or 0.0)
            row["fpts_against"] += float(t.get("fpts_against") or 0.0)
            if t.get("team_name") and t["team_name"] not in row["team_names"]:
                row["team_names"].append(t["team_name"])
            if t.get("final_rank") == 1:
                row["championships"] += 1
                row["title_years"].append(str(yr))
            elif t.get("final_rank") == 2:
                row["runner_ups"] += 1

    all_time = []
    for row in career.values():
        games = row["wins"] + row["losses"] + row["ties"]
        win_pct = ((row["wins"] + 0.5 * row["ties"]) / games) * 100.0 if games > 0 else 0.0
        all_time.append({
            **row,
            "fpts": round(row["fpts"], 2),
            "fpts_against": round(row["fpts_against"], 2),
            "win_pct": round(win_pct, 1),
        })
    all_time.sort(
        key=lambda x: (x["championships"], x["runner_ups"], x["wins"], x["fpts"]),
        reverse=True,
    )

    return {
        "league_id": archive.get("league_id", "384444"),
        "name": archive.get("name", "Clown Football for Clowns"),
        "available_seasons": ordered_years,
        "seasons": seasons_out,
        "all_time": all_time,
    }


class ArchiveProvider(FantasyProvider):
    id = "archive"
    label = "ESPN Archive (2013–2023)"
    description = "Published 2013–2023 historical ESPN archive for Clown Football for Clowns — no login required."
    requires_season = True
    auth_fields = []

    def _get_season_entry(self, season: int) -> dict[str, Any]:
        archive = _load_archive()
        entry = (archive.get("seasons") or {}).get(str(season))
        if not entry:
            available = ", ".join(sorted((archive.get("seasons") or {}).keys()))
            raise SleeperAPIError(
                f"Archived season {season} not found. Available seasons: {available}", 404
            )
        return entry

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        entry = self._get_season_entry(season)
        summary = dict(entry["summary"])
        raw_compat = {
            "status": "complete",
            "settings": {
                "playoff_week_start": summary.get("playoff_week_start", 14),
                "playoff_teams": summary.get("playoff_teams", 6),
                "leg": summary.get("leg", 13),
            },
        }
        return summary, raw_compat

    def get_standings(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        entry = self._get_season_entry(season)
        standings = [dict(t) for t in entry.get("standings") or []]
        by_roster = {
            int(t["roster_id"]): t for t in standings if t.get("roster_id") is not None
        }
        return standings, by_roster

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        entry = self._get_season_entry(season)
        _, teams_by_roster = self.get_standings(league_id, season)
        week_entries = (entry.get("weekly_raw") or {}).get(str(week)) or []

        grouped: dict[int, list[dict[str, Any]]] = {}
        for item in week_entries:
            rid = int(item["roster_id"])
            mid = int(item["matchup_id"])
            team = teams_by_roster.get(rid, {})
            games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
            proj = round(team["fpts"] / games, 2) if games > 0 and team.get("fpts", 0) > 0 else None
            grouped.setdefault(mid, []).append({
                "roster_id": rid,
                "matchup_id": mid,
                "points": round(float(item.get("points") or 0.0), 2),
                "projected_points": proj,
                "projection_source": "team_avg" if proj is not None else None,
                "team_name": team.get("team_name") or f"Team {rid}",
                "display_name": team.get("display_name") or f"Team {rid}",
                "avatar_url": team.get("avatar_url"),
                "rank": team.get("rank"),
                "wins": team.get("wins"),
                "losses": team.get("losses"),
                "ties": team.get("ties"),
            })

        matchups = []
        byes = []
        for mid in sorted(grouped):
            sides = grouped[mid]
            if len(sides) == 1:
                byes.append(sides[0])
            else:
                sides.sort(key=lambda s: (s["points"], s.get("projected_points") or 0.0), reverse=True)
                proj_vals = [s["projected_points"] for s in sides if s.get("projected_points") is not None]
                matchups.append({
                    "matchup_id": mid,
                    "projected_total": round(sum(proj_vals), 2) if len(proj_vals) == len(sides) else None,
                    "projected_margin": round(abs(proj_vals[0] - proj_vals[1]), 2) if len(proj_vals) >= 2 else None,
                    "teams": sides,
                })

        return {
            "league_id": str(league_id),
            "week": week,
            "matchups": matchups,
            "byes": byes,
        }

    def get_all_weekly_matchups(
        self, league_id: str, max_week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[int, list[dict[str, Any]]]:
        entry = self._get_season_entry(season)
        weekly_raw = entry.get("weekly_raw") or {}
        return {
            wk: [dict(item) for item in (weekly_raw.get(str(wk)) or [])]
            for wk in range(1, max(1, max_week) + 1)
        }

    def get_top_players(
        self,
        league_id: str,
        season: int,
        limit: int = 500,
        page: int = 1,
        position_filter: str | None = None,
    ) -> dict[str, Any]:
        entry = self._get_season_entry(season)
        summary = entry.get("summary") or {}
        raw_positions = entry.get("top_players") or []
        positions_out = []
        for group in raw_positions:
            pos = group.get("position")
            if position_filter and pos != position_filter:
                continue
            players = group.get("players") or []
            total = len(players)
            start = (page - 1) * limit
            positions_out.append({
                "position": pos,
                "total_players": total,
                "page": page,
                "total_pages": max(1, (total + limit - 1) // limit),
                "players": players[start : start + limit],
            })
        return {
            "league_id": str(league_id),
            "league_name": summary.get("name"),
            "season": str(season),
            "scope": "season",
            "week": None,
            "weeks_evaluated": summary.get("leg") or 13,
            "limit": limit,
            "page": page,
            "synced_seasons": [],
            "positions": positions_out,
        }

    def get_rivalries_and_awards(
        self, league_id: str, season: int
    ) -> dict[str, Any]:
        archive = _load_archive()
        seasons_map = archive.get("seasons") or {}
        entry = self._get_season_entry(season)
        summary = entry.get("summary") or {}
        standings = entry.get("standings") or []
        teams_by_roster = {
            int(t["roster_id"]): t for t in standings if t.get("roster_id") is not None
        }
        reg_weeks = max(1, int(summary.get("playoff_week_start") or 14) - 1)
        current_weekly = {
            int(wk): items
            for wk, items in (entry.get("weekly_raw") or {}).items()
            if 1 <= int(wk) <= reg_weeks
        }

        awards = analytics.compute_league_awards(
            standings=standings,
            weekly_data=current_weekly,
            roster_positions=[],
            players_map={},
            teams_by_roster=teams_by_roster,
            completed_weeks=reg_weeks,
        )

        # Build 11-year (2013-2023) H2H matchups across all archived seasons
        seasons_matchups: list[tuple[str, dict[int, dict[str, Any]], dict[int, list[dict[str, Any]]]]] = []
        owner_seasons_count: dict[str, int] = {}
        latest_owner_team: dict[str, dict[str, Any]] = {}

        for yr in sorted(seasons_map.keys(), key=int, reverse=True):
            s_entry = seasons_map[yr]
            s_standings = s_entry.get("standings") or []
            s_by_roster = {
                int(t["roster_id"]): t for t in s_standings if t.get("roster_id") is not None
            }
            s_weekly = {
                int(wk): items for wk, items in (s_entry.get("weekly_raw") or {}).items()
            }
            seasons_matchups.append((str(yr), s_by_roster, s_weekly))
            for t in s_standings:
                key = str(t.get("owner_id") or t["team_name"])
                owner_seasons_count[key] = owner_seasons_count.get(key, 0) + 1
                if key not in latest_owner_team:
                    latest_owner_team[key] = t

        # Include selected season's teams plus all multi-season (2+ yr) core managers
        matrix_teams: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for t in standings:
            key = str(t.get("owner_id") or t["team_name"])
            if key not in seen_keys:
                seen_keys.add(key)
                matrix_teams.append(t)
        for key, count in sorted(owner_seasons_count.items(), key=lambda kv: -kv[1]):
            if count >= 2 and key not in seen_keys:
                seen_keys.add(key)
                matrix_teams.append(latest_owner_team[key])

        h2h = analytics.compute_h2h_matrix(seasons_matchups, matrix_teams)
        return {
            "league_id": str(league_id),
            "league_name": summary.get("name"),
            "season": str(season),
            "completed_weeks": reg_weeks,
            "seasons_counted": len(seasons_matchups),
            "seasons_included": [yr for yr, _, _ in seasons_matchups],
            "awards": awards,
            "h2h": h2h,
        }
