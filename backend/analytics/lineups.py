"""Lineup optimization, manager coach/luck analytics, and start/sit recommendations."""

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
        actual_games = item["actual_wins"] + item["actual_losses"] + item["actual_ties"]
        # Use actual_games when available so leagues with Sleeper's "Extra Game vs. Median"
        # (2 games/week) compute accurate Expected Wins and Luck instead of inflating luck.
        games_basis = actual_games if actual_games > 0 else item["weeks_counted"]
        expected_wins = (ap_win_pct / 100.0) * games_basis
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

    # Build recommendations: match bench upgrades against eligible starters using
    # Boris Chen Weekly Tiers (primary consensus signal) + weighted Projected PPG.
    recommendations: list[dict[str, Any]] = []
    used_starter_ids: set[str] = set()

    def _effective_tier(player: dict[str, Any], slot: str) -> int | None:
        if "FLEX" in slot and player.get("boris_flex_tier") is not None:
            return int(player["boris_flex_tier"])
        if player.get("boris_tier") is not None:
            return int(player["boris_tier"])
        return None

    for bench_player in bench:
        # Never recommend starting a bench player who is on BYE or ruled Out/IR
        if bench_player.get("on_bye") or bench_player.get("is_out"):
            continue
        b_proj = bench_player.get("projected_ppg") or 0.0
        b_pos = bench_player.get("position") or "OTHER"
        best_target: tuple[str, dict[str, Any], float, int | None, str, float] | None = None

        for slot, starter in slot_for_starter:
            if starter["player_id"] in used_starter_ids:
                continue
            eligible = SLOT_ELIGIBILITY.get(slot, set())
            if b_pos not in eligible:
                continue
            s_unavailable = bool(starter.get("on_bye") or starter.get("is_out"))
            s_proj = 0.0 if s_unavailable else (starter.get("projected_ppg") or 0.0)
            delta = round(b_proj - s_proj, 2)

            b_tier = _effective_tier(bench_player, slot)
            s_tier = None if s_unavailable else _effective_tier(starter, slot)
            # Lower tier number is better (Tier 1 > Tier 3); unranked starter loses to ranked bench
            tier_gain: int | None = None
            if b_tier is not None and s_tier is not None:
                tier_gain = s_tier - b_tier
            elif b_tier is not None and s_tier is None and b_tier <= 6:
                tier_gain = 1

            reason = None
            priority = 0.0
            if s_unavailable and (b_proj > 0.0 or b_tier is not None):
                reason = "bye_or_out"
                priority = 100.0 + b_proj + ((10 - b_tier) if b_tier is not None else 0)
            elif tier_gain is not None and tier_gain >= 1 and delta >= 0.5:
                reason = "tier_and_proj"
                priority = tier_gain * 5.0 + delta
            elif tier_gain is not None and tier_gain >= 1:
                reason = "boris_tier"
                priority = tier_gain * 4.0 + max(0.0, delta)
            elif delta >= 0.5 and (tier_gain is None or tier_gain >= 0):
                reason = "projected_ppg"
                priority = delta

            if reason is not None:
                if best_target is None or priority > best_target[5]:
                    best_target = (slot, starter, delta, tier_gain, reason, priority)

        if best_target is not None:
            slot, starter, delta, tier_gain, reason, _ = best_target
            used_starter_ids.add(starter["player_id"])
            recommendations.append({
                "slot": slot,
                "start_player": bench_player,
                "sit_player": starter,
                "projected_gain": delta,
                "tier_gain": tier_gain,
                "reason": reason,
            })

    recommendations.sort(
        key=lambda r: (
            1 if r.get("reason") == "bye_or_out" else 0,
            (r.get("tier_gain") or 0) * 4.0 + (r.get("projected_gain") or 0.0),
        ),
        reverse=True,
    )

    return {
        "starters": starters,
        "bench": bench,
        "recommendations": recommendations,
    }
