"""Context builder and request handler for The Commish (/api/commish)."""

import re

from flask import current_app, jsonify, request

import analytics
import borischen_client
import fantasycalc_client
import providers
import storage
from data_processing import run_playoff_simulation
from sleeper_client import (
    SleeperAPIError,
    _score_projected_stats,
    build_team_profiles,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_sleeper_trending_players,
    fetch_sleeper_weekly_schedule_and_projections,
    fetch_weeks_matchups,
    get_nfl_players_map,
    sleeper_get,
    validate_league_id,
)


def _build_commish_roster_snapshot(
    league: dict,
    league_id: str,
    season_str: str,
    target_week: int,
    roster_id: int,
    teams_by_roster: dict[int, dict],
    matchups_raw: list,
    raw_rosters: list,
    players_map: dict[str, dict],
    sched_bundle: dict,
    pos_tiers: dict,
    flex_tiers: dict,
) -> dict | None:
    """Build a compact live lineup + Start/Sit Advisor snapshot for one roster."""
    team_info = teams_by_roster.get(roster_id)
    if not team_info:
        return None

    roster_entry = next((r for r in raw_rosters if r.get("roster_id") == roster_id), None)
    matchup_entry = next(
        (m for m in matchups_raw if isinstance(m, dict) and m.get("roster_id") == roster_id),
        None,
    )
    starter_ids = [
        str(pid)
        for pid in ((matchup_entry or {}).get("starters") or (roster_entry or {}).get("starters") or [])
        if pid and pid != "0"
    ]
    all_pids = [
        str(pid)
        for pid in ((roster_entry or {}).get("players") or (matchup_entry or {}).get("players") or [])
        if pid and pid != "0"
    ]
    starter_set = set(starter_ids)
    reserve_ids = [
        str(pid)
        for pid in ((roster_entry or {}).get("reserve") or [])
        if pid and pid != "0"
    ]
    reserve_set = set(reserve_ids)
    taxi_set = {
        str(pid)
        for pid in ((roster_entry or {}).get("taxi") or [])
        if pid and pid != "0"
    }
    bench_ids = [
        pid for pid in all_pids
        if pid not in starter_set and pid not in reserve_set and pid not in taxi_set
    ]

    weekly_proj_map = sched_bundle.get("projections") or {}
    week_opponents = sched_bundle.get("opponents") or {}
    bye_teams = sched_bundle.get("bye_teams") or set()
    bye_player_ids = sched_bundle.get("bye_player_ids") or set()
    scoring_settings = league.get("scoring_settings") or {}
    out_statuses = {"Out", "IR", "Injured Reserve", "PUP", "Suspended", "Sus", "COV"}

    # Load stored player weekly stats so healthy players missing Sleeper weekly projections
    # fall back cleanly to rolling PPG instead of showing 0.0.
    roster_pids = list(dict.fromkeys(starter_ids + bench_ids + reserve_ids))
    stored_stats: dict[str, dict[str, list[dict]]] = {}
    if roster_pids and not current_app.config.get("TESTING"):
        try:
            stored_stats = storage.get_multi_season_player_stats(
                league_ids=[str(league_id)],
                player_ids=roster_pids,
            )
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish fallback PPG lookup failed", exc_info=True)

    raw_players_pts = (matchup_entry or {}).get("players_points") or {}
    raw_starters_pts = (matchup_entry or {}).get("starters_points") or []
    starter_pts_by_pid: dict[str, float] = {}
    for idx, pid in enumerate(starter_ids):
        if idx < len(raw_starters_pts) and raw_starters_pts[idx] is not None:
            try:
                starter_pts_by_pid[pid] = round(float(raw_starters_pts[idx]), 2)
            except (TypeError, ValueError):
                pass
    week_points = round(float((matchup_entry or {}).get("points") or 0.0), 2)
    has_live_pts = week_points > 0 or any(
        float(v or 0.0) != 0.0 for v in raw_players_pts.values()
    )

    player_records: dict[str, dict] = {}
    for pid in starter_ids + bench_ids + reserve_ids:
        if pid in player_records:
            continue
        meta = players_map.get(pid) or {}
        pos = meta.get("position") or ("DEF" if pid.isalpha() else "OTHER")
        nfl_team = meta.get("team") or (pid if pos == "DEF" else None)
        nfl_team_u = str(nfl_team).upper() if nfl_team else None
        injury_status = meta.get("injury_status")
        on_bye = bool((nfl_team_u and nfl_team_u in bye_teams) or (pid in bye_player_ids))
        is_out = bool(injury_status in out_statuses)

        name = meta.get("name") or pid
        nm = borischen_client.norm_player_name(name)
        tier_info = (
            pos_tiers.get((nm, pos))
            or (pos_tiers.get((pid.lower(), "DEF")) if pos == "DEF" else None)
        )
        flex_info = flex_tiers.get(nm) if pos in ("RB", "WR", "TE") else None

        live_stats = weekly_proj_map.get(pid)
        live_pts = _score_projected_stats(live_stats, scoring_settings) if live_stats else None

        if on_bye or is_out:
            wk_proj = 0.0
            eff_tier = None
            eff_flex_tier = None
        elif live_pts is not None:
            wk_proj = round(max(0.0, float(live_pts)), 2)
            eff_tier = tier_info["tier"] if tier_info else None
            eff_flex_tier = flex_info["tier"] if flex_info else None
        else:
            career = analytics.compute_player_career_projection(
                stored_stats.get(pid, {}),
                current_season=season_str,
                position=pos,
            )
            wk_proj = round(max(0.0, float(career.get("projected_ppg") or 0.0)), 2)
            eff_tier = tier_info["tier"] if tier_info else None
            eff_flex_tier = flex_info["tier"] if flex_info else None

        actual_pts = None
        if has_live_pts:
            if pid in starter_pts_by_pid:
                actual_pts = starter_pts_by_pid[pid]
            elif pid in raw_players_pts and raw_players_pts[pid] is not None:
                try:
                    actual_pts = round(float(raw_players_pts[pid]), 2)
                except (TypeError, ValueError):
                    actual_pts = 0.0
            else:
                actual_pts = 0.0

        player_records[pid] = {
            "player_id": pid,
            "name": name,
            "position": pos,
            "nfl_team": nfl_team,
            "opponent": "BYE" if on_bye else (week_opponents.get(nfl_team_u) if nfl_team_u else None),
            "on_bye": on_bye,
            "is_out": is_out,
            "injury_status": injury_status,
            "projected_ppg": wk_proj,
            "actual_pts": actual_pts,
            "boris_tier": eff_tier,
            "boris_flex_tier": eff_flex_tier,
        }

    advice = analytics.compute_start_sit_advice(
        roster_positions=league.get("roster_positions") or [],
        starter_ids=starter_ids,
        bench_ids=bench_ids,
        player_records=player_records,
    )

    def _slim(p: dict) -> dict:
        row = {
            "name": p["name"],
            "pos": p["position"],
            "team": p["nfl_team"],
            "opp": p["opponent"],
            "proj": p["projected_ppg"],
        }
        if p.get("actual_pts") is not None:
            row["pts"] = p["actual_pts"]
        if p.get("on_bye"):
            row["on_bye"] = True
        if p.get("is_out"):
            row["is_out"] = True
        if p.get("injury_status"):
            row["status"] = p["injury_status"]
        if p.get("boris_tier"):
            row["tier"] = p["boris_tier"]
        return row

    return {
        "roster_id": roster_id,
        "display_name": team_info.get("display_name"),
        "team_name": team_info.get("team_name"),
        "record": f"{team_info.get('wins', 0)}-{team_info.get('losses', 0)}",
        "week_points": week_points if has_live_pts else None,
        "starters": [_slim(player_records[pid]) for pid in starter_ids if pid in player_records],
        "bench": [_slim(player_records[pid]) for pid in bench_ids if pid in player_records],
        "reserve": [
            {**_slim(player_records[pid]), "ready_to_activate": not player_records[pid]["is_out"]}
            for pid in reserve_ids
            if pid in player_records
        ],
        "recommendations": [
            {
                "slot": r["slot"],
                "reason": r.get("reason"),
                "start_player": _slim(r["start_player"]),
                "sit_player": _slim(r["sit_player"]),
                "projected_gain": r.get("projected_gain"),
            }
            for r in (advice.get("recommendations") or [])[:5]
        ],
    }


