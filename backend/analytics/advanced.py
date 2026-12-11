"""Advanced team analytics: True Power Rankings, Positional Advantage Matrix,
Team Consistency/Volatility, and Remaining Strength of Schedule + Playoff Leverage.
"""

# =============================================================================
# FILE OVERVIEW: backend/analytics/advanced.py
# =============================================================================
# Computes 4 advanced team-level analytics modules served by GET /api/analytics:
#   1. compute_power_rankings(): 0-100 composite Power Score blending Season
#      All-Play % (40%), Last-3-Week PPG (30%), Season PPG (20%), and Actual
#      Win % (10%), with week-over-week movement vs. prior week.
#   2. compute_positional_advantage(): weekly starter points per position
#      (QB/RB/WR/TE/K/DEF) vs. league average + automatic complementary
#      Trade-Match Finder for core skill positions.
#   3. compute_consistency_profile(): median score, stdev, % weeks beating
#      weekly league median, dynamic Boom/Dud thresholds, floor/ceiling, & tier.
#   4. compute_remaining_sos_and_leverage(): upcoming opponent difficulty
#      (50% season PPG + 50% last-3-wk PPG) and conditional Monte Carlo
#      "Must-Win" playoff odds swing (Win vs. Loss) for the upcoming matchup.
# =============================================================================

import math
import random
import statistics
from typing import Any

POSITION_COLUMNS = ["QB", "RB", "WR", "TE", "K", "DEF"]
TRADE_POSITIONS = ["QB", "RB", "WR", "TE"]


def _entry_score(entry: dict) -> float:
    """Return actual starter score for a weekly matchup entry."""
    players_points = entry.get("players_points") or {}
    starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
    pts = sum(float(players_points.get(pid) or 0.0) for pid in starters)
    if pts == 0.0 and entry.get("points"):
        pts = float(entry.get("points") or 0.0)
    return round(pts, 2)


def _normalize_map(values: dict[int, float], z_clamp: float = 2.2) -> dict[int, float]:
    """Z-score normalize roster_id -> float onto [0.0, 1.0] clamped at +/- z_clamp sigma.

    Unlike min-max scaling, Z-score normalization prevents a single abandoned or
    tanking outlier team from compressing the rest of the league into a narrow band.
    """
    if not values:
        return {}
    vals = list(values.values())
    mean_v = statistics.mean(vals)
    stdev_v = statistics.pstdev(vals) if len(vals) >= 2 else 0.0
    if stdev_v < 1e-9:
        return {k: 0.5 for k in values}
    span = 2.0 * z_clamp
    return {
        k: max(0.0, min(1.0, (((v - mean_v) / stdev_v) + z_clamp) / span))
        for k, v in values.items()
    }


def estimate_team_scoring_distributions(
    teams: list[dict],
    weekly_data: dict[int, list[dict]],
    completed_weeks: int,
    regular_season_weeks: int | None = None,
    shrinkage_games: float = 3.0,
) -> tuple[dict[int, tuple[float, float]], float, float]:
    """Estimate shrunk per-team scoring (mean, stdev) using Empirical Bayes shrinkage.

    Blends each team's observed mean (80% season + 20% recent 3-wk form once >=4 games)
    and volatility toward league-wide priors with prior weight `shrinkage_games` (3).
    Prevents 2-week flukes from creating 99% playoff odds early in the season while
    converging cleanly to true team performance late in the season.
    """
    roster_ids = [t["roster_id"] for t in teams if t.get("roster_id") is not None]
    scores_by_roster: dict[int, list[float]] = {rid: [] for rid in roster_ids}
    upper_week = (
        min(completed_weeks, regular_season_weeks)
        if regular_season_weeks is not None
        else completed_weeks
    )

    for week in range(1, max(0, upper_week) + 1):
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid in scores_by_roster:
                pts = _entry_score(entry)
                if pts > 0:
                    scores_by_roster[rid].append(pts)

    all_scores = [pts for scores in scores_by_roster.values() for pts in scores]
    league_mean = statistics.mean(all_scores) if all_scores else 110.0
    league_stdev = statistics.stdev(all_scores) if len(all_scores) >= 2 else 20.0

    team_stats: dict[int, tuple[float, float]] = {}
    for team in teams:
        rid = team.get("roster_id")
        if rid is None:
            continue
        scores = scores_by_roster.get(rid, [])
        n = len(scores)
        games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)

        if n > 0:
            raw_mean = statistics.mean(scores)
            if n >= 4:
                recent_mean = statistics.mean(scores[-3:])
                blended_obs = 0.80 * raw_mean + 0.20 * recent_mean
            else:
                blended_obs = raw_mean
            w = n / (n + shrinkage_games)
            mean = w * blended_obs + (1.0 - w) * league_mean
        elif games > 0 and float(team.get("fpts") or 0.0) > 0:
            obs = float(team["fpts"]) / games
            w = games / (games + shrinkage_games)
            mean = w * obs + (1.0 - w) * league_mean
        else:
            mean = league_mean

        if n >= 2:
            raw_sd = statistics.stdev(scores)
            w = n / (n + shrinkage_games)
            stdev = max(8.0, w * raw_sd + (1.0 - w) * league_stdev)
        else:
            stdev = max(12.0, league_stdev)

        team_stats[rid] = (mean, stdev)

    return team_stats, league_mean, league_stdev


