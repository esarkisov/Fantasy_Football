"""ESPN Fantasy Football v3 API provider adapter (public + optional espn_s2/SWID cookies)."""

import re
from typing import Any

from sleeper_client import SleeperAPIError
from .base import FantasyProvider, provider_get_json, rank_and_index_teams

ESPN_BASE_URL = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons"
ESPN_HISTORY_URL = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/leagueHistory"


class EspnProvider(FantasyProvider):
    id = "espn"
    label = "ESPN"
    description = "Public leagues work with League ID + Season; private leagues accept espn_s2 & SWID cookies."
    requires_season = True
    auth_fields = [
        {"key": "espn_s2", "label": "espn_s2 Cookie (private leagues)", "secret": True, "required": False},
        {"key": "swid", "label": "SWID Cookie (private leagues)", "secret": False, "required": False},
    ]

    def _validate_league_id(self, league_id: str) -> str:
        cleaned = (league_id or "").strip()
        if not re.fullmatch(r"\d+", cleaned):
            raise SleeperAPIError("Invalid ESPN league_id; expected a numeric league ID", 400)
        return cleaned

    def _cookies(self, auth: dict[str, str] | None) -> dict[str, str] | None:
        if not auth:
            return None
        cookies = {}
        if auth.get("espn_s2"):
            cookies["espn_s2"] = auth["espn_s2"].strip()
        if auth.get("swid"):
            swid = auth["swid"].strip()
            if swid and not swid.startswith("{"):
                swid = f"{{{swid}}}"
            cookies["SWID"] = swid
        return cookies or None

    def _fetch_league_views(
        self, league_id: str, season: int, views: list[str], auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        lid = self._validate_league_id(league_id)
        if season < 2018:
            url = f"{ESPN_HISTORY_URL}/{lid}"
            params: list[tuple[str, Any]] = [("seasonId", season), *[("view", v) for v in views]]
        else:
            url = f"{ESPN_BASE_URL}/{season}/segments/0/leagues/{lid}"
            params = [("view", v) for v in views]
        data = provider_get_json(
            url,
            provider_label="ESPN",
            params=params,
            cookies=self._cookies(auth),
        )
        if isinstance(data, list):
            data = data[0] if data and isinstance(data[0], dict) else None
        if not isinstance(data, dict):
            raise SleeperAPIError("Unexpected league payload from ESPN", 502)
        return data

    def _parse_teams(self, data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        members_by_id = {
            str(m.get("id")): m
            for m in (data.get("members") or [])
            if isinstance(m, dict) and m.get("id")
        }
        profiles: list[dict[str, Any]] = []
        for team in data.get("teams") or []:
            if not isinstance(team, dict) or team.get("id") is None:
                continue
            rid = int(team["id"])
            record = (team.get("record") or {}).get("overall") or {}
            owners = team.get("owners") or []
            primary_owner = str(owners[0]) if owners else None
            member = members_by_id.get(primary_owner, {}) if primary_owner else {}
            display_name = (
                member.get("displayName")
                or " ".join(p for p in (member.get("firstName"), member.get("lastName")) if p).strip()
                or team.get("abbrev")
                or f"Manager {rid}"
            )
            team_name = (
                team.get("name")
                or " ".join(p for p in (team.get("location"), team.get("nickname")) if p).strip()
                or display_name
            )
            profiles.append({
                "roster_id": rid,
                "owner_id": primary_owner or str(rid),
                "team_name": team_name,
                "display_name": display_name,
                "username": member.get("displayName"),
                "avatar_url": team.get("logo"),
                "wins": int(record.get("wins") or 0),
                "losses": int(record.get("losses") or 0),
                "ties": int(record.get("ties") or 0),
                "fpts": round(float(record.get("pointsFor") or 0.0), 2),
                "fpts_against": round(float(record.get("pointsAgainst") or 0.0), 2),
                "waiver_position": team.get("waiverRank"),
                "streak": record.get("streakType"),
                "record": None,
            })
        return rank_and_index_teams(profiles)

    def get_league(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        data = self._fetch_league_views(league_id, season, ["mSettings", "mTeam"], auth=auth)
        settings = data.get("settings") or {}
        schedule_settings = settings.get("scheduleSettings") or {}
        status_obj = data.get("status") or {}
        reg_weeks = int(schedule_settings.get("matchupPeriodCount") or 14)
        playoff_teams = int(schedule_settings.get("playoffTeamCount") or 4)
        current_week = int(status_obj.get("currentMatchupPeriod") or data.get("scoringPeriodId") or 1)
        is_complete = bool(status_obj.get("isActive") is False or status_obj.get("finalScoringPeriod", 18) <= current_week and status_obj.get("latestScoringPeriod", 0) >= reg_weeks + 3)

        summary = {
            "league_id": str(data.get("id") or league_id),
            "name": settings.get("name") or f"ESPN League {league_id}",
            "season": str(data.get("seasonId") or season),
            "status": "complete" if is_complete else "in_season",
            "sport": "nfl",
            "league_type": "redraft",
            "provider": self.id,
            "total_rosters": len(data.get("teams") or []),
            "avatar_url": None,
            "playoff_week_start": reg_weeks + 1,
            "playoff_teams": playoff_teams,
            "taxi_slots": 0,
            "leg": min(18, max(1, current_week)),
            "previous_league_id": None,
            "roster_positions": [],
            "nfl_state": {"week": min(18, max(1, current_week)), "season": str(season), "season_type": "regular"},
        }
        raw_compat = {
            "status": summary["status"],
            "settings": {
                "playoff_week_start": summary["playoff_week_start"],
                "playoff_teams": playoff_teams,
                "leg": summary["leg"],
            },
        }
        return summary, raw_compat

    def get_standings(
        self, league_id: str, season: int, auth: dict[str, str] | None = None
    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
        data = self._fetch_league_views(league_id, season, ["mTeam", "mStandings"], auth=auth)
        return self._parse_teams(data)

    def get_matchups(
        self, league_id: str, week: int, season: int, auth: dict[str, str] | None = None
    ) -> dict[str, Any]:
        data = self._fetch_league_views(league_id, season, ["mTeam", "mMatchup"], auth=auth)
        _, teams_by_roster = self._parse_teams(data)
        schedule = data.get("schedule") or []

        matchups = []
        byes = []
        idx = 0
        for item in schedule:
            if not isinstance(item, dict):
                continue
            if int(item.get("matchupPeriodId") or 0) != week:
                continue
            idx += 1
            sides = []
            for side_key in ("home", "away"):
                side = item.get(side_key)
                if not isinstance(side, dict) or side.get("teamId") is None:
                    continue
                rid = int(side["teamId"])
                team = teams_by_roster.get(rid, {})
                pts = round(float(side.get("totalPoints") or 0.0), 2)
                proj = side.get("totalProjectedPointsLive")
                if proj is None:
                    games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
                    proj = round(team["fpts"] / games, 2) if games > 0 and team.get("fpts", 0) > 0 else None
                else:
                    proj = round(float(proj), 2)
                sides.append({
                    "roster_id": rid,
                    "matchup_id": idx,
                    "points": pts,
                    "projected_points": proj,
                    "projection_source": "espn" if side.get("totalProjectedPointsLive") is not None else "team_avg",
                    "team_name": team.get("team_name") or f"Team {rid}",
                    "display_name": team.get("display_name") or f"Team {rid}",
                    "avatar_url": team.get("avatar_url"),
                    "rank": team.get("rank"),
                    "wins": team.get("wins"),
                    "losses": team.get("losses"),
                    "ties": team.get("ties"),
                })

            if len(sides) == 1:
                byes.append(sides[0])
            elif len(sides) >= 2:
                sides.sort(key=lambda s: (s["points"], s.get("projected_points") or 0.0), reverse=True)
                proj_vals = [s["projected_points"] for s in sides if s.get("projected_points") is not None]
                matchups.append({
                    "matchup_id": idx,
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
        data = self._fetch_league_views(league_id, season, ["mMatchup"], auth=auth)
        weekly: dict[int, list[dict[str, Any]]] = {w: [] for w in range(1, max(1, max_week) + 1)}
        counters: dict[int, int] = {}
        for item in data.get("schedule") or []:
            if not isinstance(item, dict):
                continue
            wk = int(item.get("matchupPeriodId") or 0)
            if wk < 1 or wk > max_week:
                continue
            counters[wk] = counters.get(wk, 0) + 1
            mid = counters[wk]
            for side_key in ("home", "away"):
                side = item.get(side_key)
                if not isinstance(side, dict) or side.get("teamId") is None:
                    continue
                weekly[wk].append({
                    "roster_id": int(side["teamId"]),
                    "matchup_id": mid,
                    "points": round(float(side.get("totalPoints") or 0.0), 2),
                })
        return weekly
