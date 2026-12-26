"""Draft grades, playoff brackets, linked seasons, H2H rivalries, user lookup, and Dynasty Hub."""

import re

from flask import jsonify, request

import analytics
import storage
from data_processing import _build_single_season_draft_report, sync_league_chain_player_stats
from sleeper_client import (
    DEFAULT_DYNASTY_LEAGUE_ID,
    SleeperAPIError,
    build_avatar_url,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    validate_league_id,
)


def register(api_bp):
    import routes as _r
    resolve_league_id = _r.resolve_league_id
    _resolve_source_context = _r._resolve_source_context
    _collect_linked_seasons_matchups = _r._collect_linked_seasons_matchups

    @api_bp.route('/api/draft-report', methods=['GET'])
    def get_draft_report():
        league_id = resolve_league_id()
        target_param = (request.args.get("target_league_id") or "").strip()

        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        current_standings, _ = _r.build_team_profiles(league_id)
        current_owner_teams = {
            str(t["owner_id"]): t for t in current_standings if t.get("owner_id") is not None
        }
        players_map = _r.get_nfl_players_map()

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
                            "total_weight": 0.0,
                            "best_pick": pick,
                        }
                    mgr = manager_agg[mgr_key]
                    w = float(pick.get("pick_weight") or pick.get("position_weight") or 1.0)
                    mgr["picks_count"] += 1
                    mgr["total_points"] += pick["season_points"]
                    mgr["total_value"] += pick["value_score"] * w
                    mgr["total_weight"] += w
                    if pick["value_score"] > mgr["best_pick"]["value_score"]:
                        mgr["best_pick"] = pick

            all_tot_val = sum(m["total_value"] for m in manager_agg.values())
            all_tot_wt = sum(m["total_weight"] for m in manager_agg.values())
            all_mean_val = (all_tot_val / all_tot_wt) if all_tot_wt > 0 else 0.0

            manager_grades = []
            for mgr in manager_agg.values():
                raw_avg = mgr["total_value"] / mgr["total_weight"] if mgr["total_weight"] > 0 else 0.0
                avg_val = raw_avg - all_mean_val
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


    @api_bp.route('/api/brackets', methods=['GET'])
    def get_brackets():
        league_id = resolve_league_id()
        summary, _ = fetch_league_summary(league_id, include_nfl_state=False)
        _, teams_by_roster = _r.build_team_profiles(league_id)

        try:
            winners_raw = _r.sleeper_get(f"/league/{league_id}/winners_bracket")
        except SleeperAPIError:
            winners_raw = []
        try:
            losers_raw = _r.sleeper_get(f"/league/{league_id}/losers_bracket")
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


    def _compact_team_badge(team: dict | None) -> dict | None:
        if not team:
            return None
        return {
            "roster_id": team.get("roster_id"),
            "owner_id": team.get("owner_id"),
            "team_name": team.get("team_name"),
            "display_name": team.get("display_name"),
            "avatar_url": team.get("avatar_url"),
            "rank": team.get("rank"),
            "wins": team.get("wins"),
            "losses": team.get("losses"),
            "ties": team.get("ties"),
            "fpts": team.get("fpts"),
            "fpts_against": team.get("fpts_against"),
        }


    @api_bp.route('/api/seasons', methods=['GET'])
    def get_seasons_history():
        league_id = resolve_league_id()
        seasons = []
        career: dict[str, dict] = {}
        visited: set[str] = set()
        current_id: str | None = league_id

        for _ in range(12):
            if not current_id or current_id in visited:
                break
            visited.add(current_id)
            try:
                summary, league = fetch_league_summary(current_id, include_nfl_state=False)
                standings, teams_by_roster = _r.build_team_profiles(current_id)
            except SleeperAPIError:
                break

            champion_team = None
            runner_up_team = None
            third_place_team = None
            if league.get("status") == "complete":
                try:
                    wb = _r.sleeper_get(f"/league/{current_id}/winners_bracket")
                    if isinstance(wb, list):
                        final_match = next(
                            (m for m in wb if isinstance(m, dict) and m.get("p") == 1 and m.get("w")),
                            None,
                        )
                        if final_match:
                            champion_team = teams_by_roster.get(final_match["w"])
                            if final_match.get("l") is not None:
                                runner_up_team = teams_by_roster.get(final_match["l"])
                        third_match = next(
                            (m for m in wb if isinstance(m, dict) and m.get("p") == 3 and m.get("w")),
                            None,
                        )
                        if third_match:
                            third_place_team = teams_by_roster.get(third_match["w"])
                except SleeperAPIError:
                    champion_team = None
                if not champion_team and standings:
                    champion_team = standings[0]

            champion_name = champion_team.get("team_name") if champion_team else None
            champion_key = (
                str(champion_team.get("owner_id") or champion_team.get("team_name"))
                if champion_team
                else None
            )
            runner_up_key = (
                str(runner_up_team.get("owner_id") or runner_up_team.get("team_name"))
                if runner_up_team
                else None
            )
            reg_leader = standings[0] if standings else None
            top_scorer = max(standings, key=lambda t: t.get("fpts") or 0.0) if standings else None

            seasons.append({
                "league_id": current_id,
                "season": summary.get("season"),
                "name": summary.get("name"),
                "status": summary.get("status"),
                "total_rosters": summary.get("total_rosters") or len(standings),
                "champion_name": champion_name,
                "champion": _compact_team_badge(champion_team),
                "runner_up": _compact_team_badge(runner_up_team),
                "third_place": _compact_team_badge(third_place_team),
                "regular_season_leader": _compact_team_badge(reg_leader),
                "top_scorer": _compact_team_badge(top_scorer),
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
                        "runner_ups": 0,
                        "title_years": [],
                    }
                entry = career[key]
                entry["seasons_played"] += 1
                entry["wins"] += team["wins"]
                entry["losses"] += team["losses"]
                entry["ties"] += team["ties"]
                entry["fpts"] += team["fpts"]
                if champion_key and key == champion_key:
                    entry["championships"] += 1
                    if summary.get("season"):
                        entry["title_years"].append(str(summary["season"]))
                elif runner_up_key and key == runner_up_key:
                    entry["runner_ups"] += 1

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
        all_time.sort(
            key=lambda x: (x["championships"], x["runner_ups"], x["wins"], x["fpts"]),
            reverse=True,
        )

        return jsonify({
            "league_id": league_id,
            "seasons": seasons,
            "all_time": all_time,
        })



    @api_bp.route('/api/rivalries-awards', methods=['GET'])
    def get_rivalries_and_awards():
        provider, league_id, season, _ = _resolve_source_context()
        if provider is not None:
            if not hasattr(provider, "get_rivalries_and_awards"):
                raise SleeperAPIError(
                    f"Rivalries & Awards is not available for {provider.label}", 400
                )
            return jsonify(provider.get_rivalries_and_awards(league_id, season))

        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        players_map = _r.get_nfl_players_map()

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

        seasons_matchups = _collect_linked_seasons_matchups(
            league_id=league_id,
            summary=summary,
            teams_by_roster=teams_by_roster,
            current_weekly=current_weekly,
        )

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


    @api_bp.route('/api/user-leagues', methods=['GET'])
    def lookup_user_leagues():
        username = (request.args.get("username") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", username):
            raise SleeperAPIError("Invalid Sleeper username", 400)

        raw_season = (request.args.get("season") or "").strip()
        auto_fallback = not raw_season or request.args.get("auto_fallback") in ("1", "true", "yes")
        season = raw_season or "2026"
        if not re.fullmatch(r"\d{4}", season):
            raise SleeperAPIError("Invalid season year", 400)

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

        # Put active / dynasty leagues neatly organized
        leagues.sort(key=lambda item: (item["league_type"] != "dynasty", item["name"] or ""))
        return jsonify({
            "user": {
                "user_id": user_id,
                "username": user.get("username"),
                "display_name": user.get("display_name") or user.get("username"),
                "avatar_url": build_avatar_url(user.get("avatar")),
            },
            "season": resolved_season,
            "requested_season": season,
            "leagues": leagues,
        })


    @api_bp.route('/api/dynasty', methods=['GET'])
    def get_dynasty_hub():
        raw_id = (request.args.get("league_id") or DEFAULT_DYNASTY_LEAGUE_ID or "").strip()
        league_id = validate_league_id(raw_id)

        summary, raw_league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
        players_map = _r.get_nfl_players_map()

        try:
            traded_picks = _r.sleeper_get(f"/league/{league_id}/traded_picks")
            if not isinstance(traded_picks, list):
                traded_picks = []
        except SleeperAPIError:
            traded_picks = []

        try:
            drafts_raw = _r.sleeper_get(f"/league/{league_id}/drafts")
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

