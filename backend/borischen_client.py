"""Live Boris Chen Weekly Fantasy Tiers client (borischen.co / fftiers S3).

Fetches Boris Chen's publicly hosted S3 tier text files for QB, RB, WR, TE,
FLEX, K, and DST across PPR, Half-PPR, and Standard scoring formats, caches
them in memory for 30 minutes, and maps players to Sleeper IDs & league owners.
"""

# =============================================================================
# FILE OVERVIEW: backend/borischen_client.py
# =============================================================================
# Pulls live weekly Gaussian-Mixture-Model player tiers from Boris Chen's
# public S3 bucket (https://s3-us-west-1.amazonaws.com/fftiers/out/):
#   - Supports PPR ("ppr"), Half-PPR ("half"), and Standard ("std") formats
#   - Fetches all 7 position boards (QB, RB, WR, TE, FLEX, K, DEF) concurrently
#   - Normalizes player names & NFL team defense names (e.g. "Minnesota Vikings"
#     -> "MIN") so tier badges attach cleanly to Sleeper rosters, Free Agents,
#     and the Start / Sit Lineup Advisor.
# =============================================================================

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import re
import threading
import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

S3_BASE = "https://s3-us-west-1.amazonaws.com/fftiers/out"
CACHE_TTL_SECONDS = 1800  # 30 minutes
HTTP_TIMEOUT = 10

_HTTP_SESSION = requests.Session()
_HTTP_ADAPTER = HTTPAdapter(pool_connections=8, pool_maxsize=12)
_HTTP_SESSION.mount("https://", _HTTP_ADAPTER)
_HTTP_SESSION.mount("http://", _HTTP_ADAPTER)

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

POSITION_FILES: dict[str, dict[str, str]] = {
    "ppr": {
        "QB": "text_QB.txt",
        "RB": "text_RB-PPR.txt",
        "WR": "text_WR-PPR.txt",
        "TE": "text_TE-PPR.txt",
        "FLEX": "text_FLX-PPR.txt",
        "K": "text_K.txt",
        "DEF": "text_DST.txt",
    },
    "half": {
        "QB": "text_QB.txt",
        "RB": "text_RB-HALF.txt",
        "WR": "text_WR-HALF.txt",
        "TE": "text_TE-HALF.txt",
        "FLEX": "text_FLX-HALF.txt",
        "K": "text_K.txt",
        "DEF": "text_DST.txt",
    },
    "std": {
        "QB": "text_QB.txt",
        "RB": "text_RB.txt",
        "WR": "text_WR.txt",
        "TE": "text_TE.txt",
        "FLEX": "text_FLX.txt",
        "K": "text_K.txt",
        "DEF": "text_DST.txt",
    },
}

DEF_NAME_TO_ABBR: dict[str, str] = {
    "arizonacardinals": "ARI",
    "atlantafalcons": "ATL",
    "baltimoreravens": "BAL",
    "buffalobills": "BUF",
    "carolinapanthers": "CAR",
    "chicagobears": "CHI",
    "cincinnatibengals": "CIN",
    "clevelandbrowns": "CLE",
    "dallascowboys": "DAL",
    "denverbroncos": "DEN",
    "detroitlions": "DET",
    "greenbaypackers": "GB",
    "houstontexans": "HOU",
    "indianapoliscolts": "IND",
    "jacksonvillejaguars": "JAX",
    "kansascitychiefs": "KC",
    "lasvegasraiders": "LV",
    "losangeleschargers": "LAC",
    "losangelesrams": "LAR",
    "miamidolphins": "MIA",
    "minnesotavikings": "MIN",
    "newenglandpatriots": "NE",
    "neworleanssaints": "NO",
    "newyorkgiants": "NYG",
    "newyorkjets": "NYJ",
    "philadelphiaeagles": "PHI",
    "pittsburghsteelers": "PIT",
    "sanfrancisco49ers": "SF",
    "seattleseahawks": "SEA",
    "tampabaybuccaneers": "TB",
    "tennesseetitans": "TEN",
    "washingtoncommanders": "WAS",
}


def norm_player_name(name: str | None) -> str:
    """Normalize a player name for fuzzy matching across Boris Chen and Sleeper."""
    if not name:
        return ""
    cleaned = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", name.lower())
    return re.sub(r"[^a-z0-9]", "", cleaned)