def draw_locked_matchup_scores(
    rng: random.Random,
    mean_w: float,
    stdev_w: float,
    mean_l: float,
    stdev_l: float,
) -> tuple[float, float]:
    """Sample realistic (winner_score, loser_score) conditioned on winner > loser.

    Uses rejection sampling (up to 6 draws) so an upset winner draws from its *own*
    distribution rather than inheriting the favorite's scoring mean toward tiebreaker PF.
    """
    best_w = max(0.0, rng.gauss(mean_w, stdev_w))
    best_l = max(0.0, rng.gauss(mean_l, stdev_l))
    if best_w > best_l + 1e-3:
        return best_w, best_l

    for _ in range(5):
        sw = max(0.0, rng.gauss(mean_w, stdev_w))
        sl = max(0.0, rng.gauss(mean_l, stdev_l))
        if sw > sl + 1e-3:
            return sw, sl

    # Extreme upset fallback: preserve each team's realistic midpoint around their own expectation
    mid = max(1.0, (best_w + best_l) / 2.0)
    return mid + 0.5, max(0.0, mid - 0.5)


def _collect_weekly_scores(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    max_week: int,
) -> tuple[dict[int, list[tuple[int, float]]], dict[int, list[tuple[int, float]]]]:
    """Collect per-roster weekly scores and per-week score lists for weeks 1..max_week."""
    valid_rids = {t["roster_id"] for t in standings if t.get("roster_id") is not None}
    by_roster: dict[int, list[tuple[int, float]]] = {rid: [] for rid in valid_rids}
    by_week: dict[int, list[tuple[int, float]]] = {}

    for week in range(1, max_week + 1):
        wk_list: list[tuple[int, float]] = []
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid not in valid_rids:
                continue
            pts = _entry_score(entry)
            by_roster[rid].append((week, pts))
            wk_list.append((rid, pts))
        if wk_list:
            by_week[week] = wk_list

    return by_roster, by_week


