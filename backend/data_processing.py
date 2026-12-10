"""Simulation, multi-season stat syncing, and draft/playoff data processing helpers."""

# =============================================================================
# FILE OVERVIEW: backend/data_processing.py
# =============================================================================
# Orchestrates heavier multi-step calculations shared across routes:
#   - run_playoff_simulation(): 2,000-trial Monte Carlo simulator that models
#     each team's scoring mean/stdev over remaining regular-season matchups to
#     estimate playoff odds and projected final wins.
#   - _build_single_season_draft_report(): joins draft picks with season-long
#     positional finishes to produce Draft Grades, Steals, and Busts.
#   - sync_league_chain_player_stats(): walks previous_league_id links and
#     persists weekly player scores into SQLite for career projections.
# =============================================================================

import math
import random
import statistics
from typing import Any

import analytics
import storage
from sleeper_client import (
    SleeperAPIError,
    build_team_profiles,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_week_matchups_safe,
    fetch_weeks_matchups,
    format_matchups_payload,
    get_nfl_players_map,
    sleeper_get,
)


def run_playoff_simulation(
    teams: list[dict],
    weekly_data: dict[int, list[dict]],
    playoff_teams: int,
    regular_season_weeks: int,
    completed_weeks: int,
    simulations: int = 2000,
) -> list[dict]:
    """Estimate each team's playoff odds using historical scoring stats and remaining matchups."""
    roster_ids = [t["roster_id"] for t in teams if t.get("roster_id") is not None]
    if not roster_ids:
        return []

    scores_by_roster: dict[int, list[float]] = {rid: [] for rid in roster_ids}
    for week in range(1, min(completed_weeks, regular_season_weeks) + 1):
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid in scores_by_roster:
                pts = float(entry.get("points") or 0.0)
                if pts > 0:
                    scores_by_roster[rid].append(pts)

    all_scores = [pts for scores in scores_by_roster.values() for pts in scores]
    league_mean = statistics.mean(all_scores) if all_scores else 110.0
    league_stdev = statistics.stdev(all_scores) if len(all_scores) >= 2 else 20.0

    team_stats: dict[int, tuple[float, float]] = {}
    for team in teams:
        rid = team["roster_id"]
        if rid is None:
            continue
        scores = scores_by_roster.get(rid, [])
        games = team["wins"] + team["losses"] + team["ties"]
        if scores:
            mean = statistics.mean(scores)
        elif games > 0 and team["fpts"] > 0:
            mean = team["fpts"] / games
        else:
            mean = league_mean

        if len(scores) >= 2:
            stdev = max(8.0, statistics.stdev(scores))
        else:
            stdev = max(12.0, league_stdev)
        team_stats[rid] = (mean, stdev)

    remaining_weeks = list(range(completed_weeks + 1, regular_season_weeks + 1))
    if not remaining_weeks:
        results = []
        for team in teams:
            in_playoffs = team["rank"] <= playoff_teams
            rid = team["roster_id"]
            mean, stdev = team_stats.get(rid, (league_mean, league_stdev))
            results.append({
                "roster_id": rid,
                "team_name": team["team_name"],
                "display_name": team["display_name"],
                "avatar_url": team["avatar_url"],
                "rank": team["rank"],
                "wins": team["wins"],
                "losses": team["losses"],
                "ties": team["ties"],
                "playoff_pct": 100.0 if in_playoffs else 0.0,
                "top_seed_pct": 100.0 if team["rank"] == 1 else 0.0,
                "projected_wins": float(team["wins"]),
                "projected_fpts": round(team["fpts"], 2),
                "avg_weekly_points": round(mean, 2),
                "weekly_stdev": round(stdev, 2),
            })
        return results

    scheduled_pairings: dict[int, list[tuple[int, int]]] = {}
    for week in remaining_weeks:
        grouped: dict[int, list[int]] = {}
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in team_stats and mid is not None:
                grouped.setdefault(int(mid), []).append(rid)
        pairs = [(pair[0], pair[1]) for pair in grouped.values() if len(pair) == 2]
        scheduled_pairings[week] = pairs

    rng = random.Random(42)
    playoff_counts = {rid: 0 for rid in roster_ids}
    top_seed_counts = {rid: 0 for rid in roster_ids}
    win_totals = {rid: 0.0 for rid in roster_ids}
    fpts_totals = {rid: 0.0 for rid in roster_ids}

    base_state = {
        team["roster_id"]: (team["wins"], team["ties"], team["fpts"])
        for team in teams
        if team.get("roster_id") is not None
    }

    for _ in range(simulations):
        sim_wins = {rid: base_state[rid][0] for rid in roster_ids}
        sim_ties = {rid: base_state[rid][1] for rid in roster_ids}
        sim_fpts = {rid: base_state[rid][2] for rid in roster_ids}

        for week in remaining_weeks:
            pairs = scheduled_pairings[week]
            if not pairs:
                shuffled = roster_ids[:]
                rng.shuffle(shuffled)
                pairs = [
                    (shuffled[i], shuffled[i + 1])
                    for i in range(0, len(shuffled) - 1, 2)
                ]

            played_rids = set()
            for rid_a, rid_b in pairs:
                played_rids.add(rid_a)
                played_rids.add(rid_b)
                mean_a, stdev_a = team_stats[rid_a]
                mean_b, stdev_b = team_stats[rid_b]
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

            for rid in roster_ids:
                if rid not in played_rids:
                    mean_r, stdev_r = team_stats[rid]
                    sim_fpts[rid] += max(0.0, rng.gauss(mean_r, stdev_r))

        ranked_rids = sorted(
            roster_ids,
            key=lambda rid: (sim_wins[rid], sim_ties[rid], sim_fpts[rid]),
            reverse=True,
        )
        top_seed_counts[ranked_rids[0]] += 1
        for rid in ranked_rids[:playoff_teams]:
            playoff_counts[rid] += 1
        for rid in roster_ids:
            win_totals[rid] += sim_wins[rid]
            fpts_totals[rid] += sim_fpts[rid]

    results = []
    for team in teams:
        rid = team["roster_id"]
        if rid is None:
            continue
        mean, stdev = team_stats[rid]
        results.append({
            "roster_id": rid,
            "team_name": team["team_name"],
            "display_name": team["display_name"],
            "avatar_url": team["avatar_url"],
            "rank": team["rank"],
            "wins": team["wins"],
            "losses": team["losses"],
            "ties": team["ties"],
            "playoff_pct": round((playoff_counts[rid] / simulations) * 100.0, 1),
            "top_seed_pct": round((top_seed_counts[rid] / simulations) * 100.0, 1),
            "projected_wins": round(win_totals[rid] / simulations, 1),
            "projected_fpts": round(fpts_totals[rid] / simulations, 1),
            "avg_weekly_points": round(mean, 2),
            "weekly_stdev": round(stdev, 2),
        })
    return results


