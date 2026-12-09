"""Pure calculation helpers for lineup optimization, luck index, draft grading, and brackets."""

import math
import statistics
from typing import Any

SLOT_ELIGIBILITY: dict[str, set[str]] = {
    "QB": {"QB"},
    "RB": {"RB"},
    "WR": {"WR"},
    "TE": {"TE"},
    "K": {"K"},
    "DEF": {"DEF"},
    "DL": {"DL"},
    "LB": {"LB"},
    "DB": {"DB"},
    "FLEX": {"RB", "WR", "TE"},
    "WRRB_FLEX": {"RB", "WR"},
    "REC_FLEX": {"WR", "TE"},
    "SUPER_FLEX": {"QB", "RB", "WR", "TE"},
    "IDP_FLEX": {"DL", "LB", "DB"},
}

NON_STARTER_SLOTS = {"BN", "IR", "TAXI"}


def compute_optimal_lineup_points(
    roster_positions: list[str],
    players_points: dict[str, float],
    players_map: dict[str, dict],
) -> float:
    """Compute maximum possible starter points for a week given league roster_positions."""
    starter_slots = [
        slot for slot in (roster_positions or [])
        if slot not in NON_STARTER_SLOTS and slot in SLOT_ELIGIBILITY
    ]
    # Fill single-position slots before multi-position flex slots
    starter_slots.sort(key=lambda s: len(SLOT_ELIGIBILITY[s]))

    candidates: list[tuple[str, str, float]] = []
    for raw_pid, raw_pts in (players_points or {}).items():
        pid = str(raw_pid)
        pts = float(raw_pts or 0.0)
        pos = (players_map.get(pid) or {}).get("position") or ("DEF" if pid.isalpha() else "OTHER")
        candidates.append((pid, pos, pts))

    candidates.sort(key=lambda item: item[2], reverse=True)
    used_pids: set[str] = set()
    optimal_total = 0.0

    for slot in starter_slots:
        eligible = SLOT_ELIGIBILITY[slot]
        for pid, pos, pts in candidates:
            if pid in used_pids:
                continue
            if pos in eligible:
                used_pids.add(pid)
                optimal_total += pts
                break

    return round(optimal_total, 2)


