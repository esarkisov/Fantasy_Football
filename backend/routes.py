"""Flask API Blueprint defining all Sleeper dashboard endpoints."""

# =============================================================================
# FILE OVERVIEW: backend/routes.py
# =============================================================================
# Defines every /api/* endpoint served to the React frontend:
#   - Core league views: /api/league, /api/standings, /api/matchups/<week>
#   - Playoff & History: /api/playoffs, /api/weekly-history, /api/seasons, /api/espn-archive
#   - Players & nflverse: /api/top-players, /api/players/<id>/history, /api/nflverse/buy-low-sell-high
#   - Manager Analytics: /api/analytics, /api/draft-report, /api/brackets
#   - Moves & Lineups: /api/trades, /api/waivers, /api/advisor/<roster_id>
#   - Fun & Social: /api/rivalries-awards, /api/wrapped, /api/dynasty
#
# Most endpoints support multi-platform routing via _resolve_source_context():
#   - source=sleeper (default) -> Sleeper API (sleeper_client.py)
#   - source=archive           -> Static 2013-2023 ESPN Archive (providers/archive.py)
#   - source=espn/yahoo/mfl/fleaflicker -> Live platform adapters (providers/*.py)
# =============================================================================

from concurrent.futures import ThreadPoolExecutor
import hmac
import math
import os
import re

from flask import Blueprint, current_app, g, jsonify, request

import analytics
import borischen_client
import fantasycalc_client
import nflverse_client
import providers
import storage
from data_processing import (
    _build_single_season_draft_report,
    build_what_if_playoff_machine,
    compute_and_save_playoffs,
    run_playoff_simulation,
    sync_league_chain_player_stats,
)
from sleeper_client import (
    DEFAULT_DYNASTY_LEAGUE_ID,
    POSITION_ORDER,
    SleeperAPIError,
    _load_league_transactions_and_matchups,
    _score_projected_stats,
    build_avatar_url,
    build_team_profiles,
    clear_sleeper_cache,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_sleeper_trending_players,
    fetch_sleeper_weekly_projections,
    fetch_sleeper_weekly_schedule_and_projections,
    fetch_weeks_matchups,
    fetch_weeks_transactions,
    format_matchups_payload,
    get_nfl_players_map,
    sleeper_get,
    validate_league_id,
)

api_bp = Blueprint("api", __name__)


def resolve_league_id() -> str:
    """Resolve and validate the target Sleeper league ID from query params or env."""
    return validate_league_id(request.args.get("league_id"))


def _is_admin_request() -> bool:
    """True when X-Admin-Token matches the ADMIN_TOKEN env var (constant-time compare)."""
    expected = os.getenv("ADMIN_TOKEN", "")
    provided = request.headers.get("X-Admin-Token", "")
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _require_admin() -> None:
    """Reject the request unless it carries a valid admin token."""
    if not os.getenv("ADMIN_TOKEN"):
        raise SleeperAPIError("This endpoint is disabled (ADMIN_TOKEN is not configured)", 403)
    if not _is_admin_request():
        raise SleeperAPIError("Admin token required", 401)


def _resolve_source_context():
    """Return (provider_or_none, league_id, season, auth_dict) for multi-platform endpoints."""
    # Look up external provider adapter; returns None for default Sleeper mode.
    provider = providers.get_provider(request.args.get("source"))
    raw_season = (request.args.get("season") or "2025").strip()
    try:
        season = int(raw_season)
    except ValueError as exc:
        raise SleeperAPIError("Invalid season; expected a 4-digit year", 400) from exc
    if season < 2000 or season > 2035:
        raise SleeperAPIError("Season must be between 2000 and 2035", 400)

    auth = {
        "espn_s2": request.headers.get("X-ESPN-S2", ""),
        "swid": request.headers.get("X-ESPN-SWID", ""),
        "yahoo_token": request.headers.get("X-YAHOO-TOKEN", ""),
        "mfl_api_key": request.headers.get("X-MFL-API-KEY", ""),
    }

    if provider is None:
        return None, resolve_league_id(), season, auth

    raw_lid = (request.args.get("league_id") or "").strip()
    if not raw_lid:
        raise SleeperAPIError(f"Please enter a {provider.label} league_id", 400)
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", raw_lid):
        raise SleeperAPIError(f"Invalid {provider.label} league_id format", 400)
    return provider, raw_lid, season, auth


@api_bp.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok"})


@api_bp.route('/api/providers', methods=['GET'])
def get_providers():
    return jsonify({"providers": providers.list_providers()})


@api_bp.route('/api/espn-archive', methods=['GET'])
def get_espn_archive():
    return jsonify(providers.get_archive_summary())


@api_bp.route('/league', methods=['GET'])
@api_bp.route('/api/league', methods=['GET'])
def get_league():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        summary, _ = provider.get_league(league_id, season, auth=auth)
        return jsonify(summary)
    summary, _ = fetch_league_summary(league_id, include_nfl_state=True)
    summary["provider"] = "sleeper"
    return jsonify(summary)


@api_bp.route('/standings', methods=['GET'])
@api_bp.route('/api/standings', methods=['GET'])
def get_standings():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        return jsonify(standings)
    standings, _ = build_team_profiles(league_id)
    return jsonify(standings)


@api_bp.route('/matchups/<int:week>', methods=['GET'])
@api_bp.route('/api/matchups/<int:week>', methods=['GET'])
def get_matchups(week: int):
    if week < 1 or week > 18:
        raise SleeperAPIError("Week must be between 1 and 18", 400)

    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        return jsonify(provider.get_matchups(league_id, week, season, auth=auth))

    matchups_raw = sleeper_get(f"/league/{league_id}/matchups/{week}")
    if not isinstance(matchups_raw, list):
        raise SleeperAPIError("Unexpected matchups payload from Sleeper API", 502)

    _, teams_by_roster = build_team_profiles(league_id)
    player_stats = storage.get_multi_season_player_stats([league_id])
    sleeper_projections = None
    scoring_settings = None
    players_map = None
    if not current_app.config.get("TESTING"):
        try:
            players_map = get_nfl_players_map()
        except Exception:
            players_map = None
        try:
            summary, league = fetch_league_summary(league_id, include_nfl_state=False)
            scoring_settings = league.get("scoring_settings") or {}
            season_int = int(summary.get("season") or season)
            sleeper_projections = fetch_sleeper_weekly_projections(season_int, week)
        except Exception:
            sleeper_projections = None
    else:
        try:
            players_map = storage.get_cached_players(max_age_hours=24.0)
        except Exception:
            players_map = None
    return jsonify(
        format_matchups_payload(
            league_id,
            week,
            matchups_raw,
            teams_by_roster,
            player_stats=player_stats,
            sleeper_projections=sleeper_projections,
            scoring_settings=scoring_settings,
            players_map=players_map,
        )
    )


@api_bp.route('/playoffs', methods=['GET'])
@api_bp.route('/api/playoffs', methods=['GET'])
def get_playoff_odds():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        if not standings:
            return jsonify({
                "league_id": league_id,
                "playoff_teams": 0,
                "regular_season_weeks": 0,
                "completed_weeks": 0,
                "remaining_weeks": 0,
                "simulations": 0,
                "teams": [],
            })
        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        regular_season_weeks = max(1, playoff_week_start - 1)
        default_playoff_teams = min(6, max(1, len(standings) // 2))
        playoff_teams = max(1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams)))
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings)
        completed_weeks = regular_season_weeks if league.get("status") == "complete" else min(regular_season_weeks, games_played)
        weekly_data = provider.get_all_weekly_matchups(league_id, regular_season_weeks, season, auth=auth)
        simulations = 2000 if completed_weeks < regular_season_weeks else 0
        odds = run_playoff_simulation(
            teams=standings,
            weekly_data=weekly_data,
            playoff_teams=playoff_teams,
            regular_season_weeks=regular_season_weeks,
            completed_weeks=completed_weeks,
            simulations=simulations or 2000,
        )
        return jsonify({
            "league_id": summary.get("league_id", league_id),
            "playoff_teams": playoff_teams,
            "regular_season_weeks": regular_season_weeks,
            "completed_weeks": completed_weeks,
            "remaining_weeks": max(0, regular_season_weeks - completed_weeks),
            "simulations": simulations,
            "teams": odds,
        })
    return jsonify(compute_and_save_playoffs(league_id, auto_save=True))


@api_bp.route('/api/weekly-history', methods=['GET'])
def get_weekly_history():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, _ = provider.get_standings(league_id, season, auth=auth)
    else:
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, _ = build_team_profiles(league_id)
    if not standings:
        return jsonify({
            "league_id": league_id,
            "season": summary.get("season"),
            "playoff_teams": 0,
            "regular_season_weeks": 0,
            "completed_weeks": 0,
            "weeks": [],
            "trend": {"weekKeys": [], "teams": []},
        })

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

    if provider is not None:
        weekly_data = provider.get_all_weekly_matchups(league_id, regular_season_weeks, season, auth=auth)
    else:
        weeks_to_fetch = list(range(1, regular_season_weeks + 1))
        weekly_data = fetch_weeks_matchups(league_id, weeks_to_fetch)

    weeks = analytics.compute_weekly_standings_progression(
        standings=standings,
        weekly_data=weekly_data,
        completed_weeks=completed_weeks,
    )

    season_label = str(summary.get("season") or "")
    week_keys = []
    trend_teams_map = {
        team["roster_id"]: {
            "roster_id": team["roster_id"],
            "team_name": team["team_name"],
            "byWeek": {},
        }
        for team in standings
        if team.get("roster_id") is not None
    }

    for wk_obj in weeks:
        w = wk_obj["week"]
        sim_odds = run_playoff_simulation(
            teams=wk_obj["teams"],
            weekly_data=weekly_data,
            playoff_teams=playoff_teams,
            regular_season_weeks=regular_season_weeks,
            completed_weeks=w,
            simulations=400,
        )
        odds_by_rid = {o["roster_id"]: o["playoff_pct"] for o in sim_odds}
        wk_key = f"W{w}"
        week_keys.append({"key": wk_key, "label": f"W{w}", "season": season_label})

        for team in wk_obj["teams"]:
            rid = team["roster_id"]
            pct = odds_by_rid.get(rid)
            team["playoff_pct"] = pct
            if rid in trend_teams_map:
                trend_teams_map[rid]["byWeek"][wk_key] = {
                    "playoff_pct": pct,
                    "rank": team["rank"],
                }

    return jsonify({
        "league_id": league_id,
        "season": summary.get("season"),
        "playoff_teams": playoff_teams,
        "regular_season_weeks": regular_season_weeks,
        "completed_weeks": completed_weeks,
        "weeks": weeks,
        "trend": {
            "weekKeys": week_keys,
            "teams": list(trend_teams_map.values()),
        },
    })


@api_bp.route('/api/snapshots', methods=['GET'])
def get_snapshots():
    league_id = resolve_league_id()
    return jsonify(storage.list_snapshots(league_id))


@api_bp.route('/api/snapshots', methods=['POST'])
def create_snapshot():
    _require_admin()
    league_id = resolve_league_id()
    payload = compute_and_save_playoffs(league_id, auto_save=True)
    current_app.extensions["response_cache"].clear()
    return jsonify({
        "snapshot": payload.get("snapshot"),
        "playoff_odds": payload,
    }), 201


@api_bp.route('/api/snapshots/<int:snapshot_id>', methods=['GET'])
def get_snapshot(snapshot_id: int):
    detail = storage.get_snapshot_detail(snapshot_id)
    if detail is None:
        return jsonify({"error": "Snapshot not found"}), 404
    return jsonify(detail)


POSITION_ORDER = ["QB", "RB", "WR", "TE", "K", "DEF"]


@api_bp.route('/api/player-stats/sync', methods=['POST'])
def sync_player_stats():
    """Sync linked seasons' player stats.

    Public callers (the UI's "sync past seasons" button) only fetch seasons that are
    not stored yet and invalidate this league's cached responses. A full forced
    re-fetch of every season plus a global cache wipe requires X-Admin-Token.
    """
    league_id = resolve_league_id()
    is_admin = _is_admin_request()
    chain_meta = sync_league_chain_player_stats(league_id, force_refresh=is_admin)
    cache = current_app.extensions["response_cache"]
    if is_admin:
        cache.clear()
        clear_sleeper_cache()
    else:
        cache.invalidate_prefix(league_id)
        clear_sleeper_cache(league_id)
    # Tell app.after_request we've already scoped invalidation (skip its global wipe).
    g.cache_invalidated = True
    return jsonify({
        "league_id": league_id,
        "forced": is_admin,
        "synced_seasons": chain_meta,
    })


