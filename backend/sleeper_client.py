"""Sleeper v1 HTTP client, pooling/retries, team/league loaders, and player cache."""

# =============================================================================
# FILE OVERVIEW: backend/sleeper_client.py
# =============================================================================
# Handles all communication with Sleeper's APIs:
#   - Official v1 API (api.sleeper.app/v1): leagues, rosters, users, matchups,
#     transactions, drafts, brackets, and full NFL player metadata (24h cache).
#   - Weekly Projections API (api.sleeper.com/projections/nfl/{season}/{week}):
#     fetches projected stat lines (30-min cache) and multiplies them against
#     your league's exact scoring_settings for Weekly Matchup projected totals.
#   - Shared HTTP session with automatic retries + clean SleeperAPIError messages.
# =============================================================================

from concurrent.futures import ThreadPoolExecutor
import logging
import os
import re
import threading
import time

from dotenv import load_dotenv
from flask import current_app, has_app_context, has_request_context, request
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import analytics
import cache
import storage

load_dotenv()

logger = logging.getLogger(__name__)

SLEEPER_BASE_URL = "https://api.sleeper.app/v1"
SLEEPER_AVATAR_THUMB_URL = "https://sleepercdn.com/avatars/thumbs"
REQUEST_HEADERS = {
    "User-Agent": "MyFantasyApp/1.0",
    "Accept": "application/json",
}
REQUEST_TIMEOUT = (5, 10)
DEFAULT_LEAGUE_ID = os.getenv("LEAGUE_ID", "1389533742569127936")
DEFAULT_DYNASTY_LEAGUE_ID = os.getenv("DYNASTY_LEAGUE_ID", "1332078771972345856")
POSITION_ORDER = ["QB", "RB", "WR", "TE", "K", "DEF"]
PLAYERS_MEM_CACHE_TTL_SECONDS = 6 * 3600
PLAYERS_STALE_RETRY_TTL_SECONDS = 900
_players_mem_lock = threading.Lock()
_players_mem_cache: dict[str, tuple[float, dict[str, dict]]] = {}
SLEEPER_RAW_CACHE_TTL_SECONDS = float(os.getenv("SLEEPER_RAW_CACHE_TTL_SECONDS", "180"))
SLEEPER_COMPLETED_WEEK_CACHE_TTL_SECONDS = float(
    os.getenv("SLEEPER_COMPLETED_WEEK_CACHE_TTL_SECONDS", str(12 * 3600))
)
SLEEPER_COMPLETE_LEAGUE_CACHE_TTL_SECONDS = float(
    os.getenv("SLEEPER_COMPLETE_LEAGUE_CACHE_TTL_SECONDS", str(24 * 3600))
)
SLEEPER_STALE_FALLBACK_SECONDS = float(
    os.getenv("SLEEPER_STALE_FALLBACK_SECONDS", str(24 * 3600))
)
sleeper_raw_cache = cache.TTLCache(
    default_ttl=SLEEPER_RAW_CACHE_TTL_SECONDS,
    max_entries=1024,
    max_stale_age=SLEEPER_STALE_FALLBACK_SECONDS,
)
_league_meta_lock = threading.Lock()
# league_id -> (status, leg) learned from /league/{id} responses to long-cache immutable history.
_league_meta_cache: dict[str, tuple[str, int]] = {}
_LEAGUE_ROOT_RE = re.compile(r"^/league/(\d+)$")
_LEAGUE_WEEK_RE = re.compile(r"^/league/(\d+)/(?:matchups|transactions)/(\d+)$")
_LEAGUE_SUB_RE = re.compile(r"^/league/(\d+)/")
_DRAFT_PICKS_RE = re.compile(r"^/draft/\d+/picks$")


def clear_sleeper_cache(league_id: str | None = None) -> None:
    """Clear low-level Sleeper GET cache (all entries or entries mentioning league_id)."""
    if league_id:
        sleeper_raw_cache.invalidate_prefix(str(league_id))
        with _league_meta_lock:
            _league_meta_cache.pop(str(league_id), None)
    else:
        sleeper_raw_cache.clear()
        with _league_meta_lock:
            _league_meta_cache.clear()


def _record_league_meta(path: str, data) -> None:
    """Remember league status/leg from /league/{id} so historical weeks cache much longer."""
    match = _LEAGUE_ROOT_RE.match(path)
    if not match or not isinstance(data, dict):
        return
    lid = match.group(1)
    status = str(data.get("status") or "").strip().lower()
    settings = data.get("settings") or {}
    try:
        leg = int(settings.get("leg") or 0)
    except (TypeError, ValueError):
        leg = 0
    with _league_meta_lock:
        _league_meta_cache[lid] = (status, leg)


def _resolve_sleeper_path_ttl(path: str, data=None) -> float:
    """Choose an appropriate TTL: long for immutable completed seasons/weeks, short for live data."""
    if path == "/state/nfl":
        return 60.0

    root_match = _LEAGUE_ROOT_RE.match(path)
    if root_match:
        lid = root_match.group(1)
        status = str(data.get("status") or "").strip().lower() if isinstance(data, dict) else ""
        if status == "complete":
            return max(SLEEPER_RAW_CACHE_TTL_SECONDS, SLEEPER_COMPLETE_LEAGUE_CACHE_TTL_SECONDS)
        return SLEEPER_RAW_CACHE_TTL_SECONDS

    week_match = _LEAGUE_WEEK_RE.match(path)
    if week_match:
        lid, wk = week_match.group(1), int(week_match.group(2))
        with _league_meta_lock:
            status, leg = _league_meta_cache.get(lid, ("", 0))
        if status == "complete":
            return max(SLEEPER_RAW_CACHE_TTL_SECONDS, SLEEPER_COMPLETE_LEAGUE_CACHE_TTL_SECONDS)
        # Keep a 1-week buffer behind current leg for Tuesday/Wednesday stat corrections.
        if leg >= 3 and wk <= leg - 2:
            return max(SLEEPER_RAW_CACHE_TTL_SECONDS, SLEEPER_COMPLETED_WEEK_CACHE_TTL_SECONDS)
        return SLEEPER_RAW_CACHE_TTL_SECONDS

    sub_match = _LEAGUE_SUB_RE.match(path)
    if sub_match:
        lid = sub_match.group(1)
        with _league_meta_lock:
            status, _ = _league_meta_cache.get(lid, ("", 0))
        if status == "complete":
            return max(SLEEPER_RAW_CACHE_TTL_SECONDS, SLEEPER_COMPLETE_LEAGUE_CACHE_TTL_SECONDS)

    if _DRAFT_PICKS_RE.match(path) and isinstance(data, list) and len(data) > 0:
        return max(SLEEPER_RAW_CACHE_TTL_SECONDS, SLEEPER_COMPLETED_WEEK_CACHE_TTL_SECONDS)

    return SLEEPER_RAW_CACHE_TTL_SECONDS


def _sleeper_cache_active() -> tuple[bool, bool]:
    """Return (can_use_cache, force_refresh) respecting Flask testing & ?refresh=1."""
    if SLEEPER_RAW_CACHE_TTL_SECONDS <= 0:
        return False, False
    if has_app_context():
        if current_app.config.get("TESTING") and not current_app.config.get("ENABLE_SLEEPER_CACHE_IN_TESTS"):
            return False, False
    force_refresh = False
    if has_request_context():
        force_refresh = request.args.get("refresh") in ("1", "true", "yes")
    return True, force_refresh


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


class SleeperAPIError(Exception):
    """Represents an upstream Sleeper API failure with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def sleeper_get(path: str, force_refresh: bool | None = None, allow_cache: bool | None = None):
    """Fetch JSON data from the Sleeper v1 API with pooling, short-TTL caching, and error handling."""
    cacheable_path = path != "/players/nfl"
    if cacheable_path:
        default_can_cache, default_force = _sleeper_cache_active()
        can_cache = default_can_cache if allow_cache is None else bool(allow_cache)
        bypass_read = default_force if force_refresh is None else bool(force_refresh)
    else:
        can_cache, bypass_read = False, False

    if can_cache and not bypass_read:
        cached = sleeper_raw_cache.get(path)
        if cached is not None:
            return cached

    def _fallback_stale_or_raise(exc_to_raise: SleeperAPIError, reason: str):
        if can_cache:
            stale = sleeper_raw_cache.get_stale(path)
            if stale is not None:
                logger.warning(
                    "Sleeper GET %s failed (%s); serving stale cached response",
                    path,
                    reason,
                )
                return stale
        raise exc_to_raise

    url = f"{SLEEPER_BASE_URL}{path}"
    try:
        response = http_session.get(url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT)
        if response.status_code == 404:
            raise SleeperAPIError("League or resource not found on Sleeper", 404)
        response.raise_for_status()
        data = response.json()
        if data is None:
            raise SleeperAPIError("League or resource not found on Sleeper", 404)
        _record_league_meta(path, data)
        if can_cache:
            ttl = _resolve_sleeper_path_ttl(path, data)
            sleeper_raw_cache.set(path, data, ttl=ttl)
        return data
    except SleeperAPIError:
        raise
    except requests.Timeout as exc:
        return _fallback_stale_or_raise(
            SleeperAPIError("Sleeper API request timed out; please try again", 504),
            "timeout",
        )
    except requests.ConnectionError as exc:
        return _fallback_stale_or_raise(
            SleeperAPIError("Could not connect to Sleeper API (network or DNS error)", 503),
            "connection_error",
        )
    except requests.HTTPError as exc:
        upstream_status = exc.response.status_code if exc.response is not None else None
        if upstream_status == 429:
            return _fallback_stale_or_raise(
                SleeperAPIError("Sleeper API rate limit exceeded; please try again shortly", 429),
                "HTTP 429",
            )
        if upstream_status is not None and upstream_status >= 500:
            return _fallback_stale_or_raise(
                SleeperAPIError(
                    f"Sleeper API is temporarily unavailable (HTTP {upstream_status})", 502
                ),
                f"HTTP {upstream_status}",
            )
        detail = f" (HTTP {upstream_status})" if upstream_status is not None else ""
        if upstream_status == 403:
            return _fallback_stale_or_raise(
                SleeperAPIError(f"Sleeper API rejected request{detail}", 502),
                "HTTP 403",
            )
        raise SleeperAPIError(f"Sleeper API rejected request{detail}", 502) from exc
    except requests.RequestException as exc:
        return _fallback_stale_or_raise(
            SleeperAPIError("Unexpected network error while contacting Sleeper API", 502),
            "request_error",
        )
    except ValueError as exc:
        raise SleeperAPIError("Invalid JSON response from Sleeper API", 502) from exc


def validate_league_id(raw_league_id: str | None = None) -> str:
    """Validate and return a numeric Sleeper league ID."""
    league_id = (raw_league_id or DEFAULT_LEAGUE_ID or "").strip()
    if not re.fullmatch(r"\d+", league_id):
        raise SleeperAPIError("Invalid league_id; expected a numeric Sleeper league ID", 400)
    return league_id


def collect_roster_player_ids(roster: dict | None) -> list[str]:
    """Return deduplicated player IDs across active roster, IR (reserve), and taxi slots."""
    if not isinstance(roster, dict):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for key in ("players", "reserve", "taxi"):
        for pid in roster.get(key) or []:
            spid = str(pid or "").strip()
            if spid and spid != "0" and spid not in seen:
                seen.add(spid)
                out.append(spid)
    return out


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
    """Fetch rosters and users concurrently for a league and return sorted profiles + lookup."""
    can_cache, force_refresh = _sleeper_cache_active()
    rosters_path = f"/league/{league_id}/rosters"
    users_path = f"/league/{league_id}/users"
    if can_cache and not force_refresh:
        rosters_cached = sleeper_raw_cache.get(rosters_path)
        users_cached = sleeper_raw_cache.get(users_path)
        if rosters_cached is not None and users_cached is not None:
            rosters, users = rosters_cached, users_cached
        else:
            with ThreadPoolExecutor(max_workers=2) as pool:
                f_rosters = pool.submit(sleeper_get, rosters_path, False, True)
                f_users = pool.submit(sleeper_get, users_path, False, True)
                rosters = f_rosters.result()
                users = f_users.result()
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_rosters = pool.submit(sleeper_get, rosters_path, force_refresh, can_cache)
            f_users = pool.submit(sleeper_get, users_path, force_refresh, can_cache)
            rosters = f_rosters.result()
            users = f_users.result()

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


SLEEPER_PROJECTIONS_URL = (
    "https://api.sleeper.com/projections/nfl/{season}/{week}"
    "?season_type=regular&position[]=QB&position[]=RB&position[]=WR&position[]=TE&position[]=K&position[]=DEF"
)
_PROJECTIONS_LOCK = threading.Lock()
_PROJECTIONS_MEM_CACHE: dict[tuple[int, int], tuple[float, dict[str, dict[str, float]]]] = {}
_SCHEDULE_MEM_CACHE: dict[tuple[int, int], tuple[float, dict[str, object]]] = {}
_PROJECTIONS_CACHE_TTL_SECONDS = 1800  # 30 minutes


def fetch_sleeper_weekly_schedule_and_projections(
    season: int, week: int
) -> dict[str, object]:
    """Fetch weekly Sleeper projections plus NFL team opponents and BYE-week teams (cached 30m).

    Returns dict with:
      - projections: dict[player_id, stats_dict] (active playing players only)
      - opponents: dict[nfl_team, opponent_nfl_team]
      - bye_teams: set[str] (NFL teams with no scheduled game / opponent=None this week)
      - bye_player_ids: set[str] (specific player_ids marked opponent=None, game_id=None)
    """
    cache_key = (int(season), int(week))
    now = time.time()
    stale_bundle = None
    with _PROJECTIONS_LOCK:
        cached = _SCHEDULE_MEM_CACHE.get(cache_key)
        if cached:
            if (now - cached[0]) < _PROJECTIONS_CACHE_TTL_SECONDS:
                return cached[1]
            stale_bundle = cached[1]

    url = SLEEPER_PROJECTIONS_URL.format(season=int(season), week=int(week))
    try:
        resp = http_session.get(url, timeout=12)
        if resp.status_code != 200:
            logger.warning(
                "Sleeper projections returned HTTP %s for %s week %s",
                resp.status_code,
                season,
                week,
            )
            if stale_bundle is not None:
                return stale_bundle
            return {"projections": {}, "opponents": {}, "bye_teams": set(), "bye_player_ids": set()}
        raw = resp.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Failed to fetch Sleeper projections for %s week %s: %s", season, week, exc)
        if stale_bundle is not None:
            return stale_bundle
        return {"projections": {}, "opponents": {}, "bye_teams": set(), "bye_player_ids": set()}

    projections: dict[str, dict[str, float]] = {}
    opponents: dict[str, str] = {}
    all_teams_seen: set[str] = set()
    playing_teams: set[str] = set()
    bye_player_ids: set[str] = set()

    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            pid = item.get("player_id")
            stats = item.get("stats")
            team = item.get("team")
            opp = item.get("opponent")
            game_id = item.get("game_id")

            if team:
                team_u = str(team).upper()
                all_teams_seen.add(team_u)
                if opp:
                    opp_u = str(opp).upper()
                    playing_teams.add(team_u)
                    opponents[team_u] = opp_u

            is_bye_entry = (opp is None and game_id is None and team is not None)
            if pid:
                spid = str(pid)
                if is_bye_entry:
                    bye_player_ids.add(spid)
                elif isinstance(stats, dict):
                    projections[spid] = stats
    elif isinstance(raw, dict):
        for pid, stats in raw.items():
            if isinstance(stats, dict):
                projections[str(pid)] = stats

    bye_teams = all_teams_seen - playing_teams if playing_teams else set()
    bundle: dict[str, object] = {
        "projections": projections,
        "opponents": opponents,
        "bye_teams": bye_teams,
        "bye_player_ids": bye_player_ids,
    }
    with _PROJECTIONS_LOCK:
        _SCHEDULE_MEM_CACHE[cache_key] = (now, bundle)
        _PROJECTIONS_MEM_CACHE[cache_key] = (now, projections)
    return bundle


def fetch_sleeper_weekly_projections(season: int, week: int) -> dict[str, dict[str, float]]:
    """Fetch weekly player stat projections from Sleeper's public projections endpoint (cached)."""
    cache_key = (int(season), int(week))
    now = time.time()
    with _PROJECTIONS_LOCK:
        cached = _PROJECTIONS_MEM_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _PROJECTIONS_CACHE_TTL_SECONDS:
            return cached[1]
    bundle = fetch_sleeper_weekly_schedule_and_projections(season, week)
    return bundle["projections"]  # type: ignore[return-value]


def _score_projected_stats(stats: dict[str, float], scoring_settings: dict | None) -> float | None:
    """Compute a player's projected fantasy points using the league's exact scoring_settings."""
    if not stats:
        return None
    if isinstance(scoring_settings, dict) and scoring_settings:
        total = 0.0
        matched_any = False
        for stat_key, weight in scoring_settings.items():
            if stat_key in stats and weight is not None:
                try:
                    total += float(stats[stat_key]) * float(weight)
                    matched_any = True
                except (TypeError, ValueError):
                    continue
        if matched_any:
            return total
    for fallback_key in ("pts_ppr", "pts_half_ppr", "pts_std"):
        if stats.get(fallback_key) is not None:
            try:
                return float(stats[fallback_key])
            except (TypeError, ValueError):
                continue
    return None


def _estimate_entry_projection(
    entry: dict,
    team: dict,
    player_stats: dict[str, dict[str, list[dict]]] | None = None,
    sleeper_projections: dict[str, dict[str, float]] | None = None,
    scoring_settings: dict | None = None,
) -> tuple[float | None, str | None]:
    """Estimate a matchup entry's projected total from Sleeper projections, starter PPG, or team PPG."""
    starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]

    if starters and sleeper_projections:
        proj_sum = 0.0
        matched = 0
        for pid in starters:
            p_stats = sleeper_projections.get(pid)
            pts = _score_projected_stats(p_stats, scoring_settings) if p_stats else None
            if pts is not None:
                proj_sum += pts
                matched += 1
        if matched >= max(1, len(starters) // 2):
            return round(proj_sum, 2), "sleeper_projections"

    if starters and player_stats:
        proj_sum = 0.0
        matched = 0
        for pid in starters:
            career = analytics.compute_player_career_projection(player_stats.get(pid, {}))
            if career["projected_ppg"] is not None:
                proj_sum += career["projected_ppg"]
                matched += 1
        if matched >= max(1, len(starters) // 2):
            return round(proj_sum, 2), "starters"

    games = (team.get("wins") or 0) + (team.get("losses") or 0) + (team.get("ties") or 0)
    fpts = float(team.get("fpts") or 0.0)
    if games > 0 and fpts > 0:
        return round(fpts / games, 2), "team_avg"

    return None, None


def format_matchups_payload(
    league_id: str,
    week: int,
    matchups_raw: list,
    teams_by_roster: dict[int, dict],
    player_stats: dict[str, dict[str, list[dict]]] | None = None,
    sleeper_projections: dict[str, dict[str, float]] | None = None,
    scoring_settings: dict | None = None,
    players_map: dict[str, dict] | None = None,
) -> dict:
    """Group raw Sleeper matchup entries by matchup_id and enrich with team metadata, lineups, and projections."""
    grouped: dict[int, list[dict]] = {}
    byes: list[dict] = []

    for entry in matchups_raw:
        if not isinstance(entry, dict):
            continue
        roster_id = entry.get("roster_id")
        team = teams_by_roster.get(roster_id, {})
        projected_points, projection_source = _estimate_entry_projection(
            entry,
            team,
            player_stats=player_stats,
            sleeper_projections=sleeper_projections,
            scoring_settings=scoring_settings,
        )

        raw_starters = entry.get("starters") or []
        raw_starters_pts = entry.get("starters_points") or []
        players_pts_map = entry.get("players_points") or {}
        starters_detail: list[dict] = []
        for idx, raw_pid in enumerate(raw_starters):
            pid = str(raw_pid or "")
            if not pid or pid == "0":
                continue
            meta = (players_map or {}).get(pid, {})
            pos = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
            nfl_team = meta.get("team") or (pid if pos == "DEF" else None)
            pts_val = None
            if idx < len(raw_starters_pts) and raw_starters_pts[idx] is not None:
                pts_val = raw_starters_pts[idx]
            elif pid in players_pts_map and players_pts_map[pid] is not None:
                pts_val = players_pts_map[pid]
            proj_val = None
            if sleeper_projections and pid in sleeper_projections:
                proj_val = _score_projected_stats(sleeper_projections[pid], scoring_settings)
            elif player_stats and pid in player_stats:
                career = analytics.compute_player_career_projection(player_stats.get(pid, {}))
                proj_val = career.get("projected_ppg")
            starters_detail.append({
                "player_id": pid,
                "name": meta.get("name") or pid,
                "position": pos,
                "nfl_team": nfl_team,
                "points": round(float(pts_val or 0.0), 2),
                "projected_points": round(float(proj_val), 2) if proj_val is not None else None,
            })

        formatted_entry = {
            "roster_id": roster_id,
            "matchup_id": entry.get("matchup_id"),
            "points": round(float(entry.get("points") or 0), 2),
            "projected_points": projected_points,
            "projection_source": projection_source,
            "team_name": team.get("team_name") or f"Team {roster_id}",
            "display_name": team.get("display_name") or f"Team {roster_id}",
            "avatar_url": team.get("avatar_url"),
            "rank": team.get("rank"),
            "wins": team.get("wins"),
            "losses": team.get("losses"),
            "ties": team.get("ties"),
            "starters": starters_detail,
        }

        matchup_id = entry.get("matchup_id")
        if matchup_id is None:
            byes.append(formatted_entry)
        else:
            grouped.setdefault(int(matchup_id), []).append(formatted_entry)

    matchups = []
    for matchup_id in sorted(grouped):
        teams_sorted = sorted(
            grouped[matchup_id],
            key=lambda item: (item["points"], item.get("projected_points") or 0.0),
            reverse=True,
        )
        proj_vals = [
            t["projected_points"] for t in teams_sorted if t.get("projected_points") is not None
        ]
        projected_total = (
            round(sum(proj_vals), 2)
            if proj_vals and len(proj_vals) == len(teams_sorted)
            else None
        )
        projected_margin = (
            round(abs(proj_vals[0] - proj_vals[1]), 2) if len(proj_vals) >= 2 else None
        )
        matchups.append({
            "matchup_id": matchup_id,
            "projected_total": projected_total,
            "projected_margin": projected_margin,
            "teams": teams_sorted,
        })

    return {
        "league_id": league_id,
        "week": week,
        "matchups": matchups,
        "byes": byes,
    }


def fetch_week_matchups_safe(
    league_id: str,
    week: int,
    force_refresh: bool | None = None,
    allow_cache: bool | None = None,
) -> tuple[int, list[dict]]:
    """Fetch weekly matchups, returning an empty list if a future week isn't populated."""
    try:
        data = sleeper_get(
            f"/league/{league_id}/matchups/{week}",
            force_refresh=force_refresh,
            allow_cache=allow_cache,
        )
        return week, data if isinstance(data, list) else []
    except SleeperAPIError:
        return week, []


def fetch_weeks_matchups(league_id: str, weeks: list[int]) -> dict[int, list[dict]]:
    """Concurrently fetch matchup payloads for an explicit list of weeks."""
    if not weeks:
        return {}
    can_cache, force_refresh = _sleeper_cache_active()
    weekly_data: dict[int, list[dict]] = {}
    missing_weeks: list[int] = []
    if can_cache and not force_refresh:
        for w in weeks:
            cached = sleeper_raw_cache.get(f"/league/{league_id}/matchups/{w}")
            if cached is not None and isinstance(cached, list):
                weekly_data[w] = cached
            else:
                missing_weeks.append(w)
    else:
        missing_weeks = list(weeks)

    if missing_weeks:
        with ThreadPoolExecutor(max_workers=min(3, len(missing_weeks))) as executor:
            for week, payload in executor.map(
                lambda w: fetch_week_matchups_safe(
                    league_id, w, force_refresh=force_refresh, allow_cache=can_cache
                ),
                missing_weeks,
            ):
                weekly_data[week] = payload
    return weekly_data


def fetch_weeks_transactions(league_id: str, weeks: list[int]) -> dict[int, list[dict]]:
    """Concurrently fetch transaction payloads for an explicit list of weeks."""
    if not weeks:
        return {}
    can_cache, force_refresh = _sleeper_cache_active()
    weekly_transactions: dict[int, list[dict]] = {}
    missing_weeks: list[int] = []
    if can_cache and not force_refresh:
        for w in weeks:
            cached = sleeper_raw_cache.get(f"/league/{league_id}/transactions/{w}")
            if cached is not None and isinstance(cached, list):
                weekly_transactions[w] = cached
            else:
                missing_weeks.append(w)
    else:
        missing_weeks = list(weeks)

    if missing_weeks:
        with ThreadPoolExecutor(max_workers=min(3, len(missing_weeks))) as executor:
            for week, payload in executor.map(
                lambda w: fetch_week_transactions_safe(
                    league_id, w, force_refresh=force_refresh, allow_cache=can_cache
                ),
                missing_weeks,
            ):
                weekly_transactions[week] = payload
    return weekly_transactions


def fetch_week_transactions_safe(
    league_id: str,
    week: int,
    force_refresh: bool | None = None,
    allow_cache: bool | None = None,
) -> tuple[int, list[dict]]:
    """Fetch weekly league transactions, returning an empty list if unavailable."""
    try:
        data = sleeper_get(
            f"/league/{league_id}/transactions/{week}",
            force_refresh=force_refresh,
            allow_cache=allow_cache,
        )
        return week, data if isinstance(data, list) else []
    except SleeperAPIError:
        return week, []


def fetch_league_weekly_matchups(league_id: str, max_week: int) -> dict[int, list[dict]]:
    """Concurrently fetch matchup payloads for weeks 1..max_week."""
    return fetch_weeks_matchups(league_id, list(range(1, max(1, max_week) + 1)))


MIN_VALID_NFL_PLAYERS = 500


def get_nfl_players_map() -> dict[str, dict]:
    """Return trimmed NFL player metadata, cached in memory (6h) and SQLite (24h)."""
    is_testing = bool(has_app_context() and current_app.config.get("TESTING"))
    min_expected = 1 if is_testing else MIN_VALID_NFL_PLAYERS
    db_key = storage.get_db_path()
    now = time.monotonic()
    with _players_mem_lock:
        mem_entry = _players_mem_cache.get(db_key)
        if mem_entry is not None and now < mem_entry[0] and len(mem_entry[1]) >= min_expected:
            return mem_entry[1]

    cached = storage.get_cached_players(max_age_hours=24.0)
    if (
        cached is not None
        and len(cached) >= min_expected
        and any("age" in v for v in cached.values())
    ):
        with _players_mem_lock:
            _players_mem_cache[db_key] = (now + PLAYERS_MEM_CACHE_TTL_SECONDS, cached)
        return cached

    try:
        raw_players = sleeper_get("/players/nfl")
    except SleeperAPIError as exc:
        stale = storage.get_cached_players(max_age_hours=24.0 * 30.0)
        if stale is not None and len(stale) >= min_expected:
            logger.warning(
                "Sleeper /players/nfl failed (%s); falling back to stale SQLite cache (%d entries)",
                exc.message,
                len(stale),
            )
            with _players_mem_lock:
                _players_mem_cache[db_key] = (
                    time.monotonic() + PLAYERS_STALE_RETRY_TTL_SECONDS,
                    stale,
                )
            return stale
        raise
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
            "injury_status": info.get("injury_status"),
            "depth_chart_order": info.get("depth_chart_order"),
        }

    if len(trimmed) >= min_expected:
        storage.save_cached_players(trimmed)
        with _players_mem_lock:
            _players_mem_cache[db_key] = (time.monotonic() + PLAYERS_MEM_CACHE_TTL_SECONDS, trimmed)
        return trimmed

    # Upstream returned a suspiciously tiny payload outside TESTING: preserve any healthy stale DB cache
    stale = storage.get_cached_players(max_age_hours=24.0 * 30.0)
    if stale is not None and len(stale) >= min_expected:
        logger.warning(
            "Sleeper /players/nfl returned only %d entries; keeping existing SQLite cache (%d entries)",
            len(trimmed),
            len(stale),
        )
        return stale
    return trimmed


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


_TRENDING_MEM_LOCK = threading.Lock()
_TRENDING_MEM_CACHE: dict[tuple[str, int, int], tuple[float, list[dict]]] = {}
_TRENDING_CACHE_TTL_SECONDS = 900  # 15 minutes


def fetch_sleeper_trending_players(
    trend_type: str = "add",
    lookback_hours: int = 24,
    limit: int = 60,
    force_refresh: bool = False,
) -> list[dict]:
    """Fetch Sleeper's live nationwide trending added or dropped NFL players (cached 15m)."""
    kind = "drop" if str(trend_type).strip().lower() == "drop" else "add"
    hours = max(1, min(168, int(lookback_hours)))
    capped_limit = max(1, min(100, int(limit)))
    cache_key = (kind, hours, capped_limit)

    now = time.monotonic()
    if not force_refresh:
        with _TRENDING_MEM_LOCK:
            cached = _TRENDING_MEM_CACHE.get(cache_key)
            if cached and now < cached[0]:
                return cached[1]

    try:
        raw = sleeper_get(
            f"/players/nfl/trending/{kind}?lookback_hours={hours}&limit={capped_limit}"
        )
        items = [
            {
                "player_id": str(row.get("player_id")),
                "count": int(row.get("count") or 0),
            }
            for row in (raw if isinstance(raw, list) else [])
            if isinstance(row, dict) and row.get("player_id")
        ]
    except SleeperAPIError as exc:
        logger.warning("Sleeper trending/%s fetch failed: %s", kind, exc.message)
        with _TRENDING_MEM_LOCK:
            stale = _TRENDING_MEM_CACHE.get(cache_key)
            if stale:
                return stale[1]
        return []

    with _TRENDING_MEM_LOCK:
        _TRENDING_MEM_CACHE[cache_key] = (now + _TRENDING_CACHE_TTL_SECONDS, items)
    return items
