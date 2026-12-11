"""Tuesday League Recap / Weekly Newsletter generator.

Synthesizes a league's completed week into a ready-to-share Tuesday morning
recap (both structured JSON for UI/PNG rendering and formatted chat text for
Sleeper, Discord, and iMessage):
  - High Scorer (Weekly MVP) & Low Scorer (Toilet Bowl)
  - Closest Nail-Biter & Biggest Blowout
  - Bench Blunder of the Week (most optimal lineup points left on bench)
  - Standings Risers & Fallers (week-over-week movement)
  - Next Week's Game of the Week (highest combined record / stakes)
"""

# =============================================================================
# FILE OVERVIEW: backend/analytics/recap.py
# =============================================================================
# Builds a zero-latency, deterministic "Tuesday League Recap" for any completed
# regular-season week so commissioners and league mates can copy/paste or
# download a graphic card straight into Sleeper chat or iMessage.
# =============================================================================

from __future__ import annotations

import math
from typing import Any

from .lineups import compute_optimal_lineup_points


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _extract_week_games(
    week_entries: list[dict],
    teams_by_roster: dict[int, dict],
) -> list[dict]:
    """Pair raw Sleeper matchup entries for a week into structured games."""
    grouped: dict[int, list[dict]] = {}
    for entry in week_entries or []:
        if not isinstance(entry, dict):
            continue
        rid = entry.get("roster_id")
        mid = entry.get("matchup_id")
        if rid in teams_by_roster and mid is not None:
            grouped.setdefault(int(mid), []).append(entry)

    games: list[dict] = []
    for mid, pair in sorted(grouped.items()):
        if len(pair) != 2:
            continue
        a, b = pair[0], pair[1]
        ra, rb = a["roster_id"], b["roster_id"]
        pa = round(_safe_float(a.get("points"), 0.0), 2)
        pb = round(_safe_float(b.get("points"), 0.0), 2)
        if pa == 0.0 and pb == 0.0:
            continue
        ta, tb = teams_by_roster[ra], teams_by_roster[rb]
        if pa >= pb:
            winner, loser = (ta, pa, a), (tb, pb, b)
        else:
            winner, loser = (tb, pb, b), (ta, pa, a)
        games.append({
            "matchup_id": mid,
            "is_tie": math.isclose(pa, pb, abs_tol=1e-4),
            "margin": round(abs(pa - pb), 2),
            "winner": {
                "roster_id": winner[0]["roster_id"],
                "team_name": winner[0]["team_name"],
                "display_name": winner[0]["display_name"],
                "avatar_url": winner[0].get("avatar_url"),
                "points": winner[1],
            },
            "loser": {
                "roster_id": loser[0]["roster_id"],
                "team_name": loser[0]["team_name"],
                "display_name": loser[0]["display_name"],
                "avatar_url": loser[0].get("avatar_url"),
                "points": loser[1],
            },
        })
    return games