def detect_scoring_format(scoring_settings: dict | None) -> str:
    """Detect 'ppr', 'half', or 'std' from Sleeper league scoring_settings."""
    if not isinstance(scoring_settings, dict):
        return "ppr"
    try:
        rec = float(scoring_settings.get("rec") or 0.0)
    except (TypeError, ValueError):
        return "ppr"
    if rec >= 0.8:
        return "ppr"
    if rec >= 0.4:
        return "half"
    return "std"


def parse_tier_text(raw_text: str) -> list[dict[str, Any]]:
    """Parse Boris Chen's 'Tier N: Player A, Player B' plain-text format into structured tiers."""
    tiers: list[dict[str, Any]] = []
    overall_rank = 0
    for line in (raw_text or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        match = re.match(r"^Tier\s+(\d+)\s*:\s*(.+)$", line, flags=re.IGNORECASE)
        if not match:
            continue
        tier_num = int(match.group(1))
        names_part = match.group(2).strip()
        players: list[dict[str, Any]] = []
        for raw_name in names_part.split(","):
            name = raw_name.strip()
            if not name:
                continue
            overall_rank += 1
            players.append({
                "name": name,
                "tier": tier_num,
                "rank": overall_rank,
            })
        if players:
            tiers.append({"tier": tier_num, "players": players})
    return tiers


def _fetch_single_position(pos: str, filename: str) -> tuple[str, list[dict[str, Any]], str | None]:
    url = f"{S3_BASE}/{filename}"
    try:
        resp = _HTTP_SESSION.get(url, timeout=HTTP_TIMEOUT)
        if resp.status_code != 200:
            logger.warning("Boris Chen tier fetch returned HTTP %s for %s", resp.status_code, filename)
            return pos, [], None
        last_mod = resp.headers.get("Last-Modified")
        return pos, parse_tier_text(resp.text), last_mod
    except requests.RequestException as exc:
        logger.warning("Boris Chen tier fetch failed for %s: %s", filename, exc)
        return pos, [], None


def _load_raw_tiers(scoring: str = "ppr") -> dict[str, Any]:
    fmt = scoring if scoring in POSITION_FILES else "ppr"
    now = time.time()
    stale_payload = None
    with _CACHE_LOCK:
        cached = _CACHE.get(fmt)
        if cached:
            if (now - cached[0]) < CACHE_TTL_SECONDS:
                return cached[1]
            stale_payload = cached[1]

    files_map = POSITION_FILES[fmt]
    boards: dict[str, list[dict[str, Any]]] = {}
    last_updated: str | None = None

    with ThreadPoolExecutor(max_workers=len(files_map)) as pool:
        futures = [pool.submit(_fetch_single_position, pos, fname) for pos, fname in files_map.items()]
        for fut in futures:
            pos, tiers, last_mod = fut.result()
            boards[pos] = tiers
            if last_mod and not last_updated:
                last_updated = last_mod

    available = any(bool(t) for t in boards.values())
    if not available and stale_payload is not None:
        logger.warning("Boris Chen tier refresh failed for %s; serving stale cached tiers", fmt)
        return stale_payload
    payload = {
        "scoring": fmt,
        "available": available,
        "last_updated": last_updated,
        "boards": boards,
    }
    if available:
        with _CACHE_LOCK:
            _CACHE[fmt] = (now, payload)
    return payload


def _build_sleeper_name_index(
    players_map: dict[str, dict] | None,
) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Build (norm_name, pos) -> sleeper_id and norm_name -> sleeper_id indexes."""
    by_name_pos: dict[tuple[str, str], str] = {}
    by_name: dict[str, str] = {}
    if not players_map:
        return by_name_pos, by_name

    for pid, meta in players_map.items():
        if not isinstance(meta, dict):
            continue
        pos = (meta.get("position") or ("DEF" if str(pid).isalpha() else "")).upper()
        nm = norm_player_name(meta.get("name"))
        if nm:
            if pos:
                # Prefer active NFL players (with team set) on duplicate names
                key = (nm, pos)
                if key not in by_name_pos or meta.get("team"):
                    by_name_pos[key] = str(pid)
            if nm not in by_name or meta.get("team"):
                by_name[nm] = str(pid)
        if pos == "DEF":
            by_name_pos[(str(pid).lower(), "DEF")] = str(pid)
    return by_name_pos, by_name


def _resolve_sleeper_id(
    name: str,
    pos: str,
    by_name_pos: dict[tuple[str, str], str],
    by_name: dict[str, str],
) -> str | None:
    nm = norm_player_name(name)
    if pos == "DEF":
        abbr = DEF_NAME_TO_ABBR.get(nm)
        if abbr:
            return abbr
        return by_name_pos.get((nm, "DEF"))
    if pos == "FLEX":
        for flex_pos in ("WR", "RB", "TE"):
            found = by_name_pos.get((nm, flex_pos))
            if found:
                return found
        return by_name.get(nm)
    return by_name_pos.get((nm, pos)) or by_name.get(nm)


def get_weekly_tiers(
    scoring: str = "ppr",
    players_map: dict[str, dict] | None = None,
    owner_by_player_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return Boris Chen weekly tier boards enriched with Sleeper IDs & league ownership."""
    raw = _load_raw_tiers(scoring)
    if not raw.get("available"):
        return {
            "scoring": raw.get("scoring", scoring),
            "available": False,
            "last_updated": None,
            "source_url": "https://www.borischen.co/",
            "positions": [],
        }

    by_name_pos, by_name = _build_sleeper_name_index(players_map)
    owners = owner_by_player_id or {}
    pmap = players_map or {}

    positions_out: list[dict[str, Any]] = []
    for pos in ("QB", "RB", "WR", "TE", "FLEX", "K", "DEF"):
        raw_tiers = raw["boards"].get(pos) or []
        if not raw_tiers:
            continue
        enriched_tiers = []
        for tier_obj in raw_tiers:
            enriched_players = []
            for pl in tier_obj["players"]:
                pid = _resolve_sleeper_id(pl["name"], pos, by_name_pos, by_name)
                meta = pmap.get(pid, {}) if pid else {}
                owner = owners.get(pid) if pid else None
                enriched_players.append({
                    "name": pl["name"],
                    "tier": pl["tier"],
                    "rank": pl["rank"],
                    "player_id": pid,
                    "position": meta.get("position") or (pos if pos != "FLEX" else "FLEX"),
                    "nfl_team": meta.get("team") or (pid if pos == "DEF" else None),
                    "injury_status": meta.get("injury_status"),
                    "owner_team": owner.get("team_name") if owner else None,
                    "owner_display_name": owner.get("display_name") if owner else None,
                    "owner_roster_id": owner.get("roster_id") if owner else None,
                })
            enriched_tiers.append({
                "tier": tier_obj["tier"],
                "players": enriched_players,
            })
        positions_out.append({
            "position": pos,
            "tier_count": len(enriched_tiers),
            "player_count": sum(len(t["players"]) for t in enriched_tiers),
            "tiers": enriched_tiers,
        })

    return {
        "scoring": raw["scoring"],
        "available": True,
        "last_updated": raw.get("last_updated"),
        "source_url": "https://www.borischen.co/",
        "positions": positions_out,
    }


def lookup_player_tiers(
    scoring: str = "ppr",
) -> tuple[dict[tuple[str, str], dict[str, int]], dict[str, dict[str, int]], str | None]:
    """Return fast lookup dicts: (norm_name, pos) -> {tier, rank} and norm_name -> flex {tier, rank}."""
    raw = _load_raw_tiers(scoring)
    if not raw.get("available"):
        return {}, {}, None

    pos_lookup: dict[tuple[str, str], dict[str, int]] = {}
    flex_lookup: dict[str, dict[str, int]] = {}

    for pos, tiers in (raw.get("boards") or {}).items():
        for tier_obj in tiers:
            for pl in tier_obj["players"]:
                nm = norm_player_name(pl["name"])
                entry = {"tier": pl["tier"], "rank": pl["rank"]}
                if pos == "FLEX":
                    flex_lookup[nm] = entry
                elif pos == "DEF":
                    pos_lookup[(nm, "DEF")] = entry
                    abbr = DEF_NAME_TO_ABBR.get(nm)
                    if abbr:
                        pos_lookup[(abbr.lower(), "DEF")] = entry
                else:
                    pos_lookup[(nm, pos)] = entry

    return pos_lookup, flex_lookup, raw.get("last_updated")