def compute_manager_analytics(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    roster_positions: list[str],
    players_map: dict[str, dict],
    completed_weeks: int,
) -> list[dict]:
    """Compute Coach Rating (Max PF / efficiency) and All-Play Luck Index per team."""
    stats: dict[int, dict[str, Any]] = {}
    for team in standings:
        rid = team["roster_id"]
        if rid is None:
            continue
        stats[rid] = {
            "roster_id": rid,
            "team_name": team["team_name"],
            "display_name": team["display_name"],
            "avatar_url": team["avatar_url"],
            "rank": team["rank"],
            "actual_wins": team["wins"],
            "actual_losses": team["losses"],
            "actual_ties": team["ties"],
            "actual_points": 0.0,
            "optimal_points": 0.0,
            "all_play_wins": 0.0,
            "all_play_losses": 0.0,
            "all_play_ties": 0.0,
            "weeks_counted": 0,
        }

    for week in range(1, completed_weeks + 1):
        entries = weekly_data.get(week, [])
        week_scores: list[tuple[int, float]] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid not in stats:
                continue
            players_points = entry.get("players_points") or {}
            starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
            actual_wk = sum(float(players_points.get(pid) or 0.0) for pid in starters)
            if actual_wk == 0.0 and entry.get("points"):
                actual_wk = float(entry.get("points") or 0.0)

            optimal_wk = compute_optimal_lineup_points(roster_positions, players_points, players_map)
            if optimal_wk < actual_wk:
                optimal_wk = actual_wk

            stats[rid]["actual_points"] += actual_wk
            stats[rid]["optimal_points"] += optimal_wk
            stats[rid]["weeks_counted"] += 1
            week_scores.append((rid, actual_wk))

        for rid_a, score_a in week_scores:
            for rid_b, score_b in week_scores:
                if rid_a == rid_b:
                    continue
                if score_a > score_b:
                    stats[rid_a]["all_play_wins"] += 1.0
                elif score_a < score_b:
                    stats[rid_a]["all_play_losses"] += 1.0
                else:
                    stats[rid_a]["all_play_ties"] += 1.0

    results = []
    for rid, item in stats.items():
        actual_pts = round(item["actual_points"], 2)
        optimal_pts = round(item["optimal_points"], 2)
        bench_pts = round(max(0.0, optimal_pts - actual_pts), 2)
        efficiency = round((actual_pts / optimal_pts) * 100.0, 1) if optimal_pts > 0 else 0.0

        total_ap = item["all_play_wins"] + item["all_play_losses"] + item["all_play_ties"]
        ap_win_pct = (
            ((item["all_play_wins"] + 0.5 * item["all_play_ties"]) / total_ap) * 100.0
            if total_ap > 0
            else 0.0
        )
        expected_wins = (ap_win_pct / 100.0) * item["weeks_counted"]
        actual_games = item["actual_wins"] + item["actual_losses"] + item["actual_ties"]
        actual_win_pct = (
            ((item["actual_wins"] + 0.5 * item["actual_ties"]) / actual_games) * 100.0
            if actual_games > 0
            else 0.0
        )
        luck_wins = round((item["actual_wins"] + 0.5 * item["actual_ties"]) - expected_wins, 2)

        results.append({
            "roster_id": rid,
            "team_name": item["team_name"],
            "display_name": item["display_name"],
            "avatar_url": item["avatar_url"],
            "rank": item["rank"],
            "actual_wins": item["actual_wins"],
            "actual_losses": item["actual_losses"],
            "actual_ties": item["actual_ties"],
            "actual_win_pct": round(actual_win_pct, 1),
            "all_play_wins": int(item["all_play_wins"]),
            "all_play_losses": int(item["all_play_losses"]),
            "all_play_ties": int(item["all_play_ties"]),
            "all_play_win_pct": round(ap_win_pct, 1),
            "expected_wins": round(expected_wins, 2),
            "luck_wins": luck_wins,
            "actual_points": actual_pts,
            "optimal_points": optimal_pts,
            "bench_points_lost": bench_pts,
            "coach_efficiency_pct": efficiency,
        })

    results.sort(key=lambda r: r["rank"])
    return results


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
                "best_pick": graded,
            }
        mgr = manager_totals[mgr_key]
        mgr["picks_count"] += 1
        mgr["total_points"] += season_pts
        mgr["total_value"] += value_score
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
        avg_val = mgr["total_value"] / mgr["picks_count"] if mgr["picks_count"] > 0 else 0.0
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



