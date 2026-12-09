"""League awards, head-to-head rivalry matrix, and weekly standings progression."""

import math
from typing import Any

from .lineups import compute_optimal_lineup_points

def compute_league_awards(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    roster_positions: list[str],
    players_map: dict[str, dict],
    teams_by_roster: dict[int, dict],
    completed_weeks: int,
) -> dict[str, Any]:
    """Calculate single-week superlatives, blowouts, nail-biters, bench blunders, and win streaks."""
    highest_score: dict[str, Any] | None = None
    lowest_score: dict[str, Any] | None = None
    biggest_blowout: dict[str, Any] | None = None
    closest_matchup: dict[str, Any] | None = None
    worst_bench_blunder: dict[str, Any] | None = None

    # Track per-team weekly outcomes for longest win streak
    streak_tracker: dict[int, dict[str, Any]] = {
        team["roster_id"]: {"cur": 0, "cur_start": 1, "best": 0, "best_start": 1, "best_end": 1}
        for team in standings
        if team.get("roster_id") is not None
    }

    for week in range(1, completed_weeks + 1):
        entries = weekly_data.get(week, [])
        by_matchup: dict[int, list[tuple[int, float]]] = {}

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid not in teams_by_roster:
                continue
            team = teams_by_roster[rid]
            players_points = entry.get("players_points") or {}
            starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
            actual_wk = sum(float(players_points.get(pid) or 0.0) for pid in starters)
            if actual_wk == 0.0 and entry.get("points"):
                actual_wk = float(entry.get("points") or 0.0)
            actual_wk = round(actual_wk, 2)

            if actual_wk > 0:
                if highest_score is None or actual_wk > highest_score["points"]:
                    highest_score = {
                        "team_name": team["team_name"],
                        "display_name": team["display_name"],
                        "avatar_url": team["avatar_url"],
                        "week": week,
                        "points": actual_wk,
                    }
                if lowest_score is None or actual_wk < lowest_score["points"]:
                    lowest_score = {
                        "team_name": team["team_name"],
                        "display_name": team["display_name"],
                        "avatar_url": team["avatar_url"],
                        "week": week,
                        "points": actual_wk,
                    }

            optimal_wk = compute_optimal_lineup_points(roster_positions, players_points, players_map)
            bench_lost = round(max(0.0, optimal_wk - actual_wk), 2)
            if optimal_wk > 0 and (
                worst_bench_blunder is None or bench_lost > worst_bench_blunder["bench_points_lost"]
            ):
                worst_bench_blunder = {
                    "team_name": team["team_name"],
                    "display_name": team["display_name"],
                    "avatar_url": team["avatar_url"],
                    "week": week,
                    "actual_points": actual_wk,
                    "optimal_points": optimal_wk,
                    "bench_points_lost": bench_lost,
                }

            mid = entry.get("matchup_id")
            if mid is not None:
                by_matchup.setdefault(int(mid), []).append((rid, actual_wk))

        for pair in by_matchup.values():
            if len(pair) != 2:
                continue
            (rid_a, pts_a), (rid_b, pts_b) = pair
            if pts_a == 0.0 and pts_b == 0.0:
                continue
            if pts_a > pts_b:
                win_rid, win_pts, lose_rid, lose_pts = rid_a, pts_a, rid_b, pts_b
            elif pts_b > pts_a:
                win_rid, win_pts, lose_rid, lose_pts = rid_b, pts_b, rid_a, pts_a
            else:
                streak_tracker[rid_a]["cur"] = 0
                streak_tracker[rid_b]["cur"] = 0
                continue

            margin = round(win_pts - lose_pts, 2)
            winner = teams_by_roster[win_rid]
            loser = teams_by_roster[lose_rid]
            summary = {
                "winner_name": winner["team_name"],
                "loser_name": loser["team_name"],
                "week": week,
                "winner_points": win_pts,
                "loser_points": lose_pts,
                "margin": margin,
            }
            if biggest_blowout is None or margin > biggest_blowout["margin"]:
                biggest_blowout = summary
            if closest_matchup is None or margin < closest_matchup["margin"]:
                closest_matchup = summary

            st_win = streak_tracker[win_rid]
            if st_win["cur"] == 0:
                st_win["cur_start"] = week
            st_win["cur"] += 1
            if st_win["cur"] > st_win["best"]:
                st_win["best"] = st_win["cur"]
                st_win["best_start"] = st_win["cur_start"]
                st_win["best_end"] = week
            streak_tracker[lose_rid]["cur"] = 0

    longest_win_streak = None
    for rid, st in streak_tracker.items():
        if st["best"] <= 0:
            continue
        if longest_win_streak is None or st["best"] > longest_win_streak["streak"]:
            team = teams_by_roster[rid]
            longest_win_streak = {
                "team_name": team["team_name"],
                "display_name": team["display_name"],
                "avatar_url": team["avatar_url"],
                "streak": st["best"],
                "start_week": st["best_start"],
                "end_week": st["best_end"],
            }

    return {
        "highest_score": highest_score,
        "lowest_score": lowest_score,
        "biggest_blowout": biggest_blowout,
        "closest_matchup": closest_matchup,
        "worst_bench_blunder": worst_bench_blunder,
        "longest_win_streak": longest_win_streak,
    }