def _compute_power_snapshot(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    up_to_week: int,
) -> list[dict[str, Any]]:
    """Compute composite Power Score (0-100) through up_to_week."""
    if up_to_week <= 0 or not standings:
        return []

    by_roster, by_week = _collect_weekly_scores(standings, weekly_data, up_to_week)
    ap_wins: dict[int, float] = {rid: 0.0 for rid in by_roster}
    ap_games: dict[int, int] = {rid: 0 for rid in by_roster}
    h2h_wins: dict[int, float] = {rid: 0.0 for rid in by_roster}
    h2h_games: dict[int, int] = {rid: 0 for rid in by_roster}

    for week in range(1, up_to_week + 1):
        wk_scores = by_week.get(week, [])
        for rid_a, sa in wk_scores:
            for rid_b, sb in wk_scores:
                if rid_a == rid_b:
                    continue
                ap_games[rid_a] += 1
                if sa > sb:
                    ap_wins[rid_a] += 1.0
                elif math.isclose(sa, sb, abs_tol=1e-4):
                    ap_wins[rid_a] += 0.5

        # Track H2H win % through up_to_week so prev-week power ranks are exact
        grouped: dict[int, list[tuple[int, float]]] = {}
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in by_roster and mid is not None:
                grouped.setdefault(int(mid), []).append((rid, _entry_score(entry)))
        for pair in grouped.values():
            if len(pair) == 2:
                (ra, sa), (rb, sb) = pair
                h2h_games[ra] += 1
                h2h_games[rb] += 1
                if sa > sb:
                    h2h_wins[ra] += 1.0
                elif sb > sa:
                    h2h_wins[rb] += 1.0
                else:
                    h2h_wins[ra] += 0.5
                    h2h_wins[rb] += 0.5

    ap_pct_map: dict[int, float] = {}
    recent_ppg_map: dict[int, float] = {}
    season_ppg_map: dict[int, float] = {}
    win_pct_map: dict[int, float] = {}

    for t in standings:
        rid = t.get("roster_id")
        if rid is None or rid not in by_roster:
            continue
        scores = [pts for _, pts in by_roster[rid]]
        season_ppg = statistics.mean(scores) if scores else 0.0
        recent_scores = scores[-3:] if scores else []
        recent_ppg = statistics.mean(recent_scores) if recent_scores else season_ppg
        ap_pct = (ap_wins[rid] / ap_games[rid]) * 100.0 if ap_games[rid] > 0 else 50.0
        if h2h_games[rid] > 0:
            w_pct = (h2h_wins[rid] / h2h_games[rid]) * 100.0
        else:
            games = (t.get("wins") or 0) + (t.get("losses") or 0) + (t.get("ties") or 0)
            w_pct = (((t.get("wins") or 0) + 0.5 * (t.get("ties") or 0)) / games) * 100.0 if games > 0 else 50.0

        ap_pct_map[rid] = ap_pct
        recent_ppg_map[rid] = recent_ppg
        season_ppg_map[rid] = season_ppg
        win_pct_map[rid] = w_pct

    norm_ap = _normalize_map(ap_pct_map)
    norm_recent = _normalize_map(recent_ppg_map)
    norm_season = _normalize_map(season_ppg_map)
    norm_win = _normalize_map(win_pct_map)

    rows: list[dict[str, Any]] = []
    for t in standings:
        rid = t.get("roster_id")
        if rid is None or rid not in ap_pct_map:
            continue
        # Composite 0-100 Power Score:
        # 40% All-Play Win %, 30% Recent 3-Week Form PPG, 20% Season PPG, 10% Actual Win %
        raw_score = (
            0.40 * norm_ap[rid]
            + 0.30 * norm_recent[rid]
            + 0.20 * norm_season[rid]
            + 0.10 * norm_win[rid]
        )
        power_score = round(raw_score * 100.0, 1)
        rows.append({
            "roster_id": rid,
            "team_name": t["team_name"],
            "display_name": t["display_name"],
            "avatar_url": t["avatar_url"],
            "standings_rank": t["rank"],
            "wins": t["wins"],
            "losses": t["losses"],
            "ties": t["ties"],
            "power_score": power_score,
            "all_play_win_pct": round(ap_pct_map[rid], 1),
            "recent_ppg": round(recent_ppg_map[rid], 2),
            "season_ppg": round(season_ppg_map[rid], 2),
            "recent_trend": round(recent_ppg_map[rid] - season_ppg_map[rid], 2),
        })

    rows.sort(
        key=lambda r: (r["power_score"], r["all_play_win_pct"], r["recent_ppg"]),
        reverse=True,
    )
    for idx, row in enumerate(rows, start=1):
        row["power_rank"] = idx
    return rows


def compute_power_rankings(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    completed_weeks: int,
) -> list[dict[str, Any]]:
    """Compute True Power Rankings with week-over-week movement and standings delta."""
    current = _compute_power_snapshot(standings, weekly_data, completed_weeks)
    if not current:
        return []

    prev_ranks: dict[int, int] = {}
    if completed_weeks >= 2:
        prev = _compute_power_snapshot(standings, weekly_data, completed_weeks - 1)
        prev_ranks = {r["roster_id"]: r["power_rank"] for r in prev}

    for row in current:
        rid = row["roster_id"]
        prev_r = prev_ranks.get(rid)
        row["prev_power_rank"] = prev_r
        row["rank_delta"] = (prev_r - row["power_rank"]) if prev_r is not None else 0
        # Positive means team is stronger in Power Rankings than their actual standings rank
        row["rank_vs_standings"] = row["standings_rank"] - row["power_rank"]

    return current