def compute_player_career_projection(
    season_weekly_rows: dict[str, list[dict[str, Any]]],
    current_season: str | None = None,
) -> dict[str, Any]:
    """Compute multi-season PPG, consistency (boom/bust/stdev), YoY trend, and weighted projection."""
    if not season_weekly_rows:
        return {
            "projected_ppg": None,
            "floor": None,
            "ceiling": None,
            "career_ppg": None,
            "career_stdev": None,
            "boom_pct": None,
            "bust_pct": None,
            "yoy_delta_pct": None,
            "seasons": [],
        }

    ordered_seasons = sorted(
        season_weekly_rows.keys(),
        key=lambda s: int(s) if str(s).isdigit() else 0,
    )

    season_summaries = []
    all_active_scores: list[float] = []

    for season in ordered_seasons:
        rows = sorted(season_weekly_rows[season], key=lambda r: r["week"])
        active = [r for r in rows if r["points"] != 0.0]
        pts_list = [r["points"] for r in active]
        if not pts_list:
            continue

        all_active_scores.extend(pts_list)
        total_pts = sum(pts_list)
        ppg = total_pts / len(pts_list)
        stdev = statistics.stdev(pts_list) if len(pts_list) >= 2 else 0.0
        boom_pct = (sum(1 for p in pts_list if p >= 20.0) / len(pts_list)) * 100.0
        bust_pct = (sum(1 for p in pts_list if p < 8.0) / len(pts_list)) * 100.0
        best_row = max(active, key=lambda r: r["points"])

        season_summaries.append({
            "season": season,
            "games": len(pts_list),
            "total_points": round(total_pts, 2),
            "ppg": round(ppg, 2),
            "stdev": round(stdev, 2),
            "boom_pct": round(boom_pct, 1),
            "bust_pct": round(bust_pct, 1),
            "best_week": best_row["week"],
            "best_week_points": round(best_row["points"], 2),
            "recent_4_ppg": round(statistics.mean(pts_list[-4:]), 2),
        })

    if not season_summaries:
        return {
            "projected_ppg": None,
            "floor": None,
            "ceiling": None,
            "career_ppg": None,
            "career_stdev": None,
            "boom_pct": None,
            "bust_pct": None,
            "yoy_delta_pct": None,
            "seasons": [],
        }

    target_season = str(current_season) if current_season else season_summaries[-1]["season"]
    current_entry = next((s for s in season_summaries if s["season"] == target_season), None)
    prior_entries = [s for s in season_summaries if s["season"] != target_season]
    prior_entry = prior_entries[-1] if prior_entries else None

    if current_entry and prior_entry:
        projected_ppg = (
            0.20 * prior_entry["ppg"]
            + 0.30 * current_entry["ppg"]
            + 0.50 * current_entry["recent_4_ppg"]
        )
        yoy_delta_pct = (
            ((current_entry["ppg"] - prior_entry["ppg"]) / prior_entry["ppg"]) * 100.0
            if prior_entry["ppg"] > 0
            else None
        )
    elif current_entry:
        projected_ppg = 0.40 * current_entry["ppg"] + 0.60 * current_entry["recent_4_ppg"]
        yoy_delta_pct = None
    else:
        latest = season_summaries[-1]
        projected_ppg = 0.65 * latest["ppg"] + 0.35 * latest["recent_4_ppg"]
        yoy_delta_pct = None

    career_ppg = statistics.mean(all_active_scores)
    career_stdev = statistics.stdev(all_active_scores) if len(all_active_scores) >= 2 else 0.0
    career_boom = (sum(1 for p in all_active_scores if p >= 20.0) / len(all_active_scores)) * 100.0
    career_bust = (sum(1 for p in all_active_scores if p < 8.0) / len(all_active_scores)) * 100.0

    floor_pts = max(0.0, projected_ppg - career_stdev)
    ceiling_pts = projected_ppg + career_stdev

    season_summaries.reverse()
    return {
        "projected_ppg": round(projected_ppg, 2),
        "floor": round(floor_pts, 2),
        "ceiling": round(ceiling_pts, 2),
        "career_ppg": round(career_ppg, 2),
        "career_stdev": round(career_stdev, 2),
        "boom_pct": round(career_boom, 1),
        "bust_pct": round(career_bust, 1),
        "yoy_delta_pct": round(yoy_delta_pct, 1) if yoy_delta_pct is not None else None,
        "seasons": season_summaries,
    }



