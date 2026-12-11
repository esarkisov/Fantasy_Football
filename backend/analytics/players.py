"""Multi-season player projections, consistency, and position-aware boom/bust analytics."""

import math
import statistics
from typing import Any

# Position-calibrated weekly Boom / Bust fantasy point thresholds.
POSITION_BOOM_BUST: dict[str, tuple[float, float]] = {
    "QB": (24.0, 12.0),
    "RB": (18.0, 7.0),
    "WR": (18.0, 7.0),
    "TE": (14.0, 5.0),
    "K": (11.0, 4.0),
    "DEF": (12.0, 3.0),
}
DEFAULT_BOOM_BUST = (20.0, 8.0)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0.0..1.0) on a non-empty sorted list."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = pct * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def compute_player_career_projection(
    season_weekly_rows: dict[str, list[dict[str, Any]]],
    current_season: str | None = None,
    position: str | None = None,
) -> dict[str, Any]:
    """Compute multi-season PPG, position-aware boom/bust, empirical floor/ceiling, and projection.

    Improvements over naive fixed weights:
      - Sample-size weighted blend between current and prior season (w_cur = g / (g + 4))
        so a single Week 1 game does not overwhelm an entire 17-game prior season.
      - Empirical 20th / 80th percentile Floor & Ceiling once >= 6 active games exist
        (captures fantasy scoring right-skew cleanly).
      - Position-aware Boom/Bust thresholds when `position` is provided.
    """
    boom_cut, bust_cut = POSITION_BOOM_BUST.get((position or "").upper(), DEFAULT_BOOM_BUST)

    if not season_weekly_rows:
        return {
            "projected_ppg": None,
            "floor": None,
            "ceiling": None,
            "career_ppg": None,
            "career_stdev": None,
            "boom_pct": None,
            "bust_pct": None,
            "boom_threshold": boom_cut,
            "bust_threshold": bust_cut,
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
        boom_pct = (sum(1 for p in pts_list if p >= boom_cut) / len(pts_list)) * 100.0
        bust_pct = (sum(1 for p in pts_list if p < bust_cut) / len(pts_list)) * 100.0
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
            "boom_threshold": boom_cut,
            "bust_threshold": bust_cut,
            "yoy_delta_pct": None,
            "seasons": [],
        }

    target_season = str(current_season) if current_season else season_summaries[-1]["season"]
    current_entry = next((s for s in season_summaries if s["season"] == target_season), None)
    prior_entries = [s for s in season_summaries if s["season"] != target_season]
    prior_entry = prior_entries[-1] if prior_entries else None

    if current_entry and prior_entry:
        # Dynamic sample-size weighting: ramps smoothly from 20% current in Week 1 to 75%+ by Week 12
        g_cur = max(1, int(current_entry["games"]))
        cur_weight = g_cur / (g_cur + 4.0)
        cur_signal = 0.45 * current_entry["ppg"] + 0.55 * current_entry["recent_4_ppg"]
        projected_ppg = cur_weight * cur_signal + (1.0 - cur_weight) * prior_entry["ppg"]
        yoy_delta_pct = (
            ((current_entry["ppg"] - prior_entry["ppg"]) / prior_entry["ppg"]) * 100.0
            if prior_entry["ppg"] > 0
            else None
        )
    elif current_entry:
        projected_ppg = 0.45 * current_entry["ppg"] + 0.55 * current_entry["recent_4_ppg"]
        yoy_delta_pct = None
    else:
        latest = season_summaries[-1]
        projected_ppg = 0.65 * latest["ppg"] + 0.35 * latest["recent_4_ppg"]
        yoy_delta_pct = None

    career_ppg = statistics.mean(all_active_scores)
    career_stdev = statistics.stdev(all_active_scores) if len(all_active_scores) >= 2 else 0.0
    career_boom = (sum(1 for p in all_active_scores if p >= boom_cut) / len(all_active_scores)) * 100.0
    career_bust = (sum(1 for p in all_active_scores if p < bust_cut) / len(all_active_scores)) * 100.0

    # Use empirical 20th/80th percentiles once >= 6 active games exist to capture right-skew cleanly
    if len(all_active_scores) >= 6:
        sorted_scores = sorted(all_active_scores)
        emp_floor = _percentile(sorted_scores, 0.20)
        emp_ceil = _percentile(sorted_scores, 0.80)
        # Shift empirical spread around projected_ppg when a player's role shifted significantly YoY
        shift = projected_ppg - career_ppg
        floor_pts = max(0.0, emp_floor + 0.5 * shift)
        ceiling_pts = max(floor_pts, emp_ceil + 0.5 * shift)
    else:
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
        "boom_threshold": boom_cut,
        "bust_threshold": bust_cut,
        "yoy_delta_pct": round(yoy_delta_pct, 1) if yoy_delta_pct is not None else None,
        "seasons": season_summaries,
    }
