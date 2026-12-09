"""Trade scorecard and waiver/free-agent pickup evaluation."""

from typing import Any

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