def compute_trade_scorecard(
    weekly_transactions: dict[int, list[dict]],
    weekly_data: dict[int, list[dict]],
    players_map: dict[str, dict],
    teams_by_roster: dict[int, dict],
) -> list[dict[str, Any]]:
    """Build completed league trades and tally post-trade fantasy points scored per side."""
    # Pre-index points: (week, roster_id, player_id) -> points
    pts_lookup: dict[tuple[int, int, str], float] = {}
    all_weeks = sorted(weekly_data.keys())
    for week in all_weeks:
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid is None:
                continue
            for raw_pid, raw_pts in (entry.get("players_points") or {}).items():
                pts_lookup[(week, int(rid), str(raw_pid))] = float(raw_pts or 0.0)

    trades: list[dict[str, Any]] = []
    for week in sorted(weekly_transactions.keys(), reverse=True):
        for tx in weekly_transactions[week]:
            if not isinstance(tx, dict):
                continue
            if tx.get("type") != "trade" or tx.get("status") != "complete":
                continue

            adds = tx.get("adds") or {}
            draft_picks = tx.get("draft_picks") or []
            waiver_budget = tx.get("waiver_budget") or []
            roster_ids = [int(r) for r in (tx.get("roster_ids") or []) if r is not None]
            if not roster_ids:
                roster_ids = sorted({int(r) for r in adds.values() if r is not None})

            sides: dict[int, dict[str, Any]] = {}
            for rid in roster_ids:
                team = teams_by_roster.get(rid, {})
                sides[rid] = {
                    "roster_id": rid,
                    "team_name": team.get("team_name") or f"Team {rid}",
                    "display_name": team.get("display_name") or f"Team {rid}",
                    "avatar_url": team.get("avatar_url"),
                    "players_received": [],
                    "picks_received": [],
                    "faab_received": 0,
                    "post_trade_points": 0.0,
                }

            for raw_pid, raw_rid in adds.items():
                if raw_rid is None:
                    continue
                rid = int(raw_rid)
                if rid not in sides:
                    continue
                pid = str(raw_pid)
                meta = players_map.get(pid, {})
                post_pts = sum(
                    pts_lookup.get((w, rid, pid), 0.0)
                    for w in all_weeks
                    if w >= week
                )
                post_pts = round(post_pts, 2)
                sides[rid]["players_received"].append({
                    "player_id": pid,
                    "name": meta.get("name") or pid,
                    "position": meta.get("position") or ("DEF" if pid.isalpha() else "OTHER"),
                    "nfl_team": meta.get("team"),
                    "post_trade_points": post_pts,
                })
                sides[rid]["post_trade_points"] = round(
                    sides[rid]["post_trade_points"] + post_pts, 2
                )

            for pick in draft_picks:
                if not isinstance(pick, dict):
                    continue
                owner_id = pick.get("owner_id")
                if owner_id is not None and int(owner_id) in sides:
                    sides[int(owner_id)]["picks_received"].append({
                        "season": pick.get("season"),
                        "round": pick.get("round"),
                    })

            for faab in waiver_budget:
                if not isinstance(faab, dict):
                    continue
                receiver = faab.get("receiver")
                if receiver is not None and int(receiver) in sides:
                    sides[int(receiver)]["faab_received"] += int(faab.get("amount") or 0)

            side_list = list(sides.values())
            for side in side_list:
                side["players_received"].sort(key=lambda p: p["post_trade_points"], reverse=True)

            winner_rid = None
            if len(side_list) >= 2:
                sorted_sides = sorted(side_list, key=lambda s: s["post_trade_points"], reverse=True)
                if sorted_sides[0]["post_trade_points"] > sorted_sides[1]["post_trade_points"]:
                    winner_rid = sorted_sides[0]["roster_id"]

            trades.append({
                "transaction_id": tx.get("transaction_id"),
                "week": week,
                "created": tx.get("created"),
                "winner_roster_id": winner_rid,
                "sides": side_list,
            })

    trades.sort(key=lambda t: (t["week"], t.get("created") or 0), reverse=True)
    return trades


