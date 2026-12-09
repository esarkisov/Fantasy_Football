from concurrent.futures import ThreadPoolExecutor
import math
import os
import random
import re
import statistics
import threading
import time
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from dotenv import load_dotenv
from flask import Flask, Response, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import analytics
import cache
import storage

load_dotenv()

FRONTEND_DIST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
)
app = Flask(__name__, static_folder=None)

SLEEPER_BASE_URL = "https://api.sleeper.app/v1"
SLEEPER_AVATAR_THUMB_URL = "https://sleepercdn.com/avatars/thumbs"
REQUEST_HEADERS = {"User-Agent": "MyFantasyApp/1.0"}
REQUEST_TIMEOUT = (5, 10)


def _build_http_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16, max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(REQUEST_HEADERS)
    return session


http_session = _build_http_session()
DEFAULT_LEAGUE_ID = os.getenv("LEAGUE_ID", "1389533742569127936")
DEFAULT_DYNASTY_LEAGUE_ID = os.getenv("DYNASTY_LEAGUE_ID", "1332078771972345856")
API_CACHE_TTL_SECONDS = float(os.getenv("API_CACHE_TTL_SECONDS", "300"))
response_cache = cache.TTLCache(default_ttl=API_CACHE_TTL_SECONDS)

CACHEABLE_API_PREFIXES = (
    "/api/league",
    "/api/standings",
    "/api/matchups/",
    "/api/playoffs",
    "/api/top-players",
    "/api/players/",
    "/api/analytics",
    "/api/teams/",
    "/api/draft-report",
    "/api/brackets",
    "/api/seasons",
    "/api/trades",
    "/api/pickups",
    "/api/waivers",
    "/api/advisor/",
    "/api/rivalries-awards",
    "/api/user-leagues",
    "/api/dynasty",
    "/api/weekly-history",
    "/league",
    "/standings",
    "/matchups/",
    "/playoffs",
)


class SleeperAPIError(Exception):
    """Represents an upstream Sleeper API failure with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def sleeper_get(path: str):
    """Fetch JSON data from the Sleeper v1 API with connection pooling and error handling."""
    url = f"{SLEEPER_BASE_URL}{path}"
    try:
        response = http_session.get(url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT)
        if response.status_code == 404:
            raise SleeperAPIError("League or resource not found on Sleeper", 404)
        response.raise_for_status()
        data = response.json()
        if data is None:
            raise SleeperAPIError("League or resource not found on Sleeper", 404)
        return data
    except SleeperAPIError:
        raise
    except requests.Timeout as exc:
        raise SleeperAPIError("Sleeper API request timed out; please try again", 504) from exc
    except requests.ConnectionError as exc:
        raise SleeperAPIError(
            "Could not connect to Sleeper API (network or DNS error)", 503
        ) from exc
    except requests.HTTPError as exc:
        upstream_status = exc.response.status_code if exc.response is not None else None
        if upstream_status == 429:
            raise SleeperAPIError(
                "Sleeper API rate limit exceeded; please try again shortly", 429
            ) from exc
        if upstream_status is not None and upstream_status >= 500:
            raise SleeperAPIError(
                f"Sleeper API is temporarily unavailable (HTTP {upstream_status})", 502
            ) from exc
        detail = f" (HTTP {upstream_status})" if upstream_status is not None else ""
        raise SleeperAPIError(f"Sleeper API rejected request{detail}", 502) from exc
    except requests.RequestException as exc:
        raise SleeperAPIError(
            "Unexpected network error while contacting Sleeper API", 502
        ) from exc
    except ValueError as exc:
        raise SleeperAPIError("Invalid JSON response from Sleeper API", 502) from exc


def validate_league_id(raw_league_id: str | None = None) -> str:
    """Validate and return a numeric Sleeper league ID."""
    league_id = (raw_league_id or DEFAULT_LEAGUE_ID or "").strip()
    if not re.fullmatch(r"\d+", league_id):
        raise SleeperAPIError("Invalid league_id; expected a numeric Sleeper league ID", 400)
    return league_id


def resolve_league_id() -> str:
    """Resolve and validate the target Sleeper league ID from query params or env."""
    return validate_league_id(request.args.get("league_id"))


def combine_points(settings: dict, whole_key: str, decimal_key: str) -> float:
    """Combine Sleeper's integer and two-digit decimal point fields."""
    whole = settings.get(whole_key) or 0
    decimal = settings.get(decimal_key) or 0
    return round(float(whole) + float(decimal) / 100.0, 2)


