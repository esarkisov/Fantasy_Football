"""Head-to-Head Tale of the Tape team comparison (/api/compare)."""

import math

from flask import current_app, jsonify, request

import analytics
import borischen_client
import fantasycalc_client
import storage
from data_processing import run_playoff_simulation
from sleeper_client import (
    POSITION_ORDER,
    SleeperAPIError,
    _score_projected_stats,
    fetch_league_summary,
    fetch_league_weekly_matchups,
    fetch_sleeper_weekly_schedule_and_projections,
)


def register(api_bp):
    import routes as _r
    resolve_league_id = _r.resolve_league_id
    _collect_linked_seasons_matchups = _r._collect_linked_seasons_matchups

    @api_bp.route('/api/compare', methods=['GET'])
    def compare_two_teams():
        """Head-to-Head Tale of the Tape comparing any two rosters in a Sleeper league."""
        league_id = resolve_league_id()
        summary, league = fetch_league_summary(league_id, include_nfl_state=False)
        standings, teams_by_roster = _r.build_team_profiles(league_id)
        if len(standings) < 2:
            raise SleeperAPIError("Need at least two teams in the league to compare", 400)

        raw_a = (request.args.get("roster_a") or "").strip()
        raw_b = (request.args.get("roster_b") or "").strip()
        try:
            roster_a = int(raw_a) if raw_a else int(standings[0]["roster_id"])
            roster_b = int(raw_b) if raw_b else int(
                next(
                    (t["roster_id"] for t in standings if int(t["roster_id"]) != roster_a),
                    standings[1]["roster_id"],
                )
            )
        except ValueError as exc:
            raise SleeperAPIError("Invalid roster_a or roster_b parameter", 400) from exc

        if roster_a == roster_b:
            raise SleeperAPIError("Select two different teams to compare", 400)

        team_a_base = teams_by_roster.get(roster_a)
        team_b_base = teams_by_roster.get(roster_b)
        if team_a_base is None or team_b_base is None:
            return jsonify({"error": "One or both teams were not found in this league"}), 404

        rosters_raw = _r.sleeper_get(f"/league/{league_id}/rosters")
        if not isinstance(rosters_raw, list):
            rosters_raw = []
        rosters_by_id = {
            int(r["roster_id"]): r
            for r in rosters_raw
            if isinstance(r, dict) and r.get("roster_id") is not None
        }
        players_map = _r.get_nfl_players_map()

        settings = league.get("settings") or {}
        playoff_week_start = int(settings.get("playoff_week_start") or 15)
        regular_season_weeks = max(1, playoff_week_start - 1)
        default_playoff_teams = min(6, max(1, len(standings) // 2))
        playoff_teams = max(
            1, min(len(standings), int(settings.get("playoff_teams") or default_playoff_teams))
        )
        games_played = max((t["wins"] + t["losses"] + t["ties"]) for t in standings) if standings else 0
        completed_weeks = (
            regular_season_weeks
            if league.get("status") == "complete"
            else min(regular_season_weeks, games_played)
        )
        target_week = max(1, min(18, int(settings.get("leg") or max(1, completed_weeks))))
        current_season_str = str(summary.get("season") or "")
        roster_positions = league.get("roster_positions") or []

        weekly_data = fetch_league_weekly_matchups(league_id, max(1, regular_season_weeks))

        # 1. Manager analytics (All-Play, Efficiency, Luck) & Playoff odds
        mgr_analytics = analytics.compute_manager_analytics(
            standings=standings,
            weekly_data=weekly_data,
            roster_positions=roster_positions,
            players_map=players_map,
            completed_weeks=completed_weeks,
        )
        analytics_by_rid = {int(m["roster_id"]): m for m in mgr_analytics}

        playoff_sim = run_playoff_simulation(
            teams=standings,
            weekly_data=weekly_data,
            playoff_teams=playoff_teams,
            regular_season_weeks=regular_season_weeks,
            completed_weeks=completed_weeks,
            simulations=1000 if completed_weeks < regular_season_weeks else 0,
        )
        playoff_by_rid = {int(p["roster_id"]): p for p in playoff_sim}

        # 2. All-time H2H across linked Sleeper seasons (up to 7 previous seasons)
        seasons_matchups = _collect_linked_seasons_matchups(
            league_id=league_id,
            summary=summary,
            teams_by_roster=teams_by_roster,
            current_weekly=weekly_data,
        )

        h2h_all = analytics.compute_h2h_matrix(
            seasons_matchups=seasons_matchups,
            current_standings=standings,
        )
        key_a = str(team_a_base.get("owner_id") or team_a_base["team_name"])
        key_b = str(team_b_base.get("owner_id") or team_b_base["team_name"])
        cell_ab = (h2h_all.get("matrix") or {}).get(key_a, {}).get(key_b) or {
            "wins": 0,
            "losses": 0,
            "ties": 0,
            "pts_for": 0.0,
            "pts_against": 0.0,
            "games": [],
        }
        all_games = [
            {
                "season": g["season"],
                "week": g["week"],
                "a_pts": g["pts_for"],
                "b_pts": g["pts_against"],
                "winner": "a" if g["result"] == "W" else "b" if g["result"] == "L" else "tie",
            }
            for g in (cell_ab.get("games") or [])
        ]
        season_games = [g for g in all_games if str(g["season"]) == current_season_str]
        h2h_payload = {
            "a_wins": int(cell_ab.get("wins") or 0),
            "b_wins": int(cell_ab.get("losses") or 0),
            "ties": int(cell_ab.get("ties") or 0),
            "a_pts_for": round(float(cell_ab.get("pts_for") or 0.0), 2),
            "b_pts_for": round(float(cell_ab.get("pts_against") or 0.0), 2),
            "total_games": len(all_games),
            "seasons_counted": len(seasons_matchups),
            "games": all_games,
            "season_a_wins": sum(1 for g in season_games if g["winner"] == "a"),
            "season_b_wins": sum(1 for g in season_games if g["winner"] == "b"),
            "season_ties": sum(1 for g in season_games if g["winner"] == "tie"),
        }

        # 3. Live projections, Boris Chen tiers, and FantasyCalc values (best-effort)
        boris_scoring = borischen_client.detect_scoring_format(league.get("scoring_settings"))
        pos_tiers: dict = {}
        flex_tiers: dict = {}
        weekly_proj_map: dict = {}
        week_opponents: dict[str, str] = {}
        bye_teams: set[str] = set()
        bye_player_ids: set[str] = set()
        fc_by_sid: dict = {}
        fc_by_name_pos: dict = {}
        fc_available = False

        if not current_app.config.get("TESTING"):
            try:
                pos_tiers, flex_tiers, _ = borischen_client.lookup_player_tiers(boris_scoring)
            except Exception:
                pos_tiers, flex_tiers = {}, {}
            try:
                season_int = int(current_season_str) if current_season_str.isdigit() else 2026
                sched_bundle = fetch_sleeper_weekly_schedule_and_projections(season_int, target_week)
                weekly_proj_map = sched_bundle.get("projections") or {}
                week_opponents = sched_bundle.get("opponents") or {}
                bye_teams = sched_bundle.get("bye_teams") or set()
                bye_player_ids = sched_bundle.get("bye_player_ids") or set()
            except Exception:
                weekly_proj_map, week_opponents, bye_teams, bye_player_ids = {}, {}, set(), set()
            try:
                calc_settings = fantasycalc_client.detect_league_calc_settings(league)
                fc_bundle = fantasycalc_client.get_fantasycalc_values(**calc_settings)
                fc_available = bool(fc_bundle.get("available"))
                fc_by_sid = fc_bundle.get("by_sleeper_id") or {}
                fc_by_name_pos = fc_bundle.get("by_name_pos") or {}
            except Exception:
                fc_available = False

        stored_stats = storage.get_multi_season_player_stats([league_id])
        scoring_settings = league.get("scoring_settings") or {}
        out_statuses = {"Out", "IR", "Injured Reserve", "PUP", "Suspended", "Sus", "COV"}

        def _enrich_player(pid: str) -> dict:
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
            elif live_pts is not None:
                wk_proj = round(max(0.0, float(live_pts)), 2)
                eff_tier = tier_info["tier"] if tier_info else (flex_info["tier"] if flex_info else None)
            else:
                career = analytics.compute_player_career_projection(
                    stored_stats.get(pid, {}),
                    current_season=current_season_str,
                    position=pos,
                )
                wk_proj = round(max(0.0, float(career.get("projected_ppg") or 0.0)), 2)
                eff_tier = tier_info["tier"] if tier_info else (flex_info["tier"] if flex_info else None)

            fc_rec = fc_by_sid.get(pid) or fc_by_name_pos.get(
                (fantasycalc_client.normalize_name(name), pos)
            )
            fc_val = int(fc_rec.get("value") or 0) if isinstance(fc_rec, dict) else 0

            return {
                "player_id": pid,
                "name": name,
                "position": pos,
                "nfl_team": nfl_team,
                "opponent": "BYE" if on_bye else (week_opponents.get(nfl_team_u) if nfl_team_u else None),
                "on_bye": on_bye,
                "is_out": is_out,
                "injury_status": injury_status,
                "projected_ppg": wk_proj,
                "boris_tier": eff_tier,
                "fc_value": fc_val,
            }

        def _build_team_summary(rid: int, base: dict) -> tuple[dict, list[dict], list[dict]]:
            raw_r = rosters_by_id.get(rid) or {}
            raw_starters = [str(p or "") for p in (raw_r.get("starters") or [])]
            starter_objs = [_enrich_player(pid) if pid and pid != "0" else None for pid in raw_starters]
            starter_set = {p["player_id"] for p in starter_objs if p}
            all_pids = [str(p) for p in (raw_r.get("players") or []) if p and p != "0"]
            all_objs = [_enrich_player(pid) for pid in dict.fromkeys(all_pids)]

            starters_fc = sum(p["fc_value"] for p in starter_objs if p)
            total_fc = sum(p["fc_value"] for p in all_objs)
            bench_fc = max(0, total_fc - starters_fc)
            proj_total = round(sum(p["projected_ppg"] for p in starter_objs if p), 2)

            mgr = analytics_by_rid.get(rid) or {}
            po = playoff_by_rid.get(rid) or {}
            wins = int(base.get("wins") or 0)
            losses = int(base.get("losses") or 0)
            ties = int(base.get("ties") or 0)
            gp = wins + losses + ties
            win_pct_val = round(((wins + 0.5 * ties) / gp) * 100.0, 1) if gp > 0 else 0.0
            fpts = round(float(base.get("fpts") or 0.0), 2)
            fpts_against = round(float(base.get("fpts_against") or 0.0), 2)

            summary_obj = {
                "roster_id": rid,
                "team_name": base.get("team_name"),
                "display_name": base.get("display_name"),
                "avatar_url": base.get("avatar_url"),
                "rank": base.get("rank"),
                "wins": wins,
                "losses": losses,
                "ties": ties,
                "win_pct": win_pct_val,
                "fpts": fpts,
                "fpts_against": fpts_against,
                "point_diff": round(fpts - fpts_against, 2),
                "playoff_pct": po.get("playoff_pct"),
                "top_seed_pct": po.get("top_seed_pct"),
                "avg_weekly_points": po.get("avg_weekly_points") or (round(fpts / gp, 2) if gp > 0 else 0.0),
                "weekly_stdev": po.get("weekly_stdev") or 22.0,
                "all_play_wins": mgr.get("all_play_wins", 0),
                "all_play_losses": mgr.get("all_play_losses", 0),
                "all_play_ties": mgr.get("all_play_ties", 0),
                "all_play_win_pct": mgr.get("all_play_win_pct", 0.0),
                "efficiency_pct": mgr.get("coach_efficiency_pct", 0.0),
                "bench_points_lost": mgr.get("bench_points_lost", 0.0),
                "luck_wins": mgr.get("luck_wins", 0.0),
                "total_fc_value": total_fc,
                "starters_fc_value": starters_fc,
                "bench_fc_value": bench_fc,
                "projected_starter_total": proj_total,
                "bye_or_out_starters": sum(1 for p in starter_objs if p and (p["on_bye"] or p["is_out"])),
            }
            return summary_obj, starter_objs, all_objs

        team_a_obj, starters_a, roster_a_objs = _build_team_summary(roster_a, team_a_base)
        team_b_obj, starters_b, roster_b_objs = _build_team_summary(roster_b, team_b_base)

        # 4. Slot-by-slot starter matchup table
        starter_slots = [s for s in roster_positions if s not in ("BN", "IR", "TAXI")]
        slot_count = max(len(starter_slots), len(starters_a), len(starters_b))
        starter_matchups = []
        a_slot_wins = 0
        b_slot_wins = 0
        even_slots = 0

        for idx in range(slot_count):
            slot_label = starter_slots[idx] if idx < len(starter_slots) else f"SLOT {idx + 1}"
            pa = starters_a[idx] if idx < len(starters_a) else None
            pb = starters_b[idx] if idx < len(starters_b) else None
            if pa is None and pb is None:
                continue
            proj_a = pa["projected_ppg"] if pa else 0.0
            proj_b = pb["projected_ppg"] if pb else 0.0
            diff = round(proj_a - proj_b, 2)
            if diff >= 0.5:
                edge = "a"
                a_slot_wins += 1
            elif diff <= -0.5:
                edge = "b"
                b_slot_wins += 1
            else:
                edge = "even"
                even_slots += 1
            starter_matchups.append({
                "slot": slot_label,
                "player_a": pa,
                "player_b": pb,
                "proj_diff": diff,
                "edge": edge,
            })

        # 5. Positional group comparison (trade synergy + roster strength)
        positional_breakdown = []
        for pos in POSITION_ORDER:
            a_pos_all = [p for p in roster_a_objs if p["position"] == pos]
            b_pos_all = [p for p in roster_b_objs if p["position"] == pos]
            a_pos_start = [p for p in starters_a if p and p["position"] == pos]
            b_pos_start = [p for p in starters_b if p and p["position"] == pos]
            if not a_pos_all and not b_pos_all:
                continue
            a_val = sum(p["fc_value"] for p in a_pos_all)
            b_val = sum(p["fc_value"] for p in b_pos_all)
            a_sp = round(sum(p["projected_ppg"] for p in a_pos_start), 2)
            b_sp = round(sum(p["projected_ppg"] for p in b_pos_start), 2)
            if fc_available and (a_val > 0 or b_val > 0):
                edge = "a" if a_val - b_val >= 300 else "b" if b_val - a_val >= 300 else "even"
            else:
                edge = "a" if a_sp - b_sp >= 0.5 else "b" if b_sp - a_sp >= 0.5 else "even"
            positional_breakdown.append({
                "position": pos,
                "a_fc_value": a_val,
                "b_fc_value": b_val,
                "a_starter_proj": a_sp,
                "b_starter_proj": b_sp,
                "a_count": len(a_pos_all),
                "b_count": len(b_pos_all),
                "edge": edge,
            })

        # 6. Head-to-head pre-game win probability from projected starter totals + weekly volatility
        proj_a_tot = team_a_obj["projected_starter_total"]
        proj_b_tot = team_b_obj["projected_starter_total"]
        mean_a = proj_a_tot if proj_a_tot > 0 else team_a_obj["avg_weekly_points"]
        mean_b = proj_b_tot if proj_b_tot > 0 else team_b_obj["avg_weekly_points"]
        sigma = math.hypot(team_a_obj["weekly_stdev"] or 22.0, team_b_obj["weekly_stdev"] or 22.0) or 31.1
        z = (mean_a - mean_b) / sigma
        a_prob = max(5, min(95, int(round(0.5 * (1.0 + math.erf(z / math.sqrt(2.0))) * 100))))

        return jsonify({
            "league_id": league_id,
            "league_name": summary.get("name"),
            "season": current_season_str,
            "week": target_week,
            "fc_available": fc_available,
            "team_a": team_a_obj,
            "team_b": team_b_obj,
            "h2h": h2h_payload,
            "starter_matchups": starter_matchups,
            "slot_tally": {
                "a_wins": a_slot_wins,
                "b_wins": b_slot_wins,
                "even": even_slots,
                "proj_diff": round(proj_a_tot - proj_b_tot, 2),
            },
            "positional_breakdown": positional_breakdown,
            "win_probability": {
                "a_pct": a_prob,
                "b_pct": 100 - a_prob,
            },
        })