def compute_start_sit_advice(
    roster_positions: list[str],
    starter_ids: list[str],
    bench_ids: list[str],
    player_records: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compare projected starters vs. bench players and recommend lineup swaps."""
    active_slots = [
        slot for slot in (roster_positions or [])
        if slot not in NON_STARTER_SLOTS and slot in SLOT_ELIGIBILITY
    ]

    starters = [player_records[pid] for pid in starter_ids if pid in player_records]
    bench = [player_records[pid] for pid in bench_ids if pid in player_records]
    bench.sort(key=lambda p: p.get("projected_ppg") or 0.0, reverse=True)

    # Match each starter to its positional slot (1-to-1 with active_slots if lengths align, else by position)
    slot_for_starter: list[tuple[str, dict[str, Any]]] = []
    if len(active_slots) == len(starters):
        slot_for_starter = list(zip(active_slots, starters))
    else:
        for player in starters:
            pos = player.get("position") or "FLEX"
            slot_for_starter.append((pos if pos in SLOT_ELIGIBILITY else "FLEX", player))

    # Build recommendations: greedily match highest-projected bench upgrades against weakest eligible starter
    recommendations: list[dict[str, Any]] = []
    used_starter_ids: set[str] = set()

    for bench_player in bench:
        b_proj = bench_player.get("projected_ppg") or 0.0
        b_pos = bench_player.get("position") or "OTHER"
        best_target: tuple[str, dict[str, Any], float] | None = None

        for slot, starter in slot_for_starter:
            if starter["player_id"] in used_starter_ids:
                continue
            eligible = SLOT_ELIGIBILITY.get(slot, set())
            if b_pos not in eligible:
                continue
            s_proj = starter.get("projected_ppg") or 0.0
            delta = round(b_proj - s_proj, 2)
            if delta >= 0.5:
                if best_target is None or delta > best_target[2]:
                    best_target = (slot, starter, delta)

        if best_target is not None:
            slot, starter, delta = best_target
            used_starter_ids.add(starter["player_id"])
            recommendations.append({
                "slot": slot,
                "start_player": bench_player,
                "sit_player": starter,
                "projected_gain": delta,
            })

    return {
        "starters": starters,
        "bench": bench,
        "recommendations": recommendations,
    }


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



def compute_best_pickups(
    weekly_transactions: dict[int, list[dict]],
    weekly_data: dict[int, list[dict]],
    players_map: dict[str, dict],
    teams_by_roster: dict[int, dict],
) -> list[dict[str, Any]]:
    """Rank completed waiver and free-agent pickups by points scored for the acquiring team."""
    # Pre-index weekly points and starter status: (week, roster_id, player_id) -> (pts, is_starter)
    pts_lookup: dict[tuple[int, int, str], tuple[float, bool]] = {}
    player_season_totals: dict[str, float] = {}
    all_weeks = sorted(weekly_data.keys())

    for week in all_weeks:
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid is None:
                continue
            starters = set(str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0")
            for raw_pid, raw_pts in (entry.get("players_points") or {}).items():
                pid = str(raw_pid)
                pts = float(raw_pts or 0.0)
                pts_lookup[(week, int(rid), pid)] = (pts, pid in starters)
                player_season_totals[pid] = player_season_totals.get(pid, 0.0) + pts

    # Collect drop weeks per (roster_id, player_id) to bound each pickup stint cleanly
    drop_weeks: dict[tuple[int, str], list[int]] = {}
    for week in sorted(weekly_transactions.keys()):
        for tx in weekly_transactions[week]:
            if not isinstance(tx, dict) or tx.get("status") != "complete":
                continue
            for raw_pid, raw_rid in (tx.get("drops") or {}).items():
                if raw_rid is None:
                    continue
                drop_weeks.setdefault((int(raw_rid), str(raw_pid)), []).append(int(week))

    pickups: list[dict[str, Any]] = []
    for week in sorted(weekly_transactions.keys()):
        for tx in weekly_transactions[week]:
            if not isinstance(tx, dict) or tx.get("status") != "complete":
                continue
            tx_type = tx.get("type")
            if tx_type not in ("waiver", "free_agent"):
                continue

            waiver_bid = (tx.get("settings") or {}).get("waiver_bid")
            for raw_pid, raw_rid in (tx.get("adds") or {}).items():
                if raw_rid is None:
                    continue
                rid = int(raw_rid)
                pid = str(raw_pid)
                meta = players_map.get(pid, {})
                team = teams_by_roster.get(rid, {})

                later_drops = [dw for dw in drop_weeks.get((rid, pid), []) if dw > week]
                end_week = min(later_drops) if later_drops else (all_weeks[-1] if all_weeks else week)

                post_pts = 0.0
                starter_pts = 0.0
                weeks_held = 0
                for w in all_weeks:
                    if week <= w <= end_week and (w, rid, pid) in pts_lookup:
                        w_pts, is_starter = pts_lookup[(w, rid, pid)]
                        post_pts += w_pts
                        if is_starter:
                            starter_pts += w_pts
                        if w_pts != 0.0:
                            weeks_held += 1

                pickups.append({
                    "transaction_id": tx.get("transaction_id"),
                    "player_id": pid,
                    "name": meta.get("name") or pid,
                    "position": meta.get("position") or ("DEF" if pid.isalpha() else "OTHER"),
                    "nfl_team": meta.get("team"),
                    "type": tx_type,
                    "week": week,
                    "waiver_bid": int(waiver_bid) if waiver_bid is not None else None,
                    "roster_id": rid,
                    "team_name": team.get("team_name") or f"Team {rid}",
                    "display_name": team.get("display_name") or f"Team {rid}",
                    "avatar_url": team.get("avatar_url"),
                    "post_pickup_points": round(post_pts, 2),
                    "starter_points": round(starter_pts, 2),
                    "season_points": round(player_season_totals.get(pid, 0.0), 2),
                    "weeks_held": weeks_held,
                })

    pickups.sort(
        key=lambda p: (p["post_pickup_points"], p["starter_points"], p["season_points"]),
        reverse=True,
    )
    return [
        {"rank": idx, **item}
        for idx, item in enumerate(pickups, start=1)
    ]



def compute_dynasty_overview(
    season: str,
    standings: list[dict],
    rosters_raw: list[dict],
    traded_picks: list[dict],
    players_map: dict[str, dict],
    teams_by_roster: dict[int, dict],
    include_current_year_picks: bool = False,
    rookie_rounds: int | None = None,
) -> dict[str, Any]:
    """Build future draft pick inventory, roster age/taxi profiles, and dynasty window tags."""
    base_year = int(season) if str(season).isdigit() else 2026
    start_year = base_year if include_current_year_picks else base_year + 1
    future_seasons_set = {str(start_year + offset) for offset in range(3)}
    for pick in traded_picks or []:
        if not isinstance(pick, dict):
            continue
        p_season = str(pick.get("season") or "")
        if p_season.isdigit() and int(p_season) >= start_year:
            future_seasons_set.add(p_season)
    future_seasons = sorted(future_seasons_set, key=lambda s: int(s))

    max_traded_round = max(
        (
            int(p.get("round") or 0)
            for p in (traded_picks or [])
            if isinstance(p, dict) and str(p.get("season") or "") in future_seasons_set
        ),
        default=0,
    )
    base_rounds = rookie_rounds if (rookie_rounds and 1 <= rookie_rounds <= 7) else 3
    num_rounds = max(base_rounds, min(6, max_traded_round))

    roster_ids = sorted(rid for rid in teams_by_roster.keys() if rid is not None)
    # Initialize pick ownership: (season, round, orig_roster_id) -> current_owner_roster_id
    pick_owners: dict[tuple[str, int, int], int] = {}
    for yr in future_seasons:
        for rnd in range(1, num_rounds + 1):
            for orig_rid in roster_ids:
                pick_owners[(yr, rnd, orig_rid)] = orig_rid

    for pick in traded_picks or []:
        if not isinstance(pick, dict):
            continue
        yr = str(pick.get("season") or "")
        rnd = pick.get("round")
        orig_rid = pick.get("roster_id")
        owner_id = pick.get("owner_id")
        if yr in future_seasons_set and rnd is not None and orig_rid is not None and owner_id is not None:
            key = (yr, int(rnd), int(orig_rid))
            if key in pick_owners and int(owner_id) in teams_by_roster:
                pick_owners[key] = int(owner_id)

    raw_by_roster = {
        int(r["roster_id"]): r
        for r in (rosters_raw or [])
        if isinstance(r, dict) and r.get("roster_id") is not None
    }

    total_teams = max(1, len(standings))
    baseline_picks = len(future_seasons) * num_rounds
    teams_payload = []

    for team in standings:
        rid = team.get("roster_id")
        if rid is None:
            continue
        raw = raw_by_roster.get(int(rid), {})
        starter_ids = [str(pid) for pid in (raw.get("starters") or []) if pid and pid != "0"]
        taxi_ids = [str(pid) for pid in (raw.get("taxi") or []) if pid]
        reserve_ids = [str(pid) for pid in (raw.get("reserve") or []) if pid]
        all_ids = list(dict.fromkeys(
            [str(pid) for pid in (raw.get("players") or []) if pid] + taxi_ids + reserve_ids
        ))

        ages = []
        starter_ages = []
        young_core = 0
        prime_count = 0
        veterans = 0
        starter_set = set(starter_ids)

        for pid in all_ids:
            meta = players_map.get(pid, {})
            if meta.get("position") == "DEF":
                continue
            age = meta.get("age")
            if isinstance(age, (int, float)) and age > 0:
                ages.append(float(age))
                if pid in starter_set:
                    starter_ages.append(float(age))
                if age <= 24:
                    young_core += 1
                elif age <= 27:
                    prime_count += 1
                else:
                    veterans += 1

        taxi_players = []
        for pid in taxi_ids:
            meta = players_map.get(pid, {})
            taxi_players.append({
                "player_id": pid,
                "name": meta.get("name") or pid,
                "position": meta.get("position") or "OTHER",
                "nfl_team": meta.get("team"),
                "age": meta.get("age"),
                "years_exp": meta.get("years_exp"),
            })

        avg_age = round(statistics.mean(ages), 1) if ages else None
        starter_avg_age = round(statistics.mean(starter_ages), 1) if starter_ages else None

        picks_by_season: dict[str, list[dict[str, Any]]] = {yr: [] for yr in future_seasons}
        first_rounders = 0
        second_rounders = 0
        total_future_picks = 0

        for yr in future_seasons:
            for rnd in range(1, num_rounds + 1):
                for orig_rid in roster_ids:
                    if pick_owners[(yr, rnd, orig_rid)] == int(rid):
                        orig_team = teams_by_roster.get(orig_rid, {})
                        picks_by_season[yr].append({
                            "round": rnd,
                            "original_roster_id": orig_rid,
                            "original_team_name": orig_team.get("team_name") or f"Team {orig_rid}",
                            "is_own": orig_rid == int(rid),
                        })
                        total_future_picks += 1
                        if rnd == 1:
                            first_rounders += 1
                        elif rnd == 2:
                            second_rounders += 1

        top_half = team["rank"] <= math.ceil(total_teams / 2)
        if top_half:
            window = "Win-Now Contender" if (avg_age or 26.0) >= 26.2 else "Young Contender"
        else:
            if first_rounders > len(future_seasons) or (avg_age is not None and avg_age < 25.5):
                window = "Rebuilding"
            else:
                window = "Retooling"

        teams_payload.append({
            "roster_id": rid,
            "team_name": team["team_name"],
            "display_name": team["display_name"],
            "avatar_url": team["avatar_url"],
            "rank": team["rank"],
            "wins": team["wins"],
            "losses": team["losses"],
            "ties": team["ties"],
            "fpts": team["fpts"],
            "avg_age": avg_age,
            "starter_avg_age": starter_avg_age,
            "young_core": young_core,
            "prime_count": prime_count,
            "veterans": veterans,
            "roster_size": len(all_ids),
            "taxi_players": taxi_players,
            "first_rounders": first_rounders,
            "second_rounders": second_rounders,
            "total_future_picks": total_future_picks,
            "net_pick_delta": total_future_picks - baseline_picks,
            "picks_by_season": picks_by_season,
            "window": window,
        })

    return {
        "future_seasons": future_seasons,
        "num_rounds": num_rounds,
        "teams": teams_payload,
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