def build_avatar_url(avatar_id: str | None) -> str | None:
    """Return Sleeper's thumbnail avatar URL when an avatar ID exists."""
    if not avatar_id:
        return None
    return f"{SLEEPER_AVATAR_THUMB_URL}/{avatar_id}"


def build_team_profiles(league_id: str) -> tuple[list[dict], dict[int, dict]]:
    """Fetch rosters and users for a league and return sorted profiles + lookup by roster_id."""
    rosters = sleeper_get(f"/league/{league_id}/rosters")
    users = sleeper_get(f"/league/{league_id}/users")

    if not isinstance(rosters, list) or not isinstance(users, list):
        raise SleeperAPIError("Unexpected response shape from Sleeper API", 502)

    users_by_id = {
        str(user.get("user_id")): user
        for user in users
        if isinstance(user, dict) and user.get("user_id") is not None
    }

    profiles = []
    for roster in rosters:
        if not isinstance(roster, dict):
            continue
        settings = roster.get("settings") or {}
        metadata = roster.get("metadata") or {}
        owner_id = str(roster.get("owner_id")) if roster.get("owner_id") is not None else None
        user = users_by_id.get(owner_id, {}) if owner_id else {}
        user_meta = user.get("metadata") or {}

        display_name = user.get("display_name") or user.get("username") or f"Team {roster.get('roster_id', '?')}"
        team_name = user_meta.get("team_name") or display_name
        wins = int(settings.get("wins") or 0)
        losses = int(settings.get("losses") or 0)
        ties = int(settings.get("ties") or 0)
        fpts = combine_points(settings, "fpts", "fpts_decimal")
        fpts_against = combine_points(settings, "fpts_against", "fpts_against_decimal")

        profiles.append({
            "roster_id": roster.get("roster_id"),
            "owner_id": owner_id,
            "team_name": team_name,
            "display_name": display_name,
            "username": user.get("username"),
            "avatar_url": build_avatar_url(user.get("avatar")),
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "fpts": fpts,
            "fpts_against": fpts_against,
            "waiver_position": settings.get("waiver_position"),
            "streak": metadata.get("streak"),
            "record": metadata.get("record"),
        })

    profiles.sort(key=lambda team: (team["wins"], team["ties"], team["fpts"]), reverse=True)
    ranked = [{"rank": idx, **team} for idx, team in enumerate(profiles, start=1)]
    by_roster_id = {
        team["roster_id"]: team
        for team in ranked
        if team["roster_id"] is not None
    }
    return ranked, by_roster_id


@app.errorhandler(SleeperAPIError)
def handle_sleeper_error(error: SleeperAPIError):
    return jsonify({"error": error.message}), error.status_code


