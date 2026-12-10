# =============================================================================
# FILE OVERVIEW: backend/storage.py
# =============================================================================
# SQLite persistence layer (stored in sleeper.db or /var/data/sleeper.db).
# Manages 4 tables using parameterized SQL queries:
#   1. snapshots                 -> Weekly standings & playoff odds archives
#   2. player_weekly_stats       -> Synced multi-season player weekly points
#   3. season_wrapped_ledger     -> Weekly Shame & Accolade awards for Wrapped
#   4. season_wrapped_narratives -> Cached AI-generated manager blurbs
# =============================================================================

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Iterator

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "sleeper.db")
_INIT_LOCK = threading.Lock()
_INITIALIZED_DBS: set[tuple[str, int]] = set()


def get_db_path() -> str:
    """Resolve the SQLite database path, allowing overrides for tests or deployment."""
    return os.getenv("SNAPSHOT_DB_PATH", DEFAULT_DB_PATH)


@contextmanager
def _connect(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    target_path = db_path or get_db_path()
    if target_path != ":memory:":
        parent_dir = os.path.dirname(os.path.abspath(target_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
    conn = sqlite3.connect(target_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Create the weekly snapshot tables once per SQLite database file (inode-verified)."""
    target_path = db_path or get_db_path()
    if target_path != ":memory:":
        abs_path = os.path.abspath(target_path)
        try:
            st = os.stat(abs_path)
            key = (abs_path, st.st_ino)
            if st.st_size > 0 and key in _INITIALIZED_DBS:
                return
        except FileNotFoundError:
            pass

    with _INIT_LOCK:
        if target_path != ":memory:":
            abs_path = os.path.abspath(target_path)
            try:
                st = os.stat(abs_path)
                key = (abs_path, st.st_ino)
                if st.st_size > 0 and key in _INITIALIZED_DBS:
                    return
            except FileNotFoundError:
                pass

        with _connect(target_path) as conn:
            if target_path != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("PRAGMA synchronous = NORMAL")
            conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS weekly_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                league_id TEXT NOT NULL,
                league_name TEXT,
                season TEXT NOT NULL,
                week INTEGER NOT NULL,
                playoff_teams INTEGER,
                completed_weeks INTEGER,
                remaining_weeks INTEGER,
                captured_at TEXT NOT NULL,
                league_json TEXT NOT NULL,
                UNIQUE(league_id, season, week)
            );

            CREATE TABLE IF NOT EXISTS snapshot_teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER NOT NULL REFERENCES weekly_snapshots(id) ON DELETE CASCADE,
                roster_id INTEGER NOT NULL,
                team_name TEXT NOT NULL,
                display_name TEXT,
                avatar_url TEXT,
                rank INTEGER NOT NULL,
                wins INTEGER NOT NULL,
                losses INTEGER NOT NULL,
                ties INTEGER NOT NULL,
                fpts REAL NOT NULL,
                fpts_against REAL NOT NULL,
                playoff_pct REAL,
                top_seed_pct REAL,
                projected_wins REAL,
                projected_fpts REAL,
                avg_weekly_points REAL,
                weekly_stdev REAL,
                raw_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS snapshot_matchups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER NOT NULL REFERENCES weekly_snapshots(id) ON DELETE CASCADE,
                week INTEGER NOT NULL,
                matchups_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS players_cache (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                updated_at TEXT NOT NULL,
                players_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS synced_seasons (
                league_id TEXT PRIMARY KEY,
                season TEXT NOT NULL,
                status TEXT,
                synced_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS player_weekly_stats (
                league_id TEXT NOT NULL,
                season TEXT NOT NULL,
                week INTEGER NOT NULL,
                player_id TEXT NOT NULL,
                roster_id INTEGER,
                points REAL NOT NULL,
                started INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (league_id, season, week, player_id)
            );

            CREATE INDEX IF NOT EXISTS idx_player_weekly_stats_player
                ON player_weekly_stats (player_id, season, week);

            CREATE TABLE IF NOT EXISTS season_ledger_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                league_id TEXT NOT NULL,
                season TEXT NOT NULL,
                week INTEGER NOT NULL,
                roster_id INTEGER NOT NULL,
                team_name TEXT NOT NULL,
                display_name TEXT,
                award_key TEXT NOT NULL,
                polarity TEXT NOT NULL CHECK (polarity IN ('accolade', 'shame', 'cursed')),
                metric_value REAL NOT NULL,
                receipt TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(league_id, season, week, roster_id, award_key)
            );

            CREATE INDEX IF NOT EXISTS idx_season_ledger_league_season
                ON season_ledger_entries (league_id, season, week);

            CREATE TABLE IF NOT EXISTS wrapped_narratives (
                league_id TEXT NOT NULL,
                season TEXT NOT NULL,
                completed_weeks INTEGER NOT NULL,
                tone TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                narratives_json TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                PRIMARY KEY (league_id, season, completed_weeks, tone)
            );
            """
            )
        if target_path != ":memory:":
            abs_path = os.path.abspath(target_path)
            try:
                st = os.stat(abs_path)
                _INITIALIZED_DBS.add((abs_path, st.st_ino))
            except FileNotFoundError:
                pass


def upsert_weekly_snapshot(
    league: dict[str, Any],
    standings: list[dict[str, Any]],
    playoff_payload: dict[str, Any],
    week: int,
    matchups_payload: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Insert or update one snapshot for (league_id, season, week)."""
    init_db(db_path)
    league_id = str(league.get("league_id") or "")
    season = str(league.get("season") or "")
    captured_at = datetime.now(timezone.utc).isoformat()
    odds_by_roster = {
        item["roster_id"]: item
        for item in playoff_payload.get("teams", [])
        if item.get("roster_id") is not None
    }

    with _connect(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM weekly_snapshots WHERE league_id = ? AND season = ? AND week = ?",
            (league_id, season, week),
        ).fetchone()
        created = existing is None

        conn.execute(
            """
            INSERT INTO weekly_snapshots (
                league_id, league_name, season, week,
                playoff_teams, completed_weeks, remaining_weeks,
                captured_at, league_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(league_id, season, week) DO UPDATE SET
                league_name = excluded.league_name,
                playoff_teams = excluded.playoff_teams,
                completed_weeks = excluded.completed_weeks,
                remaining_weeks = excluded.remaining_weeks,
                captured_at = excluded.captured_at,
                league_json = excluded.league_json
            """,
            (
                league_id,
                league.get("name"),
                season,
                week,
                playoff_payload.get("playoff_teams"),
                playoff_payload.get("completed_weeks"),
                playoff_payload.get("remaining_weeks"),
                captured_at,
                json.dumps(league),
            ),
        )

        row = conn.execute(
            "SELECT id FROM weekly_snapshots WHERE league_id = ? AND season = ? AND week = ?",
            (league_id, season, week),
        ).fetchone()
        snapshot_id = int(row["id"])

        conn.execute("DELETE FROM snapshot_teams WHERE snapshot_id = ?", (snapshot_id,))
        conn.execute("DELETE FROM snapshot_matchups WHERE snapshot_id = ?", (snapshot_id,))

        for team in standings:
            rid = team.get("roster_id")
            if rid is None:
                continue
            odds = odds_by_roster.get(rid, {})
            merged = {**team, **odds}
            conn.execute(
                """
                INSERT INTO snapshot_teams (
                    snapshot_id, roster_id, team_name, display_name, avatar_url,
                    rank, wins, losses, ties, fpts, fpts_against,
                    playoff_pct, top_seed_pct, projected_wins, projected_fpts,
                    avg_weekly_points, weekly_stdev, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    rid,
                    team.get("team_name") or f"Team {rid}",
                    team.get("display_name"),
                    team.get("avatar_url"),
                    int(team.get("rank") or 0),
                    int(team.get("wins") or 0),
                    int(team.get("losses") or 0),
                    int(team.get("ties") or 0),
                    float(team.get("fpts") or 0.0),
                    float(team.get("fpts_against") or 0.0),
                    odds.get("playoff_pct"),
                    odds.get("top_seed_pct"),
                    odds.get("projected_wins"),
                    odds.get("projected_fpts"),
                    odds.get("avg_weekly_points"),
                    odds.get("weekly_stdev"),
                    json.dumps(merged),
                ),
            )

        if matchups_payload is not None:
            conn.execute(
                """
                INSERT INTO snapshot_matchups (snapshot_id, week, matchups_json)
                VALUES (?, ?, ?)
                """,
                (snapshot_id, week, json.dumps(matchups_payload)),
            )

    return {
        "snapshot_id": snapshot_id,
        "league_id": league_id,
        "season": season,
        "week": week,
        "captured_at": captured_at,
        "created": created,
    }


def list_snapshots(league_id: str, db_path: str | None = None) -> dict[str, Any]:
    """List saved weekly snapshots and team playoff-odds trends for a league."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                s.id,
                s.league_id,
                s.league_name,
                s.season,
                s.week,
                s.playoff_teams,
                s.completed_weeks,
                s.remaining_weeks,
                s.captured_at,
                COUNT(t.id) AS team_count,
                MAX(CASE WHEN t.rank = 1 THEN t.team_name END) AS leader_name
            FROM weekly_snapshots s
            LEFT JOIN snapshot_teams t ON t.snapshot_id = s.id
            WHERE s.league_id = ?
            GROUP BY s.id
            ORDER BY CAST(s.season AS INTEGER) DESC, s.week DESC, s.captured_at DESC
            """,
            (league_id,),
        ).fetchall()

        snapshots = [dict(row) for row in rows]

        trend_rows = conn.execute(
            """
            SELECT
                s.season,
                s.week,
                t.roster_id,
                t.team_name,
                t.rank,
                t.wins,
                t.losses,
                t.fpts,
                t.playoff_pct
            FROM snapshot_teams t
            JOIN weekly_snapshots s ON s.id = t.snapshot_id
            WHERE s.league_id = ?
            ORDER BY CAST(s.season AS INTEGER) ASC, s.week ASC, t.rank ASC
            """,
            (league_id,),
        ).fetchall()

    return {
        "league_id": league_id,
        "snapshots": snapshots,
        "trend": [dict(row) for row in trend_rows],
    }


def get_snapshot_detail(snapshot_id: int, db_path: str | None = None) -> dict[str, Any] | None:
    """Return a single saved snapshot with its teams and matchups."""
    init_db(db_path)
    with _connect(db_path) as conn:
        snap = conn.execute(
            "SELECT * FROM weekly_snapshots WHERE id = ?",
            (snapshot_id,),
        ).fetchone()
        if snap is None:
            return None

        team_rows = conn.execute(
            """
            SELECT
                roster_id, team_name, display_name, avatar_url,
                rank, wins, losses, ties, fpts, fpts_against,
                playoff_pct, top_seed_pct, projected_wins, projected_fpts,
                avg_weekly_points, weekly_stdev
            FROM snapshot_teams
            WHERE snapshot_id = ?
            ORDER BY rank ASC
            """,
            (snapshot_id,),
        ).fetchall()

        matchup_row = conn.execute(
            "SELECT week, matchups_json FROM snapshot_matchups WHERE snapshot_id = ?",
            (snapshot_id,),
        ).fetchone()

    return {
        "id": snap["id"],
        "league_id": snap["league_id"],
        "league_name": snap["league_name"],
        "season": snap["season"],
        "week": snap["week"],
        "playoff_teams": snap["playoff_teams"],
        "completed_weeks": snap["completed_weeks"],
        "remaining_weeks": snap["remaining_weeks"],
        "captured_at": snap["captured_at"],
        "league": json.loads(snap["league_json"]),
        "teams": [dict(row) for row in team_rows],
        "matchups": json.loads(matchup_row["matchups_json"]) if matchup_row else None,
    }


def get_cached_players(max_age_hours: float = 24.0, db_path: str | None = None) -> dict[str, dict] | None:
    """Return cached NFL player metadata if fresher than max_age_hours."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT updated_at, players_json FROM players_cache WHERE id = 1"
        ).fetchone()
    if row is None:
        return None
    try:
        updated_at = datetime.fromisoformat(row["updated_at"])
    except ValueError:
        return None
    age_hours = (datetime.now(timezone.utc) - updated_at).total_seconds() / 3600.0
    if age_hours > max_age_hours:
        return None
    return json.loads(row["players_json"])


def save_cached_players(players: dict[str, dict], db_path: str | None = None) -> None:
    """Persist trimmed NFL player metadata in SQLite."""
    init_db(db_path)
    updated_at = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO players_cache (id, updated_at, players_json)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                updated_at = excluded.updated_at,
                players_json = excluded.players_json
            """,
            (updated_at, json.dumps(players)),
        )


def get_synced_season(league_id: str, db_path: str | None = None) -> dict[str, Any] | None:
    """Return sync metadata for a league season if already stored."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT league_id, season, status, synced_at FROM synced_seasons WHERE league_id = ?",
            (str(league_id),),
        ).fetchone()
    return dict(row) if row is not None else None


def upsert_season_player_stats(
    league_id: str,
    season: str,
    status: str | None,
    rows: list[tuple[int, str, int | None, float, int]],
    db_path: str | None = None,
) -> int:
    """Persist weekly player stats for a league season and mark it synced."""
    init_db(db_path)
    synced_at = datetime.now(timezone.utc).isoformat()
    lid = str(league_id)
    season_str = str(season)

    with _connect(db_path) as conn:
        conn.execute(
            "DELETE FROM player_weekly_stats WHERE league_id = ? AND season = ?",
            (lid, season_str),
        )
        conn.executemany(
            """
            INSERT INTO player_weekly_stats (
                league_id, season, week, player_id, roster_id, points, started
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(league_id, season, week, player_id) DO UPDATE SET
                roster_id = excluded.roster_id,
                points = excluded.points,
                started = excluded.started
            """,
            [(lid, season_str, wk, pid, rid, pts, started) for wk, pid, rid, pts, started in rows],
        )
        conn.execute(
            """
            INSERT INTO synced_seasons (league_id, season, status, synced_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(league_id) DO UPDATE SET
                season = excluded.season,
                status = excluded.status,
                synced_at = excluded.synced_at
            """,
            (lid, season_str, status, synced_at),
        )
    return len(rows)


def get_multi_season_player_stats(
    league_ids: list[str],
    player_id: str | None = None,
    db_path: str | None = None,
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return {player_id: {season: [{week, points, started, roster_id, league_id}, ...]}}."""
    if not league_ids:
        return {}
    init_db(db_path)
    placeholders = ",".join("?" for _ in league_ids)
    params: list[Any] = [str(lid) for lid in league_ids]
    player_clause = ""
    if player_id is not None:
        player_clause = " AND player_id = ?"
        params.append(str(player_id))

    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT league_id, season, week, player_id, roster_id, points, started
            FROM player_weekly_stats
            WHERE league_id IN ({placeholders}){player_clause}
            ORDER BY CAST(season AS INTEGER) ASC, week ASC
            """,
            params,
        ).fetchall()

    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in rows:
        pid = row["player_id"]
        season = row["season"]
        grouped.setdefault(pid, {}).setdefault(season, []).append({
            "league_id": row["league_id"],
            "season": season,
            "week": row["week"],
            "roster_id": row["roster_id"],
            "points": float(row["points"]),
            "started": bool(row["started"]),
        })
    return grouped


def upsert_season_ledger_entries(
    league_id: str,
    season: str,
    entries: list[dict[str, Any]],
    max_week: int | None = None,
    db_path: str | None = None,
) -> int:
    """Persist weekly Wrapped ledger entries idempotently for a league season."""
    init_db(db_path)
    lid = str(league_id)
    season_str = str(season)
    updated_at = datetime.now(timezone.utc).isoformat()

    with _connect(db_path) as conn:
        if max_week is not None:
            conn.execute(
                "DELETE FROM season_ledger_entries WHERE league_id = ? AND season = ? AND week <= ?",
                (lid, season_str, int(max_week)),
            )
        else:
            conn.execute(
                "DELETE FROM season_ledger_entries WHERE league_id = ? AND season = ?",
                (lid, season_str),
            )
        if entries:
            conn.executemany(
                """
                INSERT INTO season_ledger_entries (
                    league_id, season, week, roster_id, team_name, display_name,
                    award_key, polarity, metric_value, receipt, metadata_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(league_id, season, week, roster_id, award_key) DO UPDATE SET
                    team_name = excluded.team_name,
                    display_name = excluded.display_name,
                    polarity = excluded.polarity,
                    metric_value = excluded.metric_value,
                    receipt = excluded.receipt,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        lid,
                        season_str,
                        int(item["week"]),
                        int(item["roster_id"]),
                        str(item.get("team_name") or ""),
                        item.get("display_name"),
                        str(item["award_key"]),
                        str(item["polarity"]),
                        float(item.get("metric_value") or 0.0),
                        str(item.get("receipt") or ""),
                        json.dumps(item.get("metadata") or {}),
                        updated_at,
                    )
                    for item in entries
                ],
            )
    return len(entries)


def get_season_ledger_entries(
    league_id: str,
    season: str,
    max_week: int | None = None,
    db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Wrapped ledger entries ordered by week and polarity."""
    init_db(db_path)
    params: list[Any] = [str(league_id), str(season)]
    week_clause = ""
    if max_week is not None:
        week_clause = " AND week <= ?"
        params.append(int(max_week))

    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT week, roster_id, team_name, display_name, award_key,
                   polarity, metric_value, receipt, metadata_json, updated_at
            FROM season_ledger_entries
            WHERE league_id = ? AND season = ?{week_clause}
            ORDER BY week ASC, roster_id ASC, award_key ASC
            """,
            params,
        ).fetchall()

    results = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
        results.append(item)
    return results


def get_wrapped_narratives(
    league_id: str,
    season: str,
    completed_weeks: int,
    tone: str,
    db_path: str | None = None,
) -> dict[str, Any] | None:
    """Return cached LLM narratives {roster_id -> blurb} for a Wrapped snapshot if present."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT provider, model, narratives_json, generated_at
            FROM wrapped_narratives
            WHERE league_id = ? AND season = ? AND completed_weeks = ? AND tone = ?
            """,
            (str(league_id), str(season), int(completed_weeks), str(tone)),
        ).fetchone()
    if row is None:
        return None
    raw_map = json.loads(row["narratives_json"] or "{}")
    return {
        "provider": row["provider"],
        "model": row["model"],
        "generated_at": row["generated_at"],
        "narratives": {int(k): str(v) for k, v in raw_map.items()},
    }


def upsert_wrapped_narratives(
    league_id: str,
    season: str,
    completed_weeks: int,
    tone: str,
    provider: str,
    model: str,
    narratives: dict[int, str],
    db_path: str | None = None,
) -> None:
    """Persist generated LLM narratives for Personal Manager Wrapped Cards."""
    init_db(db_path)
    generated_at = datetime.now(timezone.utc).isoformat()
    serializable = {str(k): str(v) for k, v in narratives.items()}
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO wrapped_narratives (
                league_id, season, completed_weeks, tone, provider, model, narratives_json, generated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(league_id, season, completed_weeks, tone) DO UPDATE SET
                provider = excluded.provider,
                model = excluded.model,
                narratives_json = excluded.narratives_json,
                generated_at = excluded.generated_at
            """,
            (
                str(league_id),
                str(season),
                int(completed_weeks),
                str(tone),
                str(provider),
                str(model),
                json.dumps(serializable),
                generated_at,
            ),
        )
