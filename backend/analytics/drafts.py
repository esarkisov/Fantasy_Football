"""Draft pick grading, manager draft grades, and playoff bracket formatting."""

# =============================================================================
# FILE OVERVIEW: backend/analytics/drafts.py
# =============================================================================
# Grades every draft pick by comparing its Drafted Positional Rank against its
# Actual Season Positional Finish, then computes position-weighted Manager
# Draft Grades (RB/WR 1.25x, QB/TE 1.0x, K/DEF 0.45x), Top 10 Steals (Rd 3+),
# Top 10 Busts (Rd 1-6), and formatted Winners/Losers Playoff Brackets.
# =============================================================================

from typing import Any

# Relative positional importance weights used when averaging Manager Draft Grades.
POSITION_WEIGHTS: dict[str, float] = {
    "RB": 1.25,
    "WR": 1.25,
    "QB": 1.0,
    "TE": 1.0,
    "K": 0.45,
    "DEF": 0.45,
}
DEFAULT_POSITION_WEIGHT = 0.75

def score_to_letter_grade(avg_value: float) -> str:
    """Convert average draft value score into a readable letter grade."""
    if avg_value >= 12:
        return "A+"
    if avg_value >= 7:
        return "A"
    if avg_value >= 3:
        return "B+"
    if avg_value >= 0:
        return "B"
    if avg_value >= -4:
        return "C+"
    if avg_value >= -8:
        return "C"
    return "D"


