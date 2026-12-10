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

import logging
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

logger = logging.getLogger(__name__)


def _safe_int(value: Any, default: int) -> int:
    """Safely coerce a Sleeper settings value to int, returning default on malformed input."""
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Safely coerce a numeric Sleeper field to float, returning default on malformed input."""
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def run_playoff_simulation(
    teams: list[dict],
    weekly_data: dict[int, list[dict]],
    playoff_teams: int,
    regular_season_weeks: int,
    completed_weeks: int,
    simulations: int = 2000,
    locked_winners: dict[tuple[int, int], int] | None = None,
) -> list[dict]:
    """Estimate each team's playoff odds using historical scoring stats and remaining matchups.

    Args:
        teams: Current standings list (each dict has roster_id, wins, losses, ties, fpts, rank).
        weekly_data: Mapping of week number -> raw Sleeper matchup entries.
        playoff_teams: Number of teams that qualify for the playoffs.
        regular_season_weeks: Total regular-season weeks before playoffs begin.
        completed_weeks: Number of regular-season weeks already completed.
        simulations: Number of Monte Carlo trials to run (default 2,000).
        locked_winners: Optional mapping of (week, matchup_id) -> winner_roster_id for What-If mode.

    Returns:
        List of team dicts enriched with playoff_pct, top_seed_pct, projected_wins,
        projected_fpts, avg_weekly_points, and weekly_stdev.
    """
    roster_ids = [t["roster_id"] for t in teams if t.get("roster_id") is not None]
    if not roster_ids:
        return []

    # 1. Collect each team's completed weekly scores to compute its mean & volatility (stdev).
    scores_by_roster: dict[int, list[float]] = {rid: [] for rid in roster_ids}
    for week in range(1, min(completed_weeks, regular_season_weeks) + 1):
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid in scores_by_roster:
                pts = _safe_float(entry.get("points"), 0.0)
                if pts > 0:
                    scores_by_roster[rid].append(pts)

    # Fallback league-wide distribution used early in the season when teams have <2 games.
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

        # Apply a minimum stdev floor (8.0 / 12.0) so small sample sizes don't produce
        # unrealistically narrow distributions (0% or 100% odds too early in the year).
        if len(scores) >= 2:
            stdev = max(8.0, statistics.stdev(scores))
        else:
            stdev = max(12.0, league_stdev)
        team_stats[rid] = (mean, stdev)

    # 2. If the regular season is already complete, playoff spots are locked (100% / 0%).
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

    # 3. Extract scheduled remaining matchups (or shuffle randomly if schedule isn't set yet).
    scheduled_pairings: dict[int, list[tuple[int, int, int | None]]] = {}
    for week in remaining_weeks:
        grouped: dict[int, list[int]] = {}
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in team_stats and mid is not None:
                grouped.setdefault(int(mid), []).append(rid)
        pairs = [
            (pair[0], pair[1], mid)
            for mid, pair in sorted(grouped.items())
            if len(pair) == 2
        ]
        scheduled_pairings[week] = pairs

    locked = locked_winners or {}

    # Fixed RNG seed (42) keeps simulated odds deterministic & reproducible across page loads.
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
                    (shuffled[i], shuffled[i + 1], None)
                    for i in range(0, len(shuffled) - 1, 2)
                ]

            played_rids = set()
            for rid_a, rid_b, mid in pairs:
                played_rids.add(rid_a)
                played_rids.add(rid_b)
                mean_a, stdev_a = team_stats[rid_a]
                mean_b, stdev_b = team_stats[rid_b]
                score_a = max(0.0, rng.gauss(mean_a, stdev_a))
                score_b = max(0.0, rng.gauss(mean_b, stdev_b))

                forced_winner = locked.get((week, mid)) if mid is not None else None
                if forced_winner in (rid_a, rid_b):
                    hi = max(score_a, score_b)
                    lo = min(score_a, score_b)
                    if math.isclose(hi, lo, abs_tol=1e-4):
                        hi += 0.5
                    if forced_winner == rid_a:
                        score_a, score_b = hi, lo
                    else:
                        score_a, score_b = lo, hi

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
    """Compute playoff odds for a league and optionally upsert the weekly snapshot into SQLite.

    Args:
        league_id: Sleeper league ID.
        auto_save: If True, persists the current week's standings/playoff snapshot to SQLite.

    Returns:
        Playoff simulation payload dict including teams, completed_weeks, and optional snapshot.
    """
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
    playoff_week_start = _safe_int(settings.get("playoff_week_start"), 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    default_playoff_teams = min(6, max(1, len(standings) // 2))
    playoff_teams = max(1, min(len(standings), _safe_int(settings.get("playoff_teams"), default_playoff_teams)))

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


def build_standings_as_of_week(
    teams: list[dict],
    weekly_data: dict[int, list[dict]],
    through_week: int,
) -> list[dict]:
    """Reconstruct exact team standings (wins, losses, ties, fpts, rank) through a given week."""
    if through_week <= 0:
        out = []
        for idx, t in enumerate(teams, start=1):
            out.append({
                **t,
                "wins": 0,
                "losses": 0,
                "ties": 0,
                "fpts": 0.0,
                "fpts_against": 0.0,
                "rank": idx,
            })
        return out

    wins: dict[int, int] = {t["roster_id"]: 0 for t in teams if t.get("roster_id") is not None}
    losses: dict[int, int] = {rid: 0 for rid in wins}
    ties: dict[int, int] = {rid: 0 for rid in wins}
    fpts: dict[int, float] = {rid: 0.0 for rid in wins}
    fpts_against: dict[int, float] = {rid: 0.0 for rid in wins}

    for week in range(1, through_week + 1):
        grouped: dict[int, list[dict]] = {}
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in wins and mid is not None:
                grouped.setdefault(int(mid), []).append(entry)
        for pair in grouped.values():
            if len(pair) != 2:
                continue
            a, b = pair[0], pair[1]
            ra, rb = a["roster_id"], b["roster_id"]
            pa = _safe_float(a.get("points"), 0.0)
            pb = _safe_float(b.get("points"), 0.0)
            if pa == 0.0 and pb == 0.0:
                continue
            fpts[ra] += pa
            fpts[rb] += pb
            fpts_against[ra] += pb
            fpts_against[rb] += pa
            if math.isclose(pa, pb, abs_tol=1e-4):
                ties[ra] += 1
                ties[rb] += 1
            elif pa > pb:
                wins[ra] += 1
                losses[rb] += 1
            else:
                wins[rb] += 1
                losses[ra] += 1

    rebuilt = []
    for t in teams:
        rid = t.get("roster_id")
        if rid not in wins:
            continue
        rebuilt.append({
            **t,
            "wins": wins[rid],
            "losses": losses[rid],
            "ties": ties[rid],
            "fpts": round(fpts[rid], 2),
            "fpts_against": round(fpts_against[rid], 2),
        })
    rebuilt.sort(key=lambda item: (item["wins"], item["ties"], item["fpts"]), reverse=True)
    return [{"rank": idx, **{k: v for k, v in item.items() if k != "rank"}} for idx, item in enumerate(rebuilt, start=1)]


def build_what_if_playoff_machine(
    teams: list[dict],
    weekly_data: dict[int, list[dict]],
    playoff_teams: int,
    regular_season_weeks: int,
    completed_weeks: int,
    from_week: int | None = None,
    picks: dict[str, int] | None = None,
    simulations: int = 2000,
) -> dict:
    """Build interactive What-If Playoff Machine schedule + baseline vs. scenario simulation.

    Works both live mid-season (defaulting to current completed_weeks) and in
    Time-Machine mode on completed seasons (defaulting to the final 2 weeks so
    managers can replay late-season playoff races).
    """
    if not teams or regular_season_weeks <= 0:
        return {
            "playoff_teams": playoff_teams,
            "regular_season_weeks": regular_season_weeks,
            "completed_weeks": completed_weeks,
            "from_week": 0,
            "is_time_machine": False,
            "simulations": 0,
            "schedule": [],
            "teams": [],
        }

    if from_week is None:
        if completed_weeks < regular_season_weeks:
            effective_from = completed_weeks
        else:
            effective_from = max(0, regular_season_weeks - 3)
    else:
        effective_from = max(0, min(regular_season_weeks - 1, int(from_week)))

    is_time_machine = effective_from < completed_weeks
    if effective_from == completed_weeks:
        base_teams = teams
    else:
        base_teams = build_standings_as_of_week(teams, weekly_data, effective_from)

    teams_by_id = {t["roster_id"]: t for t in base_teams if t.get("roster_id") is not None}

    # Parse user picks ("week:matchup_id" -> winner_roster_id)
    locked_winners: dict[tuple[int, int], int] = {}
    for raw_key, raw_winner in (picks or {}).items():
        try:
            wk_str, mid_str = str(raw_key).split(":", 1)
            wk_int, mid_int = int(wk_str), int(mid_str)
            winner_int = int(raw_winner)
        except (ValueError, TypeError):
            continue
        if wk_int > effective_from and wk_int <= regular_season_weeks and winner_int in teams_by_id:
            locked_winners[(wk_int, mid_int)] = winner_int

    # Build clickable schedule for weeks (effective_from + 1 .. regular_season_weeks)
    schedule_weeks: list[dict] = []
    for week in range(effective_from + 1, regular_season_weeks + 1):
        grouped: dict[int, list[dict]] = {}
        for entry in weekly_data.get(week, []):
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            mid = entry.get("matchup_id")
            if rid in teams_by_id and mid is not None:
                grouped.setdefault(int(mid), []).append(entry)

        week_matchups = []
        for mid, pair in sorted(grouped.items()):
            if len(pair) != 2:
                continue
            a, b = pair[0], pair[1]
            ra, rb = a["roster_id"], b["roster_id"]
            ta, tb = teams_by_id[ra], teams_by_id[rb]
            pa = round(_safe_float(a.get("points"), 0.0), 2)
            pb = round(_safe_float(b.get("points"), 0.0), 2)
            actual_winner = None
            if week <= completed_weeks and (pa > 0 or pb > 0):
                if pa > pb:
                    actual_winner = ra
                elif pb > pa:
                    actual_winner = rb

            week_matchups.append({
                "key": f"{week}:{mid}",
                "week": week,
                "matchup_id": mid,
                "selected_winner": locked_winners.get((week, mid)),
                "actual_winner": actual_winner,
                "team_a": {
                    "roster_id": ra,
                    "team_name": ta["team_name"],
                    "display_name": ta["display_name"],
                    "avatar_url": ta["avatar_url"],
                    "wins": ta["wins"],
                    "losses": ta["losses"],
                    "ties": ta["ties"],
                    "actual_points": pa if week <= completed_weeks else None,
                },
                "team_b": {
                    "roster_id": rb,
                    "team_name": tb["team_name"],
                    "display_name": tb["display_name"],
                    "avatar_url": tb["avatar_url"],
                    "wins": tb["wins"],
                    "losses": tb["losses"],
                    "ties": tb["ties"],
                    "actual_points": pb if week <= completed_weeks else None,
                },
            })
        if week_matchups:
            schedule_weeks.append({"week": week, "matchups": week_matchups})

    baseline = run_playoff_simulation(
        teams=base_teams,
        weekly_data=weekly_data,
        playoff_teams=playoff_teams,
        regular_season_weeks=regular_season_weeks,
        completed_weeks=effective_from,
        simulations=simulations,
        locked_winners=None,
    )
    if locked_winners:
        scenario = run_playoff_simulation(
            teams=base_teams,
            weekly_data=weekly_data,
            playoff_teams=playoff_teams,
            regular_season_weeks=regular_season_weeks,
            completed_weeks=effective_from,
            simulations=simulations,
            locked_winners=locked_winners,
        )
    else:
        scenario = baseline

    baseline_by_id = {t["roster_id"]: t for t in baseline}
    enriched_teams = []
    for t in scenario:
        rid = t["roster_id"]
        base = baseline_by_id.get(rid, t)
        enriched_teams.append({
            **t,
            "baseline_playoff_pct": base["playoff_pct"],
            "playoff_delta": round(t["playoff_pct"] - base["playoff_pct"], 1),
            "baseline_top_seed_pct": base["top_seed_pct"],
            "top_seed_delta": round(t["top_seed_pct"] - base["top_seed_pct"], 1),
            "baseline_projected_wins": base["projected_wins"],
            "wins_delta": round(t["projected_wins"] - base["projected_wins"], 1),
        })

    enriched_teams.sort(
        key=lambda item: (item["playoff_pct"], item["projected_wins"], item["projected_fpts"]),
        reverse=True,
    )

    return {
        "playoff_teams": playoff_teams,
        "regular_season_weeks": regular_season_weeks,
        "completed_weeks": completed_weeks,
        "from_week": effective_from,
        "is_time_machine": is_time_machine,
        "simulations": simulations,
        "locked_count": len(locked_winners),
        "schedule": schedule_weeks,
        "teams": enriched_teams,
    }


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
    """Backfill weekly player stats across linked previous_league_id seasons into SQLite.

    Walks backward through Sleeper's previous_league_id chain (up to 8 seasons) and skips
    completed seasons that are already synced in SQLite unless force_refresh=True.

    Args:
        root_league_id: Starting (most recent) Sleeper league ID.
        prefetched_league: Optional already-fetched league dict for root_league_id.
        prefetched_weekly: Optional already-fetched weekly matchups for root_league_id.
        force_refresh: If True, re-fetches even completed seasons already in SQLite.

    Returns:
        Ordered list of metadata dicts ({league_id, season, status}) for the synced chain.
    """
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
            except SleeperAPIError as exc:
                logger.warning("Stopping league chain sync at %s: %s", current_id, exc.message)
                break
            if not isinstance(league, dict):
                break

        season = str(league.get("season") or "")
        status = league.get("status")
        settings = league.get("settings") or {}
        existing = storage.get_synced_season(current_id)

        # Only fetch from Sleeper if season is new, still in progress, or force_refresh=True.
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
                playoff_week_start = _safe_int(settings.get("playoff_week_start"), 15)
                if status == "complete":
                    max_week = max(1, min(18, _safe_int(settings.get("leg"), playoff_week_start + 2)))
                else:
                    max_week = max(1, min(18, _safe_int(settings.get("leg"), 1)))
                weekly_data = fetch_league_weekly_matchups(current_id, max_week)

            rows = extract_player_stat_rows(weekly_data)
            storage.upsert_season_player_stats(current_id, season, status, rows)
            logger.info("Synced %d player-week rows for league %s (%s)", len(rows), current_id, season)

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
    """Compute draft grades, steals, and busts for one league season using stored weekly stats.

    Args:
        season_league_id: Sleeper league ID for the target draft season.
        season_year: Four-digit season string (e.g. "2025").
        players_map: Sleeper NFL player metadata keyed by player_id.
        multi_season_stats: Stored player weekly stats from SQLite across linked seasons.
        current_owner_teams: Optional map of owner_id -> current season team profile so
            historical draft boards can show each manager's current team name.

    Returns:
        Draft report dict (draft metadata, grades, steals, busts, picks), or None if no draft exists.
    """
    try:
        drafts_raw = sleeper_get(f"/league/{season_league_id}/drafts")
    except SleeperAPIError as exc:
        logger.warning("Unable to load drafts for league %s (%s): %s", season_league_id, season_year, exc.message)
        return None
    if not isinstance(drafts_raw, list) or not drafts_raw:
        return None

    draft = drafts_raw[0]
    draft_id = str(draft.get("draft_id") or "")
    if not draft_id:
        return None
    try:
        picks = sleeper_get(f"/draft/{draft_id}/picks")
    except SleeperAPIError as exc:
        logger.warning("Unable to load draft picks for draft %s: %s", draft_id, exc.message)
        picks = []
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
