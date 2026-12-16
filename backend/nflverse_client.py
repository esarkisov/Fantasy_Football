"""Lightweight nflverse data client (stats_player, snap_counts, ff_opportunity, player IDs).

Fetches official open-source nflverse / ffverse CSV releases using only requests + stdlib csv/gzip
(no heavy pandas/polars runtime required) and caches parsed season datasets in memory.
"""

# =============================================================================
# FILE OVERVIEW: backend/nflverse_client.py
# =============================================================================
# Pulls 4 free, open-source NFL analytics datasets directly from GitHub releases:
#   1. stats_player_week_{season}.csv.gz -> Target Share, Air Yards, WOPR, EPA
#   2. snap_counts_{season}.csv.gz       -> Offensive Snap % & Last-3-Week Trend
#   3. ep_weekly_{season}.csv            -> Expected Fantasy Points (xFP) for Buy-Low / Sell-High
#   4. db_playerids.csv                  -> Crosswalk mapping Sleeper IDs <-> NFL GSIS / PFR IDs
#
# All datasets are parsed with Python's built-in csv/gzip modules and cached in
# memory (30 min for season data, 24h for player IDs) to keep Render RAM low.
# =============================================================================

from __future__ import annotations

import csv
import gzip
import io
import re
import threading
import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter

_HTTP_SESSION = requests.Session()
_HTTP_ADAPTER = HTTPAdapter(pool_connections=6, pool_maxsize=10)
_HTTP_SESSION.mount("https://", _HTTP_ADAPTER)
_HTTP_SESSION.mount("http://", _HTTP_ADAPTER)

STATS_PLAYER_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_player/stats_player_week_{season}.csv.gz"
)
SNAP_COUNTS_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "snap_counts/snap_counts_{season}.csv.gz"
)
FF_OPPORTUNITY_URL = (
    "https://github.com/ffverse/ffopportunity/releases/download/"
    "latest-data/ep_weekly_{season}.csv"
)
PLAYER_IDS_URL = (
    "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv"
)

