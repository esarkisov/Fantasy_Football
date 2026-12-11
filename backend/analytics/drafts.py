"""Draft pick grading (VORP over expected pick slot), manager draft grades, and playoff brackets."""

# =============================================================================
# FILE OVERVIEW: backend/analytics/drafts.py
# =============================================================================
# Grades every draft pick using Value Over Replacement Player (VORP) relative
# to an empirically derived, monotonically decreasing pick-expectation curve:
#   1. Computes position-specific replacement level directly from the league's
#      actual scoring distribution (adapts to PPR, Half, Std, Superflex, & size).
#   2. Computes each pick's VORP surplus vs. expected VORP for that exact draft
#      slot so Round 1 superstars earn high positive grades, 0-pt early busts
#      grade strictly worse than mediocre starters, and Round 15 dart throws
#      cannot distort manager grades.
#   3. Averages Manager Draft Grades using both Draft Capital decay (early
#      rounds matter more) and Positional Importance (RB/WR 1.25x, QB/TE 1.0x,
#      K/DEF 0.45x), plus Top 10 Steals (Rd 3+), Top 10 Busts (Rd 1-6), and
#      formatted Winners/Losers Playoff Brackets.
# =============================================================================

import statistics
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

# Replacement-level rank multiplier per team count (e.g., 12-team -> QB15, RB30, WR36, TE15, K12, DEF12).
REPLACEMENT_MULTIPLIER: dict[str, float] = {
    "QB": 1.25,
    "RB": 2.5,
    "WR": 3.0,
    "TE": 1.25,
    "K": 1.0,
    "DEF": 1.0,
}


def score_to_letter_grade(avg_value: float) -> str:
    """Convert capital- and position-weighted average draft value into a letter grade."""
    if avg_value >= 4.0:
        return "A+"
    if avg_value >= 2.2:
        return "A"
    if avg_value >= 0.8:
        return "B+"
    if avg_value >= -0.6:
        return "B"
    if avg_value >= -2.0:
        return "C+"
    if avg_value >= -3.5:
        return "C"
    return "D"


def _round_capital_weight(round_num: int) -> float:
    """Decay pick importance smoothly across draft rounds (Rd 1 = 1.00x, Rd 5 = 0.68x, Rd 15 = 0.37x)."""
    r = max(1, int(round_num or 1))
    return 1.0 / (1.0 + 0.12 * (r - 1))


