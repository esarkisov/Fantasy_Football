"""Player leaderboards, live player search, player history, stats sync, and nflverse targets."""

import math
import re

from flask import current_app, g, jsonify, request

import analytics
import nflverse_client
import storage
from data_processing import sync_league_chain_player_stats
from sleeper_client import (
    POSITION_ORDER,
    SleeperAPIError,
    clear_sleeper_cache,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_weeks_matchups,
    fetch_weeks_transactions,
)


def register(api_bp):
    import routes as _r
    resolve_league_id = _r.resolve_league_id
    _is_admin_request = _r._is_admin_request
    _require_admin = _r._require_admin
    _resolve_source_context = _r._resolve_source_context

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
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        players_map = _r.get_nfl_players_map()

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
        players_map = _r.get_nfl_players_map()

        owner_by_pid: dict[str, tuple[str, int]] = {}
        raw_league_id = (request.args.get("league_id") or "").strip()
        if raw_league_id and raw_league_id.isdigit():
            try:
                rosters_raw = _r.sleeper_get(f"/league/{raw_league_id}/rosters")
                _, teams_by_roster = _r.build_team_profiles(raw_league_id)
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
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        teams_by_owner = {
            str(t["owner_id"]): t for t in standings if t.get("owner_id") is not None
        }
        players_map = _r.get_nfl_players_map()
        meta = players_map.get(player_id, {})

        settings = league.get("settings") or {}
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
        current_leg = int(settings.get("leg") or games_played or 1)
        max_week = max(1, min(18, max(games_played, current_leg)))

        drafts_raw = _r.sleeper_get(f"/league/{league_id}/drafts")
        draft_history = []
        if isinstance(drafts_raw, list):
            for draft in drafts_raw:
                if not isinstance(draft, dict) or not draft.get("draft_id"):
                    continue
                draft_id = str(draft["draft_id"])
                try:
                    picks = _r.sleeper_get(f"/draft/{draft_id}/picks")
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
            _, teams_by_roster = _r.build_team_profiles(league_id)
            rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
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

