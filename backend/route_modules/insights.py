"""Analytics, Team Profiles, Season Wrapped, and Tuesday Recap endpoints."""

from flask import current_app, jsonify, request

import analytics
import nflverse_client
import storage
from sleeper_client import (
    POSITION_ORDER,
    SleeperAPIError,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_weeks_matchups,
    fetch_weeks_transactions,
)


def register(api_bp):
    import routes as _r
    resolve_league_id = _r.resolve_league_id
    _resolve_source_context = _r._resolve_source_context
    _resolve_league_season_state = _r._resolve_league_season_state

    @api_bp.route('/api/analytics', methods=['GET'])
    def get_manager_analytics():
        provider, league_id, season, auth = _resolve_source_context()
        if provider is not None:
            summary, league = provider.get_league(league_id, season, auth=auth)
            standings, _ = provider.get_standings(league_id, season, auth=auth)
            players_map = {}
        else:
            summary, league = fetch_league_summary(league_id, include_nfl_state=False)
            standings, _ = _r.build_team_profiles(league_id)
            players_map = _r.get_nfl_players_map()

        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        regular_season_weeks = max(1, playoff_week_start - 1)
        default_playoff_teams = min(6, max(1, len(standings) // 2))
        playoff_teams = max(1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams)))
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
        completed_weeks = regular_season_weeks if league.get("status") == "complete" else min(regular_season_weeks, games_played)
        weeks_to_load = max(1, regular_season_weeks if completed_weeks < regular_season_weeks else completed_weeks)

        if provider is not None:
            weekly_data = provider.get_all_weekly_matchups(league_id, weeks_to_load, season, auth=auth)
            roster_positions = []
        else:
            weekly_data = fetch_league_weekly_matchups(league_id, weeks_to_load)
            roster_positions = league.get("roster_positions") or []

        teams_analytics = analytics.compute_manager_analytics(
            standings=standings,
            weekly_data=weekly_data,
            roster_positions=roster_positions,
            players_map=players_map,
            completed_weeks=completed_weeks,
        )
        power_rankings = analytics.compute_power_rankings(
            standings=standings,
            weekly_data=weekly_data,
            completed_weeks=completed_weeks,
        )
        positional_advantage = analytics.compute_positional_advantage(
            standings=standings,
            weekly_data=weekly_data,
            players_map=players_map,
            completed_weeks=completed_weeks,
        )
        consistency = analytics.compute_consistency_profile(
            standings=standings,
            weekly_data=weekly_data,
            completed_weeks=completed_weeks,
        )
        remaining_sos = analytics.compute_remaining_sos_and_leverage(
            standings=standings,
            weekly_data=weekly_data,
            playoff_teams=playoff_teams,
            regular_season_weeks=regular_season_weeks,
            completed_weeks=completed_weeks,
        )

        return jsonify({
            "league_id": summary.get("league_id", league_id),
            "league_name": summary.get("name"),
            "completed_weeks": completed_weeks,
            "regular_season_weeks": regular_season_weeks,
            "teams": teams_analytics,
            "power_rankings": power_rankings,
            "positional_advantage": positional_advantage,
            "consistency": consistency,
            "remaining_sos": remaining_sos,
        })


    @api_bp.route('/api/teams/<int:roster_id>', methods=['GET'])
    def get_team_profile(roster_id: int):
        league_id = resolve_league_id()
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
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
        reserve_ids = [str(pid) for pid in (raw_roster.get("reserve") or []) if pid and pid != "0"]
        reserve_set = set(reserve_ids)
        taxi_ids = [str(pid) for pid in (raw_roster.get("taxi") or []) if pid and pid != "0"]
        taxi_set = set(taxi_ids)
        all_ids = [str(pid) for pid in (raw_roster.get("players") or []) if pid and pid != "0"]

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
        taxi = [_format_player(pid) for pid in taxi_ids]
        bench = [
            _format_player(pid)
            for pid in all_ids
            if pid not in starter_set and pid not in reserve_set and pid not in taxi_set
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
            "taxi": taxi,
            "positional_breakdown": positional_breakdown,
        })



    def _resolve_wrapped_completed_weeks(
        league: dict, standings: list[dict], scope: str
    ) -> int:
        """Resolve completed weeks for Season Wrapped (regular season or full 17-week run)."""
        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        regular_season_weeks = max(1, playoff_week_start - 1)
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
        if scope == "full":
            if league.get("status") == "complete":
                return 17
            return min(17, max(games_played, int(settings.get("leg") or games_played)))
        if league.get("status") == "complete":
            return regular_season_weeks
        return min(regular_season_weeks, games_played)


    def _attach_manager_ai_narratives(
        wrapped: dict,
        ledger_league_key: str,
        season_str: str,
        completed_weeks: int,
        refresh_ai: bool,
    ) -> dict:
        """Populate Personal Manager Wrapped Cards with cached or live chat-model blurbs."""
        manager_cards = wrapped.get("manager_cards") or []
        safe_tone = wrapped.get("tone") or "roast"
        llm_cfg = analytics.resolve_llm_config()

        if not refresh_ai and completed_weeks > 0 and manager_cards:
            cached = storage.get_wrapped_narratives(
                league_id=ledger_league_key,
                season=season_str,
                completed_weeks=completed_weeks,
                tone=safe_tone,
            )
            if cached and cached.get("narratives"):
                narratives = cached["narratives"]
                for card in manager_cards:
                    blurb = narratives.get(card["roster_id"])
                    if blurb:
                        card["ai_blurb"] = blurb
                        card["blurb_source"] = "ai_cache"
                return {
                    "enabled": llm_cfg is not None,
                    "active": True,
                    "cached": True,
                    "provider": cached["provider"],
                    "model": cached["model"],
                    "generated_at": cached["generated_at"],
                }

        if llm_cfg is None:
            return {
                "enabled": False,
                "active": False,
                "cached": False,
                "reason": "Set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY in backend/.env to enable AI-written manager cards.",
            }

        if not manager_cards or completed_weeks <= 0:
            return {"enabled": True, "active": False, "cached": False}

        try:
            blurbs, meta = analytics.generate_manager_wrapped_blurbs(
                league_name=wrapped.get("league_name") or "Fantasy League",
                season=season_str,
                completed_weeks=completed_weeks,
                tone=safe_tone,
                manager_cards=manager_cards,
            )
            if blurbs:
                storage.upsert_wrapped_narratives(
                    league_id=ledger_league_key,
                    season=season_str,
                    completed_weeks=completed_weeks,
                    tone=safe_tone,
                    provider=meta["provider"],
                    model=meta["model"],
                    narratives=blurbs,
                )
                for card in manager_cards:
                    blurb = blurbs.get(card["roster_id"])
                    if blurb:
                        card["ai_blurb"] = blurb
                        card["blurb_source"] = "ai"
                return {
                    "enabled": True,
                    "active": True,
                    "cached": False,
                    "provider": meta["provider"],
                    "model": meta["model"],
                }
            return {
                "enabled": True,
                "active": False,
                "cached": False,
                "error": "Chat model returned an empty response; showing template copy.",
            }
        except Exception as exc:  # noqa: BLE001 - graceful fallback to deterministic template
            current_app.logger.warning("Wrapped LLM generation skipped: %s", exc)
            return {
                "enabled": True,
                "active": False,
                "cached": False,
                "error": "Chat model request failed; showing template copy.",
            }


    @api_bp.route('/api/wrapped', methods=['GET'])
    def get_season_wrapped():
        tone = (request.args.get("tone") or "roast").strip().lower()
        scope = (request.args.get("scope") or "regular").strip().lower()
        refresh_ai = request.args.get("refresh_ai") in ("1", "true", "yes")
        provider, league_id, season, auth = _resolve_source_context()

        if provider is not None:
            summary, league = provider.get_league(league_id, season, auth=auth)
            standings, teams_by_roster = provider.get_standings(league_id, season, auth=auth)
            completed_weeks = _resolve_wrapped_completed_weeks(league, standings, scope)
            weekly_data = (
                provider.get_all_weekly_matchups(league_id, completed_weeks, season, auth=auth)
                if completed_weeks > 0
                else {}
            )
            weekly_transactions = None
            ledger_league_key = f"{provider.id}:{league_id}"
            players_map = {}
        else:
            summary, league = fetch_league_summary(league_id, include_nfl_state=False)
            standings, teams_by_roster = _r.build_team_profiles(league_id)
            completed_weeks = _resolve_wrapped_completed_weeks(league, standings, scope)
            weeks = list(range(1, max(1, completed_weeks) + 1)) if completed_weeks > 0 else []
            weekly_data = fetch_weeks_matchups(league_id, weeks) if weeks else {}
            weekly_transactions = fetch_weeks_transactions(league_id, weeks) if weeks else {}
            ledger_league_key = str(league_id)
            players_map = _r.get_nfl_players_map()

        wrapped = analytics.compute_season_wrapped(
            league_summary=summary,
            standings=standings,
            weekly_data=weekly_data,
            roster_positions=league.get("roster_positions") or [],
            players_map=players_map,
            teams_by_roster=teams_by_roster,
            completed_weeks=completed_weeks,
            weekly_transactions=weekly_transactions,
            tone=tone,
        )
        season_str = str(summary.get("season") or season)
        ledger_entries = wrapped.pop("ledger_entries", [])
        persisted_count = storage.upsert_season_ledger_entries(
            league_id=ledger_league_key,
            season=season_str,
            entries=ledger_entries,
            max_week=completed_weeks,
        )
        wrapped["ai_status"] = _attach_manager_ai_narratives(
            wrapped=wrapped,
            ledger_league_key=ledger_league_key,
            season_str=season_str,
            completed_weeks=completed_weeks,
            refresh_ai=refresh_ai,
        )
        wrapped["ledger_persisted_count"] = persisted_count
        wrapped["scope"] = "full" if scope == "full" else "regular"
        return jsonify(wrapped)



    @api_bp.route('/api/recap', methods=['GET'])
    def get_tuesday_recap():
        """Return a ready-to-share Tuesday League Recap for a completed week."""
        provider, league_id, season, auth = _resolve_source_context()
        raw_week = request.args.get("week")
        target_week = None
        if raw_week is not None and raw_week.strip() != "":
            try:
                target_week = int(raw_week)
            except ValueError as exc:
                raise SleeperAPIError("Invalid week parameter", 400) from exc

        if provider is not None:
            summary, league = provider.get_league(league_id, season, auth=auth)
            standings, _ = provider.get_standings(league_id, season, auth=auth)
            settings = league.get("settings") or {}
            playoff_week_start = int(settings.get("playoff_week_start") or 15)
            max_week = max(1, min(18, playoff_week_start))
            weekly_data = provider.get_all_weekly_matchups(league_id, max_week, season, auth=auth)
            players_map = {}
        else:
            summary, league = fetch_league_summary(league_id, include_nfl_state=False)
            standings, _ = _r.build_team_profiles(league_id)
            settings = league.get("settings") or {}
            playoff_week_start = int(settings.get("playoff_week_start") or 15)
            max_week = max(1, min(18, playoff_week_start))
            weekly_data = fetch_weeks_matchups(league_id, list(range(1, max_week + 1)))
            players_map = _r.get_nfl_players_map()

        recap = analytics.build_tuesday_recap(
            league_summary=summary,
            standings=standings,
            weekly_data=weekly_data,
            target_week=target_week,
            players_map=players_map,
            roster_positions=league.get("roster_positions") or [],
        )
        return jsonify(recap)