def compute_and_save_playoffs(league_id: str, auto_save: bool = True) -> dict:
    """Compute playoff odds for a league and optionally upsert the weekly snapshot."""
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    if not standings:
        return {
            "league_id": league_id,
            "playoff_teams": 0,
            "regular_season_weeks": 0,
            "completed_weeks": 0,
            "remaining_weeks": 0,
            "simulations": 0,
            "teams": [],
            "snapshot": None,
        }

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    default_playoff_teams = min(6, max(1, len(standings) // 2))
    playoff_teams = max(1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams)))

    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings)
    if league.get("status") == "complete":
        completed_weeks = regular_season_weeks
    else:
        completed_weeks = min(regular_season_weeks, games_played)

    weeks_to_fetch = list(range(1, regular_season_weeks + 1))
    weekly_data = fetch_weeks_matchups(league_id, weeks_to_fetch)

    simulations = 2000 if completed_weeks < regular_season_weeks else 0
    odds = run_playoff_simulation(
        teams=standings,
        weekly_data=weekly_data,
        playoff_teams=playoff_teams,
        regular_season_weeks=regular_season_weeks,
        completed_weeks=completed_weeks,
        simulations=simulations or 2000,
    )

    payload = {
        "league_id": league_id,
        "playoff_teams": playoff_teams,
        "regular_season_weeks": regular_season_weeks,
        "completed_weeks": completed_weeks,
        "remaining_weeks": max(0, regular_season_weeks - completed_weeks),
        "simulations": simulations,
        "teams": odds,
    }

    if auto_save:
        snapshot_week = int(settings.get("leg") or max(1, completed_weeks))
        snapshot_week = max(1, min(18, snapshot_week))
        raw_week_matchups = weekly_data.get(snapshot_week)
        if raw_week_matchups is None:
            _, raw_week_matchups = fetch_week_matchups_safe(league_id, snapshot_week)
        matchups_payload = format_matchups_payload(
            league_id, snapshot_week, raw_week_matchups, teams_by_roster
        )
        payload["snapshot"] = storage.upsert_weekly_snapshot(
            league=summary,
            standings=standings,
            playoff_payload=payload,
            week=snapshot_week,
            matchups_payload=matchups_payload,
        )

    return payload