@app.errorhandler(Exception)
def handle_unexpected_error(error: Exception):
    if isinstance(error, HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": error.description or error.name}), error.code
        return error
    app.logger.exception("Unhandled error on %s", request.path)
    return jsonify({"error": "Internal server error while processing league data"}), 500


def _cache_enabled() -> bool:
    if API_CACHE_TTL_SECONDS <= 0:
        return False
    if app.config.get("TESTING") and not app.config.get("ENABLE_CACHE_IN_TESTS"):
        return False
    return True


def _build_cache_key() -> str:
    params = sorted(
        (k, v) for k, v in request.args.items() if k not in ("refresh", "_")
    )
    return f"{request.path}?{urlencode(params)}"


@app.before_request
def check_response_cache():
    if request.method != "GET" or not _cache_enabled():
        return None
    if not request.path.startswith(CACHEABLE_API_PREFIXES):
        return None

    cache_key = _build_cache_key()
    g.cache_key = cache_key
    if request.args.get("refresh") in ("1", "true", "yes"):
        return None

    cached_body = response_cache.get(cache_key)
    if cached_body is not None:
        return Response(
            cached_body,
            status=200,
            mimetype="application/json",
            headers={"X-Cache": "HIT"},
        )
    return None


@app.after_request
def store_response_cache(response):
    cache_key = getattr(g, "cache_key", None)
    if (
        cache_key
        and request.method == "GET"
        and response.status_code == 200
        and response.headers.get("X-Cache") != "HIT"
        and _cache_enabled()
    ):
        response_cache.set(cache_key, response.get_data(as_text=True))
        response.headers["X-Cache"] = "MISS"
    return response


@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok"})


def fetch_league_summary(league_id: str, include_nfl_state: bool = True) -> tuple[dict, dict]:
    """Fetch and format a league summary along with the raw Sleeper league payload."""
    league = sleeper_get(f"/league/{league_id}")
    if not isinstance(league, dict):
        raise SleeperAPIError("Unexpected league payload from Sleeper API", 502)

    nfl_state = None
    if include_nfl_state:
        try:
            state_data = sleeper_get("/state/nfl")
            if isinstance(state_data, dict):
                nfl_state = {
                    "week": state_data.get("week"),
                    "season": state_data.get("season"),
                    "season_type": state_data.get("season_type"),
                }
        except SleeperAPIError:
            nfl_state = None

    league_settings = league.get("settings") or {}
    raw_type = league_settings.get("type")
    league_type = {0: "redraft", 1: "keeper", 2: "dynasty"}.get(raw_type, "redraft")
    summary = {
        "league_id": league.get("league_id", league_id),
        "name": league.get("name"),
        "season": league.get("season"),
        "status": league.get("status"),
        "sport": league.get("sport"),
        "league_type": league_type,
        "total_rosters": league.get("total_rosters"),
        "avatar_url": build_avatar_url(league.get("avatar")),
        "playoff_week_start": league_settings.get("playoff_week_start"),
        "playoff_teams": league_settings.get("playoff_teams"),
        "taxi_slots": league_settings.get("taxi_slots") or 0,
        "leg": league_settings.get("leg"),
        "previous_league_id": league.get("previous_league_id"),
        "roster_positions": league.get("roster_positions") or [],
        "nfl_state": nfl_state,
    }
    return summary, league


def format_matchups_payload(
    league_id: str,
    week: int,
    matchups_raw: list,
    teams_by_roster: dict[int, dict],
) -> dict:
    """Group raw Sleeper matchup entries by matchup_id and enrich with team metadata."""
    grouped: dict[int, list[dict]] = {}
    byes: list[dict] = []

    for entry in matchups_raw:
        if not isinstance(entry, dict):
            continue
        roster_id = entry.get("roster_id")
        team = teams_by_roster.get(roster_id, {})
        formatted_entry = {
            "roster_id": roster_id,
            "matchup_id": entry.get("matchup_id"),
            "points": round(float(entry.get("points") or 0), 2),
            "team_name": team.get("team_name") or f"Team {roster_id}",
            "display_name": team.get("display_name") or f"Team {roster_id}",
            "avatar_url": team.get("avatar_url"),
            "rank": team.get("rank"),
            "wins": team.get("wins"),
            "losses": team.get("losses"),
            "ties": team.get("ties"),
        }

        matchup_id = entry.get("matchup_id")
        if matchup_id is None:
            byes.append(formatted_entry)
        else:
            grouped.setdefault(int(matchup_id), []).append(formatted_entry)

    matchups = [
        {
            "matchup_id": matchup_id,
            "teams": sorted(grouped[matchup_id], key=lambda item: item["points"], reverse=True),
        }
        for matchup_id in sorted(grouped)
    ]

    return {
        "league_id": league_id,
        "week": week,
        "matchups": matchups,
        "byes": byes,
    }


@app.route('/league', methods=['GET'])
@app.route('/api/league', methods=['GET'])
def get_league():
    league_id = resolve_league_id()
    summary, _ = fetch_league_summary(league_id, include_nfl_state=True)
    return jsonify(summary)


@app.route('/standings', methods=['GET'])
@app.route('/api/standings', methods=['GET'])
def get_standings():
    league_id = resolve_league_id()
    standings, _ = build_team_profiles(league_id)
    return jsonify(standings)


@app.route('/matchups/<int:week>', methods=['GET'])
@app.route('/api/matchups/<int:week>', methods=['GET'])
def get_matchups(week: int):
    if week < 1 or week > 18:
        raise SleeperAPIError("Week must be between 1 and 18", 400)

    league_id = resolve_league_id()
    matchups_raw = sleeper_get(f"/league/{league_id}/matchups/{week}")
    if not isinstance(matchups_raw, list):
        raise SleeperAPIError("Unexpected matchups payload from Sleeper API", 502)

    _, teams_by_roster = build_team_profiles(league_id)
    return jsonify(format_matchups_payload(league_id, week, matchups_raw, teams_by_roster))


def fetch_week_matchups_safe(league_id: str, week: int) -> tuple[int, list[dict]]:
    """Fetch weekly matchups, returning an empty list if a future week isn't populated."""
    try:
        data = sleeper_get(f"/league/{league_id}/matchups/{week}")
        return week, data if isinstance(data, list) else []
    except SleeperAPIError:
        return week, []


def fetch_weeks_matchups(league_id: str, weeks: list[int]) -> dict[int, list[dict]]:
    """Concurrently fetch matchup payloads for an explicit list of weeks."""
    if not weeks:
        return {}
    weekly_data: dict[int, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        for week, payload in executor.map(
            lambda w: fetch_week_matchups_safe(league_id, w), weeks
        ):
            weekly_data[week] = payload
    return weekly_data


def fetch_weeks_transactions(league_id: str, weeks: list[int]) -> dict[int, list[dict]]:
    """Concurrently fetch transaction payloads for an explicit list of weeks."""
    if not weeks:
        return {}
    weekly_transactions: dict[int, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        for week, payload in executor.map(
            lambda w: fetch_week_transactions_safe(league_id, w), weeks
        ):
            weekly_transactions[week] = payload
    return weekly_transactions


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


@app.route('/playoffs', methods=['GET'])
@app.route('/api/playoffs', methods=['GET'])
def get_playoff_odds():
    league_id = resolve_league_id()
    return jsonify(compute_and_save_playoffs(league_id, auto_save=True))


@app.route('/api/weekly-history', methods=['GET'])
def get_weekly_history():
    league_id = resolve_league_id()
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


@app.route('/api/snapshots', methods=['GET'])
def get_snapshots():
    league_id = resolve_league_id()
    return jsonify(storage.list_snapshots(league_id))


@app.route('/api/snapshots', methods=['POST'])
def create_snapshot():
    league_id = resolve_league_id()
    payload = compute_and_save_playoffs(league_id, auto_save=True)
    response_cache.clear()
    return jsonify({
        "snapshot": payload.get("snapshot"),
        "playoff_odds": payload,
    }), 201


@app.route('/api/snapshots/<int:snapshot_id>', methods=['GET'])
def get_snapshot(snapshot_id: int):
    detail = storage.get_snapshot_detail(snapshot_id)
    if detail is None:
        return jsonify({"error": "Snapshot not found"}), 404
    return jsonify(detail)


POSITION_ORDER = ["QB", "RB", "WR", "TE", "K", "DEF"]
PLAYERS_MEM_CACHE_TTL_SECONDS = 6 * 3600
_players_mem_lock = threading.Lock()
_players_mem_cache: dict[str, tuple[float, dict[str, dict]]] = {}


def get_nfl_players_map() -> dict[str, dict]:
    """Return trimmed NFL player metadata, cached in memory (6h) and SQLite (24h)."""
    db_key = storage.get_db_path()
    now = time.monotonic()
    with _players_mem_lock:
        mem_entry = _players_mem_cache.get(db_key)
        if mem_entry is not None and now < mem_entry[0]:
            return mem_entry[1]

    cached = storage.get_cached_players(max_age_hours=24.0)
    if cached is not None and (not cached or any("age" in v for v in cached.values())):
        with _players_mem_lock:
            _players_mem_cache[db_key] = (now + PLAYERS_MEM_CACHE_TTL_SECONDS, cached)
        return cached

    raw_players = sleeper_get("/players/nfl")
    if not isinstance(raw_players, dict):
        raise SleeperAPIError("Unexpected players payload from Sleeper API", 502)

    trimmed: dict[str, dict] = {}
    for player_id, info in raw_players.items():
        if not isinstance(info, dict):
            continue
        full_name = (
            info.get("full_name")
            or " ".join(
                part for part in (info.get("first_name"), info.get("last_name")) if part
            ).strip()
            or str(player_id)
        )
        position = info.get("position") or ("DEF" if str(player_id).isalpha() else "OTHER")
        team = info.get("team") or (str(player_id) if position == "DEF" else None)
        trimmed[str(player_id)] = {
            "name": full_name,
            "position": position,
            "team": team,
            "age": info.get("age"),
            "years_exp": info.get("years_exp"),
        }

    storage.save_cached_players(trimmed)
    with _players_mem_lock:
        _players_mem_cache[db_key] = (time.monotonic() + PLAYERS_MEM_CACHE_TTL_SECONDS, trimmed)
    return trimmed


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


@app.route('/api/player-stats/sync', methods=['POST'])
def sync_player_stats():
    league_id = resolve_league_id()
    chain_meta = sync_league_chain_player_stats(league_id, force_refresh=True)
    response_cache.clear()
    return jsonify({
        "league_id": league_id,
        "synced_seasons": chain_meta,
    })


@app.route('/api/top-players', methods=['GET'])
def get_top_players():
    league_id = resolve_league_id()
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


def fetch_week_transactions_safe(league_id: str, week: int) -> tuple[int, list[dict]]:
    """Fetch weekly league transactions, returning an empty list if unavailable."""
    try:
        data = sleeper_get(f"/league/{league_id}/transactions/{week}")
        return week, data if isinstance(data, list) else []
    except SleeperAPIError:
        return week, []


@app.route('/api/players/<player_id>/history', methods=['GET'])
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
    )

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "player": {
            "player_id": player_id,
            "name": meta.get("name") or player_id,
            "position": meta.get("position") or ("DEF" if player_id.isalpha() else "OTHER"),
            "nfl_team": meta.get("team"),
            "total_points": round(total_points, 2),
        },
        "career": career,
        "draft": draft_history,
        "transactions": transactions,
        "weekly_scores": weekly_scores,
    })