def compute_h2h_matrix(
    seasons_matchups: list[tuple[str, dict[int, dict], dict[int, list[dict]]]],
    current_standings: list[dict],
) -> dict[str, Any]:
    """Compute all-time head-to-head records and game logs across linked seasons keyed by manager owner_id."""
    managers = []
    manager_keys: set[str] = set()
    for team in current_standings:
        key = str(team.get("owner_id") or team["team_name"])
        if key in manager_keys:
            continue
        manager_keys.add(key)
        managers.append({
            "manager_key": key,
            "team_name": team["team_name"],
            "display_name": team["display_name"],
            "avatar_url": team["avatar_url"],
        })

    matrix: dict[str, dict[str, dict[str, Any]]] = {
        m["manager_key"]: {} for m in managers
    }

    for season_label, teams_by_roster, weekly_data in seasons_matchups:
        for week, entries in weekly_data.items():
            by_matchup: dict[int, list[tuple[str, float]]] = {}
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                rid = entry.get("roster_id")
                mid = entry.get("matchup_id")
                if rid is None or mid is None:
                    continue
                team = teams_by_roster.get(rid)
                if not team:
                    continue
                m_key = str(team.get("owner_id") or team["team_name"])
                if m_key not in manager_keys:
                    continue
                pts = float(entry.get("points") or 0.0)
                by_matchup.setdefault(int(mid), []).append((m_key, pts))

            for pair in by_matchup.values():
                if len(pair) != 2:
                    continue
                (key_a, pts_a), (key_b, pts_b) = pair
                if key_a == key_b or (pts_a == 0.0 and pts_b == 0.0):
                    continue

                cell_ab = matrix[key_a].setdefault(
                    key_b,
                    {"wins": 0, "losses": 0, "ties": 0, "pts_for": 0.0, "pts_against": 0.0, "games": []},
                )
                cell_ba = matrix[key_b].setdefault(
                    key_a,
                    {"wins": 0, "losses": 0, "ties": 0, "pts_for": 0.0, "pts_against": 0.0, "games": []},
                )
                cell_ab["pts_for"] = round(cell_ab["pts_for"] + pts_a, 2)
                cell_ab["pts_against"] = round(cell_ab["pts_against"] + pts_b, 2)
                cell_ba["pts_for"] = round(cell_ba["pts_for"] + pts_b, 2)
                cell_ba["pts_against"] = round(cell_ba["pts_against"] + pts_a, 2)

                if pts_a > pts_b:
                    cell_ab["wins"] += 1
                    cell_ba["losses"] += 1
                    res_a, res_b = "W", "L"
                elif pts_b > pts_a:
                    cell_ab["losses"] += 1
                    cell_ba["wins"] += 1
                    res_a, res_b = "L", "W"
                else:
                    cell_ab["ties"] += 1
                    cell_ba["ties"] += 1
                    res_a, res_b = "T", "T"

                cell_ab["games"].append({
                    "season": season_label,
                    "week": int(week),
                    "pts_for": round(pts_a, 2),
                    "pts_against": round(pts_b, 2),
                    "result": res_a,
                })
                cell_ba["games"].append({
                    "season": season_label,
                    "week": int(week),
                    "pts_for": round(pts_b, 2),
                    "pts_against": round(pts_a, 2),
                    "result": res_b,
                })

    for opps in matrix.values():
        for cell in opps.values():
            cell["games"].sort(
                key=lambda g: (int(g["season"]) if str(g["season"]).isdigit() else 0, g["week"]),
                reverse=True,
            )

    return {
        "managers": managers,
        "matrix": matrix,
    }