def extract_player_stat_rows(weekly_data: dict[int, list[dict]]) -> list[tuple[int, str, int | None, float, int]]:
    """Extract (week, player_id, roster_id, points, started) tuples from weekly matchup payloads."""
    rows_by_key: dict[tuple[int, str], tuple[int, str, int | None, float, int]] = {}
    for week, entries in weekly_data.items():
        for entry in entries or []:
            if not isinstance(entry, dict):
                continue
            roster_id = entry.get("roster_id")
            starters = set(str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0")
            players_points = entry.get("players_points") or {}
            if not isinstance(players_points, dict):
                continue
            for raw_pid, raw_pts in players_points.items():
                pid = str(raw_pid)
                pts = round(float(raw_pts or 0.0), 2)
                started = 1 if pid in starters else 0
                rows_by_key[(int(week), pid)] = (int(week), pid, roster_id, pts, started)
    return list(rows_by_key.values())


def sync_league_chain_player_stats(
    root_league_id: str,
    prefetched_league: dict | None = None,
    prefetched_weekly: dict[int, list[dict]] | None = None,
    force_refresh: bool = False,
) -> list[dict]:
    """Backfill weekly player stats across linked previous_league_id seasons into SQLite."""
    chain_meta: list[dict] = []
    visited: set[str] = set()
    current_id: str | None = root_league_id

    for idx in range(8):
        if not current_id or current_id in visited:
            break
        visited.add(current_id)

        if idx == 0 and prefetched_league is not None:
            league = prefetched_league
        else:
            try:
                league = sleeper_get(f"/league/{current_id}")
            except SleeperAPIError:
                break
            if not isinstance(league, dict):
                break

        season = str(league.get("season") or "")
        status = league.get("status")
        settings = league.get("settings") or {}
        existing = storage.get_synced_season(current_id)

        should_fetch = (
            force_refresh
            or existing is None
            or (idx == 0 and prefetched_weekly is not None)
            or existing.get("status") != "complete"
        )

        if should_fetch:
            if idx == 0 and prefetched_weekly is not None:
                weekly_data = prefetched_weekly
            else:
                playoff_week_start = int(settings.get("playoff_week_start") or 15)
                if status == "complete":
                    max_week = max(1, min(18, int(settings.get("leg") or (playoff_week_start + 2))))
                else:
                    max_week = max(1, min(18, int(settings.get("leg") or 1)))
                weekly_data = fetch_league_weekly_matchups(current_id, max_week)

            rows = extract_player_stat_rows(weekly_data)
            storage.upsert_season_player_stats(current_id, season, status, rows)

        chain_meta.append({
            "league_id": current_id,
            "season": season,
            "status": status,
        })
        prev_id = league.get("previous_league_id")
        current_id = str(prev_id) if prev_id else None

    return chain_meta


def _build_single_season_draft_report(
    season_league_id: str,
    season_year: str,
    players_map: dict[str, dict],
    multi_season_stats: dict[str, dict[str, list[dict]]],
    current_owner_teams: dict[str, dict] | None = None,
) -> dict | None:
    """Compute draft grades, steals, and busts for one league season using stored weekly stats."""
    drafts_raw = sleeper_get(f"/league/{season_league_id}/drafts")
    if not isinstance(drafts_raw, list) or not drafts_raw:
        return None

    draft = drafts_raw[0]
    draft_id = str(draft["draft_id"])
    picks = sleeper_get(f"/draft/{draft_id}/picks")
    if not isinstance(picks, list):
        picks = []

    standings, teams_by_roster = build_team_profiles(season_league_id)
    teams_by_owner = {
        str(t["owner_id"]): t for t in standings if t.get("owner_id") is not None
    }

    player_totals: dict[str, float] = {}
    for pid, seasons_dict in multi_season_stats.items():
        for row in seasons_dict.get(str(season_year), []):
            if row.get("league_id") == str(season_league_id):
                player_totals[pid] = player_totals.get(pid, 0.0) + float(row.get("points") or 0.0)

    report = analytics.compute_draft_report(
        picks=picks,
        player_totals=player_totals,
        players_map=players_map,
        teams_by_owner=teams_by_owner,
        teams_by_roster=teams_by_roster,
    )

    season_label = str(draft.get("season") or season_year)
    for pick in report["picks"]:
        pick["season"] = season_label
        if current_owner_teams and pick.get("owner_id") in current_owner_teams:
            cur_team = current_owner_teams[pick["owner_id"]]
            pick["current_team_name"] = cur_team["team_name"]
    for steal in report["steals"]:
        steal["season"] = season_label
    for bust in report["busts"]:
        bust["season"] = season_label

    return {
        "draft": {
            "draft_id": draft_id,
            "season": season_label,
            "type": draft.get("type"),
            "status": draft.get("status"),
        },
        **report,
    }