def fetch_league_weekly_matchups(league_id: str, max_week: int) -> dict[int, list[dict]]:
    """Concurrently fetch matchup payloads for weeks 1..max_week."""
    return fetch_weeks_matchups(league_id, list(range(1, max(1, max_week) + 1)))


@app.route('/api/analytics', methods=['GET'])
def get_manager_analytics():
    league_id = resolve_league_id()
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, _ = build_team_profiles(league_id)
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    playoff_week_start = int(settings.get("playoff_week_start") or 15)
    regular_season_weeks = max(1, playoff_week_start - 1)
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    completed_weeks = regular_season_weeks if league.get("status") == "complete" else min(regular_season_weeks, games_played)

    weekly_data = fetch_league_weekly_matchups(league_id, max(1, completed_weeks))
    roster_positions = league.get("roster_positions") or []

    teams_analytics = analytics.compute_manager_analytics(
        standings=standings,
        weekly_data=weekly_data,
        roster_positions=roster_positions,
        players_map=players_map,
        completed_weeks=completed_weeks,
    )

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "completed_weeks": completed_weeks,
        "teams": teams_analytics,
    })


@app.route('/api/teams/<int:roster_id>', methods=['GET'])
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


@app.route('/api/draft-report', methods=['GET'])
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
                        "best_pick": pick,
                    }
                mgr = manager_agg[mgr_key]
                mgr["picks_count"] += 1
                mgr["total_points"] += pick["season_points"]
                mgr["total_value"] += pick["value_score"]
                if pick["value_score"] > mgr["best_pick"]["value_score"]:
                    mgr["best_pick"] = pick

        manager_grades = []
        for mgr in manager_agg.values():
            avg_val = mgr["total_value"] / mgr["picks_count"] if mgr["picks_count"] > 0 else 0.0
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