def compute_positional_advantage(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    players_map: dict[str, dict],
    completed_weeks: int,
) -> dict[str, Any]:
    """Compute starter PPG by position vs. league average and auto-detect trade matches."""
    if completed_weeks <= 0 or not standings or not players_map:
        return {"available": False, "positions": [], "league_avg": {}, "teams": [], "trade_matches": []}

    valid_rids = {t["roster_id"] for t in standings if t.get("roster_id") is not None}
    pos_totals: dict[int, dict[str, float]] = {rid: {p: 0.0 for p in POSITION_COLUMNS} for rid in valid_rids}
    pos_starts: dict[int, dict[str, int]] = {rid: {p: 0 for p in POSITION_COLUMNS} for rid in valid_rids}
    weeks_seen: dict[int, int] = {rid: 0 for rid in valid_rids}
    active_positions_seen: set[str] = set()

    for week in range(1, completed_weeks + 1):
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid not in valid_rids:
                continue
            starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
            players_points = entry.get("players_points") or {}
            if not starters or not players_points:
                continue
            weeks_seen[rid] += 1
            for pid in starters:
                pos = (players_map.get(pid) or {}).get("position") or ("DEF" if pid.isalpha() else "OTHER")
                if pos in pos_totals[rid]:
                    pos_totals[rid][pos] += float(players_points.get(pid) or 0.0)
                    pos_starts[rid][pos] += 1
                    active_positions_seen.add(pos)

    positions = [p for p in POSITION_COLUMNS if p in active_positions_seen]
    if not positions or not any(weeks_seen.values()):
        return {"available": False, "positions": [], "league_avg": {}, "teams": [], "trade_matches": []}

    # Normalize by per-starter PPG (total pts / starter slots started at that position) so
    # teams who start a 3rd WR in FLEX aren't artificially inflated at WR / penalized at RB.
    team_pos_avg: dict[int, dict[str, float]] = {}
    team_pos_weekly_total: dict[int, dict[str, float]] = {}
    team_pos_avg_starters: dict[int, dict[str, float]] = {}
    for rid in valid_rids:
        wks = max(1, weeks_seen[rid])
        team_pos_avg[rid] = {}
        team_pos_weekly_total[rid] = {}
        team_pos_avg_starters[rid] = {}
        for pos in positions:
            starts = pos_starts[rid][pos]
            team_pos_avg[rid][pos] = round(pos_totals[rid][pos] / starts, 2) if starts > 0 else 0.0
            team_pos_weekly_total[rid][pos] = round(pos_totals[rid][pos] / wks, 2)
            team_pos_avg_starters[rid][pos] = round(starts / wks, 2)

    league_avg: dict[str, float] = {}
    for pos in positions:
        nonzero = [team_pos_avg[rid][pos] for rid in valid_rids if pos_starts[rid][pos] > 0]
        league_avg[pos] = round(statistics.mean(nonzero), 2) if nonzero else 0.0

    # Positional rank (#1 = highest per-starter PPG at that position)
    pos_ranks: dict[str, dict[int, int]] = {}
    for pos in positions:
        ordered = sorted(valid_rids, key=lambda r: team_pos_avg[r][pos], reverse=True)
        pos_ranks[pos] = {rid: idx for idx, rid in enumerate(ordered, start=1)}

    teams_out: list[dict[str, Any]] = []
    for t in standings:
        rid = t.get("roster_id")
        if rid is None or rid not in valid_rids:
            continue
        pos_detail: dict[str, dict[str, Any]] = {}
        total_delta = 0.0
        for pos in positions:
            avg_val = team_pos_avg[rid][pos]
            delta = round(avg_val - league_avg[pos], 2)
            total_delta += delta
            pos_detail[pos] = {
                "avg": avg_val,
                "weekly_total_avg": team_pos_weekly_total[rid][pos],
                "avg_starters": team_pos_avg_starters[rid][pos],
                "delta": delta,
                "rank": pos_ranks[pos][rid],
            }

        skill_pos = [p for p in TRADE_POSITIONS if p in pos_detail]
        strongest = max(skill_pos, key=lambda p: pos_detail[p]["delta"]) if skill_pos else None
        weakest = min(skill_pos, key=lambda p: pos_detail[p]["delta"]) if skill_pos else None
        teams_out.append({
            "roster_id": rid,
            "team_name": t["team_name"],
            "display_name": t["display_name"],
            "avatar_url": t["avatar_url"],
            "rank": t["rank"],
            "positions": pos_detail,
            "net_delta": round(total_delta, 2),
            "strongest_pos": strongest,
            "weakest_pos": weakest,
        })

    teams_out.sort(key=lambda r: r["net_delta"], reverse=True)

    # Auto Trade-Match Finder: find complementary surplus <-> deficit pairs on QB/RB/WR/TE
    trade_positions = [p for p in TRADE_POSITIONS if p in positions]
    team_by_rid = {t["roster_id"]: t for t in teams_out}
    rids_sorted = sorted(valid_rids)
    trade_matches: list[dict[str, Any]] = []

    for i, rid_a in enumerate(rids_sorted):
        ta = team_by_rid[rid_a]
        for rid_b in rids_sorted[i + 1 :]:
            tb = team_by_rid[rid_b]
            best_pair: tuple[float, str, str] | None = None
            for pos_a_gives in trade_positions:
                da_surplus = ta["positions"][pos_a_gives]["delta"]
                db_deficit = tb["positions"][pos_a_gives]["delta"]
                if da_surplus < 1.2 or db_deficit > -1.2:
                    continue
                for pos_b_gives in trade_positions:
                    if pos_b_gives == pos_a_gives:
                        continue
                    db_surplus = tb["positions"][pos_b_gives]["delta"]
                    da_deficit = ta["positions"][pos_b_gives]["delta"]
                    if db_surplus < 1.2 or da_deficit > -1.2:
                        continue
                    synergy = (da_surplus - da_deficit) + (db_surplus - db_deficit)
                    if best_pair is None or synergy > best_pair[0]:
                        best_pair = (synergy, pos_a_gives, pos_b_gives)

            if best_pair is not None:
                synergy, pos_a_gives, pos_b_gives = best_pair
                trade_matches.append({
                    "synergy_score": round(synergy, 1),
                    "team_a": {
                        "roster_id": rid_a,
                        "team_name": ta["team_name"],
                        "display_name": ta["display_name"],
                        "avatar_url": ta["avatar_url"],
                        "sends_pos": pos_a_gives,
                        "sends_delta": ta["positions"][pos_a_gives]["delta"],
                        "sends_rank": ta["positions"][pos_a_gives]["rank"],
                        "needs_pos": pos_b_gives,
                        "needs_delta": ta["positions"][pos_b_gives]["delta"],
                        "needs_rank": ta["positions"][pos_b_gives]["rank"],
                    },
                    "team_b": {
                        "roster_id": rid_b,
                        "team_name": tb["team_name"],
                        "display_name": tb["display_name"],
                        "avatar_url": tb["avatar_url"],
                        "sends_pos": pos_b_gives,
                        "sends_delta": tb["positions"][pos_b_gives]["delta"],
                        "sends_rank": tb["positions"][pos_b_gives]["rank"],
                        "needs_pos": pos_a_gives,
                        "needs_delta": tb["positions"][pos_a_gives]["delta"],
                        "needs_rank": tb["positions"][pos_a_gives]["rank"],
                    },
                })

    trade_matches.sort(key=lambda m: m["synergy_score"], reverse=True)

    return {
        "available": True,
        "positions": positions,
        "league_avg": league_avg,
        "teams": teams_out,
        "trade_matches": trade_matches[:6],
    }


def compute_consistency_profile(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    completed_weeks: int,
) -> dict[str, Any]:
    """Compute Median Score, StDev, Beat-Median %, dynamic Boom/Dud rates, and Floor/Ceiling."""
    if completed_weeks <= 0 or not standings:
        return {"available": False, "boom_threshold": 135.0, "dud_threshold": 95.0, "league_median": 0.0, "teams": []}

    by_roster, by_week = _collect_weekly_scores(standings, weekly_data, completed_weeks)
    all_scores = [pts for wk_list in by_week.values() for _, pts in wk_list if pts > 0]
    if not all_scores:
        return {"available": False, "boom_threshold": 135.0, "dud_threshold": 95.0, "league_median": 0.0, "teams": []}

    league_avg = statistics.mean(all_scores)
    league_median = statistics.median(all_scores)
    # Dynamic thresholds adapt cleanly to Standard, Half-PPR, Full PPR, or Superflex scoring
    boom_threshold = round(league_avg * 1.15, 0)
    dud_threshold = round(league_avg * 0.85, 0)

    week_medians = {
        wk: statistics.median([pts for _, pts in wk_list])
        for wk, wk_list in by_week.items()
        if wk_list
    }

    rows: list[dict[str, Any]] = []
    for t in standings:
        rid = t.get("roster_id")
        if rid is None or rid not in by_roster:
            continue
        wk_pairs = by_roster[rid]
        scores = [pts for _, pts in wk_pairs]
        if not scores:
            continue

        avg_val = statistics.mean(scores)
        med_val = statistics.median(scores)
        stdev_val = statistics.stdev(scores) if len(scores) >= 2 else 0.0
        cv_pct = (stdev_val / avg_val) * 100.0 if avg_val > 0 else 0.0
        beat_med = sum(1 for wk, pts in wk_pairs if pts >= week_medians.get(wk, league_median))
        beat_med_pct = (beat_med / len(scores)) * 100.0
        booms = sum(1 for pts in scores if pts >= boom_threshold)
        duds = sum(1 for pts in scores if pts < dud_threshold)
        boom_pct = (booms / len(scores)) * 100.0
        dud_pct = (duds / len(scores)) * 100.0

        # Scale-invariant Coefficient of Variation (CV = stdev / mean) adapts cleanly
        # across Standard (90-pt avg), PPR (125-pt avg), and Superflex (165-pt avg) leagues.
        if beat_med_pct >= 60.0 and cv_pct <= 15.0:
            tier = "Rock Solid"
        elif beat_med_pct >= 55.0 and boom_pct >= 30.0:
            tier = "Explosive Contender"
        elif cv_pct >= 21.0:
            tier = "Boom-or-Bust"
        elif beat_med_pct >= 50.0 or (cv_pct <= 16.5 and avg_val >= league_avg * 0.96):
            tier = "Steady"
        else:
            tier = "Low Floor"

        rows.append({
            "roster_id": rid,
            "team_name": t["team_name"],
            "display_name": t["display_name"],
            "avatar_url": t["avatar_url"],
            "rank": t["rank"],
            "weeks": len(scores),
            "avg_score": round(avg_val, 2),
            "median_score": round(med_val, 2),
            "stdev": round(stdev_val, 2),
            "cv_pct": round(cv_pct, 1),
            "beat_median_weeks": beat_med,
            "beat_median_pct": round(beat_med_pct, 1),
            "boom_weeks": booms,
            "boom_pct": round(boom_pct, 1),
            "dud_weeks": duds,
            "dud_pct": round(dud_pct, 1),
            "floor": round(min(scores), 2),
            "ceiling": round(max(scores), 2),
            "tier": tier,
        })

    rows.sort(key=lambda r: (r["median_score"], r["beat_median_pct"], -r["stdev"]), reverse=True)
    return {
        "available": True,
        "boom_threshold": boom_threshold,
        "dud_threshold": dud_threshold,
        "league_avg": round(league_avg, 2),
        "league_median": round(league_median, 2),
        "teams": rows,
    }