@api_bp.route('/api/top-players', methods=['GET'])
def get_top_players():
    provider, league_id, season, _ = _resolve_source_context()
    scope = (request.args.get("scope") or "season").strip().lower()
    if scope not in ("season", "week"):
        raise SleeperAPIError("scope must be 'season' or 'week'", 400)

    try:
        limit = int(request.args.get("limit") or 10)
        page = int(request.args.get("page") or 1)
    except ValueError as exc:
        raise SleeperAPIError("limit and page must be integers", 400) from exc
    if page < 1:
        raise SleeperAPIError("page must be at least 1", 400)
    limit = max(1, min(500, limit))
    position_filter = (request.args.get("position") or "").strip().upper() or None

    if provider is not None:
        if not hasattr(provider, "get_top_players"):
            raise SleeperAPIError(
                f"Top players by position is not available for {provider.label}", 400
            )
        return jsonify(
            provider.get_top_players(
                league_id,
                season,
                limit=limit,
                page=page,
                position_filter=position_filter,
            )
        )

    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    current_leg = int(settings.get("leg") or games_played or 1)

    if scope == "week":
        raw_week = request.args.get("week")
        try:
            target_week = int(raw_week) if raw_week is not None else max(1, min(18, current_leg))
        except ValueError as exc:
            raise SleeperAPIError("week must be an integer", 400) from exc
        if target_week < 1 or target_week > 18:
            raise SleeperAPIError("Week must be between 1 and 18", 400)
        weeks_to_fetch = [target_week]
    else:
        max_week = max(1, min(regular_season_weeks, max(games_played, current_leg)))
        target_week = None
        weeks_to_fetch = list(range(1, max_week + 1))

    weekly_data = fetch_weeks_matchups(league_id, weeks_to_fetch)

    agg: dict[str, dict] = {}
    weeks_with_scores = 0

    for week in sorted(weekly_data):
        entries = weekly_data[week]
        week_had_scores = False
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            roster_id = entry.get("roster_id")
            team = teams_by_roster.get(roster_id, {})
            starters = set(str(pid) for pid in (entry.get("starters") or []) if pid)
            players_points = entry.get("players_points") or {}
            if not isinstance(players_points, dict):
                continue

            for raw_pid, raw_pts in players_points.items():
                pid = str(raw_pid)
                pts = float(raw_pts or 0.0)
                if pts != 0.0:
                    week_had_scores = True

                meta = players_map.get(pid, {})
                position = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
                if pid not in agg:
                    agg[pid] = {
                        "player_id": pid,
                        "name": meta.get("name") or pid,
                        "position": position,
                        "nfl_team": meta.get("team"),
                        "total_points": 0.0,
                        "games": 0,
                        "starter_weeks": 0,
                        "best_week": week,
                        "best_week_points": pts,
                        "roster_id": roster_id,
                        "fantasy_team": team.get("team_name") or f"Team {roster_id}",
                    }
                record = agg[pid]
                record["total_points"] += pts
                if pts != 0.0:
                    record["games"] += 1
                if pid in starters:
                    record["starter_weeks"] += 1
                if pts > record["best_week_points"]:
                    record["best_week_points"] = pts
                    record["best_week"] = week
                record["roster_id"] = roster_id
                record["fantasy_team"] = team.get("team_name") or f"Team {roster_id}"

        if week_had_scores:
            weeks_with_scores += 1

    by_position: dict[str, list[dict]] = {}
    for item in agg.values():
        if item["total_points"] == 0.0 and item["games"] == 0:
            continue
        item["total_points"] = round(item["total_points"], 2)
        item["best_week_points"] = round(item["best_week_points"], 2)
        item["avg_points"] = round(
            item["total_points"] / item["games"], 2
        ) if item["games"] > 0 else 0.0
        by_position.setdefault(item["position"], []).append(item)

    ordered_positions = [pos for pos in POSITION_ORDER if pos in by_position] + sorted(
        pos for pos in by_position if pos not in POSITION_ORDER
    )
    if position_filter:
        ordered_positions = [pos for pos in ordered_positions if pos == position_filter]

    chain_meta = sync_league_chain_player_stats(
        league_id,
        prefetched_league=league,
        prefetched_weekly=weekly_data if scope == "season" else None,
    )
    chain_ids = [item["league_id"] for item in chain_meta]
    multi_season_stats = storage.get_multi_season_player_stats(chain_ids)
    current_season_str = str(summary.get("season") or "")

    positions_payload = []
    for pos in ordered_positions:
        ranked_players = sorted(
            by_position[pos],
            key=lambda p: (p["total_points"], p["avg_points"], p["name"]),
            reverse=True,
        )
        total_players = len(ranked_players)
        total_pages = max(1, math.ceil(total_players / limit))
        start = (page - 1) * limit
        paged_players = ranked_players[start:start + limit]

        enriched_players = []
        for idx, player in enumerate(paged_players, start=1):
            career = analytics.compute_player_career_projection(
                multi_season_stats.get(player["player_id"], {}),
                current_season=current_season_str,
                position=player.get("position") or pos,
            )
            enriched_players.append({
                "rank": start + idx,
                **player,
                "projected_ppg": career["projected_ppg"],
                "boom_pct": career["boom_pct"],
                "bust_pct": career["bust_pct"],
                "yoy_delta_pct": career["yoy_delta_pct"],
            })

        positions_payload.append({
            "position": pos,
            "page": page,
            "limit": limit,
            "total_players": total_players,
            "total_pages": total_pages,
            "players": enriched_players,
        })

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "scope": scope,
        "week": target_week,
        "page": page,
        "limit": limit,
        "weeks_evaluated": weeks_with_scores,
        "synced_seasons": chain_meta,
        "positions": positions_payload,
    })


@api_bp.route('/api/players/search', methods=['GET'])
def search_players():
    """Fast in-memory player search with optional active-league ownership lookup."""
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify({"query": q, "results": []})

    limit = max(1, min(25, request.args.get("limit", default=12, type=int) or 12))
    players_map = get_nfl_players_map()

    owner_by_pid: dict[str, tuple[str, int]] = {}
    raw_league_id = (request.args.get("league_id") or "").strip()
    if raw_league_id and raw_league_id.isdigit():
        try:
            rosters_raw = sleeper_get(f"/league/{raw_league_id}/rosters")
            _, teams_by_roster = build_team_profiles(raw_league_id)
            if isinstance(rosters_raw, list):
                for r in rosters_raw:
                    if not isinstance(r, dict):
                        continue
                    rid = r.get("roster_id")
                    team_name = (teams_by_roster.get(rid) or {}).get("team_name") or f"Team {rid}"
                    for pid in (r.get("players") or []):
                        if pid:
                            owner_by_pid[str(pid)] = (team_name, rid)
        except Exception:
            owner_by_pid = {}

    q_low = q.lower()
    skill_positions = {"QB", "RB", "WR", "TE", "K", "DEF"}
    scored_matches: list[tuple[tuple, dict]] = []

    for pid, meta in players_map.items():
        if not isinstance(meta, dict):
            continue
        name = str(meta.get("name") or "")
        pos = str(meta.get("position") or "OTHER")
        nfl_team = meta.get("team")
        if not name:
            continue
        name_low = name.lower()
        team_low = str(nfl_team or "").lower()
        if q_low not in name_low and (len(q_low) < 2 or q_low != team_low):
            continue

        owner_info = owner_by_pid.get(pid)
        is_rostered = owner_info is not None
        is_exact_or_prefix = name_low == q_low or name_low.startswith(q_low) or any(
            part.startswith(q_low) for part in name_low.split()
        )
        is_skill = pos in skill_positions
        has_team = bool(nfl_team)

        sort_key = (
            0 if is_rostered else 1,
            0 if is_exact_or_prefix else 1,
            0 if is_skill else 1,
            0 if has_team else 1,
            len(name),
            name_low,
        )
        scored_matches.append((
            sort_key,
            {
                "player_id": pid,
                "name": name,
                "position": pos,
                "nfl_team": nfl_team,
                "owner_team": owner_info[0] if owner_info else "Free Agent",
                "owner_roster_id": owner_info[1] if owner_info else None,
                "injury_status": meta.get("injury_status"),
            },
        ))

    scored_matches.sort(key=lambda item: item[0])
    return jsonify({
        "query": q,
        "results": [item[1] for item in scored_matches[:limit]],
    })


@api_bp.route('/api/players/<player_id>/history', methods=['GET'])
def get_player_history(player_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_]+", player_id):
        raise SleeperAPIError("Invalid player_id", 400)

    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    teams_by_owner = {
        str(t["owner_id"]): t for t in standings if t.get("owner_id") is not None
    }
    players_map = get_nfl_players_map()
    meta = players_map.get(player_id, {})

    settings = league.get("settings") or {}
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    current_leg = int(settings.get("leg") or games_played or 1)
    max_week = max(1, min(18, max(games_played, current_leg)))

    drafts_raw = sleeper_get(f"/league/{league_id}/drafts")
    draft_history = []
    if isinstance(drafts_raw, list):
        for draft in drafts_raw:
            if not isinstance(draft, dict) or not draft.get("draft_id"):
                continue
            draft_id = str(draft["draft_id"])
            try:
                picks = sleeper_get(f"/draft/{draft_id}/picks")
            except SleeperAPIError:
                continue
            if not isinstance(picks, list):
                continue
            for pick in picks:
                if not isinstance(pick, dict) or str(pick.get("player_id")) != player_id:
                    continue
                picked_by = str(pick.get("picked_by") or "")
                roster_id = int(pick["roster_id"]) if pick.get("roster_id") is not None else None
                team = teams_by_owner.get(picked_by) or (teams_by_roster.get(roster_id) if roster_id is not None else None) or {}
                pick_meta = pick.get("metadata") or {}
                draft_history.append({
                    "draft_id": draft_id,
                    "season": draft.get("season") or summary.get("season"),
                    "draft_type": draft.get("type"),
                    "round": pick.get("round"),
                    "draft_slot": pick.get("draft_slot"),
                    "pick_no": pick.get("pick_no"),
                    "is_keeper": bool(pick.get("is_keeper")),
                    "amount": pick_meta.get("amount"),
                    "roster_id": roster_id,
                    "picked_by": picked_by or None,
                    "team_name": team.get("team_name") or (f"Team {roster_id}" if roster_id is not None else "Unknown"),
                    "display_name": team.get("display_name") or "Unknown Manager",
                    "avatar_url": team.get("avatar_url"),
                })

    weeks = list(range(1, max_week + 1))
    weekly_matchups = fetch_weeks_matchups(league_id, weeks)
    weekly_transactions = fetch_weeks_transactions(league_id, weeks)

    transactions = []
    for week in sorted(weekly_transactions):
        for tx in weekly_transactions[week]:
            if not isinstance(tx, dict) or tx.get("status") != "complete":
                continue
            adds = tx.get("adds") or {}
            drops = tx.get("drops") or {}
            added_to = adds.get(player_id)
            dropped_from = drops.get(player_id)
            if added_to is None and dropped_from is None:
                continue

            tx_type = tx.get("type") or "transaction"
            waiver_bid = (tx.get("settings") or {}).get("waiver_bid")
            to_team = teams_by_roster.get(int(added_to), {}) if added_to is not None else {}
            from_team = teams_by_roster.get(int(dropped_from), {}) if dropped_from is not None else {}
            transactions.append({
                "transaction_id": tx.get("transaction_id"),
                "week": week,
                "type": tx_type,
                "created": tx.get("created"),
                "waiver_bid": waiver_bid,
                "added_to_team": to_team.get("team_name") if added_to is not None else None,
                "dropped_from_team": from_team.get("team_name") if dropped_from is not None else None,
            })

    transactions.sort(key=lambda item: (item["week"], item.get("created") or 0), reverse=True)

    weekly_scores = []
    total_points = 0.0
    for week in sorted(weekly_matchups):
        for entry in weekly_matchups[week]:
            if not isinstance(entry, dict):
                continue
            players_points = entry.get("players_points") or {}
            if player_id not in players_points:
                continue
            pts = round(float(players_points.get(player_id) or 0.0), 2)
            starters = set(str(pid) for pid in (entry.get("starters") or []) if pid)
            roster_id = entry.get("roster_id")
            team = teams_by_roster.get(roster_id, {})
            total_points += pts
            weekly_scores.append({
                "week": week,
                "points": pts,
                "started": player_id in starters,
                "roster_id": roster_id,
                "fantasy_team": team.get("team_name") or f"Team {roster_id}",
            })

    chain_meta = sync_league_chain_player_stats(
        league_id,
        prefetched_league=league,
        prefetched_weekly=weekly_matchups,
    )
    chain_ids = [item["league_id"] for item in chain_meta]
    player_multi_stats = storage.get_multi_season_player_stats(chain_ids, player_id=player_id)
    career = analytics.compute_player_career_projection(
        player_multi_stats.get(player_id, {}),
        current_season=str(summary.get("season") or ""),
        position=meta.get("position") or ("DEF" if player_id.isalpha() else None),
    )

    season_int = int(summary.get("season") or 2025)
    advanced_profile = None
    try:
        advanced_profile = nflverse_client.get_player_advanced_profile(
            season=season_int,
            sleeper_id=player_id,
            name=meta.get("name"),
            position=meta.get("position"),
        )
    except Exception:
        advanced_profile = None

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "season": summary.get("season"),
        "player": {
            "player_id": player_id,
            "name": meta.get("name") or player_id,
            "position": meta.get("position") or ("DEF" if player_id.isalpha() else "OTHER"),
            "nfl_team": meta.get("team"),
            "injury_status": meta.get("injury_status"),
            "depth_chart_order": meta.get("depth_chart_order"),
            "total_points": round(total_points, 2),
        },
        "career": career,
        "advanced": advanced_profile,
        "draft": draft_history,
        "transactions": transactions,
        "weekly_scores": weekly_scores,
    })


