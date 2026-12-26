"""Weekly manager tools: Trades, Waivers, Tiers, Start/Sit Advisor, Trade Calc/Finder, and Root & Boo."""

from concurrent.futures import ThreadPoolExecutor
import re

from flask import current_app, jsonify, request

import analytics
import borischen_client
import fantasycalc_client
import nflverse_client
import storage
from data_processing import sync_league_chain_player_stats
from sleeper_client import (
    POSITION_ORDER,
    SleeperAPIError,
    _load_league_transactions_and_matchups,
    _score_projected_stats,
    build_avatar_url,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_sleeper_trending_players,
    fetch_sleeper_weekly_schedule_and_projections,
    fetch_weeks_matchups,
)


def register(api_bp):
    import routes as _r
    resolve_league_id = _r.resolve_league_id
    _load_trade_calculator_context = _r._load_trade_calculator_context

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


    @api_bp.route('/api/waivers', methods=['GET'])
    def get_waiver_gems():
        league_id = resolve_league_id()
        summary, league = _r.fetch_league_summary(league_id, include_nfl_state=False)
        standings, _ = _r.build_team_profiles(league_id)
        players_map = _r.get_nfl_players_map()

        rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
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
            summary, league = _r.fetch_league_summary(league_id, include_nfl_state=False)
            league_name = summary.get("name")
            detected_scoring = borischen_client.detect_scoring_format(league.get("scoring_settings"))
            _, teams_by_roster = _r.build_team_profiles(league_id)
            players_map = _r.get_nfl_players_map()
            rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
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
        summary, league = _r.fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        team = teams_by_roster.get(roster_id)
        if team is None:
            return jsonify({"error": "Team not found"}), 404

        rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
        raw_roster = next(
            (r for r in rosters_raw if isinstance(r, dict) and r.get("roster_id") == roster_id),
            {},
        )
        players_map = _r.get_nfl_players_map()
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



    @api_bp.route('/api/trade-calculator', methods=['GET'])
    def get_trade_calculator():
        """Return every roster enriched with live FantasyCalc market values & projected PPG."""
        league_id = resolve_league_id()
        _, payload = _load_trade_calculator_context(league_id)
        return jsonify(payload)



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

        summary, league = _r.fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        raw_rosters = _r.sleeper_get(f"/league/{league_id}/rosters")
        if not isinstance(raw_rosters, list):
            raw_rosters = []
        players_map = _r.get_nfl_players_map()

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
                _r.fetch_sleeper_trending_players, "add", hours, 60, force_refresh
            )
            f_drops = pool.submit(
                _r.fetch_sleeper_trending_players, "drop", hours, 60, force_refresh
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

        user = _r.sleeper_get(f"/user/{username}")
        if not isinstance(user, dict) or not user.get("user_id"):
            raise SleeperAPIError("Sleeper user not found", 404)

        user_id = str(user["user_id"])
        leagues_raw = _r.sleeper_get(f"/user/{user_id}/leagues/nfl/{season}")
        if not isinstance(leagues_raw, list):
            leagues_raw = []

        resolved_season = season
        if not leagues_raw and auto_fallback:
            for fallback_year in range(int(season) - 1, max(2020, int(season) - 3), -1):
                candidate = _r.sleeper_get(f"/user/{user_id}/leagues/nfl/{fallback_year}")
                if isinstance(candidate, list) and candidate:
                    leagues_raw = candidate
                    resolved_season = str(fallback_year)
                    break

        # Cap at 12 leagues so mega-portfolio users stay snappy & gentle on Sleeper's API
        target_leagues = [lg for lg in leagues_raw if isinstance(lg, dict) and lg.get("league_id")][:12]
        players_map = _r.get_nfl_players_map()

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
                rosters = _r.sleeper_get(
                    f"/league/{lid}/rosters", force_refresh=force_refresh, allow_cache=allow_cache
                )
                users_list = _r.sleeper_get(
                    f"/league/{lid}/users", force_refresh=force_refresh, allow_cache=allow_cache
                )
                matchups = _r.sleeper_get(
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