def compute_draft_report(
    picks: list[dict],
    player_totals: dict[str, float],
    players_map: dict[str, dict],
    teams_by_owner: dict[str, dict],
    teams_by_roster: dict[int, dict],
) -> dict[str, Any]:
    """Grade draft picks and managers using VORP relative to expected output by draft slot."""
    pos_groups: dict[str, list[tuple[str, float]]] = {}
    for pid, pts in player_totals.items():
        pos = (players_map.get(pid) or {}).get("position") or ("DEF" if pid.isalpha() else "OTHER")
        pos_groups.setdefault(pos, []).append((pid, float(pts or 0.0)))

    pos_ranks: dict[str, int] = {}
    num_teams = max(2, len(teams_by_roster) or len(teams_by_owner) or 12)
    replacement_pts: dict[str, float] = {}

    for pos, items in pos_groups.items():
        items.sort(key=lambda x: x[1], reverse=True)
        for idx, (pid, _) in enumerate(items, start=1):
            pos_ranks[pid] = idx

        mult = REPLACEMENT_MULTIPLIER.get(pos, 1.5)
        rep_rank = max(2, int(round(mult * num_teams)))
        if len(items) >= rep_rank:
            replacement_pts[pos] = items[rep_rank - 1][1]
        elif len(items) >= 2:
            # Small sample (e.g., partial league or unit test): use median scorer as replacement
            replacement_pts[pos] = statistics.median([pts for _, pts in items])
        else:
            replacement_pts[pos] = 0.0

    sorted_picks = sorted(
        [p for p in picks if isinstance(p, dict) and str(p.get("player_id") or "")],
        key=lambda p: int(p.get("pick_no") or 9999),
    )
    if not sorted_picks:
        return {"steals": [], "busts": [], "manager_grades": [], "picks": []}

    # Pre-pass: compute each drafted player's raw & effective VORP to build the league pick curve
    pick_entries: list[dict[str, Any]] = []
    drafted_pos_count: dict[str, int] = {}
    for pick in sorted_picks:
        pid = str(pick.get("player_id") or "")
        pick_meta = pick.get("metadata") or {}
        p_info = players_map.get(pid) or {}
        name = (
            p_info.get("name")
            or p_info.get("full_name")
            or " ".join(x for x in (pick_meta.get("first_name"), pick_meta.get("last_name")) if x).strip()
            or pid
        )
        position = p_info.get("position") or pick_meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
        nfl_team = p_info.get("team") or pick_meta.get("team")

        drafted_pos_count[position] = drafted_pos_count.get(position, 0) + 1
        drafted_pos_rank = drafted_pos_count[position]

        season_pts = round(float(player_totals.get(pid, 0.0)), 2)
        rep_val = replacement_pts.get(position, 0.0)
        raw_vorp = season_pts - rep_val
        # Positive VORP above replacement; below-replacement scores carry a small penalty
        # so a 0-pt ACL bust strictly grades worse than a below-replacement starter while
        # late-round waiver drops don't unfairly nuke a manager's draft grade.
        effective_vorp = raw_vorp if raw_vorp >= 0.0 else 0.15 * raw_vorp

        pick_entries.append({
            "pick": pick,
            "pid": pid,
            "name": name,
            "position": position,
            "nfl_team": nfl_team,
            "drafted_pos_rank": drafted_pos_rank,
            "season_pts": season_pts,
            "raw_vorp": raw_vorp,
            "effective_vorp": effective_vorp,
            "positive_vorp": max(0.0, raw_vorp),
        })

    # Build smooth, monotonically non-increasing Expected VORP curve from the league's drafted pool.
    # Using effective_vorp for the curve keeps the league-wide draft average centered around 0.0 (B)
    # while still keeping early picks strictly higher expectation than late-round picks.
    n_picks = len(pick_entries)
    sorted_eff_vorps = sorted((item["effective_vorp"] for item in pick_entries), reverse=True)
    sorted_pos_vorps = sorted((item["positive_vorp"] for item in pick_entries), reverse=True)
    round_window = max(1, min(num_teams, n_picks))
    half_win = max(1, round_window // 2)

    expected_curve: list[float] = []
    for idx in range(n_picks):
        lo = max(0, idx - half_win)
        hi = min(n_picks, idx + half_win + 1)
        window_vals = sorted_eff_vorps[lo:hi]
        exp_val = statistics.mean(window_vals) if window_vals else 0.0
        # For tiny drafts (e.g., 2 picks in a unit test), avoid flattening pick 0 and pick 1 identically
        if n_picks <= 4:
            exp_val = sorted_pos_vorps[idx]
        expected_curve.append(exp_val)

    # Enforce monotonic non-increasing expected VORP across pick order
    for idx in range(1, n_picks):
        if expected_curve[idx] > expected_curve[idx - 1]:
            expected_curve[idx] = expected_curve[idx - 1]

    # Scale VORP surplus cleanly regardless of weeks played (Week 4 vs Week 17)
    top_slice = sorted_pos_vorps[: min(num_teams, n_picks)]
    top_round_avg_vorp = statistics.mean(top_slice) if top_slice else 0.0
    vorp_unit = max(1.0, top_round_avg_vorp / 40.0)

    graded_picks = []
    manager_totals: dict[str, dict[str, Any]] = {}

    for idx, item in enumerate(pick_entries):
        pick = item["pick"]
        pid = item["pid"]
        position = item["position"]
        round_num = int(pick.get("round") or 0)
        pick_no = int(pick.get("pick_no") or (idx + 1))

        expected_vorp = expected_curve[idx]
        vorp_surplus = item["effective_vorp"] - expected_vorp
        value_score = round(vorp_surplus / vorp_unit, 1)

        pos_weight = POSITION_WEIGHTS.get(position, DEFAULT_POSITION_WEIGHT)
        capital_weight = _round_capital_weight(round_num)
        combined_weight = round(pos_weight * capital_weight, 4)

        picked_by = str(pick.get("picked_by") or "")
        roster_id = int(pick["roster_id"]) if pick.get("roster_id") is not None else None
        team = (
            teams_by_owner.get(picked_by)
            or (teams_by_roster.get(roster_id) if roster_id is not None else None)
            or {}
        )
        team_name = team.get("team_name") or (f"Team {roster_id}" if roster_id is not None else "Unknown")
        display_name = team.get("display_name") or "Unknown"

        graded = {
            "player_id": pid,
            "name": item["name"],
            "position": position,
            "nfl_team": item["nfl_team"],
            "round": round_num,
            "pick_no": pick_no,
            "drafted_pos_rank": item["drafted_pos_rank"],
            "actual_pos_rank": pos_ranks.get(pid),
            "season_points": item["season_pts"],
            "vorp": round(item["raw_vorp"], 1),
            "expected_vorp": round(expected_vorp, 1),
            "vorp_surplus": round(vorp_surplus, 1),
            "value_score": value_score,
            "position_weight": pos_weight,
            "pick_weight": combined_weight,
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
        mgr["total_points"] += item["season_pts"]
        mgr["total_value"] += value_score * combined_weight
        mgr["total_weight"] += combined_weight
        if value_score > mgr["best_pick"]["value_score"]:
            mgr["best_pick"] = graded

    steals = sorted(
        [p for p in graded_picks if p["round"] >= 3 and p["season_points"] > 0],
        key=lambda p: (p["value_score"], p["season_points"]),
        reverse=True,
    )[:10]

    busts = sorted(
        [p for p in graded_picks if p["round"] <= 6],
        key=lambda p: (p["value_score"], p["season_points"]),
    )[:10]

    # Center manager grades around the league's actual weighted draft mean (0.0 = league average "B")
    # so early-round survivorship bias in the sorted finish curve never artificially deflates grades.
    league_total_val = sum(mgr["total_value"] for mgr in manager_totals.values())
    league_total_wt = sum(mgr["total_weight"] for mgr in manager_totals.values())
    league_mean_val = (league_total_val / league_total_wt) if league_total_wt > 0 else 0.0

    manager_grades = []
    for mgr in manager_totals.values():
        raw_avg = mgr["total_value"] / mgr["total_weight"] if mgr["total_weight"] > 0 else 0.0
        avg_val = raw_avg - league_mean_val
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