@api_bp.route('/api/analytics', methods=['GET'])
def get_manager_analytics():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        players_map = {}
    else:
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, _ = build_team_profiles(league_id)
        players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    default_playoff_teams = min(6, max(1, len(standings) // 2))
    playoff_teams = max(1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams)))
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    completed_weeks = regular_season_weeks if league.get("status") == "complete" else min(regular_season_weeks, games_played)
    weeks_to_load = max(1, regular_season_weeks if completed_weeks < regular_season_weeks else completed_weeks)

    if provider is not None:
        weekly_data = provider.get_all_weekly_matchups(league_id, weeks_to_load, season, auth=auth)
        roster_positions = []
    else:
        weekly_data = fetch_league_weekly_matchups(league_id, weeks_to_load)
        roster_positions = league.get("roster_positions") or []

    teams_analytics = analytics.compute_manager_analytics(
        standings=standings,
        weekly_data=weekly_data,
        roster_positions=roster_positions,
        players_map=players_map,
        completed_weeks=completed_weeks,
    )
    power_rankings = analytics.compute_power_rankings(
        standings=standings,
        weekly_data=weekly_data,
        completed_weeks=completed_weeks,
    )
    positional_advantage = analytics.compute_positional_advantage(
        standings=standings,
        weekly_data=weekly_data,
        players_map=players_map,
        completed_weeks=completed_weeks,
    )
    consistency = analytics.compute_consistency_profile(
        standings=standings,
        weekly_data=weekly_data,
        completed_weeks=completed_weeks,
    )
    remaining_sos = analytics.compute_remaining_sos_and_leverage(
        standings=standings,
        weekly_data=weekly_data,
        playoff_teams=playoff_teams,
        regular_season_weeks=regular_season_weeks,
        completed_weeks=completed_weeks,
    )

    return jsonify({
        "league_id": summary.get("league_id", league_id),
        "league_name": summary.get("name"),
        "completed_weeks": completed_weeks,
        "regular_season_weeks": regular_season_weeks,
        "teams": teams_analytics,
        "power_rankings": power_rankings,
        "positional_advantage": positional_advantage,
        "consistency": consistency,
        "remaining_sos": remaining_sos,
    })


@api_bp.route('/api/teams/<int:roster_id>', methods=['GET'])
def get_team_profile(roster_id: int):
    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    team = teams_by_roster.get(roster_id)
    if team is None:
        return jsonify({"error": "Team not found"}), 404

    rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
    raw_roster = next(
        (r for r in rosters_raw if isinstance(r, dict) and r.get("roster_id") == roster_id),
        {},
    )
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    max_week = max(1, min(18, max(games_played, int(settings.get("leg") or 1))))
    weekly_data = fetch_league_weekly_matchups(league_id, max_week)

    player_season_pts: dict[str, float] = {}
    positional_totals: dict[str, float] = {}
    for entries in weekly_data.values():
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("roster_id") != roster_id:
                continue
            for raw_pid, raw_pts in (entry.get("players_points") or {}).items():
                pid = str(raw_pid)
                pts = float(raw_pts or 0.0)
                player_season_pts[pid] = player_season_pts.get(pid, 0.0) + pts
                pos = (players_map.get(pid) or {}).get("position") or ("DEF" if pid.isalpha() else "OTHER")
                positional_totals[pos] = positional_totals.get(pos, 0.0) + pts

    starter_ids = [str(pid) for pid in (raw_roster.get("starters") or []) if pid and pid != "0"]
    starter_set = set(starter_ids)
    reserve_ids = [str(pid) for pid in (raw_roster.get("reserve") or []) if pid]
    reserve_set = set(reserve_ids)
    all_ids = [str(pid) for pid in (raw_roster.get("players") or []) if pid]

    def _format_player(pid: str) -> dict:
        meta = players_map.get(pid, {})
        return {
            "player_id": pid,
            "name": meta.get("name") or pid,
            "position": meta.get("position") or ("DEF" if pid.isalpha() else "OTHER"),
            "nfl_team": meta.get("team"),
            "points": round(player_season_pts.get(pid, 0.0), 2),
        }

    starters = [_format_player(pid) for pid in starter_ids]
    reserve = [_format_player(pid) for pid in reserve_ids]
    bench = [
        _format_player(pid)
        for pid in all_ids
        if pid not in starter_set and pid not in reserve_set
    ]
    bench.sort(key=lambda p: p["points"], reverse=True)

    positional_breakdown = [
        {"position": pos, "points": round(positional_totals[pos], 2)}
        for pos in ([p for p in POSITION_ORDER if p in positional_totals] + sorted(
            p for p in positional_totals if p not in POSITION_ORDER
        ))
    ]

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "team": team,
        "starters": starters,
        "bench": bench,
        "reserve": reserve,
        "positional_breakdown": positional_breakdown,
    })


@api_bp.route('/api/draft-report', methods=['GET'])
def get_draft_report():
    league_id = resolve_league_id()
    target_param = (request.args.get("target_league_id") or "").strip()

    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    current_standings, _ = build_team_profiles(league_id)
    current_owner_teams = {
        str(t["owner_id"]): t for t in current_standings if t.get("owner_id") is not None
    }
    players_map = get_nfl_players_map()

    chain_meta = sync_league_chain_player_stats(league_id, prefetched_league=league)
    chain_ids = [item["league_id"] for item in chain_meta]
    multi_season_stats = storage.get_multi_season_player_stats(chain_ids)

    if target_param.lower() == "all":
        all_picks = []
        manager_agg: dict[str, dict] = {}
        seasons_included = []

        for item in chain_meta:
            season_report = _build_single_season_draft_report(
                season_league_id=item["league_id"],
                season_year=item["season"],
                players_map=players_map,
                multi_season_stats=multi_season_stats,
                current_owner_teams=current_owner_teams,
            )
            if not season_report:
                continue
            seasons_included.append(season_report["draft"]["season"])
            all_picks.extend(season_report["picks"])

            for pick in season_report["picks"]:
                owner_id = pick.get("owner_id")
                mgr_key = str(owner_id or pick["team_name"])
                cur_team = current_owner_teams.get(str(owner_id)) if owner_id else None
                if mgr_key not in manager_agg:
                    manager_agg[mgr_key] = {
                        "owner_id": owner_id,
                        "team_name": cur_team["team_name"] if cur_team else pick["team_name"],
                        "display_name": cur_team["display_name"] if cur_team else pick["display_name"],
                        "avatar_url": cur_team["avatar_url"] if cur_team else pick.get("avatar_url"),
                        "picks_count": 0,
                        "total_points": 0.0,
                        "total_value": 0.0,
                        "total_weight": 0.0,
                        "best_pick": pick,
                    }
                mgr = manager_agg[mgr_key]
                w = float(pick.get("pick_weight") or pick.get("position_weight") or 1.0)
                mgr["picks_count"] += 1
                mgr["total_points"] += pick["season_points"]
                mgr["total_value"] += pick["value_score"] * w
                mgr["total_weight"] += w
                if pick["value_score"] > mgr["best_pick"]["value_score"]:
                    mgr["best_pick"] = pick

        all_tot_val = sum(m["total_value"] for m in manager_agg.values())
        all_tot_wt = sum(m["total_weight"] for m in manager_agg.values())
        all_mean_val = (all_tot_val / all_tot_wt) if all_tot_wt > 0 else 0.0

        manager_grades = []
        for mgr in manager_agg.values():
            raw_avg = mgr["total_value"] / mgr["total_weight"] if mgr["total_weight"] > 0 else 0.0
            avg_val = raw_avg - all_mean_val
            manager_grades.append({
                "owner_id": mgr["owner_id"],
                "team_name": mgr["team_name"],
                "display_name": mgr["display_name"],
                "avatar_url": mgr["avatar_url"],
                "picks_count": mgr["picks_count"],
                "total_points": round(mgr["total_points"], 2),
                "avg_value": round(avg_val, 1),
                "grade": analytics.score_to_letter_grade(avg_val),
                "best_pick": {
                    "name": mgr["best_pick"]["name"],
                    "round": mgr["best_pick"]["round"],
                    "season": mgr["best_pick"].get("season"),
                    "season_points": mgr["best_pick"]["season_points"],
                },
            })
        manager_grades.sort(key=lambda m: (m["avg_value"], m["total_points"]), reverse=True)

        steals = sorted(
            [p for p in all_picks if p["round"] >= 3 and p["season_points"] > 0],
            key=lambda p: (p["value_score"], p["season_points"]),
            reverse=True,
        )[:10]
        busts = sorted(
            [p for p in all_picks if p["round"] <= 6],
            key=lambda p: (p["value_score"], -p["season_points"]),
        )[:10]
        all_picks.sort(key=lambda p: (-(int(p.get("season") or 0)), p["pick_no"]))

        return jsonify({
            "league_id": league_id,
            "league_name": summary.get("name"),
            "target_league_id": "all",
            "seasons": chain_meta,
            "draft": {
                "season": f"All ({len(seasons_included)} Seasons)",
                "type": "combined",
                "status": "complete",
            },
            "manager_grades": manager_grades,
            "steals": steals,
            "busts": busts,
            "picks": all_picks,
        })

    target_id = validate_league_id(target_param) if target_param else league_id
    target_meta = next((item for item in chain_meta if item["league_id"] == target_id), None)
    if target_meta is None:
        target_summary, _ = fetch_league_summary(target_id, include_nfl_state=False)
        target_season = str(target_summary.get("season") or "")
        if target_id not in chain_ids:
            sub_chain = sync_league_chain_player_stats(target_id)
            multi_season_stats = storage.get_multi_season_player_stats(
                [item["league_id"] for item in sub_chain]
            )
    else:
        target_season = target_meta["season"]

    single_report = _build_single_season_draft_report(
        season_league_id=target_id,
        season_year=target_season,
        players_map=players_map,
        multi_season_stats=multi_season_stats,
    )
    if single_report is None:
        return jsonify({
            "league_id": league_id,
            "league_name": summary.get("name"),
            "target_league_id": target_id,
            "seasons": chain_meta,
            "draft": None,
            "steals": [],
            "busts": [],
            "manager_grades": [],
            "picks": [],
        })

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "target_league_id": target_id,
        "seasons": chain_meta,
        **single_report,
    })


@api_bp.route('/api/brackets', methods=['GET'])
def get_brackets():
    league_id = resolve_league_id()
    summary, _ = fetch_league_summary(league_id, include_nfl_state=False)
    _, teams_by_roster = build_team_profiles(league_id)

    try:
        winners_raw = sleeper_get(f"/league/{league_id}/winners_bracket")
    except SleeperAPIError:
        winners_raw = []
    try:
        losers_raw = sleeper_get(f"/league/{league_id}/losers_bracket")
    except SleeperAPIError:
        losers_raw = []

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "winners_bracket": analytics.format_bracket_rounds(
            winners_raw if isinstance(winners_raw, list) else [], teams_by_roster
        ),
        "losers_bracket": analytics.format_bracket_rounds(
            losers_raw if isinstance(losers_raw, list) else [], teams_by_roster
        ),
    })


def _compact_team_badge(team: dict | None) -> dict | None:
    if not team:
        return None
    return {
        "roster_id": team.get("roster_id"),
        "owner_id": team.get("owner_id"),
        "team_name": team.get("team_name"),
        "display_name": team.get("display_name"),
        "avatar_url": team.get("avatar_url"),
        "rank": team.get("rank"),
        "wins": team.get("wins"),
        "losses": team.get("losses"),
        "ties": team.get("ties"),
        "fpts": team.get("fpts"),
        "fpts_against": team.get("fpts_against"),
    }


