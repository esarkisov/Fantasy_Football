"""Multi-season player projections, consistency, and boom/bust analytics."""

import statistics
from typing import Any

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