def handle_commish_request(resolve_league_season_state, load_trade_calculator_context):
    """The Commish: answer natural-language league questions grounded in live league data."""
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("message") or "").strip()
    if not question:
        raise SleeperAPIError("Message cannot be empty", 400)
    history = payload.get("history") if isinstance(payload.get("history"), list) else []

    source = (payload.get("source") or request.args.get("source") or "sleeper").strip().lower()
    raw_league = payload.get("league_id") or request.args.get("league_id")
    raw_roster_id = payload.get("roster_id")
    my_roster_id = None
    if raw_roster_id is not None and str(raw_roster_id).strip() != "":
        try:
            my_roster_id = int(raw_roster_id)
        except (TypeError, ValueError):
            my_roster_id = None

    q_lower = question.lower()

    # Non-Sleeper sources (ESPN Archive, ESPN, Yahoo, MFL, Fleaflicker) get standings-grounded context
    if source != "sleeper":
        provider = providers.get_provider(source)
        if provider is None:
            raise SleeperAPIError(f"Unsupported league source: {source}", 400)
        ext_lid = str(raw_league or ("384444" if source == "archive" else "")).strip()
        if not ext_lid or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", ext_lid):
            raise SleeperAPIError(f"Invalid {provider.label} league_id format", 400)
        raw_season = str(payload.get("season") or request.args.get("season") or "2023").strip()
        try:
            ext_season = int(raw_season)
        except ValueError as exc:
            raise SleeperAPIError("Invalid season; expected a 4-digit year", 400) from exc
        if ext_season < 2000 or ext_season > 2035:
            raise SleeperAPIError("Season must be between 2000 and 2035", 400)
        auth = {
            "espn_s2": request.headers.get("X-ESPN-S2", ""),
            "swid": request.headers.get("X-ESPN-SWID", ""),
            "yahoo_token": request.headers.get("X-YAHOO-TOKEN", ""),
            "mfl_api_key": request.headers.get("X-MFL-API-KEY", ""),
        }
        summary, _ = provider.get_league(ext_lid, ext_season, auth=auth)
        standings, _ = provider.get_standings(ext_lid, ext_season, auth=auth)
        commish_ctx = {
            "source": source,
            "league_name": summary.get("name"),
            "season": summary.get("season"),
            "week": summary.get("current_week"),
            "standings": [
                {
                    "rank": t.get("rank"),
                    "display_name": t.get("display_name"),
                    "team_name": t.get("team_name"),
                    "record": f"{t.get('wins', 0)}-{t.get('losses', 0)}",
                    "fpts": t.get("fpts"),
                }
                for t in standings
            ],
        }
        result = analytics.ask_the_commish(question=question, league_context=commish_ctx, history=history)
        return jsonify({
            **result,
            "league_name": summary.get("name"),
            "week": summary.get("current_week"),
        })

    league_id = validate_league_id(str(raw_league) if raw_league else None)
    summary, league = fetch_league_summary(league_id, include_nfl_state=False)
    standings, teams_by_roster = build_team_profiles(league_id)
    settings = league.get("settings") or {}
    regular_season_weeks, playoff_teams, completed_weeks = resolve_league_season_state(league, standings)

    requested_week = payload.get("week")
    if requested_week is not None and str(requested_week).isdigit():
        target_week = max(1, min(18, int(requested_week)))
    else:
        target_week = max(1, min(18, int(settings.get("leg") or max(1, completed_weeks))))

    current_season_str = str(summary.get("season") or "2026")
    is_clown = (
        str(league_id) in analytics.wrapped.CLOWN_LEAGUE_IDS
        or "clown" in str(summary.get("name") or "").lower()
    )

    raw_rosters = sleeper_get(f"/league/{league_id}/rosters")
    if not isinstance(raw_rosters, list):
        raw_rosters = []
    matchups_raw = sleeper_get(f"/league/{league_id}/matchups/{target_week}")
    if not isinstance(matchups_raw, list):
        matchups_raw = []

    players_map = get_nfl_players_map()
    scoring_fmt = borischen_client.detect_scoring_format(league.get("scoring_settings") or {})

    sched_bundle: dict = {"projections": {}, "opponents": {}, "bye_teams": set(), "bye_player_ids": set()}
    pos_tiers: dict = {}
    flex_tiers: dict = {}
    if not current_app.config.get("TESTING"):
        try:
            season_int = int(current_season_str) if current_season_str.isdigit() else 2026
            sched_bundle = fetch_sleeper_weekly_schedule_and_projections(season_int, target_week)
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish schedule/projections lookup failed", exc_info=True)
        try:
            pos_tiers, flex_tiers, _ = borischen_client.lookup_player_tiers(scoring_fmt)
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish Boris Chen tier lookup failed", exc_info=True)

    def _find_mentioned_rids(text_lower: str) -> list[int]:
        hits: list[tuple[int, int]] = []
        for rid, t in teams_by_roster.items():
            d_name = str(t.get("display_name") or "").strip().lower()
            t_name = str(t.get("team_name") or "").strip().lower()
            pos_idx: int | None = None
            if len(d_name) >= 3:
                idx = text_lower.find(d_name)
                if idx != -1:
                    pos_idx = idx
            if len(t_name) >= 4:
                idx = text_lower.find(t_name)
                if idx != -1 and (pos_idx is None or idx < pos_idx):
                    pos_idx = idx
            if pos_idx is None and is_clown:
                hist = analytics.wrapped.CLOWN_MANAGER_HISTORY.get(d_name) or {}
                real_first = str(hist.get("real_name") or "").strip().split(" ")[0].lower()
                if len(real_first) >= 3:
                    m = re.search(rf"\b{re.escape(real_first)}\b", text_lower)
                    if m:
                        pos_idx = m.start()
            if pos_idx is not None:
                hits.append((pos_idx, rid))
        hits.sort(key=lambda item: item[0])
        return [rid for _, rid in hits]

    # Detect mentioned managers (up to 2 for matchup breakdowns/roasts) or recent-turn self-ID
    mentioned_rids = _find_mentioned_rids(q_lower)
    mentioned_rid = mentioned_rids[0] if mentioned_rids else None
    second_mentioned_rid = mentioned_rids[1] if len(mentioned_rids) >= 2 else None
    history_rid = None
    if mentioned_rid is None and my_roster_id is None:
        for prev in reversed(history[-6:]):
            if isinstance(prev, dict) and str(prev.get("role") or "").lower() == "user":
                found = _find_mentioned_rids(str(prev.get("content") or "").lower())
                if found:
                    history_rid = found[0]
                    break

    # Never guess #1 in standings as the user's team when no team is pinned or mentioned
    focus_rid = mentioned_rid or my_roster_id or history_rid

    # Matchup pairings for the current week
    matchups_by_id: dict[int, list[dict]] = {}
    for m in matchups_raw:
        if not isinstance(m, dict) or m.get("matchup_id") is None:
            continue
        mid = int(m["matchup_id"])
        rid = m.get("roster_id")
        t = teams_by_roster.get(rid, {})
        matchups_by_id.setdefault(mid, []).append({
            "roster_id": rid,
            "display_name": t.get("display_name"),
            "team_name": t.get("team_name"),
            "points": round(float(m.get("points") or 0.0), 2),
        })

    commish_ctx: dict = {
        "league_id": str(league_id),
        "league_name": summary.get("name"),
        "season": current_season_str,
        "scoring_format": scoring_fmt.upper(),
        "week": target_week,
        "completed_weeks": completed_weeks,
        "regular_season_weeks": regular_season_weeks,
        "playoff_teams": playoff_teams,
        "bye_teams": sorted(sched_bundle.get("bye_teams") or set()),
        "is_clown_league": is_clown,
        "pinned_roster_id": my_roster_id,
        "mentioned_manager": (teams_by_roster.get(mentioned_rid) or {}).get("display_name") if mentioned_rid is not None else None,
        "standings": [
            {
                "roster_id": t["roster_id"],
                "rank": t["rank"],
                "display_name": t["display_name"],
                "team_name": t["team_name"],
                "record": f"{t['wins']}-{t['losses']}" + (f"-{t['ties']}" if t.get("ties") else ""),
                "fpts": t["fpts"],
                "fpts_against": t["fpts_against"],
            }
            for t in standings
        ],
        "week_matchups": [
            pair for pair in matchups_by_id.values() if len(pair) == 2
        ],
    }

    if focus_rid is not None:
        advisor_snap = _build_commish_roster_snapshot(
            league=league,
            league_id=str(league_id),
            season_str=current_season_str,
            target_week=target_week,
            roster_id=focus_rid,
            teams_by_roster=teams_by_roster,
            matchups_raw=matchups_raw,
            raw_rosters=raw_rosters,
            players_map=players_map,
            sched_bundle=sched_bundle,
            pos_tiers=pos_tiers,
            flex_tiers=flex_tiers,
        )
        if advisor_snap:
            commish_ctx["advisor"] = advisor_snap

    # Also include opponent's brief info if pinned team has an opponent this week
    focus_week_opponent_rid: int | None = None
    for pair in matchups_by_id.values():
        if len(pair) == 2:
            if my_roster_id is not None and any(p["roster_id"] == my_roster_id for p in pair):
                opp = next(p for p in pair if p["roster_id"] != my_roster_id)
                commish_ctx["my_week_opponent"] = opp
            if focus_rid is not None and any(p["roster_id"] == focus_rid for p in pair):
                opp = next(p for p in pair if p["roster_id"] != focus_rid)
                focus_week_opponent_rid = opp.get("roster_id")

    # Attach the second team's full Week N roster snapshot for 2-team matchup breakdowns/roasts
    comparison_rid = second_mentioned_rid
    if (
        comparison_rid is None
        and focus_week_opponent_rid is not None
        and any(k in q_lower for k in ("matchup", "opponent", "vs", "versus", "head to head", "h2h"))
    ):
        comparison_rid = focus_week_opponent_rid
    if comparison_rid is not None and comparison_rid != focus_rid:
        comp_snap = _build_commish_roster_snapshot(
            league=league,
            league_id=str(league_id),
            season_str=current_season_str,
            target_week=target_week,
            roster_id=comparison_rid,
            teams_by_roster=teams_by_roster,
            matchups_raw=matchups_raw,
            raw_rosters=raw_rosters,
            players_map=players_map,
            sched_bundle=sched_bundle,
            pos_tiers=pos_tiers,
            flex_tiers=flex_tiers,
        )
        if comp_snap:
            commish_ctx["comparison_roster"] = comp_snap
    if len(mentioned_rids) >= 2:
        commish_ctx["mentioned_managers"] = [
            (teams_by_roster.get(rid) or {}).get("display_name")
            for rid in mentioned_rids[:2]
            if teams_by_roster.get(rid)
        ]

    # Intent-triggered enrichers (fast & targeted)
    if any(k in q_lower for k in ("playoff", "clinch", "seed", "odds", "make it", "schedule", "bye", "chances")):
        try:
            sim_weeks = fetch_league_weekly_matchups(league_id, regular_season_weeks)
            sim_rows = run_playoff_simulation(
                teams=standings,
                weekly_data=sim_weeks,
                playoff_teams=playoff_teams,
                regular_season_weeks=regular_season_weeks,
                completed_weeks=completed_weeks,
                simulations=1000,
            )
            commish_ctx["playoff_odds"] = [
                {
                    "rank": r.get("rank"),
                    "display_name": r.get("display_name"),
                    "record": f"{r.get('wins', 0)}-{r.get('losses', 0)}",
                    "playoff_pct": r.get("playoff_pct"),
                    "first_seed_pct": r.get("top_seed_pct"),
                    "projected_wins": r.get("projected_wins"),
                }
                for r in sim_rows
            ]
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish playoff-odds enrichment failed", exc_info=True)

    if any(k in q_lower for k in ("waiver", "free agent", "pickup", "add", "drop", "trending", "wire", "stream")):
        try:
            rostered_pids = {
                str(pid)
                for r in raw_rosters
                for pid in (r.get("players") or [])
                if pid and pid != "0"
            }
            raw_adds = fetch_sleeper_trending_players("add", 48, 45, False)
            fa_list = []
            for item in raw_adds:
                pid = str(item["player_id"])
                if pid in rostered_pids:
                    continue
                meta = players_map.get(pid) or {}
                pos = (meta.get("position") or ("DEF" if pid.isalpha() else "FLEX")).upper()
                name = meta.get("name") or pid
                nm = borischen_client.norm_player_name(name)
                t_info = pos_tiers.get((nm, pos)) or flex_tiers.get(nm)
                fa_list.append({
                    "name": name,
                    "position": pos,
                    "team": meta.get("team"),
                    "add_count": int(item.get("count") or 0),
                    "boris_tier": t_info.get("tier") if t_info else None,
                    "injury_status": meta.get("injury_status"),
                })
                if len(fa_list) >= 12:
                    break
            commish_ctx["trending_waivers"] = fa_list
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish trending-waivers enrichment failed", exc_info=True)

    if any(k in q_lower for k in ("trade", "deal", "offer", "buy", "sell", "target", "value")):
        try:
            if focus_rid is not None:
                _, calc_payload = load_trade_calculator_context(league_id)
                finder = fantasycalc_client.find_fair_trades(
                    calc_payload=calc_payload,
                    target_roster_id=focus_rid,
                    max_results=5,
                )
                commish_ctx["trade_ideas"] = [
                    {
                        "partner": p.get("partner_display_name"),
                        "partner_team": p.get("partner_team_name"),
                        "you_send": [a.get("name") for a in (p.get("give_assets") or [])],
                        "you_receive": [a.get("name") for a in (p.get("receive_assets") or [])],
                        "my_ppg_delta": p.get("my_ppg_delta"),
                        "partner_ppg_delta": p.get("partner_ppg_delta"),
                        "fairness_score": p.get("fairness_score"),
                    }
                    for p in (finder.get("proposals") or [])[:5]
                ]
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish trade-ideas enrichment failed", exc_info=True)

    if any(k in q_lower for k in ("roast", "shame", "trash", "wrapped", "blunder", "worst", "fraud", "luck", "receipt", "history", "champ", "ring", "clown", "joke", "opponent")):
        try:
            weeks_done = list(range(1, max(1, completed_weeks) + 1)) if completed_weeks > 0 else []
            w_matchups = fetch_weeks_matchups(league_id, weeks_done) if weeks_done else {}
            wrapped_data = analytics.compute_season_wrapped(
                league_summary=summary,
                standings=standings,
                weekly_data=w_matchups,
                roster_positions=league.get("roster_positions") or [],
                players_map=players_map,
                teams_by_roster=teams_by_roster,
                completed_weeks=completed_weeks,
                tone="roast",
            )
            commish_ctx["shame_ledger"] = [
                {
                    "display_name": row["display_name"],
                    "team_name": row["team_name"],
                    "shame_count": row["shame_count"],
                    "cursed_count": row["cursed_count"],
                    "accolade_count": row["accolade_count"],
                    "bench_points_lost": row["bench_points_lost"],
                    "one_swap_losses": row["one_swap_losses"],
                    "efficiency_pct": row["efficiency_pct"],
                    "luck_wins": row["luck_wins"],
                }
                for row in (wrapped_data.get("ledger_leaderboard") or [])
            ]
            commish_ctx["manager_archetypes"] = [
                {
                    "display_name": c["display_name"],
                    "archetype": (c.get("archetype") or {}).get("title"),
                    "team_says_about_you": c.get("team_says_about_you"),
                    "shames": (c.get("shames") or [])[:2],
                    "clown_quip": analytics.wrapped._get_clown_weekly_quip(
                        league_id=str(league_id),
                        league_name=str(summary.get("name") or ""),
                        display_name=c["display_name"],
                        team_name=c["team_name"],
                        polarity="shame",
                        week=target_week,
                        roster_id=c["roster_id"],
                        tone="roast",
                    ),
                }
                for c in (wrapped_data.get("manager_cards") or [])
            ]
        except Exception:  # noqa: BLE001
            current_app.logger.warning("Commish roast/wrapped enrichment failed", exc_info=True)

    result = analytics.ask_the_commish(
        question=question,
        league_context=commish_ctx,
        history=history,
    )
    return jsonify({
        **result,
        "league_name": summary.get("name"),
        "week": target_week,
        "context_team": (commish_ctx.get("advisor") or {}).get("team_name"),
    })