def _simulate_conditional_playoff_odds(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    team_stats: dict[int, tuple[float, float]],
    remaining_weeks: list[int],
    playoff_teams: int,
    forced_next_week_winner: int | None = None,
    forced_next_week_loser: int | None = None,
    simulations: int = 600,
) -> dict[int, float]:
    """Run Monte Carlo over remaining_weeks with an optional forced Win/Loss in remaining_weeks[0]."""
    roster_ids = [t["roster_id"] for t in standings if t.get("roster_id") is not None]
    if not roster_ids:
        return {}

    scheduled_pairings: dict[int, list[tuple[int, int]]] = {}
    for wk in remaining_weeks:
        grouped: dict[int, list[int]] = {}
        for entry in weekly_data.get(wk, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in team_stats and mid is not None:
                grouped.setdefault(int(mid), []).append(rid)
        scheduled_pairings[wk] = [(p[0], p[1]) for p in grouped.values() if len(p) == 2]

    base_state = {
        t["roster_id"]: (t["wins"], t["ties"], float(t["fpts"] or 0.0))
        for t in standings
        if t.get("roster_id") is not None
    }
    first_week = remaining_weeks[0] if remaining_weeks else None
    # Match Playoff Odds tab's deterministic seed (42) so baseline playoff % agrees across tabs.
    rng = random.Random(42)
    playoff_counts = {rid: 0 for rid in roster_ids}

    for _ in range(simulations):
        sim_wins = {rid: base_state[rid][0] for rid in roster_ids}
        sim_ties = {rid: base_state[rid][1] for rid in roster_ids}
        sim_fpts = {rid: base_state[rid][2] for rid in roster_ids}

        for wk in remaining_weeks:
            pairs = scheduled_pairings.get(wk) or []
            if not pairs:
                shuffled = roster_ids[:]
                rng.shuffle(shuffled)
                pairs = [(shuffled[i], shuffled[i + 1]) for i in range(0, len(shuffled) - 1, 2)]

            for rid_a, rid_b in pairs:
                mean_a, stdev_a = team_stats[rid_a]
                mean_b, stdev_b = team_stats[rid_b]

                if (
                    wk == first_week
                    and forced_next_week_winner is not None
                    and forced_next_week_loser is not None
                    and {rid_a, rid_b} == {forced_next_week_winner, forced_next_week_loser}
                ):
                    if forced_next_week_winner == rid_a:
                        sw, sl = draw_locked_matchup_scores(rng, mean_a, stdev_a, mean_b, stdev_b)
                    else:
                        sw, sl = draw_locked_matchup_scores(rng, mean_b, stdev_b, mean_a, stdev_a)
                    sim_fpts[forced_next_week_winner] += sw
                    sim_fpts[forced_next_week_loser] += sl
                    sim_wins[forced_next_week_winner] += 1
                    continue

                score_a = max(0.0, rng.gauss(mean_a, stdev_a))
                score_b = max(0.0, rng.gauss(mean_b, stdev_b))
                sim_fpts[rid_a] += score_a
                sim_fpts[rid_b] += score_b
                if math.isclose(score_a, score_b, abs_tol=1e-4):
                    sim_ties[rid_a] += 1
                    sim_ties[rid_b] += 1
                elif score_a > score_b:
                    sim_wins[rid_a] += 1
                else:
                    sim_wins[rid_b] += 1

        ranked = sorted(
            roster_ids,
            key=lambda rid: (sim_wins[rid], sim_ties[rid], sim_fpts[rid]),
            reverse=True,
        )
        for rid in ranked[:playoff_teams]:
            playoff_counts[rid] += 1

    return {rid: round((playoff_counts[rid] / simulations) * 100.0, 1) for rid in roster_ids}


def compute_remaining_sos_and_leverage(
    standings: list[dict],
    weekly_data: dict[int, list[dict]],
    playoff_teams: int,
    regular_season_weeks: int,
    completed_weeks: int,
) -> dict[str, Any]:
    """Compute Remaining Strength of Schedule and Next-Week Must-Win Playoff Leverage."""
    remaining_weeks = list(range(completed_weeks + 1, regular_season_weeks + 1))
    if not standings or not remaining_weeks:
        return {
            "available": False,
            "season_complete": True,
            "next_week": None,
            "remaining_weeks": 0,
            "teams": [],
        }

    by_roster, _ = _collect_weekly_scores(standings, weekly_data, completed_weeks)
    team_stats, league_mean, _ = estimate_team_scoring_distributions(
        teams=standings,
        weekly_data=weekly_data,
        completed_weeks=completed_weeks,
        regular_season_weeks=regular_season_weeks,
    )

    # Blend 50% season PPG + 50% recent 3-week PPG to rate each opponent's true threat level
    team_by_rid = {t["roster_id"]: t for t in standings if t.get("roster_id") is not None}
    opp_strength: dict[int, float] = {}

    for rid, t in team_by_rid.items():
        scores = [pts for _, pts in by_roster.get(rid, []) if pts > 0]
        games = (t.get("wins") or 0) + (t.get("losses") or 0) + (t.get("ties") or 0)
        season_ppg = (
            statistics.mean(scores)
            if scores
            else (float(t.get("fpts") or 0.0) / games if games > 0 else league_mean)
        )
        recent_ppg = statistics.mean(scores[-3:]) if scores else season_ppg
        opp_strength[rid] = round(0.5 * season_ppg + 0.5 * recent_ppg, 2)

    # Extract remaining schedule opponents per roster
    remaining_opps: dict[int, list[dict[str, Any]]] = {rid: [] for rid in team_by_rid}
    next_week = remaining_weeks[0]
    next_week_pairs: list[tuple[int, int]] = []

    for wk in remaining_weeks:
        grouped: dict[int, list[int]] = {}
        for entry in weekly_data.get(wk, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in team_by_rid and mid is not None:
                grouped.setdefault(int(mid), []).append(rid)
        for pair in grouped.values():
            if len(pair) == 2:
                ra, rb = pair
                if wk == next_week:
                    next_week_pairs.append((ra, rb))
                remaining_opps[ra].append({
                    "week": wk,
                    "roster_id": rb,
                    "team_name": team_by_rid[rb]["team_name"],
                    "display_name": team_by_rid[rb]["display_name"],
                    "opp_power_ppg": opp_strength[rb],
                })
                remaining_opps[rb].append({
                    "week": wk,
                    "roster_id": ra,
                    "team_name": team_by_rid[ra]["team_name"],
                    "display_name": team_by_rid[ra]["display_name"],
                    "opp_power_ppg": opp_strength[ra],
                })

    # Baseline playoff odds (2,000 trials matching Playoff Odds tab) + conditional Win/Loss swings
    baseline_odds = _simulate_conditional_playoff_odds(
        standings=standings,
        weekly_data=weekly_data,
        team_stats=team_stats,
        remaining_weeks=remaining_weeks,
        playoff_teams=playoff_teams,
        simulations=2000,
    )

    win_odds: dict[int, float] = {}
    loss_odds: dict[int, float] = {}
    for ra, rb in next_week_pairs:
        a_wins_map = _simulate_conditional_playoff_odds(
            standings=standings,
            weekly_data=weekly_data,
            team_stats=team_stats,
            remaining_weeks=remaining_weeks,
            playoff_teams=playoff_teams,
            forced_next_week_winner=ra,
            forced_next_week_loser=rb,
            simulations=800,
        )
        b_wins_map = _simulate_conditional_playoff_odds(
            standings=standings,
            weekly_data=weekly_data,
            team_stats=team_stats,
            remaining_weeks=remaining_weeks,
            playoff_teams=playoff_teams,
            forced_next_week_winner=rb,
            forced_next_week_loser=ra,
            simulations=800,
        )
        win_odds[ra] = a_wins_map.get(ra, baseline_odds.get(ra, 0.0))
        loss_odds[ra] = b_wins_map.get(ra, baseline_odds.get(ra, 0.0))
        win_odds[rb] = b_wins_map.get(rb, baseline_odds.get(rb, 0.0))
        loss_odds[rb] = a_wins_map.get(rb, baseline_odds.get(rb, 0.0))

    sos_ppg_by_rid = {
        rid: round(statistics.mean(o["opp_power_ppg"] for o in opps), 2) if opps else round(league_mean, 2)
        for rid, opps in remaining_opps.items()
    }
    sos_order = sorted(team_by_rid.keys(), key=lambda r: sos_ppg_by_rid[r], reverse=True)
    sos_rank_map = {rid: idx for idx, rid in enumerate(sos_order, start=1)}
    n_teams = max(1, len(sos_order))

    rows: list[dict[str, Any]] = []
    for rid, t in team_by_rid.items():
        opps = remaining_opps[rid]
        next_opp = next((o for o in opps if o["week"] == next_week), None)
        cur_p = baseline_odds.get(rid, 0.0)
        w_p = win_odds.get(rid, cur_p)
        l_p = loss_odds.get(rid, cur_p)
        swing = round(max(0.0, w_p - l_p), 1)

        if l_p >= 99.5:
            stakes = "Clinched"
        elif w_p <= 0.5:
            stakes = "Eliminated"
        elif swing >= 25.0:
            stakes = "Must-Win"
        elif swing >= 12.0:
            stakes = "High Stakes"
        else:
            stakes = "Low Stakes"

        sr = sos_rank_map[rid]
        if sr <= max(1, round(n_teams * 0.2)):
            sos_label = "Brutal"
        elif sr <= max(2, round(n_teams * 0.4)):
            sos_label = "Tough"
        elif sr >= max(n_teams - 1, round(n_teams * 0.8)):
            sos_label = "Cakewalk"
        elif sr >= round(n_teams * 0.65):
            sos_label = "Favorable"
        else:
            sos_label = "Average"

        rows.append({
            "roster_id": rid,
            "team_name": t["team_name"],
            "display_name": t["display_name"],
            "avatar_url": t["avatar_url"],
            "rank": t["rank"],
            "wins": t["wins"],
            "losses": t["losses"],
            "ties": t["ties"],
            "next_opponent": next_opp["team_name"] if next_opp else None,
            "next_opponent_ppg": next_opp["opp_power_ppg"] if next_opp else None,
            "remaining_sos_ppg": sos_ppg_by_rid[rid],
            "sos_rank": sr,
            "sos_label": sos_label,
            "current_playoff_pct": cur_p,
            "win_playoff_pct": w_p,
            "loss_playoff_pct": l_p,
            "leverage_swing": swing,
            "stakes": stakes,
        })

    # Sort highest-stakes / Must-Win matchups to the top
    rows.sort(key=lambda r: (r["leverage_swing"], r["current_playoff_pct"], -r["rank"]), reverse=True)
    return {
        "available": True,
        "season_complete": False,
        "next_week": next_week,
        "remaining_weeks": len(remaining_weeks),
        "league_avg_sos_ppg": round(statistics.mean(sos_ppg_by_rid.values()), 2),
        "teams": rows,
    }