@api_bp.route('/api/seasons', methods=['GET'])
def get_seasons_history():
    league_id = resolve_league_id()
    seasons = []
    career: dict[str, dict] = {}
    visited: set[str] = set()
    current_id: str | None = league_id

    for _ in range(12):
        if not current_id or current_id in visited:
            break
        visited.add(current_id)
        try:
            summary, league = fetch_league_summary(current_id, include_nfl_state=False)
            standings, teams_by_roster = build_team_profiles(current_id)
        except SleeperAPIError:
            break

        champion_team = None
        runner_up_team = None
        third_place_team = None
        if league.get("status") == "complete":
            try:
                wb = sleeper_get(f"/league/{current_id}/winners_bracket")
                if isinstance(wb, list):
                    final_match = next(
                        (m for m in wb if isinstance(m, dict) and m.get("p") == 1 and m.get("w")),
                        None,
                    )
                    if final_match:
                        champion_team = teams_by_roster.get(final_match["w"])
                        if final_match.get("l") is not None:
                            runner_up_team = teams_by_roster.get(final_match["l"])
                    third_match = next(
                        (m for m in wb if isinstance(m, dict) and m.get("p") == 3 and m.get("w")),
                        None,
                    )
                    if third_match:
                        third_place_team = teams_by_roster.get(third_match["w"])
            except SleeperAPIError:
                champion_team = None
            if not champion_team and standings:
                champion_team = standings[0]

        champion_name = champion_team.get("team_name") if champion_team else None
        champion_key = (
            str(champion_team.get("owner_id") or champion_team.get("team_name"))
            if champion_team
            else None
        )
        runner_up_key = (
            str(runner_up_team.get("owner_id") or runner_up_team.get("team_name"))
            if runner_up_team
            else None
        )
        reg_leader = standings[0] if standings else None
        top_scorer = max(standings, key=lambda t: t.get("fpts") or 0.0) if standings else None

        seasons.append({
            "league_id": current_id,
            "season": summary.get("season"),
            "name": summary.get("name"),
            "status": summary.get("status"),
            "total_rosters": summary.get("total_rosters") or len(standings),
            "champion_name": champion_name,
            "champion": _compact_team_badge(champion_team),
            "runner_up": _compact_team_badge(runner_up_team),
            "third_place": _compact_team_badge(third_place_team),
            "regular_season_leader": _compact_team_badge(reg_leader),
            "top_scorer": _compact_team_badge(top_scorer),
        })

        for team in standings:
            key = str(team.get("owner_id") or team.get("team_name"))
            if key not in career:
                career[key] = {
                    "owner_id": team.get("owner_id"),
                    "team_name": team["team_name"],
                    "display_name": team["display_name"],
                    "avatar_url": team["avatar_url"],
                    "seasons_played": 0,
                    "wins": 0,
                    "losses": 0,
                    "ties": 0,
                    "fpts": 0.0,
                    "championships": 0,
                    "runner_ups": 0,
                    "title_years": [],
                }
            entry = career[key]
            entry["seasons_played"] += 1
            entry["wins"] += team["wins"]
            entry["losses"] += team["losses"]
            entry["ties"] += team["ties"]
            entry["fpts"] += team["fpts"]
            if champion_key and key == champion_key:
                entry["championships"] += 1
                if summary.get("season"):
                    entry["title_years"].append(str(summary["season"]))
            elif runner_up_key and key == runner_up_key:
                entry["runner_ups"] += 1

        prev_id = summary.get("previous_league_id")
        current_id = str(prev_id) if prev_id else None

    all_time = []
    for entry in career.values():
        games = entry["wins"] + entry["losses"] + entry["ties"]
        win_pct = ((entry["wins"] + 0.5 * entry["ties"]) / games) * 100.0 if games > 0 else 0.0
        all_time.append({
            **entry,
            "fpts": round(entry["fpts"], 2),
            "win_pct": round(win_pct, 1),
        })
    all_time.sort(
        key=lambda x: (x["championships"], x["runner_ups"], x["wins"], x["fpts"]),
        reverse=True,
    )

    return jsonify({
        "league_id": league_id,
        "seasons": seasons,
        "all_time": all_time,
    })


@api_bp.route('/api/trades', methods=['GET'])
def get_trades_scorecard():
    league_id = resolve_league_id()
    summary, teams_by_roster, players_map, weekly_data, weekly_transactions = (
        _load_league_transactions_and_matchups(league_id)
    )

    trades = analytics.compute_trade_scorecard(
        weekly_transactions=weekly_transactions,
        weekly_data=weekly_data,
        players_map=players_map,
        teams_by_roster=teams_by_roster,
    )
    pickups = analytics.compute_best_pickups(
        weekly_transactions=weekly_transactions,
        weekly_data=weekly_data,
        players_map=players_map,
        teams_by_roster=teams_by_roster,
    )

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "trades": trades,
        "pickups": pickups,
    })


@api_bp.route('/api/pickups', methods=['GET'])
def get_best_pickups():
    league_id = resolve_league_id()
    summary, teams_by_roster, players_map, weekly_data, weekly_transactions = (
        _load_league_transactions_and_matchups(league_id)
    )
    pickups = analytics.compute_best_pickups(
        weekly_transactions=weekly_transactions,
        weekly_data=weekly_data,
        players_map=players_map,
        teams_by_roster=teams_by_roster,
    )
    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "pickups": pickups,
    })


@api_bp.route('/api/waivers', methods=['GET'])
def get_waiver_gems():
    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, _ = build_team_profiles(league_id)
    players_map = get_nfl_players_map()

    rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
    rostered_ids: set[str] = set()
    if isinstance(rosters_raw, list):
        for r in rosters_raw:
            if not isinstance(r, dict):
                continue
            for pid in (r.get("players") or []) + (r.get("reserve") or []):
                if pid:
                    rostered_ids.add(str(pid))

    settings = league.get("settings") or {}
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    max_week = max(1, min(18, max(games_played, int(settings.get("leg") or 1))))
    weekly_data = fetch_league_weekly_matchups(league_id, max_week)

    chain_meta = sync_league_chain_player_stats(
        league_id,
        prefetched_league=league,
        prefetched_weekly=weekly_data,
    )
    chain_ids = [item["league_id"] for item in chain_meta]
    multi_season_stats = storage.get_multi_season_player_stats(chain_ids)
    current_season_str = str(summary.get("season") or "")

    season_pts: dict[str, float] = {}
    season_games: dict[str, int] = {}
    for entries in weekly_data.values():
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for raw_pid, raw_pts in (entry.get("players_points") or {}).items():
                pid = str(raw_pid)
                pts = float(raw_pts or 0.0)
                season_pts[pid] = season_pts.get(pid, 0.0) + pts
                if pts != 0.0:
                    season_games[pid] = season_games.get(pid, 0) + 1

    candidate_ids = (set(season_pts.keys()) | set(multi_season_stats.keys())) - rostered_ids
    by_position: dict[str, list[dict]] = {}

    for pid in candidate_ids:
        meta = players_map.get(pid, {})
        pos = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
        if pos not in POSITION_ORDER:
            continue

        career = analytics.compute_player_career_projection(
            multi_season_stats.get(pid, {}),
            current_season=current_season_str,
            position=pos,
        )
        cur_total = round(season_pts.get(pid, 0.0), 2)
        cur_games = season_games.get(pid, 0)
        cur_avg = round(cur_total / cur_games, 2) if cur_games > 0 else 0.0
        proj = career["projected_ppg"]
        if cur_total <= 0 and (proj is None or proj <= 0):
            continue

        by_position.setdefault(pos, []).append({
            "player_id": pid,
            "name": meta.get("name") or pid,
            "position": pos,
            "nfl_team": meta.get("team"),
            "injury_status": meta.get("injury_status"),
            "depth_chart_order": meta.get("depth_chart_order"),
            "season_points": cur_total,
            "games": cur_games,
            "avg_points": cur_avg,
            "projected_ppg": proj if proj is not None else cur_avg,
            "boom_pct": career["boom_pct"],
            "bust_pct": career["bust_pct"],
        })

    positions_payload = []
    for pos in [p for p in POSITION_ORDER if p in by_position]:
        ranked = sorted(
            by_position[pos],
            key=lambda p: (p["projected_ppg"] or 0.0, p["season_points"], p["name"]),
            reverse=True,
        )[:15]
        positions_payload.append({
            "position": pos,
            "players": [
                {"rank": idx, **player}
                for idx, player in enumerate(ranked, start=1)
            ],
        })

    season_int = int(summary.get("season") or 2025)
    try:
        positions_payload = nflverse_client.enrich_waiver_gems_with_usage(
            season=season_int,
            waiver_positions=positions_payload,
        )
    except Exception:
        pass

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "season": summary.get("season"),
        "positions": positions_payload,
    })


@api_bp.route('/api/nflverse/buy-low-sell-high', methods=['GET'])
def get_buy_low_sell_high():
    position = (request.args.get("position") or "ALL").strip().upper()
    raw_season = (request.args.get("season") or "").strip()
    owner_by_sleeper_id: dict[str, dict] = {}
    season_int = 2025

    try:
        league_id = resolve_league_id()
        summary, _ = fetch_league_summary(league_id, include_nfl_state=False)
        season_int = int(raw_season) if raw_season.isdigit() else int(summary.get("season") or 2025)
        _, teams_by_roster = build_team_profiles(league_id)
        rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
        if isinstance(rosters_raw, list):
            for r in rosters_raw:
                if not isinstance(r, dict) or r.get("roster_id") is None:
                    continue
                team = teams_by_roster.get(int(r["roster_id"]), {})
                for pid in (r.get("players") or []) + (r.get("reserve") or []):
                    if pid:
                        owner_by_sleeper_id[str(pid)] = team
    except SleeperAPIError:
        if raw_season.isdigit():
            season_int = int(raw_season)

    data = nflverse_client.get_buy_low_sell_high(
        season=season_int,
        owner_by_sleeper_id=owner_by_sleeper_id,
        position=position,
        limit=12,
    )
    return jsonify(data)


@api_bp.route('/api/tiers', methods=['GET'])
def get_weekly_tiers():
    """Return Boris Chen weekly positional tier boards enriched with league roster ownership."""
    raw_scoring = (request.args.get("scoring") or "").strip().lower()
    owner_by_player_id: dict[str, dict] = {}
    players_map: dict[str, dict] = {}
    detected_scoring = "ppr"
    league_name = None

    try:
        league_id = resolve_league_id()
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        league_name = summary.get("name")
        detected_scoring = borischen_client.detect_scoring_format(league.get("scoring_settings"))
        _, teams_by_roster = build_team_profiles(league_id)
        players_map = get_nfl_players_map()
        rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
        if isinstance(rosters_raw, list):
            for r in rosters_raw:
                if not isinstance(r, dict) or r.get("roster_id") is None:
                    continue
                team = teams_by_roster.get(int(r["roster_id"]), {})
                for pid in (r.get("players") or []) + (r.get("reserve") or []):
                    if pid:
                        owner_by_player_id[str(pid)] = team
    except SleeperAPIError:
        pass

    scoring = raw_scoring if raw_scoring in ("ppr", "half", "std") else detected_scoring
    data = borischen_client.get_weekly_tiers(
        scoring=scoring,
        players_map=players_map,
        owner_by_player_id=owner_by_player_id,
    )
    return jsonify({
        **data,
        "league_name": league_name,
        "detected_scoring": detected_scoring,
    })