SKILL_POSITIONS = {"QB", "RB", "WR", "TE"}
_CACHE_LOCK = threading.Lock()
_KEY_LOCKS: dict[str, threading.Lock] = {}
_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_TTL_SECONDS = 1800  # 30 minutes
_IDS_TTL_SECONDS = 86400   # 24 hours
_HTTP_TIMEOUT = 15


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "" or val == "NA":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None or val == "" or val == "NA":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _norm_name(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", name.lower())
    return re.sub(r"[^a-z0-9]", "", cleaned)


def _fetch_csv_rows(url: str, gzipped: bool = False) -> list[dict[str, str]]:
    resp = _HTTP_SESSION.get(url, timeout=_HTTP_TIMEOUT)
    if resp.status_code != 200:
        return []
    raw = resp.content
    text = gzip.decompress(raw).decode("utf-8", errors="replace") if gzipped else raw.decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def _get_cached(key: str, ttl: int, loader) -> Any:
    now = time.time()
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached and (now - cached[0]) < ttl:
            return cached[1]
        key_lock = _KEY_LOCKS.setdefault(key, threading.Lock())

    with key_lock:
        now = time.time()
        with _CACHE_LOCK:
            cached = _CACHE.get(key)
            if cached and (now - cached[0]) < ttl:
                return cached[1]
        try:
            data = loader()
        except Exception:
            data = None
        with _CACHE_LOCK:
            _CACHE[key] = (time.time(), data)
        return data


def _load_player_id_maps() -> dict[str, Any]:
    def _loader():
        rows = _fetch_csv_rows(PLAYER_IDS_URL, gzipped=False)
        sleeper_to_gsis: dict[str, str] = {}
        gsis_to_sleeper: dict[str, str] = {}
        pfr_to_gsis: dict[str, str] = {}
        name_pos_to_gsis: dict[tuple[str, str], str] = {}
        name_to_gsis: dict[str, str] = {}
        for r in rows:
            gsis = (r.get("gsis_id") or "").strip()
            if not gsis:
                continue
            sid = (r.get("sleeper_id") or "").strip()
            pfr = (r.get("pfr_id") or "").strip()
            pos = (r.get("position") or "").strip().upper()
            nm = _norm_name(r.get("name"))
            if sid:
                sleeper_to_gsis[sid] = gsis
                gsis_to_sleeper[gsis] = sid
            if pfr:
                pfr_to_gsis[pfr] = gsis
            if nm:
                if pos:
                    name_pos_to_gsis[(nm, pos)] = gsis
                name_to_gsis.setdefault(nm, gsis)
        return {
            "sleeper_to_gsis": sleeper_to_gsis,
            "gsis_to_sleeper": gsis_to_sleeper,
            "pfr_to_gsis": pfr_to_gsis,
            "name_pos_to_gsis": name_pos_to_gsis,
            "name_to_gsis": name_to_gsis,
        }

    return _get_cached("player_ids", _IDS_TTL_SECONDS, _loader) or {
        "sleeper_to_gsis": {},
        "gsis_to_sleeper": {},
        "pfr_to_gsis": {},
        "name_pos_to_gsis": {},
        "name_to_gsis": {},
    }


def _load_season_bundle(season: int) -> dict[str, Any]:
    """Load and merge stats_player, snap_counts, and ff_opportunity for a given NFL season."""

    def _loader():
        id_maps = _load_player_id_maps()
        pfr_to_gsis = id_maps["pfr_to_gsis"]
        name_pos_to_gsis = id_maps["name_pos_to_gsis"]
        name_to_gsis = id_maps["name_to_gsis"]

        stats_rows = _fetch_csv_rows(STATS_PLAYER_URL.format(season=season), gzipped=True)
        if not stats_rows:
            return {"season": season, "available": False, "players": {}, "name_index": {}}

        players: dict[str, dict[str, Any]] = {}
        name_index: dict[tuple[str, str], str] = {}
        name_only_index: dict[str, str] = {}

        for r in stats_rows:
            if (r.get("season_type") or "REG").upper() != "REG":
                continue
            pos = (r.get("position") or "").strip().upper()
            if pos not in SKILL_POSITIONS:
                continue
            gsis = (r.get("player_id") or "").strip()
            if not gsis:
                continue
            week = _safe_int(r.get("week"))
            if week <= 0:
                continue

            display_name = (r.get("player_display_name") or r.get("player_name") or gsis).strip()
            team = (r.get("team") or "").strip().upper()
            opp = (r.get("opponent_team") or "").strip().upper()

            p = players.get(gsis)
            if p is None:
                p = {
                    "gsis_id": gsis,
                    "sleeper_id": id_maps["gsis_to_sleeper"].get(gsis),
                    "name": display_name,
                    "position": pos,
                    "team": team,
                    "headshot_url": (r.get("headshot_url") or "").strip() or None,
                    "weeks": {},
                }
                players[gsis] = p
                nm = _norm_name(display_name)
                if nm:
                    name_index[(nm, pos)] = gsis
                    name_only_index.setdefault(nm, gsis)
            elif team:
                p["team"] = team

            pass_epa = _safe_float(r.get("passing_epa"))
            rush_epa = _safe_float(r.get("rushing_epa"))
            rec_epa = _safe_float(r.get("receiving_epa"))

            p["weeks"][week] = {
                "week": week,
                "opponent": opp,
                "targets": _safe_int(r.get("targets")),
                "receptions": _safe_int(r.get("receptions")),
                "carries": _safe_int(r.get("carries")),
                "passing_yards": _safe_float(r.get("passing_yards")),
                "rushing_yards": _safe_float(r.get("rushing_yards")),
                "receiving_yards": _safe_float(r.get("receiving_yards")),
                "air_yards": _safe_float(r.get("receiving_air_yards")),
                "yac": _safe_float(r.get("receiving_yards_after_catch")),
                "target_share": _safe_float(r.get("target_share")),
                "air_yards_share": _safe_float(r.get("air_yards_share")),
                "wopr": _safe_float(r.get("wopr")),
                "epa": round(pass_epa + rush_epa + rec_epa, 2),
                "fantasy_points_ppr": _safe_float(r.get("fantasy_points_ppr")),
                "offense_snaps": None,
                "snap_pct": None,
                "actual_fp": None,
                "expected_fp": None,
            }

        # Merge snap counts (best-effort)
        snap_rows = _fetch_csv_rows(SNAP_COUNTS_URL.format(season=season), gzipped=True)
        for r in snap_rows:
            if (r.get("game_type") or "REG").upper() != "REG":
                continue
            week = _safe_int(r.get("week"))
            if week <= 0:
                continue
            pfr = (r.get("pfr_player_id") or "").strip()
            pos = (r.get("position") or "").strip().upper()
            nm = _norm_name(r.get("player"))
            gsis = (
                pfr_to_gsis.get(pfr)
                or name_index.get((nm, pos))
                or name_pos_to_gsis.get((nm, pos))
                or name_only_index.get(nm)
                or name_to_gsis.get(nm)
            )
            if not gsis or gsis not in players:
                continue
            wk_entry = players[gsis]["weeks"].get(week)
            if wk_entry is None:
                continue
            wk_entry["offense_snaps"] = _safe_int(r.get("offense_snaps"))
            wk_entry["snap_pct"] = round(_safe_float(r.get("offense_pct")) * 100.0, 1)

        # Merge ff_opportunity expected fantasy points (best-effort)
        opp_rows = _fetch_csv_rows(FF_OPPORTUNITY_URL.format(season=season), gzipped=False)
        for r in opp_rows:
            gsis = (r.get("player_id") or "").strip()
            week = _safe_int(r.get("week"))
            if not gsis or gsis not in players or week <= 0:
                continue
            wk_entry = players[gsis]["weeks"].get(week)
            if wk_entry is None:
                continue
            wk_entry["actual_fp"] = round(_safe_float(r.get("total_fantasy_points")), 2)
            wk_entry["expected_fp"] = round(_safe_float(r.get("total_fantasy_points_exp")), 2)

        # Compute season summaries per player
        for p in players.values():
            wk_list = [p["weeks"][w] for w in sorted(p["weeks"].keys())]
            games = len(wk_list)
            total_targets = sum(w["targets"] for w in wk_list)
            total_receptions = sum(w["receptions"] for w in wk_list)
            total_carries = sum(w["carries"] for w in wk_list)
            total_air_yards = round(sum(w["air_yards"] for w in wk_list), 1)
            total_yac = round(sum(w["yac"] for w in wk_list), 1)
            total_epa = round(sum(w["epa"] for w in wk_list), 2)

            ts_vals = [w["target_share"] for w in wk_list if w["target_share"] > 0]
            ay_vals = [w["air_yards_share"] for w in wk_list if w["air_yards_share"] > 0]
            wopr_vals = [w["wopr"] for w in wk_list if w["wopr"] > 0]
            snap_vals = [w["snap_pct"] for w in wk_list if w["snap_pct"] is not None]
            recent_snaps = [w["snap_pct"] for w in wk_list[-3:] if w["snap_pct"] is not None]
            recent_ts = [w["target_share"] for w in wk_list[-3:] if w["target_share"] > 0]
            recent_fps = [w["fantasy_points_ppr"] for w in wk_list[-3:]]
            recent_fp_avg = round(sum(recent_fps) / len(recent_fps), 1) if recent_fps else None

            opp_weeks = [w for w in wk_list if w["expected_fp"] is not None]
            actual_fp = round(sum(w["actual_fp"] for w in opp_weeks), 2) if opp_weeks else None
            expected_fp = round(sum(w["expected_fp"] for w in opp_weeks), 2) if opp_weeks else None
            expected_fp_per_game = (
                round(expected_fp / len(opp_weeks), 1)
                if expected_fp is not None and opp_weeks
                else None
            )
            fp_diff = (
                round(actual_fp - expected_fp, 2)
                if actual_fp is not None and expected_fp is not None
                else None
            )

            avg_snap = round(sum(snap_vals) / len(snap_vals), 1) if snap_vals else None
            rec_snap = round(sum(recent_snaps) / len(recent_snaps), 1) if recent_snaps else None

            p["summary"] = {
                "season": season,
                "games": games,
                "targets": total_targets,
                "receptions": total_receptions,
                "carries": total_carries,
                "air_yards": total_air_yards,
                "yac": total_yac,
                "avg_target_share": round((sum(ts_vals) / len(ts_vals)) * 100.0, 1) if ts_vals else None,
                "recent_target_share": round((sum(recent_ts) / len(recent_ts)) * 100.0, 1) if recent_ts else None,
                "avg_air_yards_share": round((sum(ay_vals) / len(ay_vals)) * 100.0, 1) if ay_vals else None,
                "avg_wopr": round(sum(wopr_vals) / len(wopr_vals), 3) if wopr_vals else None,
                "total_epa": total_epa,
                "epa_per_game": round(total_epa / games, 2) if games else 0.0,
                "avg_snap_pct": avg_snap,
                "recent_snap_pct": rec_snap,
                "snap_trend": round(rec_snap - avg_snap, 1)
                if avg_snap is not None and rec_snap is not None
                else None,
                "actual_fp": actual_fp,
                "expected_fp": expected_fp,
                "expected_fp_per_game": expected_fp_per_game,
                "fp_diff": fp_diff,
                "recent_fp_avg": recent_fp_avg,
                "opportunity_games": len(opp_weeks),
            }
            p["weekly"] = wk_list

        return {
            "season": season,
            "available": True,
            "players": players,
            "name_index": name_index,
            "name_only_index": name_only_index,
        }

    return _get_cached(f"season_bundle_{season}", _CACHE_TTL_SECONDS, _loader) or {
        "season": season,
        "available": False,
        "players": {},
        "name_index": {},
        "name_only_index": {},
    }


def _resolve_gsis(
    bundle: dict[str, Any],
    sleeper_id: str | None = None,
    name: str | None = None,
    position: str | None = None,
) -> str | None:
    players = bundle.get("players") or {}
    id_maps = _load_player_id_maps()

    if sleeper_id:
        gsis = id_maps["sleeper_to_gsis"].get(str(sleeper_id))
        if gsis and gsis in players:
            return gsis

    nm = _norm_name(name)
    pos = (position or "").strip().upper()
    if nm:
        if pos:
            gsis = bundle.get("name_index", {}).get((nm, pos))
            if gsis and gsis in players:
                return gsis
        gsis = bundle.get("name_only_index", {}).get(nm)
        if gsis and gsis in players:
            return gsis
    return None


def get_player_advanced_profile(
    season: int,
    sleeper_id: str | None = None,
    name: str | None = None,
    position: str | None = None,
) -> dict[str, Any] | None:
    """Return nflverse advanced stats summary + weekly breakdown for a single player."""
    bundle = _load_season_bundle(season)
    if not bundle.get("available"):
        return None
    gsis = _resolve_gsis(bundle, sleeper_id=sleeper_id, name=name, position=position)
    if not gsis:
        return None
    p = bundle["players"][gsis]
    return {
        "gsis_id": gsis,
        "sleeper_id": p.get("sleeper_id") or (str(sleeper_id) if sleeper_id else None),
        "name": p["name"],
        "position": p["position"],
        "team": p["team"],
        "summary": p["summary"],
        "weekly": [
            {
                "week": w["week"],
                "opponent": w["opponent"],
                "targets": w["targets"],
                "receptions": w["receptions"],
                "carries": w["carries"],
                "air_yards": round(w["air_yards"], 1),
                "target_share": round(w["target_share"] * 100.0, 1) if w["target_share"] > 0 else None,
                "wopr": round(w["wopr"], 3) if w["wopr"] > 0 else None,
                "epa": w["epa"],
                "snap_pct": w["snap_pct"],
                "actual_fp": w["actual_fp"],
                "expected_fp": w["expected_fp"],
            }
            for w in p["weekly"]
        ],
    }


def get_buy_low_sell_high(
    season: int,
    owner_by_sleeper_id: dict[str, dict[str, Any]] | None = None,
    position: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Rank Buy-Low (underperforming expected FP) and Sell-High (overperforming expected FP) players."""
    bundle = _load_season_bundle(season)
    if not bundle.get("available"):
        return {"season": season, "available": False, "buy_low": [], "sell_high": []}

    owner_map = owner_by_sleeper_id or {}
    pos_filter = (position or "").strip().upper()
    if pos_filter == "ALL":
        pos_filter = ""

    candidates: list[dict[str, Any]] = []
    for p in bundle["players"].values():
        if pos_filter and p["position"] != pos_filter:
            continue
        s = p["summary"]
        if s["fp_diff"] is None or s["opportunity_games"] < 3:
            continue
        if max(s["actual_fp"] or 0.0, s["expected_fp"] or 0.0) < 25.0:
            continue

        sid = p.get("sleeper_id")
        owner = owner_map.get(str(sid)) if sid else None
        candidates.append({
            "gsis_id": p["gsis_id"],
            "player_id": sid or p["gsis_id"],
            "name": p["name"],
            "position": p["position"],
            "nfl_team": p["team"],
            "games": s["opportunity_games"],
            "actual_fp": s["actual_fp"],
            "expected_fp": s["expected_fp"],
            "fp_diff": s["fp_diff"],
            "fp_diff_per_game": round(s["fp_diff"] / s["opportunity_games"], 2),
            "avg_snap_pct": s["avg_snap_pct"],
            "avg_target_share": s["avg_target_share"],
            "avg_wopr": s["avg_wopr"],
            "total_epa": s["total_epa"],
            "owner_team": owner.get("team_name") if owner else None,
            "owner_display_name": owner.get("display_name") if owner else None,
            "owner_roster_id": owner.get("roster_id") if owner else None,
        })

    buy_low = sorted(
        [c for c in candidates if c["fp_diff"] < 0],
        key=lambda x: x["fp_diff"],
    )[:limit]
    sell_high = sorted(
        [c for c in candidates if c["fp_diff"] > 0],
        key=lambda x: x["fp_diff"],
        reverse=True,
    )[:limit]

    return {
        "season": season,
        "available": bool(candidates),
        "buy_low": buy_low,
        "sell_high": sell_high,
    }


def enrich_waiver_gems_with_usage(
    season: int,
    waiver_positions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach nflverse snap %, target share, WOPR, and expected FP to waiver wire gem players."""
    bundle = _load_season_bundle(season)
    if not bundle.get("available"):
        return waiver_positions

    enriched_positions = []
    for group in waiver_positions:
        enriched_players = []
        for pl in group.get("players") or []:
            gsis = _resolve_gsis(
                bundle,
                sleeper_id=pl.get("player_id"),
                name=pl.get("name"),
                position=pl.get("position"),
            )
            adv = bundle["players"][gsis]["summary"] if gsis else None
            enriched_players.append({
                **pl,
                "avg_snap_pct": adv.get("avg_snap_pct") if adv else None,
                "recent_snap_pct": adv.get("recent_snap_pct") if adv else None,
                "snap_trend": adv.get("snap_trend") if adv else None,
                "avg_target_share": adv.get("avg_target_share") if adv else None,
                "recent_target_share": adv.get("recent_target_share") if adv else None,
                "avg_wopr": adv.get("avg_wopr") if adv else None,
                "expected_fp": adv.get("expected_fp") if adv else None,
                "expected_fp_per_game": adv.get("expected_fp_per_game") if adv else None,
                "fp_diff": adv.get("fp_diff") if adv else None,
                "recent_fp_avg": adv.get("recent_fp_avg") if adv else None,
            })
        enriched_positions.append({**group, "players": enriched_players})
    return enriched_positions