def compute_draft_report(
    picks: list[dict],
    player_totals: dict[str, float],
    players_map: dict[str, dict],
    teams_by_owner: dict[str, dict],
    teams_by_roster: dict[int, dict],
) -> dict[str, Any]:
    """Grade draft picks and managers by comparing draft position against season output."""
    pos_groups: dict[str, list[tuple[str, float]]] = {}
    for pid, pts in player_totals.items():
        pos = (players_map.get(pid) or {}).get("position") or ("DEF" if pid.isalpha() else "OTHER")
        pos_groups.setdefault(pos, []).append((pid, pts))

    pos_ranks: dict[str, int] = {}
    for pos, items in pos_groups.items():
        items.sort(key=lambda x: x[1], reverse=True)
        for idx, (pid, _) in enumerate(items, start=1):
            pos_ranks[pid] = idx

    # Track how many players of each position were drafted before each pick (expected pos rank)
    drafted_pos_count: dict[str, int] = {}
    sorted_picks = sorted(
        [p for p in picks if isinstance(p, dict)],
        key=lambda p: int(p.get("pick_no") or 9999),
    )

    graded_picks = []
    manager_totals: dict[str, dict[str, Any]] = {}

    for pick in sorted_picks:
        pid = str(pick.get("player_id") or "")
        if not pid:
            continue
        pick_meta = pick.get("metadata") or {}
        p_info = players_map.get(pid) or {}
        name = (
            p_info.get("name")
            or " ".join(x for x in (pick_meta.get("first_name"), pick_meta.get("last_name")) if x).strip()
            or pid
        )
        position = p_info.get("position") or pick_meta.get("position") or "OTHER"
        nfl_team = p_info.get("team") or pick_meta.get("team")

        drafted_pos_count[position] = drafted_pos_count.get(position, 0) + 1
        drafted_pos_rank = drafted_pos_count[position]

        season_pts = round(float(player_totals.get(pid, 0.0)), 2)
        actual_pos_rank = pos_ranks.get(pid, drafted_pos_rank + 15)
        value_score = round(float(drafted_pos_rank - actual_pos_rank), 1)
        pos_weight = POSITION_WEIGHTS.get(position, DEFAULT_POSITION_WEIGHT)

        picked_by = str(pick.get("picked_by") or "")
        roster_id = int(pick["roster_id"]) if pick.get("roster_id") is not None else None
        team = teams_by_owner.get(picked_by) or (teams_by_roster.get(roster_id) if roster_id is not None else None) or {}
        team_name = team.get("team_name") or (f"Team {roster_id}" if roster_id is not None else "Unknown")
        display_name = team.get("display_name") or "Unknown"

        graded = {
            "player_id": pid,
            "name": name,
            "position": position,
            "nfl_team": nfl_team,
            "round": int(pick.get("round") or 0),
            "pick_no": int(pick.get("pick_no") or 0),
            "drafted_pos_rank": drafted_pos_rank,
            "actual_pos_rank": actual_pos_rank if pid in pos_ranks else None,
            "season_points": season_pts,
            "value_score": value_score,
            "position_weight": pos_weight,
            "owner_id": team.get("owner_id"),
            "team_name": team_name,
            "display_name": display_name,
            "avatar_url": team.get("avatar_url"),
        }
        graded_picks.append(graded)

        mgr_key = str(team.get("owner_id") or (roster_id if roster_id is not None else team_name))
        if mgr_key not in manager_totals:
            manager_totals[mgr_key] = {
                "owner_id": team.get("owner_id"),
                "team_name": team_name,
                "display_name": display_name,
                "avatar_url": team.get("avatar_url"),
                "picks_count": 0,
                "total_points": 0.0,
                "total_value": 0.0,
                "total_weight": 0.0,
                "best_pick": graded,
            }
        mgr = manager_totals[mgr_key]
        mgr["picks_count"] += 1
        mgr["total_points"] += season_pts
        mgr["total_value"] += value_score * pos_weight
        mgr["total_weight"] += pos_weight
        if value_score > mgr["best_pick"]["value_score"]:
            mgr["best_pick"] = graded

    steals = sorted(
        [p for p in graded_picks if p["round"] >= 3 and p["season_points"] > 0],
        key=lambda p: (p["value_score"], p["season_points"]),
        reverse=True,
    )[:10]

    busts = sorted(
        [p for p in graded_picks if p["round"] <= 6],
        key=lambda p: (p["value_score"], -p["season_points"]),
    )[:10]

    manager_grades = []
    for mgr in manager_totals.values():
        avg_val = mgr["total_value"] / mgr["total_weight"] if mgr["total_weight"] > 0 else 0.0
        manager_grades.append({
            "owner_id": mgr.get("owner_id"),
            "team_name": mgr["team_name"],
            "display_name": mgr["display_name"],
            "avatar_url": mgr["avatar_url"],
            "picks_count": mgr["picks_count"],
            "total_points": round(mgr["total_points"], 2),
            "avg_value": round(avg_val, 1),
            "grade": score_to_letter_grade(avg_val),
            "best_pick": {
                "name": mgr["best_pick"]["name"],
                "round": mgr["best_pick"]["round"],
                "season_points": mgr["best_pick"]["season_points"],
            },
        })
    manager_grades.sort(key=lambda m: (m["avg_value"], m["total_points"]), reverse=True)

    return {
        "steals": steals,
        "busts": busts,
        "manager_grades": manager_grades,
        "picks": graded_picks,
    }


def format_bracket_rounds(
    raw_nodes: list[dict],
    teams_by_roster: dict[int, dict],
) -> list[dict]:
    """Group Sleeper bracket nodes by round and enrich team slots."""
    rounds_map: dict[int, list[dict]] = {}

    def _team_info(rid: Any) -> dict | None:
        if rid is None or not isinstance(rid, int):
            return None
        team = teams_by_roster.get(rid, {})
        return {
            "roster_id": rid,
            "team_name": team.get("team_name") or f"Team {rid}",
            "display_name": team.get("display_name") or f"Team {rid}",
            "avatar_url": team.get("avatar_url"),
            "rank": team.get("rank"),
        }

    for node in raw_nodes or []:
        if not isinstance(node, dict):
            continue
        rnd = int(node.get("r") or 1)
        rounds_map.setdefault(rnd, []).append({
            "round": rnd,
            "match_id": node.get("m"),
            "team1": _team_info(node.get("t1")),
            "team2": _team_info(node.get("t2")),
            "t1_from": node.get("t1_from"),
            "t2_from": node.get("t2_from"),
            "winner_roster_id": node.get("w"),
            "loser_roster_id": node.get("l"),
            "place": node.get("p"),
        })

    return [
        {
            "round": rnd,
            "matches": sorted(rounds_map[rnd], key=lambda m: m.get("match_id") or 0),
        }
        for rnd in sorted(rounds_map)
    ]
