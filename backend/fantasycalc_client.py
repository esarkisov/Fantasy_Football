"""Live FantasyCalc market trade value client (api.fantasycalc.com).

Fetches crowdsourced real-trade player & draft-pick valuations from
FantasyCalc's public API, caches them in memory for 6 hours per league format,
and enriches Sleeper rosters with market values, 30-day trends, and optimal
starter projections for the interactive Trade Calculator.
"""

# =============================================================================
# FILE OVERVIEW: backend/fantasycalc_client.py
# =============================================================================
# Connects to FantasyCalc's open public trade-value API:
#   GET https://api.fantasycalc.com/values/current
# Supports Redraft & Dynasty, 1QB & Superflex/2QB, PPR/Half/Standard, and
# 8/10/12/14-team league sizing. Maps valuations onto Sleeper rosters via
# `sleeperId` (with normalized name+position fallback) and exposes Dynasty
# draft-pick valuations for interactive trade building.
# =============================================================================

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

FANTASYCALC_URL = "https://api.fantasycalc.com/values/current"
CACHE_TTL_SECONDS = 6 * 3600  # 6 hours
HTTP_TIMEOUT = 10

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple[bool, int, int, float], tuple[float, dict[str, Any]]] = {}

_NAME_SUFFIX_RE = re.compile(r"\b(jr\.?|sr\.?|ii|iii|iv|v)\b", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_FLEX_ELIGIBLE = {
    "FLEX": {"RB", "WR", "TE"},
    "SUPER_FLEX": {"QB", "RB", "WR", "TE"},
    "REC_FLEX": {"WR", "TE"},
    "WRRB_FLEX": {"RB", "WR"},
}


def normalize_name(name: str) -> str:
    """Normalize player name for fuzzy fallback matching across data sources."""
    cleaned = _NAME_SUFFIX_RE.sub("", (name or "").lower())
    return _NON_ALNUM_RE.sub("", cleaned)


def detect_league_calc_settings(league: dict[str, Any] | None) -> dict[str, Any]:
    """Infer FantasyCalc API parameters from a Sleeper league object."""
    league = league or {}
    settings = league.get("settings") or {}
    scoring = league.get("scoring_settings") or {}
    roster_positions = league.get("roster_positions") or []

    raw_type = settings.get("type")
    is_dynasty = raw_type == 2

    qb_slots = sum(1 for pos in roster_positions if pos == "QB")
    has_sf = any(pos == "SUPER_FLEX" for pos in roster_positions)
    num_qbs = 2 if (has_sf or qb_slots >= 2) else 1

    rec = scoring.get("rec")
    if rec is None:
        ppr = 1.0
    else:
        try:
            rec_f = float(rec)
        except (TypeError, ValueError):
            rec_f = 1.0
        if rec_f >= 0.75:
            ppr = 1.0
        elif rec_f >= 0.25:
            ppr = 0.5
        else:
            ppr = 0.0

    raw_teams = league.get("total_rosters") or settings.get("num_teams") or 12
    try:
        raw_teams_int = int(raw_teams)
    except (TypeError, ValueError):
        raw_teams_int = 12
    num_teams = min((8, 10, 12, 14), key=lambda n: abs(n - raw_teams_int))

    return {
        "is_dynasty": is_dynasty,
        "num_qbs": num_qbs,
        "ppr": ppr,
        "num_teams": num_teams,
    }


def _snap_ppr(raw_ppr: Any, default: float = 1.0) -> float:
    if raw_ppr is None or raw_ppr == "":
        return default
    s = str(raw_ppr).strip().lower()
    if s in ("ppr", "full", "1", "1.0"):
        return 1.0
    if s in ("half", "0.5", ".5"):
        return 0.5
    if s in ("std", "standard", "0", "0.0"):
        return 0.0
    try:
        val = float(s)
        return min((0.0, 0.5, 1.0), key=lambda x: abs(x - val))
    except ValueError:
        return default


def get_fantasycalc_values(
    is_dynasty: bool = False,
    num_qbs: int = 1,
    num_teams: int = 12,
    ppr: float = 1.0,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch and index FantasyCalc values with a 6-hour in-memory TTL cache."""
    norm_dynasty = bool(is_dynasty)
    norm_qbs = 2 if int(num_qbs) >= 2 else 1
    norm_teams = min((8, 10, 12, 14), key=lambda n: abs(n - int(num_teams)))
    norm_ppr = _snap_ppr(ppr, 1.0)
    cache_key = (norm_dynasty, norm_qbs, norm_teams, norm_ppr)

    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _CACHE.get(cache_key)
            if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
                return cached[1]

    params = {
        "isDynasty": "true" if norm_dynasty else "false",
        "numQbs": str(norm_qbs),
        "numTeams": str(norm_teams),
        "ppr": str(int(norm_ppr) if norm_ppr in (0.0, 1.0) else norm_ppr),
    }

    try:
        resp = requests.get(
            FANTASYCALC_URL,
            params=params,
            headers={"User-Agent": "MyFantasyApp/1.0"},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        raw_items = resp.json()
        if not isinstance(raw_items, list):
            raise ValueError("Unexpected FantasyCalc response format")
    except Exception as exc:  # noqa: BLE001
        logger.warning("FantasyCalc API fetch failed (%s): %s", cache_key, exc)
        with _CACHE_LOCK:
            stale = _CACHE.get(cache_key)
            if stale:
                return stale[1]
        return {
            "available": False,
            "by_sleeper_id": {},
            "by_name_pos": {},
            "picks": [],
            "fetched_at": None,
            "settings": {
                "is_dynasty": norm_dynasty,
                "num_qbs": norm_qbs,
                "num_teams": norm_teams,
                "ppr": norm_ppr,
            },
        }

    by_sleeper_id: dict[str, dict[str, Any]] = {}
    by_name_pos: dict[tuple[str, str], dict[str, Any]] = {}
    picks: list[dict[str, Any]] = []

    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        p = entry.get("player") or {}
        if not isinstance(p, dict):
            continue
        pos = (p.get("position") or "").upper()
        name = (p.get("name") or "").strip()
        sleeper_id = str(p.get("sleeperId") or "").strip()
        value = int(round(float(entry.get("value") or 0)))
        overall_rank = entry.get("overallRank")
        pos_rank = entry.get("positionRank")
        trend = int(round(float(entry.get("trend30Day") or entry.get("trend") or 0)))
        age = p.get("maybeAge")

        record = {
            "fc_id": p.get("id"),
            "sleeper_id": sleeper_id or None,
            "name": name,
            "position": pos,
            "nfl_team": p.get("maybeTeam"),
            "age": round(float(age), 1) if isinstance(age, (int, float)) else None,
            "value": value,
            "overall_rank": overall_rank,
            "position_rank": pos_rank,
            "trend_30d": trend,
            "tier": entry.get("maybeTier"),
        }

        if pos == "PICK":
            picks.append({
                "pick_id": sleeper_id or f"pick-{p.get('id') or len(picks)}",
                "name": name,
                "position": "PICK",
                "fc_value": value,
                "fc_overall_rank": overall_rank,
                "fc_trend": trend,
            })
            continue

        if sleeper_id:
            by_sleeper_id[sleeper_id] = record
        if name and pos:
            by_name_pos[(normalize_name(name), pos)] = record

    picks.sort(key=lambda item: (-item["fc_value"], item["name"]))

    payload = {
        "available": True,
        "by_sleeper_id": by_sleeper_id,
        "by_name_pos": by_name_pos,
        "picks": picks,
        "fetched_at": now,
        "settings": {
            "is_dynasty": norm_dynasty,
            "num_qbs": norm_qbs,
            "num_teams": norm_teams,
            "ppr": norm_ppr,
        },
    }
    with _CACHE_LOCK:
        _CACHE[cache_key] = (now, payload)
    return payload


def compute_optimal_lineup_ppg(
    players: list[dict[str, Any]],
    roster_positions: list[str],
) -> tuple[float, int]:
    """Compute optimal starting lineup projected PPG and starter market value."""
    starter_slots = [
        slot for slot in (roster_positions or [])
        if slot not in ("BN", "IR", "TAXI")
    ]
    if not starter_slots:
        starter_slots = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "DEF"]

    exact_slots = [s for s in starter_slots if s not in _FLEX_ELIGIBLE]
    flex_slots = [s for s in starter_slots if s in _FLEX_ELIGIBLE]

    used_ids: set[str] = set()
    total_ppg = 0.0
    total_val = 0

    # Fill strict position slots first (highest projected_ppg, then fc_value)
    ranked_pool = sorted(
        players,
        key=lambda p: (float(p.get("projected_ppg") or 0.0), int(p.get("fc_value") or 0)),
        reverse=True,
    )

    for slot in exact_slots:
        for pl in ranked_pool:
            pid = str(pl.get("player_id") or "")
            if pid in used_ids:
                continue
            if (pl.get("position") or "").upper() == slot:
                used_ids.add(pid)
                total_ppg += float(pl.get("projected_ppg") or 0.0)
                total_val += int(pl.get("fc_value") or 0)
                break

    for slot in flex_slots:
        allowed = _FLEX_ELIGIBLE.get(slot, set())
        for pl in ranked_pool:
            pid = str(pl.get("player_id") or "")
            if pid in used_ids:
                continue
            if (pl.get("position") or "").upper() in allowed:
                used_ids.add(pid)
                total_ppg += float(pl.get("projected_ppg") or 0.0)
                total_val += int(pl.get("fc_value") or 0)
                break

    return round(total_ppg, 2), int(total_val)


def build_trade_calculator_payload(
    league_summary: dict[str, Any],
    league_raw: dict[str, Any],
    standings: list[dict[str, Any]],
    raw_rosters: list[dict[str, Any]],
    players_map: dict[str, dict[str, Any]],
    weekly_data: dict[int, list[dict[str, Any]]],
    is_dynasty_override: bool | None = None,
    ppr_override: Any = None,
    num_qbs_override: int | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Assemble team rosters enriched with FantasyCalc values and projected PPG."""
    detected = detect_league_calc_settings(league_raw)
    is_dynasty = detected["is_dynasty"] if is_dynasty_override is None else bool(is_dynasty_override)
    ppr = _snap_ppr(ppr_override, detected["ppr"])
    num_qbs = detected["num_qbs"] if num_qbs_override is None else (2 if int(num_qbs_override) >= 2 else 1)
    num_teams = detected["num_teams"]

    fc = get_fantasycalc_values(
        is_dynasty=is_dynasty,
        num_qbs=num_qbs,
        num_teams=num_teams,
        ppr=ppr,
        force_refresh=force_refresh,
    )

    # Collect per-player season scoring history from weekly matchup data
    player_scores: dict[str, list[float]] = {}
    for week_num in sorted(weekly_data.keys()):
        for entry in weekly_data.get(week_num) or []:
            if not isinstance(entry, dict):
                continue
            pts_map = entry.get("players_points") or {}
            if not isinstance(pts_map, dict):
                continue
            for pid, pts in pts_map.items():
                try:
                    val = float(pts)
                except (TypeError, ValueError):
                    continue
                if val > 0:
                    player_scores.setdefault(str(pid), []).append(val)

    roster_positions = league_raw.get("roster_positions") or []
    rosters_by_id = {
        r.get("roster_id"): r
        for r in (raw_rosters or [])
        if isinstance(r, dict) and r.get("roster_id") is not None
    }
    by_sid = fc["by_sleeper_id"]
    by_np = fc["by_name_pos"]

    teams_out: list[dict[str, Any]] = []
    for team in standings:
        rid = team.get("roster_id")
        roster = rosters_by_id.get(rid) or {}
        player_ids = list(dict.fromkeys([
            str(pid)
            for pid in (
                (roster.get("players") or [])
                + (roster.get("reserve") or [])
                + (roster.get("taxi") or [])
            )
            if pid
        ]))
        starters_set = {str(pid) for pid in (roster.get("starters") or []) if pid}

        enriched_players: list[dict[str, Any]] = []
        for pid in player_ids:
            meta = players_map.get(pid) or {}
            pos = (meta.get("position") or ("DEF" if not pid.isdigit() else "")).upper()
            nfl_team = meta.get("team") or (pid if pos == "DEF" else None)

            raw_meta_name = (
                meta.get("name")
                or meta.get("full_name")
                or f"{meta.get('first_name') or ''} {meta.get('last_name') or ''}".strip()
            )
            fc_entry = by_sid.get(pid)
            if fc_entry is None and raw_meta_name and pos:
                fc_entry = by_np.get((normalize_name(raw_meta_name), pos))

            full_name = raw_meta_name or (fc_entry.get("name") if fc_entry else None) or pid
            if not pos and fc_entry:
                pos = (fc_entry.get("position") or "").upper()
            if not nfl_team and fc_entry:
                nfl_team = fc_entry.get("nfl_team")

            scores = player_scores.get(pid, [])
            season_ppg = round(sum(scores) / len(scores), 2) if scores else 0.0
            if len(scores) >= 4:
                recent = scores[-4:]
                projected_ppg = round(0.6 * (sum(recent) / len(recent)) + 0.4 * season_ppg, 2)
            else:
                projected_ppg = season_ppg

            # If a player hasn't logged points yet this season (e.g. offseason/rookie),
            # estimate a light replacement baseline from FantasyCalc value so optimal PPG stays informative.
            fc_val = int(fc_entry["value"]) if fc_entry else 0
            if projected_ppg == 0.0 and fc_val > 0 and pos in ("QB", "RB", "WR", "TE"):
                base_mult = {"QB": 21.0, "RB": 17.5, "WR": 17.5, "TE": 13.5}.get(pos, 14.0)
                projected_ppg = round(min(base_mult + 3.0, 5.0 + (fc_val / 10000.0) * base_mult), 2)

            enriched_players.append({
                "player_id": pid,
                "name": full_name,
                "position": pos or "FLEX",
                "nfl_team": nfl_team,
                "age": fc_entry.get("age") if fc_entry else meta.get("age"),
                "injury_status": meta.get("injury_status"),
                "is_starter": pid in starters_set,
                "fc_value": fc_val,
                "fc_overall_rank": fc_entry.get("overall_rank") if fc_entry else None,
                "fc_pos_rank": fc_entry.get("position_rank") if fc_entry else None,
                "fc_trend": fc_entry.get("trend_30d") if fc_entry else 0,
                "ppg": season_ppg,
                "projected_ppg": projected_ppg,
            })

        enriched_players.sort(key=lambda item: (-item["fc_value"], -item["projected_ppg"], item["name"]))
        total_value = sum(p["fc_value"] for p in enriched_players)
        optimal_ppg, starter_value = compute_optimal_lineup_ppg(enriched_players, roster_positions)

        teams_out.append({
            "roster_id": rid,
            "owner_id": team.get("owner_id"),
            "team_name": team.get("team_name"),
            "display_name": team.get("display_name"),
            "avatar_url": team.get("avatar_url"),
            "rank": team.get("rank"),
            "wins": team.get("wins", 0),
            "losses": team.get("losses", 0),
            "ties": team.get("ties", 0),
            "total_value": total_value,
            "starter_value": starter_value,
            "optimal_starter_ppg": optimal_ppg,
            "players": enriched_players,
        })

    # Rank teams by market value (Power Value Rank)
    ranked_by_val = sorted(teams_out, key=lambda t: (-t["total_value"], -t["optimal_starter_ppg"]))
    val_rank_map = {t["roster_id"]: idx for idx, t in enumerate(ranked_by_val, start=1)}
    for t in teams_out:
        t["value_rank"] = val_rank_map.get(t["roster_id"], t["rank"])

    teams_out.sort(key=lambda t: (t["value_rank"], t["rank"]))

    return {
        "league_id": league_summary.get("league_id"),
        "league_name": league_summary.get("name"),
        "available": fc["available"],
        "source": "FantasyCalc",
        "settings": fc["settings"],
        "roster_positions": [s for s in roster_positions if s not in ("BN", "IR", "TAXI")],
        "teams": teams_out,
        "picks": fc["picks"] if is_dynasty else [],
    }