def _compute_bench_blunder(
    week_entries: list[dict],
    teams_by_roster: dict[int, dict],
    players_map: dict[str, dict] | None,
    roster_positions: list[str] | None = None,
) -> dict | None:
    """Find the manager with the largest Optimal Max PF − Actual Starter PF gap (including FLEX)."""
    players_map = players_map or {}
    worst: dict | None = None

    for entry in week_entries or []:
        if not isinstance(entry, dict):
            continue
        rid = entry.get("roster_id")
        if rid not in teams_by_roster:
            continue
        starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
        pts_map = entry.get("players_points") or {}
        if not starters or not isinstance(pts_map, dict):
            continue
        starter_set = set(starters)

        actual_wk = sum(_safe_float(pts_map.get(pid), 0.0) for pid in starters)
        if actual_wk == 0.0 and entry.get("points"):
            actual_wk = _safe_float(entry.get("points"), 0.0)

        # Highlight the single biggest same-position OR FLEX bench-over-starter miss
        flex_pos = {"RB", "WR", "TE"}
        starters_by_pos: dict[str, list[tuple[str, float]]] = {}
        bench_by_pos: dict[str, list[tuple[str, float]]] = {}
        flex_starters: list[tuple[str, str, float]] = []
        flex_bench: list[tuple[str, str, float]] = []
        for pid, raw_pts in pts_map.items():
            spid = str(pid)
            pts = round(_safe_float(raw_pts, 0.0), 2)
            pos = ((players_map.get(spid) or {}).get("position") or "FLEX").upper()
            if spid in starter_set:
                starters_by_pos.setdefault(pos, []).append((spid, pts))
                if pos in flex_pos:
                    flex_starters.append((spid, pos, pts))
            else:
                bench_by_pos.setdefault(pos, []).append((spid, pts))
                if pos in flex_pos:
                    flex_bench.append((spid, pos, pts))

        best_swap = None
        fallback_wasted = 0.0
        for pos, s_list in starters_by_pos.items():
            b_list = bench_by_pos.get(pos)
            if not b_list:
                continue
            s_sorted = sorted(s_list, key=lambda item: item[1])
            b_sorted = sorted(b_list, key=lambda item: item[1], reverse=True)
            for (s_pid, s_pts), (b_pid, b_pts) in zip(s_sorted, b_sorted):
                diff = round(b_pts - s_pts, 2)
                if diff > 0:
                    fallback_wasted += diff
                    if best_swap is None or diff > best_swap["diff"]:
                        s_meta = players_map.get(s_pid) or {}
                        b_meta = players_map.get(b_pid) or {}
                        s_name = s_meta.get("name") or s_meta.get("full_name") or s_pid
                        b_name = b_meta.get("name") or b_meta.get("full_name") or b_pid
                        best_swap = {
                            "position": pos,
                            "benched_name": b_name,
                            "benched_pts": b_pts,
                            "started_name": s_name,
                            "started_pts": s_pts,
                            "diff": diff,
                        }

        # Check cross-position FLEX upgrade (e.g. benched RB over started WR in FLEX)
        if flex_starters and flex_bench:
            low_s = min(flex_starters, key=lambda x: x[2])
            hi_b = max(flex_bench, key=lambda x: x[2])
            f_diff = round(hi_b[2] - low_s[2], 2)
            if f_diff > 0 and (best_swap is None or f_diff > best_swap["diff"]):
                s_meta = players_map.get(low_s[0]) or {}
                b_meta = players_map.get(hi_b[0]) or {}
                best_swap = {
                    "position": "FLEX",
                    "benched_name": b_meta.get("name") or b_meta.get("full_name") or hi_b[0],
                    "benched_pts": hi_b[2],
                    "started_name": s_meta.get("name") or s_meta.get("full_name") or low_s[0],
                    "started_pts": low_s[2],
                    "diff": f_diff,
                }

        if roster_positions:
            optimal_wk = compute_optimal_lineup_points(roster_positions, pts_map, players_map)
            total_wasted = round(max(0.0, optimal_wk - actual_wk), 2)
        else:
            total_wasted = round(fallback_wasted, 2)

        if total_wasted > 0 and (worst is None or total_wasted > worst["points_wasted"]):
            team = teams_by_roster[rid]
            worst = {
                "roster_id": rid,
                "team_name": team["team_name"],
                "display_name": team["display_name"],
                "avatar_url": team.get("avatar_url"),
                "points_wasted": total_wasted,
                "worst_swap": best_swap,
            }

    return worst


def _compute_rank_movers(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    week: int,
) -> tuple[dict | None, dict | None]:
    """Compare standings rank after `week - 1` vs. after `week` to find biggest riser/faller."""
    if week <= 1 or not standings:
        return None, None

    rids = [t["roster_id"] for t in standings if t.get("roster_id") is not None]
    teams_by_id = {t["roster_id"]: t for t in standings if t.get("roster_id") is not None}

    def _ranks_through(limit: int) -> dict[int, int]:
        wins = {rid: 0 for rid in rids}
        ties = {rid: 0 for rid in rids}
        fpts = {rid: 0.0 for rid in rids}
        for wk in range(1, limit + 1):
            grouped: dict[int, list[dict]] = {}
            for entry in weekly_data.get(wk, []):
                if not isinstance(entry, dict):
                    continue
                rid = entry.get("roster_id")
                mid = entry.get("matchup_id")
                if rid in wins and mid is not None:
                    grouped.setdefault(int(mid), []).append(entry)
            for pair in grouped.values():
                if len(pair) != 2:
                    continue
                ra, rb = pair[0]["roster_id"], pair[1]["roster_id"]
                pa = _safe_float(pair[0].get("points"), 0.0)
                pb = _safe_float(pair[1].get("points"), 0.0)
                if pa == 0.0 and pb == 0.0:
                    continue
                fpts[ra] += pa
                fpts[rb] += pb
                if math.isclose(pa, pb, abs_tol=1e-4):
                    ties[ra] += 1
                    ties[rb] += 1
                elif pa > pb:
                    wins[ra] += 1
                else:
                    wins[rb] += 1
        ordered = sorted(rids, key=lambda r: (wins[r], ties[r], fpts[r]), reverse=True)
        return {rid: idx for idx, rid in enumerate(ordered, start=1)}

    prev_ranks = _ranks_through(week - 1)
    curr_ranks = _ranks_through(week)

    riser = None
    faller = None
    for rid in rids:
        delta = prev_ranks[rid] - curr_ranks[rid]  # positive = moved UP in standings
        t = teams_by_id[rid]
        entry = {
            "roster_id": rid,
            "team_name": t["team_name"],
            "display_name": t["display_name"],
            "avatar_url": t.get("avatar_url"),
            "prev_rank": prev_ranks[rid],
            "curr_rank": curr_ranks[rid],
            "delta": delta,
        }
        if delta > 0 and (riser is None or delta > riser["delta"]):
            riser = entry
        if delta < 0 and (faller is None or delta < faller["delta"]):
            faller = entry

    return riser, faller