@app.route('/api/brackets', methods=['GET'])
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


@app.route('/api/seasons', methods=['GET'])
def get_seasons_history():
    league_id = resolve_league_id()
    seasons = []
    career: dict[str, dict] = {}
    visited: set[str] = set()
    current_id: str | None = league_id

    for _ in range(8):
        if not current_id or current_id in visited:
            break
        visited.add(current_id)
        try:
            summary, league = fetch_league_summary(current_id, include_nfl_state=False)
            standings, teams_by_roster = build_team_profiles(current_id)
        except SleeperAPIError:
            break

        champion_name = None
        if league.get("status") == "complete":
            try:
                wb = sleeper_get(f"/league/{current_id}/winners_bracket")
                if isinstance(wb, list):
                    final_match = next(
                        (m for m in wb if isinstance(m, dict) and m.get("p") == 1 and m.get("w")),
                        None,
                    )
                    if final_match:
                        champ = teams_by_roster.get(final_match["w"], {})
                        champion_name = champ.get("team_name")
            except SleeperAPIError:
                champion_name = None
            if not champion_name and standings:
                champion_name = standings[0]["team_name"]

        seasons.append({
            "league_id": current_id,
            "season": summary.get("season"),
            "name": summary.get("name"),
            "status": summary.get("status"),
            "champion_name": champion_name,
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
                }
            entry = career[key]
            entry["seasons_played"] += 1
            entry["wins"] += team["wins"]
            entry["losses"] += team["losses"]
            entry["ties"] += team["ties"]
            entry["fpts"] += team["fpts"]
            if champion_name and team["team_name"] == champion_name:
                entry["championships"] += 1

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
    all_time.sort(key=lambda x: (x["championships"], x["wins"], x["fpts"]), reverse=True)

    return jsonify({
        "league_id": league_id,
        "seasons": seasons,
        "all_time": all_time,
    })


def _load_league_transactions_and_matchups(league_id: str) -> tuple[dict, dict, dict, dict, dict]:
    """Fetch summary, teams, players_map, weekly matchups, and weekly transactions for a league."""
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    players_map = get_nfl_players_map()

    settings = league.get("settings") or {}
    games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
    max_week = max(1, min(18, max(games_played, int(settings.get("leg") or 1))))

    weeks = list(range(1, max_week + 1))
    weekly_data = fetch_league_weekly_matchups(league_id, max_week)
    weekly_transactions = fetch_weeks_transactions(league_id, weeks)

    return summary, teams_by_roster, players_map, weekly_data, weekly_transactions


@app.route('/api/trades', methods=['GET'])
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


@app.route('/api/pickups', methods=['GET'])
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


@app.route('/api/waivers', methods=['GET'])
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

    return jsonify({
        "league_id": league_id,
        "league_name": summary.get("name"),
        "positions": positions_payload,
    })


@app.route('/api/advisor/<int:roster_id>', methods=['GET'])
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
    reserve_set = set(str(pid) for pid in (raw_roster.get("reserve") or []) if pid)
    all_ids = [str(pid) for pid in (raw_roster.get("players") or []) if pid]
    bench_ids = [pid for pid in all_ids if pid not in starter_set and pid not in reserve_set]

    player_records: dict[str, dict] = {}
    for pid in starter_ids + bench_ids:
        if pid in player_records:
            continue
        meta = players_map.get(pid, {})
        career = analytics.compute_player_career_projection(
            multi_season_stats.get(pid, {}),
            current_season=current_season_str,
        )
        cur_season_summary = next(
            (s for s in career["seasons"] if s["season"] == current_season_str),
            None,
        )
        player_records[pid] = {
            "player_id": pid,
            "name": meta.get("name") or pid,
            "position": meta.get("position") or ("DEF" if pid.isalpha() else "OTHER"),
            "nfl_team": meta.get("team"),
            "projected_ppg": career["projected_ppg"] or 0.0,
            "floor": career["floor"] or 0.0,
            "ceiling": career["ceiling"] or 0.0,
            "boom_pct": career["boom_pct"],
            "bust_pct": career["bust_pct"],
            "season_points": cur_season_summary["total_points"] if cur_season_summary else 0.0,
            "season_ppg": cur_season_summary["ppg"] if cur_season_summary else 0.0,
        }

    advice = analytics.compute_start_sit_advice(
        roster_positions=league.get("roster_positions") or [],
        starter_ids=starter_ids,
        bench_ids=bench_ids,
        player_records=player_records,
    )

    return jsonify({
        "league_id": league_id,
        "team": team,
        **advice,
    })


@app.route('/api/rivalries-awards', methods=['GET'])
def get_rivalries_and_awards():
    league_id = resolve_league_id()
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


@app.route('/api/user-leagues', methods=['GET'])
def lookup_user_leagues():
    username = (request.args.get("username") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", username):
        raise SleeperAPIError("Invalid Sleeper username", 400)

    season = (request.args.get("season") or "2026").strip()
    if not re.fullmatch(r"\d{4}", season):
        raise SleeperAPIError("Invalid season year", 400)

    user = sleeper_get(f"/user/{username}")
    if not isinstance(user, dict) or not user.get("user_id"):
        raise SleeperAPIError("Sleeper user not found", 404)

    user_id = str(user["user_id"])
    leagues_raw = sleeper_get(f"/user/{user_id}/leagues/nfl/{season}")
    if not isinstance(leagues_raw, list):
        leagues_raw = []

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

    # Put dynasty leagues first so they're easy to find
    leagues.sort(key=lambda item: (item["league_type"] != "dynasty", item["name"] or ""))
    return jsonify({
        "user": {
            "user_id": user_id,
            "username": user.get("username"),
            "display_name": user.get("display_name") or user.get("username"),
            "avatar_url": build_avatar_url(user.get("avatar")),
        },
        "season": season,
        "leagues": leagues,
    })


@app.route('/api/dynasty', methods=['GET'])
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


@app.route("/", defaults={"path": ""}, methods=["GET"])
@app.route("/<path:path>", methods=["GET"])
def serve_frontend(path: str):
    """Serve the built React SPA from frontend/dist while keeping /api/* returning JSON 404."""
    if path == "api" or path.startswith("api/"):
        return jsonify({"error": "Not found"}), 404

    dist_dir = app.config.get("FRONTEND_DIST_DIR", FRONTEND_DIST_DIR)
    if os.path.isdir(dist_dir):
        if path:
            candidate = os.path.abspath(os.path.join(dist_dir, path))
            if candidate.startswith(dist_dir + os.sep) and os.path.isfile(candidate):
                return send_from_directory(dist_dir, path)
        index_file = os.path.join(dist_dir, "index.html")
        if os.path.isfile(index_file):
            return send_from_directory(dist_dir, "index.html")

    return jsonify({
        "status": "ok",
        "message": "Backend is running. Run `npm --prefix frontend run build` to serve the UI.",
    })


def start_weekly_snapshot_worker() -> None:
    """Periodically capture/refresh the configured league's current weekly snapshot."""
    interval_hours = float(os.getenv("AUTO_SNAPSHOT_INTERVAL_HOURS", "6"))
    if interval_hours <= 0:
        return

    def _worker() -> None:
        while True:
            try:
                league_id = validate_league_id(DEFAULT_LEAGUE_ID)
                compute_and_save_playoffs(league_id, auto_save=True)
            except Exception as exc:  # noqa: BLE001 - keep background worker alive
                print(f"[auto-snapshot] skipped: {exc}")
            time.sleep(interval_hours * 3600)

    thread = threading.Thread(target=_worker, name="weekly-snapshot-worker", daemon=True)
    thread.start()


if os.getenv("RUN_SNAPSHOT_WORKER_ON_IMPORT", "").lower() == "true":
    start_weekly_snapshot_worker()


if __name__ == "__main__":
    start_weekly_snapshot_worker()
    port = int(os.getenv("PORT", os.getenv("FLASK_PORT", "5001")))
    host = os.getenv("FLASK_HOST", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    app.run(
        host=host,
        port=port,
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )
