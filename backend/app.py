"""Flask application entrypoint, response caching middleware, SPA serving, and worker."""

# =============================================================================
# FILE OVERVIEW: backend/app.py
# =============================================================================
# This is the main web server file that runs on both localhost (port 5001) and
# Render in production. Its responsibilities are:
#   1. Create the Flask app and register all /api/* routes from routes.py.
#   2. Enforce per-IP rate limits on expensive/write endpoints (before_request).
#   3. Serve & store 5-minute in-memory TTL cached responses for fast GET /api/*.
#   4. Attach HTTP security headers (CSP, X-Frame-Options, nosniff) on every response.
#   5. Serve the built React frontend (frontend/dist/index.html) for non-API URLs.
# =============================================================================

from collections import defaultdict, deque
import gzip
import os
import threading
import time
from urllib.parse import urlencode

from dotenv import load_dotenv
from flask import Flask, Response, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import cache
from data_processing import compute_and_save_playoffs, run_playoff_simulation
from routes import api_bp
from sleeper_client import (
    DEFAULT_DYNASTY_LEAGUE_ID,
    DEFAULT_LEAGUE_ID,
    SleeperAPIError,
    _players_mem_cache,
    clear_sleeper_cache,
    http_session,
    validate_league_id,
)

load_dotenv()

FRONTEND_DIST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
)
app = Flask(__name__, static_folder=None)

API_CACHE_TTL_SECONDS = float(os.getenv("API_CACHE_TTL_SECONDS", "300"))
ARCHIVE_CACHE_TTL_SECONDS = float(os.getenv("ARCHIVE_CACHE_TTL_SECONDS", "3600"))
RESPONSE_CACHE_MAX_BYTES = int(os.getenv("RESPONSE_CACHE_MAX_BYTES", str(32 * 1024 * 1024)))
response_cache = cache.TTLCache(
    default_ttl=API_CACHE_TTL_SECONDS,
    max_entries=256,
    max_bytes=RESPONSE_CACHE_MAX_BYTES,
)
app.extensions["response_cache"] = response_cache

COMPRESSIBLE_MIMETYPES = frozenset({
    "application/json",
    "application/javascript",
    "text/javascript",
    "text/html",
    "text/css",
    "text/plain",
    "image/svg+xml",
})
GZIP_MIN_BYTES = 1024

SECURITY_CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https:; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)


class _SlidingWindowRateLimiter:
    """Lightweight thread-safe in-memory sliding-window rate limiter."""

    SWEEP_INTERVAL_SECONDS = 60.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._max_window = 0.0
        self._last_sweep = time.monotonic()

    def _sweep_locked(self, now: float) -> None:
        """Drop buckets whose newest hit is older than the longest window (bounds memory)."""
        cutoff = now - self._max_window
        stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]
        self._last_sweep = now

    def check(self, key: str, limit: int, window_seconds: float) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._max_window = max(self._max_window, window_seconds)
            if now - self._last_sweep >= self.SWEEP_INTERVAL_SECONDS:
                self._sweep_locked(now)
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = _SlidingWindowRateLimiter()
app.extensions["rate_limiter"] = rate_limiter

# Allowed GET API prefixes eligible for the 5-minute in-memory response cache.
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
    "/api/tiers",
    "/api/advisor/",
    "/api/compare",
    "/api/rivalries-awards",
    "/api/wrapped",
    "/api/recap",
    "/api/trade-calculator",
    "/api/trade-finder",
    "/api/trending-waivers",
    "/api/root-and-boo",
    "/api/user-leagues",
    "/api/dynasty",
    "/api/weekly-history",
    "/api/espn-archive",
    "/league",
    "/standings",
    "/matchups/",
    "/playoffs",
)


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


_NON_LEAGUE_CACHE_PATHS = frozenset({
    "/api/espn-archive",
    "/api/user-leagues",
    "/api/root-and-boo",
})


def _build_cache_key() -> str:
    params_dict = {
        k: v for k, v in request.args.items() if k not in ("refresh", "refresh_ai", "_")
    }
    source = (params_dict.get("source") or "sleeper").strip().lower()
    if (
        source == "sleeper"
        and "league_id" not in params_dict
        and request.path not in _NON_LEAGUE_CACHE_PATHS
        and DEFAULT_LEAGUE_ID
    ):
        params_dict["league_id"] = str(DEFAULT_LEAGUE_ID)
    params = sorted(params_dict.items())
    return f"{request.path}?{urlencode(params)}"


PRIVATE_AUTH_HEADERS = ("X-ESPN-S2", "X-ESPN-SWID", "X-YAHOO-TOKEN", "X-MFL-API-KEY")


def _has_private_auth() -> bool:
    return any(request.headers.get(h) for h in PRIVATE_AUTH_HEADERS)


def _client_ip() -> str:
    """Resolve client IP from the rightmost trusted proxy hop (prevents X-Forwarded-For spoofing).

    TRUSTED_PROXY_HOPS = number of reverse proxies in front of the app (1 on Render).
    Set it to 0 when running without a proxy so X-Forwarded-For is ignored entirely.
    """
    fallback = request.remote_addr or "unknown"
    try:
        hops = max(0, int(os.getenv("TRUSTED_PROXY_HOPS", "1")))
    except ValueError:
        hops = 1
    if hops == 0:
        return fallback
    raw_xff = request.headers.get("X-Forwarded-For") or ""
    parts = [p.strip() for p in raw_xff.split(",") if p.strip()]
    # Fewer entries than trusted proxies means the header didn't come through our
    # proxy chain, so none of it can be trusted.
    if len(parts) < hops:
        return fallback
    return parts[len(parts) - hops]


def _rate_limit_enabled() -> bool:
    if app.config.get("TESTING") and not app.config.get("ENABLE_RATE_LIMIT_IN_TESTS"):
        return False
    return True


READ_ONLY_POST_PATHS = ("/api/playoffs/machine", "/api/commish")


# Guard against abuse on AI regeneration, POST writes, and forced cache refreshes.
@app.before_request
def enforce_rate_limits():
    if not _rate_limit_enabled() or not request.path.startswith("/api/"):
        return None
    ip = _client_ip()

    if request.args.get("refresh_ai") in ("1", "true", "yes"):
        allowed, retry_after = rate_limiter.check(f"ai:{ip}", limit=2, window_seconds=300)
        if not allowed:
            return jsonify({"error": "AI refresh rate limit reached; please wait a few minutes."}), 429, {"Retry-After": str(retry_after)}

    if request.method == "POST":
        if request.path == "/api/commish":
            allowed, retry_after = rate_limiter.check(f"commish:{ip}", limit=15, window_seconds=300)
            if not allowed:
                return jsonify({"error": "The Commish needs a breather — rate limit reached, try again in a few minutes."}), 429, {"Retry-After": str(retry_after)}
        elif request.path in READ_ONLY_POST_PATHS:
            allowed, retry_after = rate_limiter.check(f"sim:{ip}", limit=60, window_seconds=60)
            if not allowed:
                return jsonify({"error": "Too many simulation requests; please wait a moment."}), 429, {"Retry-After": str(retry_after)}
        else:
            allowed, retry_after = rate_limiter.check(f"post:{ip}", limit=10, window_seconds=60)
            if not allowed:
                return jsonify({"error": "Too many write requests; please wait a moment and try again."}), 429, {"Retry-After": str(retry_after)}

    if request.args.get("refresh") in ("1", "true", "yes"):
        allowed, retry_after = rate_limiter.check(f"refresh:{ip}", limit=12, window_seconds=60)
        if not allowed:
            return jsonify({"error": "Too many force-refresh requests; please wait a moment."}), 429, {"Retry-After": str(retry_after)}

    return None


_NON_CACHEABLE_API_PATHS = frozenset({
    "/api/players/search",
})


# Return cached JSON immediately for repeat GET requests (skipped on ?refresh=1
# or when private platform auth headers like ESPN cookies are present).
@app.before_request
def check_response_cache():
    if request.method != "GET" or not _cache_enabled() or _has_private_auth():
        return None
    if request.path in _NON_CACHEABLE_API_PATHS:
        return None
    if not request.path.startswith(CACHEABLE_API_PREFIXES):
        return None

    cache_key = _build_cache_key()
    g.cache_key = cache_key
    if (
        request.args.get("refresh") in ("1", "true", "yes")
        or request.args.get("refresh_ai") in ("1", "true", "yes")
    ):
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


def _resolve_cache_ttl(path: str) -> float:
    """Return a longer TTL for static archive endpoints and the default TTL for live endpoints."""
    if path == "/api/espn-archive" or (request.args.get("source") or "").strip().lower() == "archive":
        return max(API_CACHE_TTL_SECONDS, ARCHIVE_CACHE_TTL_SECONDS)
    return API_CACHE_TTL_SECONDS