@api_bp.route('/api/advisor/<int:roster_id>', methods=['GET'])
def get_lineup_advisor(roster_id: int):
    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    team = teams_by_roster.get(roster_id)
    if team is None:
        return jsonify({"error": "Team not found"}), 404

    rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
    raw_roster = next(
        (r for r in rosters_raw if isinstance(r, dict) and r.get("roster_id") == roster_id),
        {},
    )
    players_map = get_nfl_players_map()
    settings = league.get("settings") or {}
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    max_week = max(1, min(18, max(games_played, int(settings.get("leg") or 1))))
    weekly_data = fetch_league_weekly_matchups(league_id, max_week)

    chain_meta = sync_league_chain_player_stats(
        league_id,
        prefetched_league=league,
        prefetched_weekly=weekly_data,
    )
    chain_ids = [item["league_id"] for item in chain_meta]
    multi_season_stats = storage.get_multi_season_player_stats(chain_ids)
    current_season_str = str(summary.get("season") or "")

    starter_ids = [str(pid) for pid in (raw_roster.get("starters") or []) if pid and pid != "0"]
    starter_set = set(starter_ids)
    reserve_ids = [str(pid) for pid in (raw_roster.get("reserve") or []) if pid and pid != "0"]
    reserve_set = set(reserve_ids)
    taxi_set = {str(pid) for pid in (raw_roster.get("taxi") or []) if pid and pid != "0"}
    all_ids = [str(pid) for pid in (raw_roster.get("players") or []) if pid]
    bench_ids = [
        pid for pid in all_ids
        if pid not in starter_set and pid not in reserve_set and pid not in taxi_set
    ]

    boris_scoring = borischen_client.detect_scoring_format(league.get("scoring_settings"))
    pos_tiers: dict = {}
    flex_tiers: dict = {}
    boris_updated: str | None = None
    target_week = max(1, min(18, int(settings.get("leg") or max_week or 1)))
    weekly_proj_map: dict = {}
    week_opponents: dict[str, str] = {}
    bye_teams: set[str] = set()
    bye_player_ids: set[str] = set()

    if not current_app.config.get("TESTING"):
        try:
            pos_tiers, flex_tiers, boris_updated = borischen_client.lookup_player_tiers(boris_scoring)
        except Exception:
            pos_tiers, flex_tiers, boris_updated = {}, {}, None
        try:
            season_int = int(current_season_str) if current_season_str.isdigit() else 2026
            sched_bundle = fetch_sleeper_weekly_schedule_and_projections(season_int, target_week)
            weekly_proj_map = sched_bundle.get("projections") or {}
            week_opponents = sched_bundle.get("opponents") or {}
            bye_teams = sched_bundle.get("bye_teams") or set()
            bye_player_ids = sched_bundle.get("bye_player_ids") or set()
        except Exception:
            weekly_proj_map, week_opponents, bye_teams, bye_player_ids = {}, {}, set(), set()

    out_statuses = {"Out", "IR", "Injured Reserve", "PUP", "Suspended", "Sus", "COV"}
    scoring_settings = league.get("scoring_settings") or {}

    player_records: dict[str, dict] = {}
    for pid in starter_ids + bench_ids + reserve_ids:
        if pid in player_records:
            continue
        meta = players_map.get(pid, {})
        pos = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
        nfl_team = (meta.get("team") or (pid if pos == "DEF" else None))
        nfl_team_u = str(nfl_team).upper() if nfl_team else None
        injury_status = meta.get("injury_status")

        on_bye = bool(
            (nfl_team_u and nfl_team_u in bye_teams)
            or (pid in bye_player_ids)
        )
        is_out = bool(injury_status in out_statuses)

        career = analytics.compute_player_career_projection(
            multi_season_stats.get(pid, {}),
            current_season=current_season_str,
            position=pos,
        )
        cur_season_summary = next(
            (s for s in career["seasons"] if s["season"] == current_season_str),
            None,
        )
        name = meta.get("name") or pid
        nm = borischen_client.norm_player_name(name)
        tier_info = (
            pos_tiers.get((nm, pos))
            or (pos_tiers.get((pid.lower(), "DEF")) if pos == "DEF" else None)
        )
        flex_info = flex_tiers.get(nm) if pos in ("RB", "WR", "TE") else None

        ros_proj = career["projected_ppg"] or 0.0
        live_stats = weekly_proj_map.get(pid)
        live_pts = _score_projected_stats(live_stats, scoring_settings) if live_stats else None

        if on_bye or is_out:
            week_proj = 0.0
            floor_val = 0.0
            ceil_val = 0.0
            eff_tier = None
            eff_rank = None
            eff_flex_tier = None
            eff_flex_rank = None
            proj_source = "bye" if on_bye else "out"
        elif live_pts is not None:
            week_proj = round(max(0.0, live_pts), 2)
            # Keep player's empirical spread scaled cleanly around this week's live Sleeper projection
            half_span = max(2.0, ((career["ceiling"] or 0.0) - (career["floor"] or 0.0)) / 2.0)
            floor_val = round(max(0.0, week_proj - half_span), 2)
            ceil_val = round(week_proj + half_span, 2)
            eff_tier = tier_info["tier"] if tier_info else None
            eff_rank = tier_info["rank"] if tier_info else None
            eff_flex_tier = flex_info["tier"] if flex_info else None
            eff_flex_rank = flex_info["rank"] if flex_info else None
            proj_source = "sleeper_weekly"
        else:
            week_proj = ros_proj
            floor_val = career["floor"] or 0.0
            ceil_val = career["ceiling"] or 0.0
            eff_tier = tier_info["tier"] if tier_info else None
            eff_rank = tier_info["rank"] if tier_info else None
            eff_flex_tier = flex_info["tier"] if flex_info else None
            eff_flex_rank = flex_info["rank"] if flex_info else None
            proj_source = "rolling_ppg"

        player_records[pid] = {
            "player_id": pid,
            "name": name,
            "position": pos,
            "nfl_team": nfl_team,
            "opponent": "BYE" if on_bye else week_opponents.get(nfl_team_u) if nfl_team_u else None,
            "on_bye": on_bye,
            "is_out": is_out,
            "injury_status": injury_status,
            "projected_ppg": week_proj,
            "ros_projected_ppg": ros_proj,
            "projection_source": proj_source,
            "floor": floor_val,
            "ceiling": ceil_val,
            "boom_pct": career["boom_pct"],
            "bust_pct": career["bust_pct"],
            "season_points": cur_season_summary["total_points"] if cur_season_summary else 0.0,
            "season_ppg": cur_season_summary["ppg"] if cur_season_summary else 0.0,
            "boris_tier": eff_tier,
            "boris_rank": eff_rank,
            "boris_flex_tier": eff_flex_tier,
            "boris_flex_rank": eff_flex_rank,
        }

    advice = analytics.compute_start_sit_advice(
        roster_positions=league.get("roster_positions") or [],
        starter_ids=starter_ids,
        bench_ids=bench_ids,
        player_records=player_records,
    )

    reserve_list = [
        {
            **player_records[pid],
            "ready_to_activate": not player_records[pid]["is_out"],
        }
        for pid in reserve_ids
        if pid in player_records
    ]

    return jsonify({
        "league_id": league_id,
        "week": target_week,
        "bye_teams": sorted(bye_teams),
        "team": team,
        "boris_scoring": boris_scoring,
        "boris_updated": boris_updated,
        "reserve": reserve_list,
        **advice,
    })


@api_bp.route('/api/rivalries-awards', methods=['GET'])
def get_rivalries_and_awards():
    provider, league_id, season, _ = _resolve_source_context()
    if provider is not None:
        if not hasattr(provider, "get_rivalries_and_awards"):
            raise SleeperAPIError(
                f"Rivalries & Awards is not available for {provider.label}", 400
            )
        return jsonify(provider.get_rivalries_and_awards(league_id, season))

    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    completed_weeks = regular_season_weeks if league.get("status") == "complete" else min(regular_season_weeks, games_played)

    current_weekly = fetch_league_weekly_matchups(league_id, max(1, completed_weeks))
    awards = analytics.compute_league_awards(
        standings=standings,
        weekly_data=current_weekly,
        roster_positions=league.get("roster_positions") or [],
        players_map=players_map,
        teams_by_roster=teams_by_roster,
        completed_weeks=completed_weeks,
    )

    seasons_matchups: list[tuple[str, dict[int, dict], dict[int, list[dict]]]] = [
        (str(summary.get("season") or ""), teams_by_roster, current_weekly)
    ]
    visited = {league_id}
    prev_id = summary.get("previous_league_id")
    current_prev = str(prev_id) if prev_id else None

    for _ in range(7):
        if not current_prev or current_prev in visited:
            break
        visited.add(current_prev)
        try:
            prev_summary, prev_league = fetch_league_summary(current_prev, include_nfl_state=False)
            prev_standings, prev_by_roster = build_team_profiles(current_prev)
        except SleeperAPIError:
            break
        prev_settings = prev_league.get("settings") or {}
        prev_playoff_start = int(prev_settings.get("playoff_week_start") or 15)
        prev_reg_weeks = max(1, prev_playoff_start - 1)
        prev_games = max((t["wins"] + t["losses"] + t["ties"]) for t in prev_standings) if prev_standings else 0
        prev_completed = prev_reg_weeks if prev_league.get("status") == "complete" else min(prev_reg_weeks, prev_games)
        if prev_completed > 0:
            seasons_matchups.append((
                str(prev_summary.get("season") or ""),
                prev_by_roster,
                fetch_league_weekly_matchups(current_prev, prev_completed),
            ))
        next_prev = prev_summary.get("previous_league_id")
        current_prev = str(next_prev) if next_prev else None

    h2h = analytics.compute_h2h_matrix(
        seasons_matchups=seasons_matchups,
        current_standings=standings,
    )

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "completed_weeks": completed_weeks,
        "seasons_counted": len(seasons_matchups),
        "awards": awards,
        "h2h": h2h,
    })


