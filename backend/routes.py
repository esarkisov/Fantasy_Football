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


@api_bp.route('/api/league', methods=['GET'])
def get_league():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        summary, _ = provider.get_league(league_id, season, auth=auth)
        return jsonify(summary)
    summary, _ = fetch_league_summary(league_id, include_nfl_state=True)
    summary["provider"] = "sleeper"
    return jsonify(summary)


@api_bp.route('/api/standings', methods=['GET'])
def get_standings():
    provider, league_id, season, auth = _resolve_source_context()
    if provider is not None:
        standings, _ = provider.get_standings(league_id, season, auth=auth)
        return jsonify(standings)
    standings, _ = build_team_profiles(league_id)
    return jsonify(standings)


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



def _collect_linked_seasons_matchups(
    league_id: str,
    summary: dict,
    teams_by_roster: dict[int, dict],
    current_weekly: dict[int, list[dict]],
    max_prev: int = 7,
) -> list[tuple[str, dict[int, dict], dict[int, list[dict]]]]:
    """Walk previous_league_id links and return (season, teams_by_roster, weekly_matchups) tuples."""
    seasons_matchups: list[tuple[str, dict[int, dict], dict[int, list[dict]]]] = [
        (str(summary.get("season") or ""), teams_by_roster, current_weekly)
    ]
    visited = {league_id}
    prev_id = summary.get("previous_league_id")
    current_prev = str(prev_id) if prev_id else None

    for _ in range(max_prev):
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

    return seasons_matchups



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



@api_bp.route('/api/commish', methods=['POST'])
def post_ask_the_commish():
    """The Commish: answer natural-language league questions grounded in live league data."""
    import commish_context

    return commish_context.handle_commish_request(
        resolve_league_season_state=_resolve_league_season_state,
        load_trade_calculator_context=_load_trade_calculator_context,
    )


# Register modular domain endpoints onto the shared Blueprint.
from route_modules import compare as _compare_routes
from route_modules import history as _history_routes
from route_modules import insights as _insights_routes
from route_modules import players as _players_routes
from route_modules import tools as _tools_routes

_players_routes.register(api_bp)
_history_routes.register(api_bp)
_tools_routes.register(api_bp)
_compare_routes.register(api_bp)
_insights_routes.register(api_bp)