def compute_weekly_standings_progression(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    completed_weeks: int,
) -> list[dict[str, Any]]:
    """Build week-by-week cumulative standings, matchup results, and rank changes."""
    if not standings or completed_weeks <= 0:
        return []

    teams_meta: dict[int, dict[str, Any]] = {}
    cum_state: dict[int, dict[str, Any]] = {}
    for team in standings:
        rid = team.get("roster_id")
        if rid is None:
            continue
        teams_meta[int(rid)] = team
        cum_state[int(rid)] = {
            "wins": 0,
            "losses": 0,
            "ties": 0,
            "fpts": 0.0,
            "fpts_against": 0.0,
            "prev_rank": None,
        }

    if not cum_state:
        return []

    weeks_out: list[dict[str, Any]] = []
    for week in range(1, completed_weeks + 1):
        entries = weekly_data.get(week, [])
        scores_this_week: dict[int, float] = {}
        matchup_groups: dict[int, list[int]] = {}

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid is None or int(rid) not in cum_state:
                continue
            rid = int(rid)
            pts = float(entry.get("points") or 0.0)
            if pts == 0.0 and entry.get("players_points"):
                players_points = entry.get("players_points") or {}
                starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
                pts = sum(float(players_points.get(pid) or 0.0) for pid in starters)
            scores_this_week[rid] = pts
            mid = entry.get("matchup_id")
            if mid is not None:
                matchup_groups.setdefault(int(mid), []).append(rid)

        if not any(pts > 0 for pts in scores_this_week.values()):
            continue

        week_matchup_info: dict[int, dict[str, Any]] = {}
        for pair in matchup_groups.values():
            if len(pair) != 2:
                continue
            rid_a, rid_b = pair
            pts_a = scores_this_week.get(rid_a, 0.0)
            pts_b = scores_this_week.get(rid_b, 0.0)
            if pts_a == 0.0 and pts_b == 0.0:
                continue

            if math.isclose(pts_a, pts_b, abs_tol=1e-4):
                res_a, res_b = "T", "T"
                cum_state[rid_a]["ties"] += 1
                cum_state[rid_b]["ties"] += 1
            elif pts_a > pts_b:
                res_a, res_b = "W", "L"
                cum_state[rid_a]["wins"] += 1
                cum_state[rid_b]["losses"] += 1
            else:
                res_a, res_b = "L", "W"
                cum_state[rid_b]["wins"] += 1
                cum_state[rid_a]["losses"] += 1

            cum_state[rid_a]["fpts"] += pts_a
            cum_state[rid_a]["fpts_against"] += pts_b
            cum_state[rid_b]["fpts"] += pts_b
            cum_state[rid_b]["fpts_against"] += pts_a

            week_matchup_info[rid_a] = {
                "opponent_name": teams_meta[rid_b]["team_name"],
                "opponent_points": round(pts_b, 2),
                "week_result": res_a,
            }
            week_matchup_info[rid_b] = {
                "opponent_name": teams_meta[rid_a]["team_name"],
                "opponent_points": round(pts_a, 2),
                "week_result": res_b,
            }

        for rid, pts in scores_this_week.items():
            if rid not in week_matchup_info and pts > 0:
                cum_state[rid]["fpts"] += pts
                week_matchup_info[rid] = {
                    "opponent_name": None,
                    "opponent_points": None,
                    "week_result": "BYE",
                }

        ranked_rids = sorted(
            cum_state.keys(),
            key=lambda rid: (cum_state[rid]["wins"], cum_state[rid]["ties"], cum_state[rid]["fpts"]),
            reverse=True,
        )

        top_rid = max(scores_this_week, key=lambda rid: scores_this_week[rid]) if scores_this_week else None
        top_scorer = (
            {
                "roster_id": top_rid,
                "team_name": teams_meta[top_rid]["team_name"],
                "points": round(scores_this_week[top_rid], 2),
            }
            if top_rid is not None and scores_this_week.get(top_rid, 0.0) > 0
            else None
        )

        week_teams = []
        for idx, rid in enumerate(ranked_rids, start=1):
            st = cum_state[rid]
            meta = teams_meta[rid]
            prev_rank = st["prev_rank"]
            rank_change = (prev_rank - idx) if prev_rank is not None else 0
            m_info = week_matchup_info.get(rid, {
                "opponent_name": None,
                "opponent_points": None,
                "week_result": "BYE",
            })
            week_teams.append({
                "rank": idx,
                "prev_rank": prev_rank,
                "rank_change": rank_change,
                "roster_id": rid,
                "team_name": meta["team_name"],
                "display_name": meta["display_name"],
                "avatar_url": meta["avatar_url"],
                "week_points": round(scores_this_week.get(rid, 0.0), 2),
                "opponent_name": m_info["opponent_name"],
                "opponent_points": m_info["opponent_points"],
                "week_result": m_info["week_result"],
                "wins": st["wins"],
                "losses": st["losses"],
                "ties": st["ties"],
                "fpts": round(st["fpts"], 2),
                "fpts_against": round(st["fpts_against"], 2),
            })
            st["prev_rank"] = idx

        weeks_out.append({
            "week": week,
            "leader_name": week_teams[0]["team_name"] if week_teams else None,
            "top_scorer": top_scorer,
            "teams": week_teams,
        })

    return weeks_out
