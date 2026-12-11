"""Multi-League "Root & Boo" Sunday Hub aggregator.

Given a Sleeper user's active NFL leagues and each league's weekly matchup
bundle (rosters, users, week matchups), aggregates:
  1. Unified Multi-League Scoreboard (every matchup + Empty/Injured starter alerts)
  2. ROOT FOR list (players started by the user across 1+ leagues)
  3. BOO / ROOT AGAINST list (players started by opponents across 1+ leagues)
  4. CONFLICT WATCH (players started in one league and faced in another)
"""

# =============================================================================
# FILE OVERVIEW: backend/analytics/root_and_boo.py
# =============================================================================
# Solves "Sunday app-fatigue" for managers in multiple Sleeper leagues by
# showing every active matchup, lineup health warning, and exactly which NFL
# players to cheer for or boo on RedZone in a single view.
# =============================================================================

from __future__ import annotations

import math
from typing import Any

SEVERE_INJURY_STATUSES = {"Out", "IR", "Injured Reserve", "Doubtful", "PUP", "Suspended", "Sus", "COV"}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _player_meta(pid: str, players_map: dict[str, dict]) -> dict[str, Any]:
    meta = players_map.get(pid) or {}
    pos = (meta.get("position") or ("DEF" if pid.isalpha() else "FLEX")).upper()
    name = meta.get("name") or meta.get("full_name") or pid
    nfl_team = meta.get("team") or (pid if pos == "DEF" else None)
    return {
        "player_id": pid,
        "name": name,
        "position": pos,
        "nfl_team": nfl_team,
        "injury_status": meta.get("injury_status"),
    }


