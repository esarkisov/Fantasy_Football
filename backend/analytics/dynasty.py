"""Dynasty future draft pick inventory, roster age profiles, and competitive windows."""

import math
import statistics
from typing import Any

def compute_dynasty_overview(
    season: str,
    standings: list[dict],
    rosters_raw: list[dict],
    traded_picks: list[dict],
    players_map: dict[str, dict],
    teams_by_roster: dict[int, dict],
    include_current_year_picks: bool = False,
    rookie_rounds: int | None = None,
) -> dict[str, Any]:
    """Build future draft pick inventory, roster age/taxi profiles, and dynasty window tags."""
    base_year = int(season) if str(season).isdigit() else 2026
    start_year = base_year if include_current_year_picks else base_year + 1
    future_seasons_set = {str(start_year + offset) for offset in range(3)}
    for pick in traded_picks or []:
        if not isinstance(pick, dict):
            continue
        p_season = str(pick.get("season") or "")
        if p_season.isdigit() and int(p_season) >= start_year:
            future_seasons_set.add(p_season)
    future_seasons = sorted(future_seasons_set, key=lambda s: int(s))

    max_traded_round = max(
        (
            int(p.get("round") or 0)
            for p in (traded_picks or [])
            if isinstance(p, dict) and str(p.get("season") or "") in future_seasons_set
        ),
        default=0,
    )
    base_rounds = rookie_rounds if (rookie_rounds and 1 <= rookie_rounds <= 7) else 3
    num_rounds = max(base_rounds, min(6, max_traded_round))

    roster_ids = sorted(rid for rid in teams_by_roster.keys() if rid is not None)
    # Initialize pick ownership: (season, round, orig_roster_id) -> current_owner_roster_id
    pick_owners: dict[tuple[str, int, int], int] = {}
    for yr in future_seasons:
        for rnd in range(1, num_rounds + 1):
            for orig_rid in roster_ids:
                pick_owners[(yr, rnd, orig_rid)] = orig_rid

    for pick in traded_picks or []:
        if not isinstance(pick, dict):
            continue
        yr = str(pick.get("season") or "")
        rnd = pick.get("round")
        orig_rid = pick.get("roster_id")
        owner_id = pick.get("owner_id")
        if yr in future_seasons_set and rnd is not None and orig_rid is not None and owner_id is not None:
            key = (yr, int(rnd), int(orig_rid))
            if key in pick_owners and int(owner_id) in teams_by_roster:
                pick_owners[key] = int(owner_id)

    raw_by_roster = {
        int(r["roster_id"]): r
        for r in (rosters_raw or [])
        if isinstance(r, dict) and r.get("roster_id") is not None
    }

    total_teams = max(1, len(standings))
    baseline_picks = len(future_seasons) * num_rounds
    teams_payload = []

    for team in standings:
        rid = team.get("roster_id")
        if rid is None:
            continue
        raw = raw_by_roster.get(int(rid), {})
        starter_ids = [str(pid) for pid in (raw.get("starters") or []) if pid and pid != "0"]
        taxi_ids = [str(pid) for pid in (raw.get("taxi") or []) if pid]
        reserve_ids = [str(pid) for pid in (raw.get("reserve") or []) if pid]
        all_ids = list(dict.fromkeys(
            [str(pid) for pid in (raw.get("players") or []) if pid] + taxi_ids + reserve_ids
        ))

        ages = []
        starter_ages = []
        young_core = 0
        prime_count = 0
        veterans = 0
        starter_set = set(starter_ids)

        for pid in all_ids:
            meta = players_map.get(pid, {})
            if meta.get("position") == "DEF":
                continue
            age = meta.get("age")
            if isinstance(age, (int, float)) and age > 0:
                ages.append(float(age))
                if pid in starter_set:
                    starter_ages.append(float(age))
                if age <= 24:
                    young_core += 1
                elif age <= 27:
                    prime_count += 1
                else:
                    veterans += 1

        taxi_players = []
        for pid in taxi_ids:
            meta = players_map.get(pid, {})
            taxi_players.append({
                "player_id": pid,
                "name": meta.get("name") or pid,
                "position": meta.get("position") or "OTHER",
                "nfl_team": meta.get("team"),
                "age": meta.get("age"),
                "years_exp": meta.get("years_exp"),
            })

        avg_age = round(statistics.mean(ages), 1) if ages else None
        starter_avg_age = round(statistics.mean(starter_ages), 1) if starter_ages else None

        picks_by_season: dict[str, list[dict[str, Any]]] = {yr: [] for yr in future_seasons}
        first_rounders = 0
        second_rounders = 0
        total_future_picks = 0

        for yr in future_seasons:
            for rnd in range(1, num_rounds + 1):
                for orig_rid in roster_ids:
                    if pick_owners[(yr, rnd, orig_rid)] == int(rid):
                        orig_team = teams_by_roster.get(orig_rid, {})
                        picks_by_season[yr].append({
                            "round": rnd,
                            "original_roster_id": orig_rid,
                            "original_team_name": orig_team.get("team_name") or f"Team {orig_rid}",
                            "is_own": orig_rid == int(rid),
                        })
                        total_future_picks += 1
                        if rnd == 1:
                            first_rounders += 1
                        elif rnd == 2:
                            second_rounders += 1

        top_half = team["rank"] <= math.ceil(total_teams / 2)
        if top_half:
            window = "Win-Now Contender" if (avg_age or 26.0) >= 26.2 else "Young Contender"
        else:
            if first_rounders > len(future_seasons) or (avg_age is not None and avg_age < 25.5):
                window = "Rebuilding"
            else:
                window = "Retooling"

        teams_payload.append({
            "roster_id": rid,
            "team_name": team["team_name"],
            "display_name": team["display_name"],
            "avatar_url": team["avatar_url"],
            "rank": team["rank"],
            "wins": team["wins"],
            "losses": team["losses"],
            "ties": team["ties"],
            "fpts": team["fpts"],
            "avg_age": avg_age,
            "starter_avg_age": starter_avg_age,
            "young_core": young_core,
            "prime_count": prime_count,
            "veterans": veterans,
            "roster_size": len(all_ids),
            "taxi_players": taxi_players,
            "first_rounders": first_rounders,
            "second_rounders": second_rounders,
            "total_future_picks": total_future_picks,
            "net_pick_delta": total_future_picks - baseline_picks,
            "picks_by_season": picks_by_season,
            "window": window,
        })

    return {
        "future_seasons": future_seasons,
        "num_rounds": num_rounds,
        "teams": teams_payload,
    }