def _find_next_game_of_the_week(
    weekly_data: dict[int, list[dict]],
    next_week: int,
    teams_by_roster: dict[int, dict],
) -> dict | None:
    """Pick next week's marquee matchup (lowest combined rank / highest combined wins)."""
    entries = weekly_data.get(next_week) or []
    grouped: dict[int, list[int]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        rid = entry.get("roster_id")
        mid = entry.get("matchup_id")
        if rid in teams_by_roster and mid is not None:
            grouped.setdefault(int(mid), []).append(rid)

    best = None
    best_score = -1.0
    for mid, pair in grouped.items():
        if len(pair) != 2:
            continue
        ta, tb = teams_by_roster[pair[0]], teams_by_roster[pair[1]]
        rank_a, rank_b = ta.get("rank", 99), tb.get("rank", 99)
        combined_wins = (ta.get("wins") or 0) + (tb.get("wins") or 0)
        closeness_bonus = max(0, 6 - abs(rank_a - rank_b))
        score = combined_wins * 3.0 + closeness_bonus - (rank_a + rank_b) * 0.5
        if score > best_score:
            best_score = score
            best = {
                "week": next_week,
                "matchup_id": mid,
                "team_a": {
                    "roster_id": ta["roster_id"],
                    "team_name": ta["team_name"],
                    "display_name": ta["display_name"],
                    "rank": rank_a,
                    "wins": ta.get("wins", 0),
                    "losses": ta.get("losses", 0),
                    "ties": ta.get("ties", 0),
                },
                "team_b": {
                    "roster_id": tb["roster_id"],
                    "team_name": tb["team_name"],
                    "display_name": tb["display_name"],
                    "rank": rank_b,
                    "wins": tb.get("wins", 0),
                    "losses": tb.get("losses", 0),
                    "ties": tb.get("ties", 0),
                },
            }
    return best


def build_tuesday_recap(
    league_summary: dict,
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    target_week: int | None = None,
    players_map: dict[str, dict] | None = None,
    roster_positions: list[str] | None = None,
) -> dict:
    """Build structured + copy-ready Tuesday League Recap for a completed week."""
    teams_by_roster = {
        t["roster_id"]: t for t in standings if t.get("roster_id") is not None
    }
    completed_weeks_list: list[int] = []
    for wk in sorted(weekly_data.keys()):
        games = _extract_week_games(weekly_data.get(wk) or [], teams_by_roster)
        if games:
            completed_weeks_list.append(wk)

    if not completed_weeks_list:
        return {
            "league_name": league_summary.get("name"),
            "season": league_summary.get("season"),
            "available": False,
            "week": None,
            "available_weeks": [],
            "share_text": "",
        }

    week = (
        int(target_week)
        if target_week is not None and int(target_week) in completed_weeks_list
        else completed_weeks_list[-1]
    )
    week_entries = weekly_data.get(week) or []
    games = _extract_week_games(week_entries, teams_by_roster)

    # All individual team scores this week
    team_scores = []
    for g in games:
        team_scores.append(g["winner"])
        team_scores.append(g["loser"])
    team_scores.sort(key=lambda s: s["points"], reverse=True)

    high_scorer = team_scores[0] if team_scores else None
    low_scorer = team_scores[-1] if team_scores else None
    league_avg = (
        round(sum(s["points"] for s in team_scores) / len(team_scores), 2)
        if team_scores
        else 0.0
    )

    closest_game = min(games, key=lambda g: g["margin"]) if games else None
    biggest_blowout = max(games, key=lambda g: g["margin"]) if games else None
    bench_blunder = _compute_bench_blunder(
        week_entries, teams_by_roster, players_map, roster_positions=roster_positions
    )
    riser, faller = _compute_rank_movers(standings, weekly_data, week)
    game_of_next_week = _find_next_game_of_the_week(weekly_data, week + 1, teams_by_roster)

    league_name = league_summary.get("name") or "Fantasy League"
    season = league_summary.get("season") or ""

    # Compose crisp, funny copy-paste newsletter text for Sleeper / Discord / iMessage
    lines = [
        f"📰 {league_name.upper()} — WEEK {week} TUESDAY RECEIPTS ({season})",
        f"League Average: {league_avg:.1f} pts",
        "",
    ]
    if high_scorer:
        lines.append(
            f"🏆 WEEKLY MVP: {high_scorer['team_name']} ({high_scorer['points']:.1f} pts)"
        )
    if low_scorer:
        lines.append(
            f"🚽 TOILET BOWL: {low_scorer['team_name']} ({low_scorer['points']:.1f} pts)"
        )
    if closest_game:
        lines.append(
            f"😬 NAIL-BITER: {closest_game['winner']['team_name']} escaped "
            f"{closest_game['loser']['team_name']} "
            f"{closest_game['winner']['points']:.1f}–{closest_game['loser']['points']:.1f} "
            f"(by {closest_game['margin']:.1f} pts)"
        )
    if biggest_blowout and biggest_blowout != closest_game:
        lines.append(
            f"💥 BLOWOUT: {biggest_blowout['winner']['team_name']} demolished "
            f"{biggest_blowout['loser']['team_name']} "
            f"{biggest_blowout['winner']['points']:.1f}–{biggest_blowout['loser']['points']:.1f} "
            f"(+{biggest_blowout['margin']:.1f})"
        )
    if bench_blunder:
        swap = bench_blunder.get("worst_swap")
        swap_note = (
            f" — benched {swap['benched_name']} ({swap['benched_pts']:.1f}) "
            f"for {swap['started_name']} ({swap['started_pts']:.1f})"
            if swap
            else ""
        )
        lines.append(
            f"🪑 BENCH BLUNDER: {bench_blunder['team_name']} left "
            f"{bench_blunder['points_wasted']:.1f} pts on the pine{swap_note}"
        )
    if riser or faller:
        lines.append("")
        if riser:
            lines.append(
                f"📈 RISER: {riser['team_name']} (#{riser['prev_rank']} → #{riser['curr_rank']}, +{riser['delta']})"
            )
        if faller:
            lines.append(
                f"📉 FALLER: {faller['team_name']} (#{faller['prev_rank']} → #{faller['curr_rank']}, {faller['delta']})"
            )
    if game_of_next_week:
        ta, tb = game_of_next_week["team_a"], game_of_next_week["team_b"]
        lines.append("")
        lines.append(
            f"🔥 WEEK {game_of_next_week['week']} GAME OF THE WEEK: "
            f"#{ta['rank']} {ta['team_name']} ({ta['wins']}-{ta['losses']}) vs. "
            f"#{tb['rank']} {tb['team_name']} ({tb['wins']}-{tb['losses']})"
        )

    lines.append("")
    lines.append("SCOREBOARD:")
    for g in games:
        lines.append(
            f"• {g['winner']['team_name']} {g['winner']['points']:.1f} def. "
            f"{g['loser']['team_name']} {g['loser']['points']:.1f}"
        )

    return {
        "available": True,
        "league_name": league_name,
        "season": season,
        "week": week,
        "available_weeks": completed_weeks_list,
        "league_avg": league_avg,
        "high_scorer": high_scorer,
        "low_scorer": low_scorer,
        "closest_game": closest_game,
        "biggest_blowout": biggest_blowout,
        "bench_blunder": bench_blunder,
        "riser": riser,
        "faller": faller,
        "game_of_next_week": game_of_next_week,
        "games": games,
        "share_text": "\n".join(lines),
    }