def build_root_and_boo_hub(
    user: dict[str, Any],
    season: str,
    leagues_raw: list[dict[str, Any]],
    league_bundles: dict[str, dict[str, Any]],
    players_map: dict[str, dict[str, Any]] | None = None,
    requested_week: int | None = None,
    bye_teams_by_week: dict[int, set[str]] | None = None,
) -> dict[str, Any]:
    """Assemble multi-league scoreboard, starter alerts, Root For, Boo, and Conflict lists."""
    players_map = players_map or {}
    user_id = str(user.get("user_id") or "")

    scoreboard: list[dict[str, Any]] = []
    # player_id -> aggregation dict
    root_map: dict[str, dict[str, Any]] = {}
    boo_map: dict[str, dict[str, Any]] = {}

    for lg in leagues_raw or []:
        if not isinstance(lg, dict) or not lg.get("league_id"):
            continue
        lid = str(lg["league_id"])
        bundle = league_bundles.get(lid)
        if not bundle:
            continue

        rosters = bundle.get("rosters") or []
        users_list = bundle.get("users") or []
        matchups = bundle.get("matchups") or []
        week_used = int(bundle.get("week") or requested_week or 1)

        users_by_id = {
            str(u.get("user_id")): u
            for u in users_list
            if isinstance(u, dict) and u.get("user_id") is not None
        }
        rosters_by_id = {
            r.get("roster_id"): r
            for r in rosters
            if isinstance(r, dict) and r.get("roster_id") is not None
        }

        my_roster = next(
            (
                r for r in rosters
                if isinstance(r, dict)
                and (
                    str(r.get("owner_id") or "") == user_id
                    or user_id in [str(co) for co in (r.get("co_owners") or [])]
                )
            ),
            None,
        )
        if not my_roster:
            continue

        my_rid = my_roster.get("roster_id")
        my_settings = my_roster.get("settings") or {}
        my_wins = int(my_settings.get("wins") or 0)
        my_losses = int(my_settings.get("losses") or 0)
        my_ties = int(my_settings.get("ties") or 0)

        def _team_label(roster_obj: dict | None) -> tuple[str, str]:
            if not roster_obj:
                return ("Unknown Team", "")
            oid = str(roster_obj.get("owner_id") or "")
            u = users_by_id.get(oid) or {}
            umeta = u.get("metadata") or {}
            disp = u.get("display_name") or u.get("username") or f"Team {roster_obj.get('roster_id', '?')}"
            tname = umeta.get("team_name") or disp
            return (tname, disp)

        my_team_name, _ = _team_label(my_roster)

        # Find user's matchup entry and opponent entry for `week_used`
        my_entry = next(
            (m for m in matchups if isinstance(m, dict) and m.get("roster_id") == my_rid),
            None,
        )
        opp_entry = None
        if my_entry and my_entry.get("matchup_id") is not None:
            mid = my_entry.get("matchup_id")
            opp_entry = next(
                (
                    m for m in matchups
                    if isinstance(m, dict)
                    and m.get("matchup_id") == mid
                    and m.get("roster_id") != my_rid
                ),
                None,
            )

        my_starters = [
            str(pid) for pid in (
                (my_entry.get("starters") if my_entry else None)
                or my_roster.get("starters")
                or []
            )
            if pid is not None
        ]
        opp_starters = [
            str(pid) for pid in ((opp_entry.get("starters") if opp_entry else None) or [])
            if pid and str(pid) != "0"
        ]

        my_pts = round(_safe_float(my_entry.get("points") if my_entry else 0.0), 2)
        opp_pts = round(_safe_float(opp_entry.get("points") if opp_entry else 0.0), 2)
        my_pp_map = (my_entry.get("players_points") if my_entry else None) or {}
        opp_pp_map = (opp_entry.get("players_points") if opp_entry else None) or {}

        opp_roster = rosters_by_id.get(opp_entry.get("roster_id")) if opp_entry else None
        opp_team_name, opp_display_name = _team_label(opp_roster) if opp_roster else ("Bye / Open", "")

        if my_pts == 0.0 and opp_pts == 0.0:
            status = "upcoming"
        elif math.isclose(my_pts, opp_pts, abs_tol=1e-4):
            status = "tied"
        elif my_pts > opp_pts:
            status = "winning"
        else:
            status = "losing"

        # Detect starter health alerts (empty slot, BYE week, Out/IR/Doubtful/Questionable)
        week_byes = (bye_teams_by_week or {}).get(week_used, set())
        starter_alerts: list[dict[str, Any]] = []
        for spid in my_starters:
            if spid == "0" or spid == "":
                starter_alerts.append({
                    "player_id": "0",
                    "name": "Empty Starter Slot",
                    "severity": "critical",
                    "status": "EMPTY",
                })
                continue
            pinfo = _player_meta(spid, players_map)
            nfl_t = str(pinfo.get("nfl_team") or "").upper()
            inj = pinfo.get("injury_status")
            if nfl_t and nfl_t in week_byes:
                starter_alerts.append({
                    "player_id": spid,
                    "name": pinfo["name"],
                    "position": pinfo["position"],
                    "severity": "critical",
                    "status": "BYE",
                })
            elif inj in SEVERE_INJURY_STATUSES:
                starter_alerts.append({
                    "player_id": spid,
                    "name": pinfo["name"],
                    "position": pinfo["position"],
                    "severity": "critical",
                    "status": inj,
                })
            elif inj == "Questionable":
                starter_alerts.append({
                    "player_id": spid,
                    "name": pinfo["name"],
                    "position": pinfo["position"],
                    "severity": "warning",
                    "status": "Questionable",
                })

        lg_settings = lg.get("settings") or {}
        league_type = {0: "redraft", 1: "keeper", 2: "dynasty"}.get(lg_settings.get("type"), "redraft")
        lg_name = lg.get("name") or f"League {lid}"

        scoreboard.append({
            "league_id": lid,
            "league_name": lg_name,
            "league_type": league_type,
            "avatar_url": bundle.get("avatar_url"),
            "week": week_used,
            "my_roster_id": my_rid,
            "my_team_name": my_team_name,
            "record": f"{my_wins}-{my_losses}-{my_ties}" if my_ties > 0 else f"{my_wins}-{my_losses}",
            "my_points": my_pts,
            "opp_team_name": opp_team_name,
            "opp_display_name": opp_display_name,
            "opp_points": opp_pts,
            "margin": round(my_pts - opp_pts, 2),
            "status": status,
            "starter_alerts": starter_alerts,
        })

        # Accumulate Root For (my starters)
        for spid in dict.fromkeys(p for p in my_starters if p and p != "0"):
            pts = round(_safe_float(my_pp_map.get(spid), 0.0), 2)
            entry = root_map.setdefault(
                spid,
                {
                    **_player_meta(spid, players_map),
                    "leagues": [],
                    "points_list": [],
                },
            )
            entry["leagues"].append({
                "league_id": lid,
                "league_name": lg_name,
                "points": pts,
            })
            if pts > 0:
                entry["points_list"].append(pts)

        # Accumulate Boo / Root Against (opponent starters)
        for spid in dict.fromkeys(opp_starters):
            pts = round(_safe_float(opp_pp_map.get(spid), 0.0), 2)
            entry = boo_map.setdefault(
                spid,
                {
                    **_player_meta(spid, players_map),
                    "leagues": [],
                    "points_list": [],
                },
            )
            entry["leagues"].append({
                "league_id": lid,
                "league_name": lg_name,
                "opponent_team": opp_team_name,
                "points": pts,
            })
            if pts > 0:
                entry["points_list"].append(pts)

    # Identify conflicts (started in >=1 league AND faced in >=1 league)
    conflict_ids = set(root_map.keys()) & set(boo_map.keys())
    conflicts: list[dict[str, Any]] = []
    for pid in conflict_ids:
        r_entry = root_map[pid]
        b_entry = boo_map[pid]
        start_count = len(r_entry["leagues"])
        face_count = len(b_entry["leagues"])
        net = start_count - face_count
        verdict = (
            f"Net Root (+{net})" if net > 0
            else f"Net Boo ({net})" if net < 0
            else "Even Split"
        )
        conflicts.append({
            "player_id": pid,
            "name": r_entry["name"],
            "position": r_entry["position"],
            "nfl_team": r_entry["nfl_team"],
            "injury_status": r_entry["injury_status"],
            "start_count": start_count,
            "face_count": face_count,
            "net_stake": net,
            "verdict": verdict,
            "start_leagues": r_entry["leagues"],
            "face_leagues": b_entry["leagues"],
        })
    conflicts.sort(key=lambda c: (-(c["start_count"] + c["face_count"]), -abs(c["net_stake"]), c["name"]))

    def _finalize_side(side_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for pid, entry in side_map.items():
            pts_list = entry["points_list"]
            avg_pts = round(sum(pts_list) / len(pts_list), 2) if pts_list else 0.0
            out.append({
                "player_id": pid,
                "name": entry["name"],
                "position": entry["position"],
                "nfl_team": entry["nfl_team"],
                "injury_status": entry["injury_status"],
                "league_count": len(entry["leagues"]),
                "is_conflict": pid in conflict_ids,
                "avg_points": avg_pts,
                "leagues": entry["leagues"],
            })
        out.sort(key=lambda x: (-x["league_count"], -x["avg_points"], x["name"]))
        return out

    root_for = _finalize_side(root_map)
    boo_against = _finalize_side(boo_map)

    total_alerts = sum(len(s["starter_alerts"]) for s in scoreboard)
    critical_alerts = sum(
        1 for s in scoreboard for a in s["starter_alerts"] if a["severity"] == "critical"
    )

    return {
        "user": user,
        "season": season,
        "requested_week": requested_week,
        "league_count": len(scoreboard),
        "total_alerts": total_alerts,
        "critical_alerts": critical_alerts,
        "scoreboard": scoreboard,
        "root_for": root_for,
        "boo_against": boo_against,
        "conflicts": conflicts,
    }