# Save fresh 200 OK JSON responses into the TTL cache and attach security headers.
@app.after_request
def store_response_cache(response):
    # Automatically invalidate cached league data after any successful POST write/sync.
    if (
        request.method == "POST"
        and request.path.startswith("/api/")
        and request.path not in READ_ONLY_POST_PATHS
        and 200 <= response.status_code < 300
        and _cache_enabled()
        and not getattr(g, "cache_invalidated", False)
    ):
        lid = (request.args.get("league_id") or "").strip()
        if lid:
            response_cache.invalidate_prefix(lid)
            clear_sleeper_cache(lid)
        else:
            response_cache.clear()
            clear_sleeper_cache()

    cache_key = getattr(g, "cache_key", None)
    if (
        cache_key
        and request.method == "GET"
        and response.status_code == 200
        and response.headers.get("X-Cache") != "HIT"
        and _cache_enabled()
        and not _has_private_auth()
    ):
        ttl = _resolve_cache_ttl(request.path)
        response_cache.set(cache_key, response.get_data(as_text=True), ttl=ttl)
        response.headers["X-Cache"] = "MISS"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", SECURITY_CSP)

    # Compress larger JSON / static payloads when client advertises gzip support.
    if (
        not response.direct_passthrough
        and "Content-Encoding" not in response.headers
        and response.status_code == 200
        and response.mimetype in COMPRESSIBLE_MIMETYPES
        and "gzip" in (request.headers.get("Accept-Encoding") or "").lower()
    ):
        raw_body = response.get_data()
        if len(raw_body) >= GZIP_MIN_BYTES:
            compressed = gzip.compress(raw_body, compresslevel=5)
            if len(compressed) < len(raw_body):
                response.set_data(compressed)
                response.headers["Content-Encoding"] = "gzip"
                response.headers["Content-Length"] = str(len(compressed))
                vary = response.headers.get("Vary")
                if not vary:
                    response.headers["Vary"] = "Accept-Encoding"
                elif "accept-encoding" not in vary.lower():
                    response.headers["Vary"] = f"{vary}, Accept-Encoding"
    return response


app.register_blueprint(api_bp)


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
                try:
                    resp = send_from_directory(dist_dir, path)
                    if path.startswith("assets/"):
                        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                    return resp
                except (FileNotFoundError, IsADirectoryError, PermissionError) as exc:
                    app.logger.warning("Static asset unavailable (%s): %s", path, exc)
                    return jsonify({"error": "Requested static asset is unavailable"}), 404
        index_file = os.path.join(dist_dir, "index.html")
        if os.path.isfile(index_file):
            try:
                resp = send_from_directory(dist_dir, "index.html")
                resp.headers["Cache-Control"] = "no-cache"
                return resp
            except (FileNotFoundError, IsADirectoryError, PermissionError) as exc:
                app.logger.error("Failed to serve SPA index.html: %s", exc)
                return jsonify({"error": "Frontend entrypoint is temporarily unavailable"}), 503

    return jsonify({
        "status": "ok",
        "message": "Backend is running. Run `npm --prefix frontend run build` to serve the UI.",
    })


def start_weekly_snapshot_worker() -> None:
    """Periodically capture/refresh the configured league's current weekly snapshot."""
    try:
        interval_hours = float(os.getenv("AUTO_SNAPSHOT_INTERVAL_HOURS", "6"))
    except ValueError:
        app.logger.warning("Invalid AUTO_SNAPSHOT_INTERVAL_HOURS; defaulting to 6 hours")
        interval_hours = 6.0
    if interval_hours <= 0:
        return

    def _worker() -> None:
        while True:
            try:
                league_id = validate_league_id(DEFAULT_LEAGUE_ID)
                compute_and_save_playoffs(league_id, auto_save=True)
            except SleeperAPIError as exc:
                app.logger.warning("[auto-snapshot] Sleeper API error (HTTP %s): %s", exc.status_code, exc.message)
            except (KeyError, TypeError, ValueError) as exc:
                app.logger.warning("[auto-snapshot] Data format error while building snapshot: %s", exc)
            except Exception:  # noqa: BLE001 - keep background worker alive
                app.logger.exception("[auto-snapshot] Unexpected error while saving snapshot")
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