@api_bp.route('/api/user-leagues', methods=['GET'])
def lookup_user_leagues():
    username = (request.args.get("username") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", username):
        raise SleeperAPIError("Invalid Sleeper username", 400)

    raw_season = (request.args.get("season") or "").strip()
    auto_fallback = not raw_season or request.args.get("auto_fallback") in ("1", "true", "yes")
    season = raw_season or "2026"
    if not re.fullmatch(r"\d{4}", season):
        raise SleeperAPIError("Invalid season year", 400)

    user = sleeper_get(f"/user/{username}")
    if not isinstance(user, dict) or not user.get("user_id"):
        raise SleeperAPIError("Sleeper user not found", 404)

    user_id = str(user["user_id"])
    leagues_raw = sleeper_get(f"/user/{user_id}/leagues/nfl/{season}")
    if not isinstance(leagues_raw, list):
        leagues_raw = []

    resolved_season = season
    if not leagues_raw and auto_fallback:
        for fallback_year in range(int(season) - 1, max(2020, int(season) - 3), -1):
            candidate = sleeper_get(f"/user/{user_id}/leagues/nfl/{fallback_year}")
            if isinstance(candidate, list) and candidate:
                leagues_raw = candidate
                resolved_season = str(fallback_year)
                break

    leagues = []
    for lg in leagues_raw:
        if not isinstance(lg, dict) or not lg.get("league_id"):
            continue
        lg_settings = lg.get("settings") or {}
        raw_type = lg_settings.get("type")
        league_type = {0: "redraft", 1: "keeper", 2: "dynasty"}.get(raw_type, "redraft")
        leagues.append({
            "league_id": str(lg["league_id"]),
            "name": lg.get("name"),
            "season": lg.get("season"),
            "status": lg.get("status"),
            "total_rosters": lg.get("total_rosters"),
            "league_type": league_type,
            "avatar_url": build_avatar_url(lg.get("avatar")),
        })

    # Put active / dynasty leagues neatly organized
    leagues.sort(key=lambda item: (item["league_type"] != "dynasty", item["name"] or ""))
    return jsonify({
        "user": {
            "user_id": user_id,
            "username": user.get("username"),
            "display_name": user.get("display_name") or user.get("username"),
            "avatar_url": build_avatar_url(user.get("avatar")),
        },
        "season": resolved_season,
        "requested_season": season,
        "leagues": leagues,
    })


@api_bp.route('/api/dynasty', methods=['GET'])
def get_dynasty_hub():
    raw_id = (request.args.get("league_id") or DEFAULT_DYNASTY_LEAGUE_ID or "").strip()
    league_id = validate_league_id(raw_id)

    summary, raw_league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
    players_map = get_nfl_players_map()

    try:
        traded_picks = sleeper_get(f"/league/{league_id}/traded_picks")
        if not isinstance(traded_picks, list):
            traded_picks = []
    except SleeperAPIError:
        traded_picks = []

    try:
        drafts_raw = sleeper_get(f"/league/{league_id}/drafts")
        if not isinstance(drafts_raw, list):
            drafts_raw = []
    except SleeperAPIError:
        drafts_raw = []

    rookie_rounds = None
    for d in drafts_raw:
        if not isinstance(d, dict):
            continue
        d_rounds = (d.get("settings") or {}).get("rounds")
        if isinstance(d_rounds, int) and 1 <= d_rounds <= 7:
            rookie_rounds = d_rounds
            break
    if rookie_rounds is None:
        cfg_rounds = (raw_league.get("settings") or {}).get("draft_rounds")
        if isinstance(cfg_rounds, int) and 1 <= cfg_rounds <= 7:
            rookie_rounds = cfg_rounds

    include_current_year_picks = any(
        isinstance(d, dict) and d.get("status") != "complete"
        for d in drafts_raw
    )

    overview = analytics.compute_dynasty_overview(
        season=str(summary.get("season") or "2026"),
        standings=standings,
        rosters_raw=rosters_raw if isinstance(rosters_raw, list) else [],
        traded_picks=traded_picks,
        players_map=players_map,
        teams_by_roster=teams_by_roster,
        include_current_year_picks=include_current_year_picks,
        rookie_rounds=rookie_rounds,
    )

    return jsonify({
        "league": summary,
        **overview,
    })


def _resolve_wrapped_completed_weeks(
    league: dict, standings: list[dict], scope: str
) -> int:
    """Resolve completed weeks for Season Wrapped (regular season or full 17-week run)."""
    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    if scope == "full":
        if league.get("status") == "complete":
            return 17
        return min(17, max(games_played, int(settings.get("leg") or games_played)))
    if league.get("status") == "complete":
        return regular_season_weeks
    return min(regular_season_weeks, games_played)


def _attach_manager_ai_narratives(
    wrapped: dict,
    ledger_league_key: str,
    season_str: str,
    completed_weeks: int,
    refresh_ai: bool,
) -> dict:
    """Populate Personal Manager Wrapped Cards with cached or live chat-model blurbs."""
    manager_cards = wrapped.get("manager_cards") or []
    safe_tone = wrapped.get("tone") or "roast"
    llm_cfg = analytics.resolve_llm_config()

    if not refresh_ai and completed_weeks > 0 and manager_cards:
        cached = storage.get_wrapped_narratives(
            league_id=ledger_league_key,
            season=season_str,
            completed_weeks=completed_weeks,
            tone=safe_tone,
        )
        if cached and cached.get("narratives"):
            narratives = cached["narratives"]
            for card in manager_cards:
                blurb = narratives.get(card["roster_id"])
                if blurb:
                    card["ai_blurb"] = blurb
                    card["blurb_source"] = "ai_cache"
            return {
                "enabled": llm_cfg is not None,
                "active": True,
                "cached": True,
                "provider": cached["provider"],
                "model": cached["model"],
                "generated_at": cached["generated_at"],
            }

    if llm_cfg is None:
        return {
            "enabled": False,
            "active": False,
            "cached": False,
            "reason": "Set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY in backend/.env to enable AI-written manager cards.",
        }

    if not manager_cards or completed_weeks <= 0:
        return {"enabled": True, "active": False, "cached": False}

    try:
        blurbs, meta = analytics.generate_manager_wrapped_blurbs(
            league_name=wrapped.get("league_name") or "Fantasy League",
            season=season_str,
            completed_weeks=completed_weeks,
            tone=safe_tone,
            manager_cards=manager_cards,
        )
        if blurbs:
            storage.upsert_wrapped_narratives(
                league_id=ledger_league_key,
                season=season_str,
                completed_weeks=completed_weeks,
                tone=safe_tone,
                provider=meta["provider"],
                model=meta["model"],
                narratives=blurbs,
            )
            for card in manager_cards:
                blurb = blurbs.get(card["roster_id"])
                if blurb:
                    card["ai_blurb"] = blurb
                    card["blurb_source"] = "ai"
            return {
                "enabled": True,
                "active": True,
                "cached": False,
                "provider": meta["provider"],
                "model": meta["model"],
            }
        return {
            "enabled": True,
            "active": False,
            "cached": False,
            "error": "Chat model returned an empty response; showing template copy.",
        }
    except Exception as exc:  # noqa: BLE001 - graceful fallback to deterministic template
        current_app.logger.warning("Wrapped LLM generation skipped: %s", exc)
        return {
            "enabled": True,
            "active": False,
            "cached": False,
            "error": "Chat model request failed; showing template copy.",
        }


@api_bp.route('/api/wrapped', methods=['GET'])
def get_season_wrapped():
    tone = (request.args.get("tone") or "roast").strip().lower()
    scope = (request.args.get("scope") or "regular").strip().lower()
    refresh_ai = request.args.get("refresh_ai") in ("1", "true", "yes")
    provider, league_id, season, auth = _resolve_source_context()

    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, teams_by_roster = provider.get_standings(league_id, season, auth=auth)
        completed_weeks = _resolve_wrapped_completed_weeks(league, standings, scope)
        weekly_data = (
            provider.get_all_weekly_matchups(league_id, completed_weeks, season, auth=auth)
            if completed_weeks > 0
            else {}
        )
        weekly_transactions = None
        ledger_league_key = f"{provider.id}:{league_id}"
        players_map = {}
    else:
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = build_team_profiles(league_id)
        completed_weeks = _resolve_wrapped_completed_weeks(league, standings, scope)
        weeks = list(range(1, max(1, completed_weeks) + 1)) if completed_weeks > 0 else []
        weekly_data = fetch_weeks_matchups(league_id, weeks) if weeks else {}
        weekly_transactions = fetch_weeks_transactions(league_id, weeks) if weeks else {}
        ledger_league_key = str(league_id)
        players_map = get_nfl_players_map()

    wrapped = analytics.compute_season_wrapped(
        league_summary=summary,
        standings=standings,
        weekly_data=weekly_data,
        roster_positions=league.get("roster_positions") or [],
        players_map=players_map,
        teams_by_roster=teams_by_roster,
        completed_weeks=completed_weeks,
        weekly_transactions=weekly_transactions,
        tone=tone,
    )
    season_str = str(summary.get("season") or season)
    ledger_entries = wrapped.pop("ledger_entries", [])
    persisted_count = storage.upsert_season_ledger_entries(
        league_id=ledger_league_key,
        season=season_str,
        entries=ledger_entries,
        max_week=completed_weeks,
    )
    wrapped["ai_status"] = _attach_manager_ai_narratives(
        wrapped=wrapped,
        ledger_league_key=ledger_league_key,
        season_str=season_str,
        completed_weeks=completed_weeks,
        refresh_ai=refresh_ai,
    )
    wrapped["ledger_persisted_count"] = persisted_count
    wrapped["scope"] = "full" if scope == "full" else "regular"
    return jsonify(wrapped)


def _resolve_league_season_state(league: dict, standings: list[dict]) -> tuple[int, int, int]:
    """Return (regular_season_weeks, playoff_teams, completed_weeks) consistently across routes."""
    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    default_playoff_teams = min(6, max(1, len(standings) // 2))
    playoff_teams = max(
        1,
        min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams)),
    ) if standings else 0
    games_played = max(((t["wins"] + t["losses"] + t["ties"]) for t in standings), default=0)
    completed_weeks = (
        regular_season_weeks
        if league.get("status") == "complete"
        else min(regular_season_weeks, games_played)
    )
    return regular_season_weeks, playoff_teams, completed_weeks


def _load_trade_calculator_context(league_id: str) -> tuple[dict, dict]:
    """Load league, rosters, weekly matchups, and FantasyCalc payload for Calculator & Finder."""
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, _ = build_team_profiles(league_id)
    raw_rosters = sleeper_get(f"/league/{league_id}/rosters")
    if not isinstance(raw_rosters, list):
        raw_rosters = []
    players_map = get_nfl_players_map()
    _, _, completed_weeks = _resolve_league_season_state(league, standings)
    weekly_data = (
        fetch_weeks_matchups(league_id, list(range(1, completed_weeks + 1)))
        if completed_weeks > 0
        else {}
    )

    raw_dyn = request.args.get("is_dynasty")
    is_dynasty_override = None
    if raw_dyn is not None and raw_dyn != "":
        is_dynasty_override = raw_dyn.strip().lower() in ("1", "true", "yes", "dynasty")

    raw_qbs = request.args.get("num_qbs")
    num_qbs_override = None
    if raw_qbs is not None and raw_qbs != "":
        try:
            num_qbs_override = int(raw_qbs)
        except ValueError:
            num_qbs_override = None

    ppr_override = request.args.get("ppr")
    force_refresh = request.args.get("refresh") in ("1", "true", "yes")

    calc_payload = fantasycalc_client.build_trade_calculator_payload(
        league_summary=summary,
        league_raw=league,
        standings=standings,
        raw_rosters=raw_rosters,
        players_map=players_map,
        weekly_data=weekly_data,
        is_dynasty_override=is_dynasty_override,
        ppr_override=ppr_override,
        num_qbs_override=num_qbs_override,
        force_refresh=force_refresh,
    )
    return summary, calc_payload


@api_bp.route('/api/playoffs/machine', methods=['GET', 'POST'])
def playoff_what_if_machine():
    """Interactive What-If Playoff Machine supporting live remaining weeks & Time-Machine replays."""
    provider, league_id, season, auth = _resolve_source_context()
    body = request.get_json(silent=True) if request.method == "POST" else {}
    if not isinstance(body, dict):
        body = {}

    raw_from_week = body.get("from_week") if "from_week" in body else request.args.get("from_week")
    from_week = None
    if raw_from_week is not None and str(raw_from_week).strip() != "":
        try:
            from_week = int(raw_from_week)
        except (TypeError, ValueError) as exc:
            raise SleeperAPIError("Invalid from_week parameter", 400) from exc

    picks = body.get("picks") if isinstance(body.get("picks"), dict) else {}

    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        regular_season_weeks, playoff_teams, completed_weeks = _resolve_league_season_state(league, standings)
        weekly_data = provider.get_all_weekly_matchups(league_id, regular_season_weeks, season, auth=auth)
    else:
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, _ = build_team_profiles(league_id)
        regular_season_weeks, playoff_teams, completed_weeks = _resolve_league_season_state(league, standings)
        weekly_data = fetch_weeks_matchups(league_id, list(range(1, regular_season_weeks + 1)))

    result = build_what_if_playoff_machine(
        teams=standings,
        weekly_data=weekly_data,
        playoff_teams=playoff_teams,
        regular_season_weeks=regular_season_weeks,
        completed_weeks=completed_weeks,
        from_week=from_week,
        picks=picks,
        simulations=2000,
    )
    result["league_id"] = summary.get("league_id", league_id)
    result["league_name"] = summary.get("name")
    return jsonify(result)


@api_bp.route('/api/trade-calculator', methods=['GET'])
def get_trade_calculator():
    """Return every roster enriched with live FantasyCalc market values & projected PPG."""
    league_id = resolve_league_id()
    _, payload = _load_trade_calculator_context(league_id)
    return jsonify(payload)


@api_bp.route('/api/recap', methods=['GET'])
def get_tuesday_recap():
    """Return a ready-to-share Tuesday League Recap for a completed week."""
    provider, league_id, season, auth = _resolve_source_context()
    raw_week = request.args.get("week")
    target_week = None
    if raw_week is not None and raw_week.strip() != "":
        try:
            target_week = int(raw_week)
        except ValueError as exc:
            raise SleeperAPIError("Invalid week parameter", 400) from exc

    if provider is not None:
        summary, league = provider.get_league(league_id, season, auth=auth)
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        max_week = max(1, min(18, playoff_week_start))
        weekly_data = provider.get_all_weekly_matchups(league_id, max_week, season, auth=auth)
        players_map = {}
    else:
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, _ = build_team_profiles(league_id)
        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        max_week = max(1, min(18, playoff_week_start))
        weekly_data = fetch_weeks_matchups(league_id, list(range(1, max_week + 1)))
        players_map = get_nfl_players_map()

    recap = analytics.build_tuesday_recap(
        league_summary=summary,
        standings=standings,
        weekly_data=weekly_data,
        target_week=target_week,
        players_map=players_map,
        roster_positions=league.get("roster_positions") or [],
    )
    return jsonify(recap)


@api_bp.route('/api/trending-waivers', methods=['GET'])
def get_trending_waivers():
    """Return Sleeper's live 24h/48h/7d trending adds & drops filtered against league rosters."""
    league_id = resolve_league_id()
    raw_hours = (request.args.get("hours") or "24").strip()
    try:
        hours = int(raw_hours)
    except ValueError:
        hours = 24
    hours = min((24, 48, 168), key=lambda h: abs(h - max(1, min(168, hours))))
    force_refresh = request.args.get("refresh") in ("1", "true", "yes")

    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    raw_rosters = sleeper_get(f"/league/{league_id}/rosters")
    if not isinstance(raw_rosters, list):
        raw_rosters = []
    players_map = get_nfl_players_map()

    owner_by_pid: dict[str, dict] = {}
    for roster in raw_rosters:
        if not isinstance(roster, dict):
            continue
        rid = roster.get("roster_id")
        team = teams_by_roster.get(rid) or {}
        for pid in (
            (roster.get("players") or [])
            + (roster.get("reserve") or [])
            + (roster.get("taxi") or [])
        ):
            if pid:
                owner_by_pid[str(pid)] = {
                    "roster_id": rid,
                    "team_name": team.get("team_name") or f"Team {rid}",
                    "display_name": team.get("display_name") or "",
                }

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_adds = pool.submit(
            fetch_sleeper_trending_players, "add", hours, 60, force_refresh
        )
        f_drops = pool.submit(
            fetch_sleeper_trending_players, "drop", hours, 60, force_refresh
        )
        raw_adds = f_adds.result()
        raw_drops = f_drops.result()

    # Best-effort Boris Chen weekly tier lookup so trending gems show their consensus tier
    pos_tier_lookup: dict = {}
    flex_tier_lookup: dict = {}
    try:
        scoring_fmt = borischen_client.detect_scoring_format(league.get("scoring_settings") or {})
        pos_tier_lookup, flex_tier_lookup, _ = borischen_client.lookup_player_tiers(scoring_fmt)
    except Exception:  # noqa: BLE001
        pos_tier_lookup, flex_tier_lookup = {}, {}

    def _enrich(raw_items: list[dict]) -> list[dict]:
        enriched = []
        for idx, item in enumerate(raw_items, start=1):
            pid = str(item["player_id"])
            meta = players_map.get(pid) or {}
            pos = (meta.get("position") or ("DEF" if pid.isalpha() else "")).upper()
            if not pos:
                pos = "FLEX"
            name = meta.get("name") or meta.get("full_name") or pid
            nfl_team = meta.get("team") or (pid if pos == "DEF" else None)
            owner = owner_by_pid.get(pid)

            norm_nm = borischen_client.norm_player_name(name)
            tier_info = (
                pos_tier_lookup.get((norm_nm, pos))
                or (pos_tier_lookup.get((pid.lower(), "DEF")) if pos == "DEF" else None)
                or flex_tier_lookup.get(norm_nm)
            )
            enriched.append({
                "rank": idx,
                "player_id": pid,
                "name": name,
                "position": pos,
                "nfl_team": nfl_team,
                "injury_status": meta.get("injury_status"),
                "count": int(item.get("count") or 0),
                "is_fa": owner is None,
                "owner_roster_id": owner["roster_id"] if owner else None,
                "owner_team": owner["team_name"] if owner else None,
                "owner_display_name": owner["display_name"] if owner else None,
                "boris_tier": tier_info.get("tier") if tier_info else None,
            })
        return enriched

    all_adds = _enrich(raw_adds)
    all_drops = _enrich(raw_drops)
    available_adds = [p for p in all_adds if p["is_fa"]]

    return jsonify({
        "league_id": summary.get("league_id", league_id),
        "league_name": summary.get("name"),
        "lookback_hours": hours,
        "available_adds_count": len(available_adds),
        "available_adds": available_adds,
        "all_adds": all_adds,
        "all_drops": all_drops,
    })


@api_bp.route('/api/trade-finder', methods=['GET'])
def get_auto_trade_finder():
    """Scan all league rosters with FantasyCalc values to generate mutual win-win trade offers."""
    league_id = resolve_league_id()
    raw_rid = (request.args.get("roster_id") or "").strip()
    try:
        target_roster_id = int(raw_rid)
    except ValueError as exc:
        raise SleeperAPIError("Missing or invalid roster_id parameter", 400) from exc

    raw_partner = (request.args.get("partner_roster_id") or "").strip()
    partner_roster_id = None
    if raw_partner:
        try:
            partner_roster_id = int(raw_partner)
        except ValueError:
            partner_roster_id = None

    deal_type = (request.args.get("deal_type") or "all").strip().lower()
    summary, calc_payload = _load_trade_calculator_context(league_id)
    finder_payload = fantasycalc_client.find_fair_trades(
        calc_payload=calc_payload,
        target_roster_id=target_roster_id,
        max_results=12,
        partner_roster_id=partner_roster_id,
        deal_type=deal_type,
    )
    finder_payload["league_id"] = summary.get("league_id", league_id)
    finder_payload["league_name"] = summary.get("name")
    return jsonify(finder_payload)


@api_bp.route('/api/root-and-boo', methods=['GET'])
def get_root_and_boo_hub():
    """Aggregate all of a Sleeper user's active leagues into a Sunday Root & Boo Hub."""
    username = (request.args.get("username") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", username):
        raise SleeperAPIError("Invalid Sleeper username", 400)

    raw_season = (request.args.get("season") or "").strip()
    auto_fallback = not raw_season or request.args.get("auto_fallback") in ("1", "true", "yes")
    season = raw_season or "2026"
    if not re.fullmatch(r"\d{4}", season):
        raise SleeperAPIError("Invalid season year", 400)

    raw_week = (request.args.get("week") or "").strip()
    requested_week = None
    if raw_week:
        try:
            requested_week = max(1, min(18, int(raw_week)))
        except ValueError as exc:
            raise SleeperAPIError("Invalid week parameter", 400) from exc

    user = sleeper_get(f"/user/{username}")
    if not isinstance(user, dict) or not user.get("user_id"):
        raise SleeperAPIError("Sleeper user not found", 404)

    user_id = str(user["user_id"])
    leagues_raw = sleeper_get(f"/user/{user_id}/leagues/nfl/{season}")
    if not isinstance(leagues_raw, list):
        leagues_raw = []

    resolved_season = season
    if not leagues_raw and auto_fallback:
        for fallback_year in range(int(season) - 1, max(2020, int(season) - 3), -1):
            candidate = sleeper_get(f"/user/{user_id}/leagues/nfl/{fallback_year}")
            if isinstance(candidate, list) and candidate:
                leagues_raw = candidate
                resolved_season = str(fallback_year)
                break

    # Cap at 12 leagues so mega-portfolio users stay snappy & gentle on Sleeper's API
    target_leagues = [lg for lg in leagues_raw if isinstance(lg, dict) and lg.get("league_id")][:12]
    players_map = get_nfl_players_map()

    force_refresh = request.args.get("refresh") in ("1", "true", "yes")
    allow_cache = not (
        current_app.config.get("TESTING")
        and not current_app.config.get("ENABLE_SLEEPER_CACHE_IN_TESTS")
    )

    def _fetch_bundle(lg: dict) -> tuple[str, dict | None]:
        lid = str(lg["league_id"])
        lg_settings = lg.get("settings") or {}
        week_to_load = requested_week or max(1, min(18, int(lg_settings.get("leg") or 1)))
        try:
            rosters = sleeper_get(
                f"/league/{lid}/rosters", force_refresh=force_refresh, allow_cache=allow_cache
            )
            users_list = sleeper_get(
                f"/league/{lid}/users", force_refresh=force_refresh, allow_cache=allow_cache
            )
            matchups = sleeper_get(
                f"/league/{lid}/matchups/{week_to_load}",
                force_refresh=force_refresh,
                allow_cache=allow_cache,
            )
            return lid, {
                "week": week_to_load,
                "avatar_url": build_avatar_url(lg.get("avatar")),
                "rosters": rosters if isinstance(rosters, list) else [],
                "users": users_list if isinstance(users_list, list) else [],
                "matchups": matchups if isinstance(matchups, list) else [],
            }
        except SleeperAPIError:
            return lid, None

    league_bundles: dict[str, dict] = {}
    if target_leagues:
        with ThreadPoolExecutor(max_workers=min(6, len(target_leagues))) as pool:
            for lid, bundle in pool.map(_fetch_bundle, target_leagues):
                if bundle is not None:
                    league_bundles[lid] = bundle

    bye_teams_by_week: dict[int, set[str]] = {}
    if not current_app.config.get("TESTING") and league_bundles:
        season_int = int(resolved_season) if str(resolved_season).isdigit() else 2026
        distinct_weeks = {int(b.get("week") or 1) for b in league_bundles.values()}
        for wk_num in distinct_weeks:
            try:
                sched = fetch_sleeper_weekly_schedule_and_projections(season_int, wk_num)
                bye_teams_by_week[wk_num] = set(sched.get("bye_teams") or set())
            except Exception:  # noqa: BLE001
                bye_teams_by_week[wk_num] = set()

    user_obj = {
        "user_id": user_id,
        "username": user.get("username"),
        "display_name": user.get("display_name") or user.get("username"),
        "avatar_url": build_avatar_url(user.get("avatar")),
    }
    hub = analytics.build_root_and_boo_hub(
        user=user_obj,
        season=resolved_season,
        leagues_raw=target_leagues,
        league_bundles=league_bundles,
        players_map=players_map,
        requested_week=requested_week,
        bye_teams_by_week=bye_teams_by_week,
    )
    hub["total_leagues_found"] = len(leagues_raw)
    return jsonify(hub)



@api_bp.route('/api/compare', methods=['GET'])
def compare_two_teams():
    """Head-to-Head Tale of the Tape comparing any two rosters in a Sleeper league."""
    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    if len(standings) < 2:
        raise SleeperAPIError("Need at least two teams in the league to compare", 400)

    raw_a = (request.args.get("roster_a") or "").strip()
    raw_b = (request.args.get("roster_b") or "").strip()
    try:
        roster_a = int(raw_a) if raw_a else int(standings[0]["roster_id"])
        roster_b = int(raw_b) if raw_b else int(
            next(
                (t["roster_id"] for t in standings if int(t["roster_id"]) != roster_a),
                standings[1]["roster_id"],
            )
        )
    except ValueError as exc:
        raise SleeperAPIError("Invalid roster_a or roster_b parameter", 400) from exc

    if roster_a == roster_b:
        raise SleeperAPIError("Select two different teams to compare", 400)

    team_a_base = teams_by_roster.get(roster_a)
    team_b_base = teams_by_roster.get(roster_b)
    if team_a_base is None or team_b_base is None:
        return jsonify({"error": "One or both teams were not found in this league"}), 404

    rosters_raw = sleeper_get(f"/league/{league_id}/rosters")
    if not isinstance(rosters_raw, list):
        rosters_raw = []
    rosters_by_id = {
        int(r["roster_id"]): r
        for r in rosters_raw
        if isinstance(r, dict) and r.get("roster_id") is not None
    }
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    default_playoff_teams = min(6, max(1, len(standings) // 2))
    playoff_teams = max(
        1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams))
    )
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    completed_weeks = (
        regular_season_weeks
        if league.get("status") == "complete"
        else min(regular_season_weeks, games_played)
    )
    target_week = max(1, min(18, int(settings.get("leg") or max(1, completed_weeks))))
    current_season_str = str(summary.get("season") or "")
    roster_positions = league.get("roster_positions") or []

    weekly_data = fetch_league_weekly_matchups(league_id, max(1, regular_season_weeks))

    # 1. Manager analytics (All-Play, Efficiency, Luck) & Playoff odds
    mgr_analytics = analytics.compute_manager_analytics(
        standings=standings,
        weekly_data=weekly_data,
        roster_positions=roster_positions,
        players_map=players_map,
        completed_weeks=completed_weeks,
    )
    analytics_by_rid = {int(m["roster_id"]): m for m in mgr_analytics}

    playoff_sim = run_playoff_simulation(
        teams=standings,
        weekly_data=weekly_data,
        playoff_teams=playoff_teams,
        regular_season_weeks=regular_season_weeks,
        completed_weeks=completed_weeks,
        simulations=1000 if completed_weeks < regular_season_weeks else 0,
    )
    playoff_by_rid = {int(p["roster_id"]): p for p in playoff_sim}

    # 2. All-time H2H across linked Sleeper seasons (up to 7 previous seasons)
    seasons_matchups: list[tuple[str, dict[int, dict], dict[int, list[dict]]]] = [
        (current_season_str, teams_by_roster, weekly_data)
    ]
    visited = {league_id}
    current_prev = str(summary.get("previous_league_id")) if summary.get("previous_league_id") else None
    for _ in range(7):
        if not current_prev or current_prev in visited:
            break
        visited.add(current_prev)
        try:
            prev_summary, prev_league = fetch_league_summary(current_prev, include_nfl_state=False)
            prev_standings, prev_by_roster = build_team_profiles(current_prev)
        except SleeperAPIError:
            break
        prev_settings = prev_league.get("settings") or {}
        prev_playoff_start = int(prev_settings.get("playoff_week_start") or 15)
        prev_reg_weeks = max(1, prev_playoff_start - 1)
        prev_games = (
            max((t["wins"] + t["losses"] + t["ties"]) for t in prev_standings)
            if prev_standings
            else 0
        )
        prev_completed = (
            prev_reg_weeks
            if prev_league.get("status") == "complete"
            else min(prev_reg_weeks, prev_games)
        )
        if prev_completed > 0:
            seasons_matchups.append((
                str(prev_summary.get("season") or ""),
                prev_by_roster,
                fetch_league_weekly_matchups(current_prev, prev_completed),
            ))
        next_prev = prev_summary.get("previous_league_id")
        current_prev = str(next_prev) if next_prev else None

    h2h_all = analytics.compute_h2h_matrix(
        seasons_matchups=seasons_matchups,
        current_standings=standings,
    )
    key_a = str(team_a_base.get("owner_id") or team_a_base["team_name"])
    key_b = str(team_b_base.get("owner_id") or team_b_base["team_name"])
    cell_ab = (h2h_all.get("matrix") or {}).get(key_a, {}).get(key_b) or {
        "wins": 0,
        "losses": 0,
        "ties": 0,
        "pts_for": 0.0,
        "pts_against": 0.0,
        "games": [],
    }
    all_games = [
        {
            "season": g["season"],
            "week": g["week"],
            "a_pts": g["pts_for"],
            "b_pts": g["pts_against"],
            "winner": "a" if g["result"] == "W" else "b" if g["result"] == "L" else "tie",
        }
        for g in (cell_ab.get("games") or [])
    ]
    season_games = [g for g in all_games if str(g["season"]) == current_season_str]
    h2h_payload = {
        "a_wins": int(cell_ab.get("wins") or 0),
        "b_wins": int(cell_ab.get("losses") or 0),
        "ties": int(cell_ab.get("ties") or 0),
        "a_pts_for": round(float(cell_ab.get("pts_for") or 0.0), 2),
        "b_pts_for": round(float(cell_ab.get("pts_against") or 0.0), 2),
        "total_games": len(all_games),
        "seasons_counted": len(seasons_matchups),
        "games": all_games,
        "season_a_wins": sum(1 for g in season_games if g["winner"] == "a"),
        "season_b_wins": sum(1 for g in season_games if g["winner"] == "b"),
        "season_ties": sum(1 for g in season_games if g["winner"] == "tie"),
    }

    # 3. Live projections, Boris Chen tiers, and FantasyCalc values (best-effort)
    boris_scoring = borischen_client.detect_scoring_format(league.get("scoring_settings"))
    pos_tiers: dict = {}
    flex_tiers: dict = {}
    weekly_proj_map: dict = {}
    week_opponents: dict[str, str] = {}
    bye_teams: set[str] = set()
    bye_player_ids: set[str] = set()
    fc_by_sid: dict = {}
    fc_by_name_pos: dict = {}
    fc_available = False

    if not current_app.config.get("TESTING"):
        try:
            pos_tiers, flex_tiers, _ = borischen_client.lookup_player_tiers(boris_scoring)
        except Exception:
            pos_tiers, flex_tiers = {}, {}
        try:
            season_int = int(current_season_str) if current_season_str.isdigit() else 2026
            sched_bundle = fetch_sleeper_weekly_schedule_and_projections(season_int, target_week)
            weekly_proj_map = sched_bundle.get("projections") or {}
            week_opponents = sched_bundle.get("opponents") or {}
            bye_teams = sched_bundle.get("bye_teams") or set()
            bye_player_ids = sched_bundle.get("bye_player_ids") or set()
        except Exception:
            weekly_proj_map, week_opponents, bye_teams, bye_player_ids = {}, {}, set(), set()
        try:
            calc_settings = fantasycalc_client.detect_league_calc_settings(league)
            fc_bundle = fantasycalc_client.get_fantasycalc_values(**calc_settings)
            fc_available = bool(fc_bundle.get("available"))
            fc_by_sid = fc_bundle.get("by_sleeper_id") or {}
            fc_by_name_pos = fc_bundle.get("by_name_pos") or {}
        except Exception:
            fc_available = False

    stored_stats = storage.get_multi_season_player_stats([league_id])
    scoring_settings = league.get("scoring_settings") or {}
    out_statuses = {"Out", "IR", "Injured Reserve", "PUP", "Suspended", "Sus", "COV"}

    def _enrich_player(pid: str) -> dict:
        meta = players_map.get(pid) or {}
        pos = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
        nfl_team = meta.get("team") or (pid if pos == "DEF" else None)
        nfl_team_u = str(nfl_team).upper() if nfl_team else None
        injury_status = meta.get("injury_status")
        on_bye = bool((nfl_team_u and nfl_team_u in bye_teams) or (pid in bye_player_ids))
        is_out = bool(injury_status in out_statuses)
        name = meta.get("name") or pid

        nm = borischen_client.norm_player_name(name)
        tier_info = (
            pos_tiers.get((nm, pos))
            or (pos_tiers.get((pid.lower(), "DEF")) if pos == "DEF" else None)
        )
        flex_info = flex_tiers.get(nm) if pos in ("RB", "WR", "TE") else None

        live_stats = weekly_proj_map.get(pid)
        live_pts = _score_projected_stats(live_stats, scoring_settings) if live_stats else None
        if on_bye or is_out:
            wk_proj = 0.0
            eff_tier = None
        elif live_pts is not None:
            wk_proj = round(max(0.0, float(live_pts)), 2)
            eff_tier = tier_info["tier"] if tier_info else (flex_info["tier"] if flex_info else None)
        else:
            career = analytics.compute_player_career_projection(
                stored_stats.get(pid, {}),
                current_season=current_season_str,
                position=pos,
            )
            wk_proj = round(max(0.0, float(career.get("projected_ppg") or 0.0)), 2)
            eff_tier = tier_info["tier"] if tier_info else (flex_info["tier"] if flex_info else None)

        fc_rec = fc_by_sid.get(pid) or fc_by_name_pos.get(
            (fantasycalc_client.normalize_name(name), pos)
        )
        fc_val = int(fc_rec.get("value") or 0) if isinstance(fc_rec, dict) else 0

        return {
            "player_id": pid,
            "name": name,
            "position": pos,
            "nfl_team": nfl_team,
            "opponent": "BYE" if on_bye else (week_opponents.get(nfl_team_u) if nfl_team_u else None),
            "on_bye": on_bye,
            "is_out": is_out,
            "injury_status": injury_status,
            "projected_ppg": wk_proj,
            "boris_tier": eff_tier,
            "fc_value": fc_val,
        }

    def _build_team_summary(rid: int, base: dict) -> tuple[dict, list[dict], list[dict]]:
        raw_r = rosters_by_id.get(rid) or {}
        raw_starters = [str(p or "") for p in (raw_r.get("starters") or [])]
        starter_objs = [_enrich_player(pid) if pid and pid != "0" else None for pid in raw_starters]
        starter_set = {p["player_id"] for p in starter_objs if p}
        all_pids = [str(p) for p in (raw_r.get("players") or []) if p and p != "0"]
        all_objs = [_enrich_player(pid) for pid in dict.fromkeys(all_pids)]

        starters_fc = sum(p["fc_value"] for p in starter_objs if p)
        total_fc = sum(p["fc_value"] for p in all_objs)
        bench_fc = max(0, total_fc - starters_fc)
        proj_total = round(sum(p["projected_ppg"] for p in starter_objs if p), 2)

        mgr = analytics_by_rid.get(rid) or {}
        po = playoff_by_rid.get(rid) or {}
        wins = int(base.get("wins") or 0)
        losses = int(base.get("losses") or 0)
        ties = int(base.get("ties") or 0)
        gp = wins + losses + ties
        win_pct_val = round(((wins + 0.5 * ties) / gp) * 100.0, 1) if gp > 0 else 0.0
        fpts = round(float(base.get("fpts") or 0.0), 2)
        fpts_against = round(float(base.get("fpts_against") or 0.0), 2)

        summary_obj = {
            "roster_id": rid,
            "team_name": base.get("team_name"),
            "display_name": base.get("display_name"),
            "avatar_url": base.get("avatar_url"),
            "rank": base.get("rank"),
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "win_pct": win_pct_val,
            "fpts": fpts,
            "fpts_against": fpts_against,
            "point_diff": round(fpts - fpts_against, 2),
            "playoff_pct": po.get("playoff_pct"),
            "top_seed_pct": po.get("top_seed_pct"),
            "avg_weekly_points": po.get("avg_weekly_points") or (round(fpts / gp, 2) if gp > 0 else 0.0),
            "weekly_stdev": po.get("weekly_stdev") or 22.0,
            "all_play_wins": mgr.get("all_play_wins", 0),
            "all_play_losses": mgr.get("all_play_losses", 0),
            "all_play_ties": mgr.get("all_play_ties", 0),
            "all_play_win_pct": mgr.get("all_play_win_pct", 0.0),
            "efficiency_pct": mgr.get("coach_efficiency_pct", 0.0),
            "bench_points_lost": mgr.get("bench_points_lost", 0.0),
            "luck_wins": mgr.get("luck_wins", 0.0),
            "total_fc_value": total_fc,
            "starters_fc_value": starters_fc,
            "bench_fc_value": bench_fc,
            "projected_starter_total": proj_total,
            "bye_or_out_starters": sum(1 for p in starter_objs if p and (p["on_bye"] or p["is_out"])),
        }
        return summary_obj, starter_objs, all_objs

    team_a_obj, starters_a, roster_a_objs = _build_team_summary(roster_a, team_a_base)
    team_b_obj, starters_b, roster_b_objs = _build_team_summary(roster_b, team_b_base)

    # 4. Slot-by-slot starter matchup table
    starter_slots = [s for s in roster_positions if s not in ("BN", "IR", "TAXI")]
    slot_count = max(len(starter_slots), len(starters_a), len(starters_b))
    starter_matchups = []
    a_slot_wins = 0
    b_slot_wins = 0
    even_slots = 0

    for idx in range(slot_count):
        slot_label = starter_slots[idx] if idx < len(starter_slots) else f"SLOT {idx + 1}"
        pa = starters_a[idx] if idx < len(starters_a) else None
        pb = starters_b[idx] if idx < len(starters_b) else None
        if pa is None and pb is None:
            continue
        proj_a = pa["projected_ppg"] if pa else 0.0
        proj_b = pb["projected_ppg"] if pb else 0.0
        diff = round(proj_a - proj_b, 2)
        if diff >= 0.5:
            edge = "a"
            a_slot_wins += 1
        elif diff <= -0.5:
            edge = "b"
            b_slot_wins += 1
        else:
            edge = "even"
            even_slots += 1
        starter_matchups.append({
            "slot": slot_label,
            "player_a": pa,
            "player_b": pb,
            "proj_diff": diff,
            "edge": edge,
        })

    # 5. Positional group comparison (trade synergy + roster strength)
    positional_breakdown = []
    for pos in POSITION_ORDER:
        a_pos_all = [p for p in roster_a_objs if p["position"] == pos]
        b_pos_all = [p for p in roster_b_objs if p["position"] == pos]
        a_pos_start = [p for p in starters_a if p and p["position"] == pos]
        b_pos_start = [p for p in starters_b if p and p["position"] == pos]
        if not a_pos_all and not b_pos_all:
            continue
        a_val = sum(p["fc_value"] for p in a_pos_all)
        b_val = sum(p["fc_value"] for p in b_pos_all)
        a_sp = round(sum(p["projected_ppg"] for p in a_pos_start), 2)
        b_sp = round(sum(p["projected_ppg"] for p in b_pos_start), 2)
        if fc_available and (a_val > 0 or b_val > 0):
            edge = "a" if a_val - b_val >= 300 else "b" if b_val - a_val >= 300 else "even"
        else:
            edge = "a" if a_sp - b_sp >= 0.5 else "b" if b_sp - a_sp >= 0.5 else "even"
        positional_breakdown.append({
            "position": pos,
            "a_fc_value": a_val,
            "b_fc_value": b_val,
            "a_starter_proj": a_sp,
            "b_starter_proj": b_sp,
            "a_count": len(a_pos_all),
            "b_count": len(b_pos_all),
            "edge": edge,
        })

    # 6. Head-to-head pre-game win probability from projected starter totals + weekly volatility
    proj_a_tot = team_a_obj["projected_starter_total"]
    proj_b_tot = team_b_obj["projected_starter_total"]
    mean_a = proj_a_tot if proj_a_tot > 0 else team_a_obj["avg_weekly_points"]
    mean_b = proj_b_tot if proj_b_tot > 0 else team_b_obj["avg_weekly_points"]
    sigma = math.hypot(team_a_obj["weekly_stdev"] or 22.0, team_b_obj["weekly_stdev"] or 22.0) or 31.1
    z = (mean_a - mean_b) / sigma
    a_prob = max(5, min(95, int(round(0.5 * (1.0 + math.erf(z / math.sqrt(2.0))) * 100))))

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "season": current_season_str,
        "week": target_week,
        "fc_available": fc_available,
        "team_a": team_a_obj,
        "team_b": team_b_obj,
        "h2h": h2h_payload,
        "starter_matchups": starter_matchups,
        "slot_tally": {
            "a_wins": a_slot_wins,
            "b_wins": b_slot_wins,
            "even": even_slots,
            "proj_diff": round(proj_a_tot - proj_b_tot, 2),
        },
        "positional_breakdown": positional_breakdown,
        "win_probability": {
            "a_pct": a_prob,
            "b_pct": 100 - a_prob,
        },
    })


@api_bp.route('/api/commish', methods=['POST'])
def post_ask_the_commish():
    """The Commish: answer natural-language league questions grounded in live league data."""
    import commish_context

    return commish_context.handle_commish_request(
        resolve_league_season_state=_resolve_league_season_state,
        load_trade_calculator_context=_load_trade_calculator_context,
    )
