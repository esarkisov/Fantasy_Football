"""Season-End Wrapped compiler: Shame & Accolades ledger, archetypes, and group-chat digests."""

# =============================================================================
# FILE OVERVIEW: backend/analytics/wrapped.py
# =============================================================================
# Compiles the full Season Wrapped experience from weekly matchup & roster data:
#   - Weekly Awards Ledger: detects 18 headline awards (One-Swap Losses, Bench
#     Blunders, Bench Volcanoes, One-Man Armies, Mercy-Rule Blowouts, Wasted
#     Masterpieces, Shootout Casualties, Landmine Specials, Schedule Victims,
#     Heartbreakers, Clutch Wins, Waiver Gems, FAAB Burns) + 16 contextual
#     weekly verdicts so every manager in the league is profiled every week.
#   - 24 Unique Manager Archetypes (assign_unique_manager_archetypes): scores
#     every (manager, archetype) pair across the league so no label repeats.
#   - "What Your Fantasy Team Says About You": blends Clown Football trophy
#     history + personal inside jokes with each manager's live season stats.
#   - 6 Mirrored League Wrapped Slides (Accolade vs. Shame).
# =============================================================================

from collections import defaultdict
from statistics import median
from typing import Any

from .lineups import NON_STARTER_SLOTS, SLOT_ELIGIBILITY, compute_optimal_lineup_points
from .transactions import compute_best_pickups

AWARD_CATALOG: dict[str, dict[str, str]] = {
    "top_scorer": {
        "badge_title": "WEEKLY JUGGERNAUT",
        "polarity": "accolade",
        "emoji": "🔥",
        "short_label": "Top Scorer",
    },
    "optimal_coach": {
        "badge_title": "MASTER TACTICIAN",
        "polarity": "accolade",
        "emoji": "🧠",
        "short_label": "Optimal Coach",
    },
    "clutch_win": {
        "badge_title": "ICE IN THEIR VEINS",
        "polarity": "accolade",
        "emoji": "🧊",
        "short_label": "Clutch Win",
    },
    "waiver_gem": {
        "badge_title": "WAIVER WIRE SNIPER",
        "polarity": "accolade",
        "emoji": "💎",
        "short_label": "Waiver Gem",
    },
    "one_swap_loss": {
        "badge_title": "COACHING MALPRACTICE",
        "polarity": "shame",
        "emoji": "🤦",
        "short_label": "One-Swap Choke",
    },
    "optimal_gap_leader": {
        "badge_title": "BRAIN-DEAD BENCHING",
        "polarity": "shame",
        "emoji": "🪑",
        "short_label": "Bench Blunder",
    },
    "lowest_scorer": {
        "badge_title": "WEEKLY DUMPSTER FIRE",
        "polarity": "shame",
        "emoji": "🚽",
        "short_label": "Dumpster Fire",
    },
    "ugly_win": {
        "badge_title": "CERTIFIED FRAUD",
        "polarity": "shame",
        "emoji": "🎭",
        "short_label": "Fraud Win",
    },
    "asleep_at_the_wheel": {
        "badge_title": "FREE BYE WEEK",
        "polarity": "shame",
        "emoji": "💤",
        "short_label": "0-Pt / Empty Start",
    },
    "faab_burn": {
        "badge_title": "DONATING TO THE LEAGUE",
        "polarity": "shame",
        "emoji": "💸",
        "short_label": "FAAB Burn",
    },
    "schedule_victim": {
        "badge_title": "THE SCHEDULE VICTIM",
        "polarity": "cursed",
        "emoji": "🕯️",
        "short_label": "Schedule Victim",
    },
    "heartbreaker": {
        "badge_title": "CHOKED AT THE BUZZER",
        "polarity": "cursed",
        "emoji": "💔",
        "short_label": "Heartbreaker",
    },
    "one_man_army": {
        "badge_title": "ONE-MAN ARMY",
        "polarity": "accolade",
        "emoji": "🦸",
        "short_label": "One-Man Army",
    },
    "blowout_artist": {
        "badge_title": "PUBLIC EXECUTION",
        "polarity": "accolade",
        "emoji": "🥊",
        "short_label": "Public Execution",
    },
    "bench_explosion": {
        "badge_title": "GENERATIONAL FUMBLE",
        "polarity": "shame",
        "emoji": "🌋",
        "short_label": "Bench Volcano",
    },
    "bust_of_the_week": {
        "badge_title": "CERTIFIED BUM SQUAD",
        "polarity": "shame",
        "emoji": "💣",
        "short_label": "Bum Squad",
    },
    "wasted_masterpiece": {
        "badge_title": "RUINED A MASTERCLASS",
        "polarity": "cursed",
        "emoji": "🎻",
        "short_label": "Wasted Gem",
    },
    "shootout_casualty": {
        "badge_title": "SHOOTOUT CASUALTY",
        "polarity": "cursed",
        "emoji": "🔫",
        "short_label": "Shootout Loss",
    },
}

# Contextual weekly verdict badges for managers who didn't trigger one of the
# 18 headline awards in a given week, ensuring every manager in the league is
# profiled every single week without inflating Season Ledger headline counts.
WEEKLY_VERDICT_CATALOG: dict[str, dict[str, str]] = {
    "blowout_win": {
        "badge_title": "BELT TO ASS",
        "polarity": "accolade",
        "emoji": "💪",
        "short_label": "Blowout Win",
    },
    "shootout_survivor": {
        "badge_title": "SHOOTOUT SURVIVOR",
        "polarity": "accolade",
        "emoji": "🤠",
        "short_label": "Shootout Win",
    },
    "star_powered_win": {
        "badge_title": "CARRIED LIKE A TODDLER",
        "polarity": "accolade",
        "emoji": "⚡",
        "short_label": "Star Carry",
    },
    "balanced_attack": {
        "badge_title": "WELL-OILED MACHINE",
        "polarity": "accolade",
        "emoji": "⚙️",
        "short_label": "Balanced Win",
    },
    "sharp_win": {
        "badge_title": "CLINICAL WIN",
        "polarity": "accolade",
        "emoji": "🎯",
        "short_label": "Sharp Win",
    },
    "mud_fight_win": {
        "badge_title": "TRASH-CAN BRAWL",
        "polarity": "accolade",
        "emoji": "🪨",
        "short_label": "Mud Fight Win",
    },
    "solid_win": {
        "badge_title": "BARELY COMPETENT W",
        "polarity": "accolade",
        "emoji": "✅",
        "short_label": "Solid Win",
    },
    "left_points_win": {
        "badge_title": "FAILED UPWARDS",
        "polarity": "shame",
        "emoji": "🫣",
        "short_label": "Failed Upwards",
    },
    "opponent_popoff": {
        "badge_title": "VICTIM OF A CRIME SCENE",
        "polarity": "cursed",
        "emoji": "☄️",
        "short_label": "Crime Scene",
    },
    "tough_draw": {
        "badge_title": "WRONG PLACE, WRONG TIME",
        "polarity": "cursed",
        "emoji": "😤",
        "short_label": "Tough Draw",
    },
    "close_call_loss": {
        "badge_title": "ALMOST COUNTS FOR NOTHING",
        "polarity": "cursed",
        "emoji": "🤏",
        "short_label": "Close Loss",
    },
    "bench_regret": {
        "badge_title": "OUTCOACHED BY YOURSELF",
        "polarity": "shame",
        "emoji": "😬",
        "short_label": "Bench Regret",
    },
    "no_show_offense": {
        "badge_title": "CARDIO MERCHANT SQUAD",
        "polarity": "shame",
        "emoji": "👻",
        "short_label": "Cardio Squad",
    },
    "blowout_loss": {
        "badge_title": "BODYBAGGED",
        "polarity": "shame",
        "emoji": "💥",
        "short_label": "Bodybagged",
    },
    "cold_week": {
        "badge_title": "NO-SHOW CLOWN",
        "polarity": "shame",
        "emoji": "🥶",
        "short_label": "No-Show",
    },
    "bye_week_rest": {
        "badge_title": "BYE WEEK REST",
        "polarity": "accolade",
        "emoji": "🛋️",
        "short_label": "Bye Week",
    },
}

# Priority order when a manager earns 2+ headline awards in the same week;
# the top-ranked award becomes the primary card and others appear under also_earned.
HEADLINE_AWARD_PRIORITY: dict[str, int] = {
    "one_swap_loss": 0,
    "top_scorer": 1,
    "lowest_scorer": 2,
    "schedule_victim": 3,
    "wasted_masterpiece": 4,
    "heartbreaker": 5,
    "shootout_casualty": 6,
    "clutch_win": 7,
    "blowout_artist": 8,
    "one_man_army": 9,
    "ugly_win": 10,
    "bench_explosion": 11,
    "asleep_at_the_wheel": 12,
    "bust_of_the_week": 13,
    "optimal_gap_leader": 14,
    "optimal_coach": 15,
    "waiver_gem": 16,
    "faab_burn": 17,
}

SKILL_POSITIONS = {"QB", "RB", "WR", "TE"}
VALID_TONES = {"chill", "roast", "savage"}


def _player_meta(players_map: dict[str, dict], pid: str) -> tuple[str, str]:
    info = players_map.get(pid) or {}
    name = info.get("name") or pid
    pos = info.get("position") or ("DEF" if pid.isalpha() else "OTHER")
    return name, pos


def _starter_slot_pairs(
    roster_positions: list[str],
    starters_raw: list[Any],
    players_map: dict[str, dict],
) -> list[tuple[str, str]]:
    active_slots = [
        slot for slot in (roster_positions or [])
        if slot not in NON_STARTER_SLOTS and slot in SLOT_ELIGIBILITY
    ]
    raw_list = [str(pid) if pid else "0" for pid in (starters_raw or [])]
    if active_slots and len(active_slots) == len(raw_list):
        return list(zip(active_slots, raw_list))

    pairs: list[tuple[str, str]] = []
    for pid in raw_list:
        if pid == "0":
            pairs.append(("FLEX", "0"))
        else:
            _, pos = _player_meta(players_map, pid)
            pairs.append((pos if pos in SLOT_ELIGIBILITY else "FLEX", pid))
    return pairs


def compute_one_swap_loss(
    roster_positions: list[str],
    entry: dict[str, Any],
    players_map: dict[str, dict],
    margin: float,
) -> dict[str, Any] | None:
    """Return the biggest legal single starter<->bench swap that would have flipped a loss into a win."""
    if margin >= 0:
        return None

    players_points = entry.get("players_points") or {}
    starters_raw = entry.get("starters") or []
    if not players_points or not starters_raw:
        return None

    starter_pairs = _starter_slot_pairs(roster_positions, starters_raw, players_map)
    starter_ids = {pid for _, pid in starter_pairs if pid != "0"}

    bench_candidates: list[tuple[str, str, str, float]] = []
    for raw_pid, raw_pts in players_points.items():
        pid = str(raw_pid)
        if pid in starter_ids or pid == "0":
            continue
        b_name, b_pos = _player_meta(players_map, pid)
        bench_candidates.append((pid, b_name, b_pos, round(float(raw_pts or 0.0), 2)))

    if not bench_candidates:
        return None

    needed = abs(margin)
    best_swap: dict[str, Any] | None = None

    for slot, s_pid in starter_pairs:
        eligible = SLOT_ELIGIBILITY.get(slot, set())
        if s_pid == "0":
            s_name, s_pts = "Empty Slot", 0.0
        else:
            s_name, _ = _player_meta(players_map, s_pid)
            s_pts = round(float(players_points.get(s_pid) or 0.0), 2)

        for b_pid, b_name, b_pos, b_pts in bench_candidates:
            if b_pos not in eligible:
                continue
            swing = round(b_pts - s_pts, 2)
            if swing <= needed:
                continue
            if best_swap is None or swing > best_swap["swing"]:
                best_swap = {
                    "slot": slot,
                    "starter_id": s_pid,
                    "starter_name": s_name,
                    "starter_points": s_pts,
                    "bench_id": b_pid,
                    "bench_name": b_name,
                    "bench_points": b_pts,
                    "swing": swing,
                    "flipped_margin": round(margin + swing, 2),
                    "receipt": f"Started {s_name} ({s_pts:.2f}) over {b_name} ({b_pts:.2f})",
                }
    return best_swap


def _find_best_dud_swap(
    roster_positions: list[str],
    entry: dict[str, Any],
    players_map: dict[str, dict],
) -> dict[str, Any] | None:
    """Return the widest single starter<->bench point gap on a roster for receipt context."""
    players_points = entry.get("players_points") or {}
    starters_raw = entry.get("starters") or []
    if not players_points or not starters_raw:
        return None

    starter_pairs = _starter_slot_pairs(roster_positions, starters_raw, players_map)
    starter_ids = {pid for _, pid in starter_pairs if pid != "0"}

    bench_candidates = []
    for raw_pid, raw_pts in players_points.items():
        pid = str(raw_pid)
        if pid in starter_ids or pid == "0":
            continue
        b_name, b_pos = _player_meta(players_map, pid)
        bench_candidates.append((pid, b_name, b_pos, round(float(raw_pts or 0.0), 2)))

    best: dict[str, Any] | None = None
    for slot, s_pid in starter_pairs:
        eligible = SLOT_ELIGIBILITY.get(slot, set())
        if s_pid == "0":
            s_name, s_pts = "Empty Slot", 0.0
        else:
            s_name, _ = _player_meta(players_map, s_pid)
            s_pts = round(float(players_points.get(s_pid) or 0.0), 2)
        for b_pid, b_name, b_pos, b_pts in bench_candidates:
            if b_pos not in eligible:
                continue
            swing = round(b_pts - s_pts, 2)
            if swing <= 0:
                continue
            if best is None or swing > best["swing"]:
                best = {
                    "slot": slot,
                    "starter_name": s_name,
                    "starter_points": s_pts,
                    "bench_name": b_name,
                    "bench_points": b_pts,
                    "swing": swing,
                    "receipt": f"Started {s_name} ({s_pts:.2f}) over {b_name} ({b_pts:.2f})",
                }
    return best


def _find_zero_point_starters(
    entry: dict[str, Any],
    players_map: dict[str, dict],
) -> list[dict[str, str]]:
    """Identify empty starter slots or skill-position starters (QB/RB/WR/TE) who posted <= 0.0."""
    players_points = entry.get("players_points") or {}
    starters_raw = entry.get("starters") or []
    if not starters_raw:
        return []

    zeros: list[dict[str, str]] = []
    for raw_pid in starters_raw:
        pid = str(raw_pid) if raw_pid else "0"
        if pid == "0":
            zeros.append({"player_id": "0", "name": "Empty Slot", "position": "SLOT", "points": "0.00"})
            continue
        name, pos = _player_meta(players_map, pid)
        pts = float(players_points.get(pid) or 0.0)
        if pos in SKILL_POSITIONS and pts <= 0.0:
            zeros.append({"player_id": pid, "name": name, "position": pos, "points": f"{pts:.2f}"})
    return zeros


ARCHETYPE_CATALOG: list[dict[str, str]] = [
    {
        "id": "juggernaut",
        "title": "The Juggernaut",
        "tagline": "Drafted right, coached tight, terrified the league.",
        "badge_tone": "accolade",
    },
    {
        "id": "lucky_fraud",
        "title": "The Shameless Fraud",
        "tagline": "Zero skill, 100% schedule welfare. Everyone knows you don't belong here.",
        "badge_tone": "shame",
    },
    {
        "id": "cursed_contender",
        "title": "The Cursed Contender",
        "tagline": "Playoff-caliber roster trapped in a haunted schedule.",
        "badge_tone": "cursed",
    },
    {
        "id": "self_saboteur",
        "title": "The Self-Saboteur",
        "tagline": "Could draft the #1 team in the league and still coach yourself out of the playoffs.",
        "badge_tone": "shame",
    },
    {
        "id": "waiver_shark",
        "title": "The Waiver Shark",
        "tagline": "Built half a starting lineup from Tuesday night scraps.",
        "badge_tone": "accolade",
    },
    {
        "id": "lineup_surgeon",
        "title": "The Lineup Surgeon",
        "tagline": "Barely left a single point on the bench all season.",
        "badge_tone": "accolade",
    },
    {
        "id": "bench_baron",
        "title": "The Bench Hoarder",
        "tagline": "Your bench would sweep your starting lineup in a 7-game series.",
        "badge_tone": "shame",
    },
    {
        "id": "rollercoaster",
        "title": "The Rollercoaster",
        "tagline": "150 one week, 70 the next — pure chaos every Sunday.",
        "badge_tone": "accolade",
    },
    {
        "id": "cardiac_kid",
        "title": "The Cardiac Kid",
        "tagline": "Lives for nail-biters and steals games at the buzzer.",
        "badge_tone": "accolade",
    },
    {
        "id": "heartbreak_kid",
        "title": "Born To Choke",
        "tagline": "Always one garbage-time checkdown away from putting a fist through drywall.",
        "badge_tone": "cursed",
    },
    {
        "id": "glass_cannon",
        "title": "The Glass Cannon",
        "tagline": "Scores in bunches, gives up points even faster.",
        "badge_tone": "cursed",
    },
    {
        "id": "metronome",
        "title": "The Metronome",
        "tagline": "Same reliable output every Sunday, rain or shine.",
        "badge_tone": "accolade",
    },
    {
        "id": "tank_commander",
        "title": "The League Donation",
        "tagline": "Thanks for Venmoing your dues early so real managers can split the pot.",
        "badge_tone": "shame",
    },
    {
        "id": "dark_horse",
        "title": "The Dark Horse",
        "tagline": "Flew under the radar while quietly stacking wins.",
        "badge_tone": "accolade",
    },
    {
        "id": "paper_tiger",
        "title": "All Bark, Zero Rings",
        "tagline": "Talks like a contender, folds the second a matchup actually matters.",
        "badge_tone": "shame",
    },
    {
        "id": "chaotic_neutral",
        "title": "The Chaotic Neutral",
        "tagline": "Zero predictability, maximum group-chat entertainment.",
        "badge_tone": "accolade",
    },
    {
        "id": "sunday_sniper",
        "title": "The Sunday Sniper",
        "tagline": "Always peaks on the exact week it matters most.",
        "badge_tone": "accolade",
    },
    {
        "id": "trench_warlord",
        "title": "The Trench Warlord",
        "tagline": "Wins ugly rock fights nobody else wants to watch.",
        "badge_tone": "accolade",
    },
    {
        "id": "closing_bell",
        "title": "The Closing Bell",
        "tagline": "Never panics — just quietly stacks wins and cashes checks.",
        "badge_tone": "accolade",
    },
    {
        "id": "faab_arsonist",
        "title": "The FAAB Idiot",
        "tagline": "Never met a bum on Tuesday night waivers they wouldn't blow $40 on.",
        "badge_tone": "shame",
    },
    {
        "id": "tinker_stinker",
        "title": "The Sunday Overthinker",
        "tagline": "Bench-swaps at 9:59 AM and picks the wrong player with surgical precision.",
        "badge_tone": "shame",
    },
    {
        "id": "ghost_manager",
        "title": "The Deadbeat Manager",
        "tagline": "Drafted a team in August and went into witness protection by October.",
        "badge_tone": "shame",
    },
    {
        "id": "punching_bag",
        "title": "The League Doormat",
        "tagline": "Every opponent circles your name on the calendar for a free confidence boost.",
        "badge_tone": "cursed",
    },
    {
        "id": "almost_famous",
        "title": "Almost Famous",
        "tagline": "Always a top-half roster stuck two points outside glory.",
        "badge_tone": "cursed",
    },
]
_ARCHETYPE_BY_ID: dict[str, dict[str, str]] = {a["id"]: a for a in ARCHETYPE_CATALOG}


def classify_manager_archetype(stats: dict[str, Any]) -> dict[str, str]:
    """Deterministically assign a Season Wrapped archetype from win luck, efficiency, and shame."""
    actual_pct = float(stats.get("actual_win_pct") or 0.0)
    all_play_pct = float(stats.get("all_play_win_pct") or 0.0)
    efficiency_pct = float(stats.get("efficiency_pct") or 0.0)
    shame_count = int(stats.get("shame_count") or 0)
    waiver_pts = float(stats.get("waiver_starter_points") or 0.0)
    luck_delta = actual_pct - all_play_pct

    if all_play_pct >= 62.0 and efficiency_pct >= 90.0:
        return dict(_ARCHETYPE_BY_ID["juggernaut"])
    if luck_delta >= 12.0:
        return dict(_ARCHETYPE_BY_ID["lucky_fraud"])
    if luck_delta <= -12.0:
        return dict(_ARCHETYPE_BY_ID["cursed_contender"])
    if shame_count >= 4 or (efficiency_pct > 0 and efficiency_pct < 83.0):
        return dict(_ARCHETYPE_BY_ID["self_saboteur"])
    if waiver_pts >= 100.0:
        return dict(_ARCHETYPE_BY_ID["waiver_shark"])
    return dict(_ARCHETYPE_BY_ID["chaotic_neutral"])


def assign_unique_manager_archetypes(
    team_stats_by_rid: dict[int, dict[str, Any]],
) -> dict[int, dict[str, str]]:
    """Assign each manager in the league a unique archetype based on best statistical fit."""
    if not team_stats_by_rid:
        return {}

    rids = sorted(team_stats_by_rid.keys())

    def _norm(key: str, val: float, invert: bool = False) -> float:
        vals = [float(team_stats_by_rid[r].get(key) or 0.0) for r in rids]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            return 0.5
        score = (val - lo) / (hi - lo)
        return (1.0 - score) if invert else score

    scored_pairs: list[tuple[float, int, str]] = []
    for rid in rids:
        s = team_stats_by_rid[rid]
        actual_pct = float(s.get("actual_win_pct") or 0.0)
        ap_pct = float(s.get("all_play_win_pct") or 0.0)
        eff_pct = float(s.get("efficiency_pct") or 0.0)
        shame_cnt = float(s.get("shame_count") or 0.0)
        waiver_pts = float(s.get("waiver_starter_points") or 0.0)
        bench_lost = float(s.get("bench_points_lost") or 0.0)
        one_swap = float(s.get("one_swap_losses") or 0.0)
        sched_victims = float(s.get("schedule_victims") or 0.0)
        swing = float(s.get("score_swing") or 0.0)
        best_wk = float(s.get("best_week_points") or 0.0)
        has_clutch = 1.0 if s.get("has_clutch_win") else 0.0
        has_heartbreaker = 1.0 if s.get("has_heartbreaker") else 0.0
        pf = float(s.get("fpts") or 0.0)
        pa = float(s.get("fpts_against") or 0.0)
        faab_burned = float(s.get("faab_burned_total") or 0.0)
        zero_starts = float(s.get("zero_starts") or 0.0)
        clutch_losses = float(s.get("clutch_losses") or 0.0)
        luck_delta = actual_pct - ap_pct

        affinities: dict[str, float] = {
            "juggernaut": (
                0.55 * _norm("all_play_win_pct", ap_pct)
                + 0.30 * _norm("actual_win_pct", actual_pct)
                + 0.15 * _norm("efficiency_pct", eff_pct)
                + (0.35 if ap_pct >= 60.0 and eff_pct >= 88.0 else 0.0)
            ),
            "lucky_fraud": (
                0.85 * _norm("luck_delta", luck_delta)
                + 0.15 * _norm("actual_win_pct", actual_pct)
                + (0.35 if luck_delta >= 10.0 else -0.4 if luck_delta <= 0 else 0.0)
            ),
            "cursed_contender": (
                0.65 * _norm("luck_delta", luck_delta, invert=True)
                + 0.20 * _norm("all_play_win_pct", ap_pct)
                + 0.15 * _norm("schedule_victims", sched_victims)
                + (0.35 if luck_delta <= -10.0 else -0.4 if luck_delta >= 0 else 0.0)
            ),
            "self_saboteur": (
                0.50 * _norm("efficiency_pct", eff_pct, invert=True)
                + 0.30 * _norm("shame_count", shame_cnt)
                + 0.20 * _norm("one_swap_losses", one_swap)
                + (0.25 if shame_cnt >= 3 or (eff_pct > 0 and eff_pct < 85.0) else 0.0)
            ),
            "waiver_shark": (
                0.85 * _norm("waiver_starter_points", waiver_pts)
                + 0.15 * _norm("actual_win_pct", actual_pct)
                + (0.25 if waiver_pts >= 80.0 else -0.3 if waiver_pts <= 0 else 0.0)
            ),
            "lineup_surgeon": (
                0.70 * _norm("efficiency_pct", eff_pct)
                + 0.30 * _norm("bench_points_lost", bench_lost, invert=True)
                + (0.20 if eff_pct >= 90.0 else 0.0)
            ),
            "bench_baron": (
                0.70 * _norm("bench_points_lost", bench_lost)
                + 0.30 * _norm("efficiency_pct", eff_pct, invert=True)
            ),
            "rollercoaster": (
                0.80 * _norm("score_swing", swing)
                + 0.20 * _norm("best_week_points", best_wk)
            ),
            "cardiac_kid": (
                0.45 * has_clutch
                + 0.35 * _norm("actual_win_pct", actual_pct)
                + 0.20 * _norm("luck_delta", luck_delta)
            ),
            "heartbreak_kid": (
                0.45 * has_heartbreaker
                + 0.35 * _norm("one_swap_losses", one_swap)
                + 0.20 * _norm("schedule_victims", sched_victims)
            ),
            "glass_cannon": (
                0.50 * _norm("fpts", pf)
                + 0.50 * _norm("fpts_against", pa)
            ),
            "metronome": (
                0.75 * _norm("score_swing", swing, invert=True)
                + 0.25 * _norm("efficiency_pct", eff_pct)
            ),
            "tank_commander": (
                0.60 * _norm("actual_win_pct", actual_pct, invert=True)
                + 0.40 * _norm("all_play_win_pct", ap_pct, invert=True)
                + (0.25 if actual_pct <= 35.0 else -0.35 if actual_pct >= 55.0 else 0.0)
            ),
            "dark_horse": (
                0.55 * _norm("actual_win_pct", actual_pct)
                + 0.25 * _norm("shame_count", shame_cnt, invert=True)
                + 0.20 * _norm("fpts", pf)
            ),
            "paper_tiger": (
                0.55 * _norm("best_week_points", best_wk)
                + 0.45 * _norm("actual_win_pct", actual_pct, invert=True)
            ),
            "chaotic_neutral": (
                0.50 * _norm("score_swing", swing)
                + 0.25 * (1.0 - abs(actual_pct - 50.0) / 50.0)
                + 0.25 * _norm("shame_count", shame_cnt)
            ),
            "sunday_sniper": (
                0.55 * _norm("best_week_points", best_wk)
                + 0.45 * _norm("actual_win_pct", actual_pct)
                + (0.20 if actual_pct >= 55.0 else -0.25 if actual_pct < 40.0 else 0.0)
            ),
            "trench_warlord": (
                0.50 * _norm("actual_win_pct", actual_pct)
                + 0.35 * _norm("fpts_against", pa, invert=True)
                + 0.15 * _norm("fpts", pf, invert=True)
                + (0.15 if actual_pct >= 50.0 and pa > 0 else -0.35)
            ),
            "closing_bell": (
                0.45 * _norm("efficiency_pct", eff_pct)
                + 0.35 * _norm("actual_win_pct", actual_pct)
                + 0.20 * _norm("shame_count", shame_cnt, invert=True)
            ),
            "faab_arsonist": (
                0.75 * _norm("faab_burned_total", faab_burned)
                + 0.25 * _norm("shame_count", shame_cnt)
                + (0.35 if faab_burned >= 20.0 else -0.45 if faab_burned <= 0 else 0.0)
            ),
            "tinker_stinker": (
                0.65 * _norm("one_swap_losses", one_swap)
                + 0.35 * _norm("efficiency_pct", eff_pct, invert=True)
                + (0.30 if one_swap >= 2.0 else -0.35 if one_swap <= 0 else 0.0)
            ),
            "ghost_manager": (
                0.65 * _norm("zero_starts", zero_starts)
                + 0.35 * _norm("actual_win_pct", actual_pct, invert=True)
                + (0.35 if zero_starts >= 2.0 else -0.45 if zero_starts <= 0 else 0.0)
            ),
            "punching_bag": (
                0.70 * _norm("fpts_against", pa)
                + 0.30 * _norm("luck_delta", luck_delta, invert=True)
                + (0.25 if pa > 0 and luck_delta < 0 else -0.30 if pa <= 0 else 0.0)
            ),
            "almost_famous": (
                0.45 * _norm("all_play_win_pct", ap_pct)
                + 0.35 * _norm("clutch_losses", clutch_losses)
                + 0.20 * _norm("luck_delta", luck_delta, invert=True)
                + (0.25 if clutch_losses >= 2.0 else -0.25 if clutch_losses <= 0 else 0.0)
            ),
        }

        for arch_id, score in affinities.items():
            scored_pairs.append((score, rid, arch_id))

    scored_pairs.sort(key=lambda item: (-item[0], item[1], item[2]))

    assigned: dict[int, dict[str, str]] = {}
    used_arch_ids: set[str] = set()
    for _, rid, arch_id in scored_pairs:
        if rid in assigned or arch_id in used_arch_ids:
            continue
        assigned[rid] = dict(_ARCHETYPE_BY_ID[arch_id])
        used_arch_ids.add(arch_id)
        if len(assigned) == len(rids):
            break

    # Safety fallback if a league has more teams than catalog entries
    for idx, rid in enumerate(rids):
        if rid not in assigned:
            base = dict(ARCHETYPE_CATALOG[idx % len(ARCHETYPE_CATALOG)])
            assigned[rid] = base

    return assigned


CLOWN_LEAGUE_IDS = {
    "1389533742569127936",
    "1234602859954184192",
    "1075862633930199040",
    "384444",
}

# Historical trophy & personal league context for Clown Football for Clowns (2013–2025)
CLOWN_MANAGER_HISTORY: dict[str, dict[str, Any]] = {
    "themightyduckman": {
        "real_name": "Emil",
        "titles": [2025],
        "title_teams": ["Constipation Connection"],
        "custom_hist": (
            "Fresh off hoisting the {last_title} trophy, you're out partying with kAnDyBoiZ while fighting him "
            "for the aux cord to play actual good music. Easily the funniest, coolest manager in the chat — "
            "even if #{rank} ({record_str}) screams championship hangover."
        ),
    },
    "emil sarkisov": {
        "real_name": "Emil",
        "titles": [2025],
        "title_teams": ["Constipation Connection"],
        "custom_hist": (
            "Fresh off hoisting the {last_title} trophy, you're out partying with kAnDyBoiZ while fighting him "
            "for the aux cord to play actual good music. Easily the funniest, coolest manager in the chat — "
            "even if #{rank} ({record_str}) screams championship hangover."
        ),
    },
    "teamchatfield": {
        "real_name": "Kevin Chatfield",
        "titles": [2024],
        "title_teams": ["Team Chatfield"],
        "custom_hist": (
            "Only {drought} years removed from your {last_title} ring, you're posted up at #{rank} ({record_str}) "
            "with a controller in one hand, a cold drink in the other, and a playlist that actually hits about half the time."
        ),
    },
    "lucid truth": {
        "real_name": "Kevin Chatfield",
        "titles": [2024],
        "title_teams": ["Team Chatfield"],
        "custom_hist": (
            "Only {drought} years removed from your {last_title} ring, you're posted up at #{rank} ({record_str}) "
            "with a controller in one hand, a cold drink in the other, and a playlist that actually hits about half the time."
        ),
    },
    "molbork": {
        "real_name": "Bart",
        "titles": [2014, 2023],
        "title_teams": ["Vaguely Unimpressive", "COMPETITIVE PUNISHMENT"],
        "custom_hist": (
            "A {titles_len}x champion ({yrs}) who treats fantasy football like a World of Warcraft raid night — "
            "dual monitors glowing, grinding loot, and hovering at #{rank} ({record_str}) until it's time to wipe the bracket."
        ),
    },
    "bart gasiewski": {
        "real_name": "Bart",
        "titles": [2014, 2023],
        "title_teams": ["Vaguely Unimpressive", "COMPETITIVE PUNISHMENT"],
        "custom_hist": (
            "A {titles_len}x champion ({yrs}) who treats fantasy football like a World of Warcraft raid night — "
            "dual monitors glowing, grinding loot, and hovering at #{rank} ({record_str}) until it's time to wipe the bracket."
        ),
    },
    "acthecoolest": {
        "real_name": "AC Money",
        "titles": [2015, 2018],
        "title_teams": ["Oakland Bay Sharks", "The Tundra"],
        "custom_hist": (
            "Two rings ({yrs}) and somehow still the only guy in the league who actually lives up to his username — "
            "effortlessly cool while cruising at #{rank} ({record_str}) after {drought} years off the trophy."
        ),
    },
    "ac money": {
        "real_name": "AC Money",
        "titles": [2015, 2018],
        "title_teams": ["Oakland Bay Sharks", "The Tundra"],
        "custom_hist": (
            "Two rings ({yrs}) and somehow still the only guy in the league who actually lives up to his username — "
            "effortlessly cool while cruising at #{rank} ({record_str}) after {drought} years off the trophy."
        ),
    },
    "itsscottinhere": {
        "real_name": "Scotty B",
        "titles": [2013, 2022],
        "title_teams": ["Romo Phobia", "Ja' Marroquai"],
        "custom_hist": (
            "A {titles_len}x champion ({yrs}) riding the ultimate emotional pendulum — sometimes funny, sometimes sad, "
            "and currently staring at #{rank} ({record_str}) wondering which mood Sunday is going to bring."
        ),
    },
    "scottyblunt": {
        "real_name": "Scotty B",
        "titles": [2013, 2022],
        "title_teams": ["Romo Phobia", "Ja' Marroquai"],
        "custom_hist": (
            "A {titles_len}x champion ({yrs}) riding the ultimate emotional pendulum — sometimes funny, sometimes sad, "
            "and currently staring at #{rank} ({record_str}) wondering which mood Sunday is going to bring."
        ),
    },
    "kmeyer268": {
        "real_name": "Kevin Meyer",
        "titles": [2020, 2021],
        "title_teams": ["Theilen Myself", "d1ck Pillzerian"],
    },
    "jaredtc33": {
        "real_name": "Jared",
        "titles": [2019],
        "title_teams": ["SHOW ME THE MONEY!"],
        "custom_hist": (
            "Still riding that {last_title} title {drought} years later — pure former high school swimmer energy, "
            "casually bringing up your championship split times at every league reunion while cruising at #{rank} ({record_str})."
        ),
    },
    "jcamp3782": {
        "real_name": "Jared",
        "titles": [2019],
        "title_teams": ["SHOW ME THE MONEY!"],
        "custom_hist": (
            "Still riding that {last_title} title {drought} years later — pure former high school swimmer energy, "
            "casually bringing up your championship split times at every league reunion while cruising at #{rank} ({record_str})."
        ),
    },
    "tbarber628": {
        "real_name": "Tom Barber",
        "titles": [2016],
        "title_teams": ["San Francisco 4th and 9ers"],
        "custom_hist": (
            "A former swimmer who sells insurance and still picks unflavored tobacco pouches — somehow you found an even blander "
            "way to sit at #{rank} ({record_str}) a full {drought} years after your {last_title} title. Did you underwrite a policy against tough matchups too?"
        ),
    },
    "adolescent00": {
        "real_name": "Matt Sanchez",
        "titles": [2017],
        "title_teams": ["Dez Pacito"],
    },
    "glienke": {
        "real_name": "Glienke",
        "titles": [],
        "runner_ups": [2025],
        "custom_hist": (
            "Still carrying the scars of that 2025 finals loss, you're genuinely good at fantasy football, funny about 40% of the time, "
            "and definitely setting your #{rank} ({record_str}) lineup while blasting children's music on repeat."
        ),
    },
    "kandyboiz": {
        "real_name": "kAnDyBoiZ",
        "titles": [],
        "runner_ups": [],
        "custom_hist": (
            "Zero rings on the plaque so far, yet you're charging into #{rank} ({record_str}) fueled entirely by terrible 174 BPM "
            "drum & bass and questionable 3 AM afterparty energy. Nobody else is submitting waiver claims with bass rattling the windows at dawn."
        ),
    },
    "berkeleyfc": {
        "real_name": "berkeleyfc",
        "titles": [],
        "runner_ups": [],
        "custom_hist": (
            "Still ringless on the plaque, sitting at #{rank} ({record_str}) while burning through cheap cigarettes and leaving "
            "a 9% tip on the bar tab. At least your fantasy points are more generous than your tipping."
        ),
    },
    "reggielives": {
        "real_name": "reggielives",
        "titles": [],
        "runner_ups": [],
        "custom_hist": (
            "Still zero engravings on the trophy, and sitting at #{rank} ({record_str}) confirms you're taking L's on both "
            "the console and the Sleeper app — at least you're consistent across every screen."
        ),
    },
    "illsauce": {
        "real_name": "illsauce",
        "titles": [],
        "runner_ups": [],
        "custom_hist": (
            "Still ringless at #{rank} ({record_str}), bringing loud East Coast Italian hand-gesturing confidence to a squad "
            "that's allergic to winning — and somehow your roster is still funnier than any joke you've ever dropped in the group chat."
        ),
    },
    "irishchemist": {
        "real_name": "irishchemist",
        "titles": [],
        "runner_ups": [2024],
    },
}


def _lookup_clown_history(
    league_id: str,
    league_name: str,
    display_name: str,
    team_name: str,
) -> dict[str, Any] | None:
    is_clown = str(league_id or "") in CLOWN_LEAGUE_IDS or "clown" in (league_name or "").lower()
    if not is_clown:
        return None
    d_key = (display_name or "").strip().lower()
    t_key = (team_name or "").strip().lower()
    if d_key in CLOWN_MANAGER_HISTORY:
        return CLOWN_MANAGER_HISTORY[d_key]
    if t_key in CLOWN_MANAGER_HISTORY:
        return CLOWN_MANAGER_HISTORY[t_key]
    return {"real_name": display_name, "titles": [], "runner_ups": []}


# Weekly Shame & Accolades personalized inside jokes + absurd/rude made-up lies
# for Clown Football for Clowns ONLY (all 12 managers, equal-opportunity chaos).
CLOWN_WEEKLY_QUIPS: dict[str, dict[str, list[str]]] = {
    "themightyduckman": {
        "accolade": [
            "Defending 2025 champ still running the aux cord — though rumor has it he got kicked out of a wedding for unplugging the DJ booth to play his own Spotify queue.",
            "Allegedly carries his 2025 fantasy trophy to brunch in a baby Bjorn and insists the waitress pour mimosas directly into it.",
            "Sources say he only won this week because he stayed up with kAnDyBoiZ until 6 AM threatening to revoke everyone's aux privileges if they beat him.",
            "Word in the chat is he hired a guy off Craigslist to laugh at all his group-chat jokes so he keeps the 'funniest manager' title.",
        ],
        "shame": [
            "Defending 2025 champ got cooked so bad that sources spotted him aggressively guarding the Bluetooth speaker at a house party just to feel in control again.",
            "As commissioner, he allegedly spent 45 minutes at 2 AM trying to delete this loss out of the SQLite database before accidentally locking himself out of his own admin panel.",
            "Rumor has it he got banned from a local karaoke bar for fighting kAnDyBoiZ over the mic after his RB1 fumbled.",
            "Word is he stood in front of a mirror after this L whispering 'I'm still the funniest guy in the chat' for 25 straight minutes.",
        ],
    },
    "kandyboiz": {
        "shame": [
            "Definitely set this lineup at 4:30 AM while blasting horrific 174 BPM drum & bass so loud his neighbors called the Coast Guard.",
            "Rumor has it he got permanently banned from a local Chuck E. Cheese for trying to DJ a waiver claim over the birthday intercom.",
            "Sources confirm he tried to pay this year's league dues in expired festival wristbands, two loose AA batteries, and a warm Monster Energy.",
            "Word in the chat is he once got kicked out of an Uber for unplugging the driver's GPS to play a 14-minute jungle remix he made on GarageBand.",
        ],
        "accolade": [
            "Miraculously stole a win despite listening to the worst drum & bass known to mankind at 3 AM in a dimly lit parking garage.",
            "Allegedly celebrates every fantasy W by standing on a coffee table with glowsticks and screaming 'DROP THE BASS' at his dog.",
            "Sources say he still thinks 'BYE week' is an invite-only warehouse rave he wasn't cool enough to get into.",
            "Word is he only won because he kept his opponent awake until 5 AM texting them terrible SoundCloud links.",
        ],
    },
    "tbarber628": {
        "shame": [
            "Popped four unflavored tobacco pouches at once and still couldn't underwrite a policy against this total dumpster fire.",
            "Sources confirm he wears swim goggles and a nose clip in the shower so he stays 'hydrodynamic' while checking Sleeper.",
            "Allegedly got asked to leave a Chili's for trying to sell the host a 30-year term life policy while complaining about his tight end.",
            "Word in the chat is he eats plain dry toast with lukewarm tap water because anything with flavor 'throws off his deductible.'",
        ],
        "accolade": [
            "Won the week with all the raw charisma of an unflavored nicotine pouch and a 47-page homeowners deductible.",
            "Rumor has it he only won because he bored his opponent into a coma pitching umbrella insurance before kickoff.",
            "Sources say he still introduces himself to waiters as 'basically an Olympian' whenever his fantasy team breaks 100.",
            "Allegedly celebrates every win by dipping an unflavored pouch in mayonnaise and reading the fine print on a rental car agreement.",
        ],
    },
    "jaredtc33": {
        "shame": [
            "Sank straight to the bottom of the deep end faster than he brings up his 2009 high school swim splits at a wedding.",
            "Sources confirm he got banned from a municipal YMCA lap pool for screaming at a 12-year-old over his fantasy FLEX spot.",
            "Allegedly still sleeps in a Speedo and his varsity letterman jacket while mumbling about his 2019 championship.",
            "Word is he tried to fight a mall Santa last December after being told his 2019 ring 'doesn't count as a real athletic achievement.'",
        ],
        "accolade": [
            "Celebrated this W by doing an aggressive butterfly stroke in a Holiday Inn hot tub while yelling about his 2019 title.",
            "Rumor has it he shaves his forearms and eyebrows every Sunday morning because he thinks it cuts drag on his waiver claims.",
            "Sources say he still lists 'Former High School Swimmer & 2019 Fantasy Champ' at the very top of his LinkedIn headline.",
            "Allegedly demanded a lifeguard blow a whistle every time his quarterback threw a touchdown.",
        ],
    },
    "molbork": {
        "shame": [
            "Completely forgot to check the injury report because his World of Warcraft guild wiped on a digital dragon at 9:56 AM.",
            "Allegedly tried to trade his RB2 for 60,000 World of Warcraft gold, a rare spectral horse, and a half-eaten bag of Doritos.",
            "Sources confirm he hasn't seen direct sunlight since 2018 and his smoke detector battery has been chirping on Discord for four years.",
            "Word is he tried to cast a 'healing spell' on his injured wide receiver by whispering into his gaming headset.",
        ],
        "accolade": [
            "Pulled off a win without ever standing up from his dual-monitor World of Warcraft throne or blinking once.",
            "Rumor has it he runs his fantasy roster like a raid guild and screams 'MINUS 50 DKP' at his TV whenever someone drops a screen pass.",
            "Sources say he once skipped his own cousin's wedding to farm virtual mushrooms and set his Sunday FLEX spot.",
            "Allegedly celebrated this W by buying himself a $90 glowing sword for his Level 80 elf and muting human society until Tuesday.",
        ],
    },
    "acthecoolest": {
        "shame": [
            "Acts effortlessly cool in the chat, yet sources caught him weeping in a Panera Bread parking lot listening to Coldplay after this L.",
            "Allegedly got kicked out of an Applebee's for trying to pay his $34 tab with 'pure vibes' and two dusty rings from the 2010s.",
            "Word is he rehearses his 'unbothered cool guy' smirk in the bathroom mirror for 40 minutes every Sunday morning and still got cooked.",
            "Sources say he secretly runs a burner Twitter account that just replies 'he's actually really cool' under his own posts.",
        ],
        "accolade": [
            "Effortlessly cool on the surface, though rumor has it he carries a laminated screenshot of his Sleeper username to show airport TSA.",
            "Sources claim he trademarked 'acthecoolest' in 2015 and once sent a cease-and-desist letter to a 9-year-old on Roblox.",
            "Cruised to a W — allegedly celebrates every win by wearing indoor sunglasses at Costco and refusing to take a free sample.",
            "Word is he tips his fedora at his own reflection in the microwave every time he cracks 120 points.",
        ],
    },
    "glienke": {
        "shame": [
            "Usually good at fantasy, except this lineup clearly got set while cranking Baby Shark at full volume in traffic.",
            "Sources confirm he was in the top 0.001% of Wiggles listeners on Spotify Wrapped and fought a barista who tried to change the song.",
            "Allegedly dropped a joke in the group chat about this loss — landed dead center in the painfully unfunny 60%.",
            "Word is he got politely escorted out of a Target after singing 'Wheels on the Bus' aggressively in the electronics aisle.",
        ],
        "accolade": [
            "Actually knows ball, even if he celebrated this win by blasting Kidz Bop Volume 19 with all four car windows rolled down.",
            "Rumor has it he left a 1-star Yelp review on a local daycare because their nap-time playlist 'lacked bangers.'",
            "Another sharp week — sources confirm he only tells funny jokes on Tuesdays and Thursdays (roughly 40% of the calendar).",
            "Allegedly rewards himself for every fantasy win with a Capri Sun, dino nuggets, and three hours of Cocomelon.",
        ],
    },
    "berkeleyfc": {
        "shame": [
            "Chain-smoked half a carton of bootleg gas-station cigarettes and left a proud 3% tip on a $14 bar tab.",
            "Allegedly asked a waitress to split a $5 basket of curly fries six ways and left three lint-covered pennies as a tip.",
            "Sources say he buys loose cigarettes from a raccoon behind a bowling alley and writes 'GET A REAL JOB' on the tip line.",
            "Word is he got banned from three diners in one weekend for trying to pay with expired Burger King coupons and pocket ash.",
        ],
        "accolade": [
            "Scored big this week — too bad he celebrated by tipping 6% at the bar and bumming a lighter off a stranger.",
            "Rumor has it he bought himself a $3.50 pack of mystery-brand smokes after this W and argued with the clerk over two cents of sales tax.",
            "Sources confirm he tried to negotiate a 20% discount on league dues because he 'doesn't use all the tabs on the website.'",
            "Allegedly puts up big fantasy numbers solely because he refuses to spend a single dollar on anything in real life.",
        ],
    },
    "itsscottinhere": {
        "shame": [
            "Plunged straight into the 'sad' half of his sometimes-funny, sometimes-sad personality — currently staring dramatically at rain on a window.",
            "Allegedly locked himself in a dark closet listening to Adele on repeat for four hours after his WR2 dropped a slant route.",
            "Sources confirm he left a 1-star review on the Weather Channel app calling Sunday 'emotionally abusive.'",
            "Word in the chat is he got kicked out of a Petco for trauma-dumping about his fantasy lineup to a parakeet.",
        ],
        "accolade": [
            "Actually landed on the 'funny' side of the emotional roller coaster this week — soak it in before Tuesday's existential spiral.",
            "Rumor has it he wept openly at an Applebee's after this W and forced the busboy to look at his 2013 championship screenshot.",
            "Sources say he drafts two texts every Sunday morning: one stand-up comedy set and one bleak Victorian goodbye letter.",
            "Allegedly celebrated this win by laughing maniacally for 90 seconds and then immediately getting sad about a commercial.",
        ],
    },
    "teamchatfield": {
        "shame": [
            "Seven cold ones deep and nine hours into a video game binge — didn't even realize his starters were getting cooked.",
            "Allegedly spiked two Xbox controllers into the drywall and emailed Sleeper support blaming this loss on 'controller drift.'",
            "Sources confirm he tried to pause a live CBS broadcast with his TV remote so he could grab another beer and swap his FLEX.",
            "Word is he got muted in a Call of Duty lobby by a 10-year-old while arguing about which song to put on the queue.",
        ],
        "accolade": [
            "Controller in one hand, cold drink in the other, actually picked a good song for once — stumbled straight into a W.",
            "Rumor has it he celebrates every fantasy win by drinking warm IPAs out of his 2024 trophy and yelling at teenagers on Xbox Live.",
            "Sources say he skipped a family reunion claiming he was 'breaking down All-22 film' (he was playing Madden on Rookie with a 12-pack).",
            "Allegedly tried to tip his bartender with a 'sick Spotify playlist' — only half the songs were actually good.",
        ],
    },
    "reggielives": {
        "shame": [
            "Collecting historic L's on both the console and the Sleeper app — genuinely hopeless at anything with a score attached.",
            "Sources confirm he has a 0.09 K/D ratio in every shooter and once lost a 1-on-1 match to the tutorial dummy on Easy.",
            "Allegedly texted the commissioner asking where the 'beginner difficulty' slider is hidden in the Sleeper settings.",
            "Word is his PlayStation automatically dims the screen whenever he picks up the controller out of secondhand embarrassment.",
        ],
        "accolade": [
            "Shocked the entire league by winning something on a screen for once — even a blindfolded toddler eventually beats Level 1.",
            "Rumor has it he printed and framed this box score right next to the one time he finished 6th in Mario Kart on 50cc.",
            "Sources say he thought he lost this week until three people patiently explained that the bigger number wins.",
            "Allegedly celebrated this rare W by immediately jumping into an online lobby and going 0-for-24 to restore balance to the universe.",
        ],
    },
    "illsauce": {
        "shame": [
            "Waving both hands aggressively with peak East Coast Italian confidence while running a roster that belongs in a landfill.",
            "Allegedly told a joke in the group chat in 2019 that was so painfully unfunny two people threw their phones into the ocean.",
            "Sources confirm he yelled at a referee in broken Italian for 25 minutes at a sports bar before realizing it was a recorded 2017 game.",
            "Word is he got banned from a New Jersey Olive Garden for claiming the breadsticks were 'disrespecting his family' after a fantasy L.",
        ],
        "accolade": [
            "Miraculously won a fantasy game — still holds the unbroken league record of 0 funny jokes told in his entire East Coast Italian life.",
            "Rumor has it he celebrated this fluke W by telling a pizzeria cashier he's 'the Vince Lombardi of Sleeper' (dead silence).",
            "Sources say he tried to argue his nonna invented PPR scoring in Hoboken in 1973 to explain how this terrible roster won.",
            "Allegedly waved his hands so violently celebrating this win that he knocked his own marinara off the table.",
        ],
    },
}

_CLOWN_WEEKLY_ALIASES: dict[str, str] = {
    "emil sarkisov": "themightyduckman",
    "lucid truth": "teamchatfield",
    "bart gasiewski": "molbork",
    "ac money": "acthecoolest",
    "scottyblunt": "itsscottinhere",
    "jcamp3782": "jaredtc33",
}


def _get_clown_weekly_quip(
    league_id: str,
    league_name: str,
    display_name: str,
    team_name: str,
    polarity: str,
    week: int,
    roster_id: int,
    tone: str,
) -> str:
    """Return a deterministic weekly inside-joke / absurd-lie quip for Clown Football managers."""
    if tone == "chill":
        return ""
    is_clown = str(league_id or "") in CLOWN_LEAGUE_IDS or "clown" in (league_name or "").lower()
    if not is_clown:
        return ""
    d_key = (display_name or "").strip().lower()
    t_key = (team_name or "").strip().lower()
    canonical = (
        d_key if d_key in CLOWN_WEEKLY_QUIPS
        else _CLOWN_WEEKLY_ALIASES.get(d_key)
        or (t_key if t_key in CLOWN_WEEKLY_QUIPS else _CLOWN_WEEKLY_ALIASES.get(t_key))
    )
    if not canonical:
        return ""
    bucket = "accolade" if polarity == "accolade" else "shame"
    pool = CLOWN_WEEKLY_QUIPS[canonical].get(bucket) or []
    if not pool:
        return ""
    idx = (int(week) * 7 + int(roster_id) * 3) % len(pool)
    return pool[idx]


def _build_team_says_about_you(
    *,
    roster_id: int = 0,
    display_name: str,
    team_name: str,
    rank: int,
    total_teams: int,
    record_str: str,
    eff_pct: float,
    bench_lost: float,
    one_swap_losses: int,
    luck_wins: float,
    waiver_pts: float,
    archetype: dict[str, str],
    season: str,
    history: dict[str, Any] | None,
) -> str:
    """Build a funny, historically grounded 'What your fantasy team says about you' read."""
    arch_id = archetype.get("id") or "chaotic_neutral"
    season_num = int(season) if str(season or "").isdigit() else 2026
    variant_seed = abs(int(roster_id) + sum(ord(ch) for ch in (display_name or "")))

    # Sentence 1: Historical context (when available for Clown Football for Clowns)
    hist_sentence = ""
    if history is not None:
        titles = [y for y in (history.get("titles") or []) if y < season_num]
        runner_ups = [y for y in (history.get("runner_ups") or []) if y < season_num]
        if history.get("custom_hist") and (not history.get("titles") or titles):
            last_title = max(titles) if titles else 0
            drought = (season_num - last_title) if last_title else 0
            yrs = " & ".join(str(y) for y in titles)
            hist_sentence = history["custom_hist"].format(
                last_title=last_title,
                drought=drought,
                titles_len=len(titles),
                yrs=yrs,
                rank=rank,
                record_str=record_str,
            )
        elif titles:
            last_title = max(titles)
            drought = season_num - last_title
            if drought == 1:
                if rank <= 3:
                    hist_sentence = (
                        f"Fresh off hoisting the {last_title} trophy, you're refusing to give the plaque back without a fight at #{rank}."
                    )
                else:
                    hist_sentence = (
                        f"Fresh off winning the {last_title} title, sitting at #{rank} ({record_str}) has 'championship hangover' written all over it."
                    )
            elif len(titles) >= 2:
                yrs = " & ".join(str(y) for y in titles)
                multi_champ_variants = [
                    f"A {len(titles)}x league champion ({yrs}) who hasn't touched the trophy in {drought} years — you're still living off dynasty clout in the group chat.",
                    f"With {len(titles)} rings ({yrs}) already on the plaque, you treat the regular season like a warm-up until December panic kicks in.",
                    f"Two-time champ ({yrs}) energy means you act unbothered at #{rank} ({record_str}), even though it's been {drought} years since your last parade.",
                ]
                hist_sentence = multi_champ_variants[variant_seed % len(multi_champ_variants)]
            else:
                if drought >= 6:
                    long_drought_variants = [
                        f"Still flexing that {last_title} ring {drought} years later like a vintage collector's item, you're sitting at #{rank} ({record_str}) trying to prove it wasn't a one-hit wonder.",
                        f"It's been {drought} long years since your {last_title} title, yet you're back at #{rank} ({record_str}) acting like the trophy never left your living room.",
                        f"That {last_title} championship is old enough to be in elementary school ({drought} years ago), and #{rank} ({record_str}) is your latest bid to renew the lease.",
                    ]
                    hist_sentence = long_drought_variants[variant_seed % len(long_drought_variants)]
                else:
                    hist_sentence = (
                        f"Only {drought} year{'s' if drought != 1 else ''} removed from your {last_title} championship, you're reminding everyone how thin the line is between genius and chaos."
                    )
        elif runner_ups:
            last_ru = max(runner_ups)
            hist_sentence = (
                f"Still carrying the scars of that {last_ru} finals loss, you're chasing your first engraving on the trophy with a chip the size of a bowling ball."
            )
        else:
            if rank <= 4:
                ringless_contender_variants = [
                    f"Still hunting for your first ring on the trophy plaque, sitting at #{rank} ({record_str}) is your loudest bid yet to finally crash the champions club.",
                    f"Zero engravings on the plaque so far, but a #{rank} ({record_str}) run has the former champs nervously checking the playoff bracket.",
                    f"You've watched everyone else take turns with the trophy — #{rank} ({record_str}) feels like the year you finally stop being a spectator.",
                ]
                hist_sentence = ringless_contender_variants[variant_seed % len(ringless_contender_variants)]
            else:
                ringless_grind_variants = [
                    f"Still waiting to get your name anywhere near the championship plaque, and a {record_str} campaign isn't exactly speeding up the engraving.",
                    f"The trophy engraver still doesn't know how to spell your name, and sitting at #{rank} ({record_str}) keeps that streak alive.",
                    f"Zero rings in the league cabinet so far — #{rank} ({record_str}) is basically another year of paying dues to fund someone else's parade.",
                    f"Still ringless in Clown Football history, and #{rank} ({record_str}) has you firmly in 'maybe next year' territory.",
                ]
                hist_sentence = ringless_grind_variants[variant_seed % len(ringless_grind_variants)]

    # Sentence 2: Funny archetype + team personality punchline
    team_label = (team_name or display_name).strip()
    punchlines: dict[str, str] = {
        "juggernaut": (
            f"Running '{team_label}' at {eff_pct:.1f}% efficiency means you're the person who brings a spreadsheet to a casual pizza night — and somehow still wins the argument."
        ),
        "lucky_fraud": (
            f"Riding {luck_wins:+.2f} schedule welfare with '{team_label}' proves you're a total fraud — winning Monopoly purely off Chance cards and bragging like it took a brain."
        ),
        "cursed_contender": (
            f"Coaching '{team_label}' through {luck_wins:+.2f} schedule luck says you could do everything right and the fantasy gods would still find a new way to ruin your Sunday."
        ),
        "self_saboteur": (
            f"Pissing away {bench_lost:.1f} points on the bench ({one_swap_losses} one-swap loss{'es' if one_swap_losses != 1 else ''}) proves your biggest enemy isn't your opponents — it's your own thumbs at 9:58 AM."
        ),
        "waiver_shark": (
            f"Squeezing {waiver_pts:.1f} starter points off the waiver wire means you're refreshing Sleeper at 3 AM on Wednesday like it's a sneaker drop."
        ),
        "lineup_surgeon": (
            f"Posting {eff_pct:.1f}% lineup efficiency with '{team_label}' says you actually read injury reports instead of vibes — terrifying behavior in this league."
        ),
        "bench_baron": (
            f"Stranding {bench_lost:.1f} points on the pine proves '{team_label}' has a better roster sitting on the bench than the bums you actually start."
        ),
        "rollercoaster": (
            f"'{team_label}' screams 'all gas, no brakes' — you're either texting trash talk by 1 PM or muting the league chat until Tuesday."
        ),
        "cardiac_kid": (
            f"Living on razor-thin wins with '{team_label}' says you thrive on Monday Night Football stat-correction anxiety and love making opponents sweat."
        ),
        "heartbreak_kid": (
            f"With '{team_label}', you were literally born to choke — always one garbage-time checkdown away from throwing your phone through drywall."
        ),
        "glass_cannon": (
            f"'{team_label}' is pure fireworks with zero defense — every matchup turns into a track meet where nobody leaves with a normal heart rate."
        ),
        "metronome": (
            f"Consistent week after week, '{team_label}' says you order the exact same thing at every restaurant and never get burned by a risky menu special."
        ),
        "tank_commander": (
            f"Steering '{team_label}' at #{rank} of {total_teams} makes you the league's favorite charity — thanks for donating your buy-in so real managers can get paid."
        ),
        "dark_horse": (
            f"Quietly stacking wins with '{team_label}' says you don't talk much in the group chat until you're suddenly ruining someone's playoff seeding."
        ),
        "paper_tiger": (
            f"'{team_label}' talks like a juggernaut and folds like a lawn chair the second a matchup actually counts — all bark, zero rings."
        ),
        "chaotic_neutral": (
            f"Calling your squad '{team_label}' while cruising at {record_str} says you treat fantasy football less like chess and more like a reality TV show you refuse to miss."
        ),
        "sunday_sniper": (
            f"Timing monster ceiling weeks with '{team_label}' ({record_str}) says you don't waste ammo — you save your biggest fireworks for the exact Sundays that break someone's spirit."
        ),
        "trench_warlord": (
            f"Dragging opponents into low-scoring mud fights with '{team_label}' ({record_str}) says you'd rather win ugly 92–89 than lose pretty 145–150."
        ),
        "closing_bell": (
            f"Running '{team_label}' at {eff_pct:.1f}% efficiency ({record_str}) says you treat Sunday like a Wall Street closing bell — calm, disciplined, and quietly collecting checks."
        ),
        "faab_arsonist": (
            f"Setting your waiver budget on fire with '{team_label}' proves you never met a Tuesday night bum you wouldn't blow $40 of FAAB on."
        ),
        "tinker_stinker": (
            f"Coupling {one_swap_losses} one-swap choke{'s' if one_swap_losses != 1 else ''} with '{team_label}' proves you swap your lineup six times Sunday morning and pick wrong with surgical precision."
        ),
        "ghost_manager": (
            f"Rolling out empty and zero-point spots with '{team_label}' makes you the league's official deadbeat — showed up for the draft and went into witness protection by October."
        ),
        "punching_bag": (
            f"Getting dogwalked by everybody's season-high with '{team_label}' ({luck_wins:+.2f} luck) means opponents circle your name on the calendar for a free confidence boost."
        ),
        "almost_famous": (
            f"Living on the razor's edge with '{team_label}' ({record_str}) says you're permanently one 11-yard checkdown away from running the entire league."
        ),
    }
    punchline = punchlines.get(arch_id, punchlines["chaotic_neutral"])

    if hist_sentence:
        return f"{hist_sentence} {punchline}"
    return punchline


def _build_manager_fallback_blurb(
    display_name: str,
    record_str: str,
    ap_str: str,
    eff_pct: float,
    bench_lost: float,
    one_swap_losses: int,
    luck_wins: float,
    archetype: dict[str, str],
    tone: str,
) -> str:
    """Deterministic personalized summary for Manager Wrapped Cards when no chat model key is set."""
    if tone == "chill":
        return (
            f"{display_name} finished {record_str} ({ap_str} All-Play) with {eff_pct:.1f}% lineup efficiency. "
            f"Left {bench_lost:.1f} points on the bench across the season ({luck_wins:+.2f} schedule luck)."
        )
    if tone == "savage":
        swap_word = "One-Swap Loss" if one_swap_losses == 1 else "One-Swap Losses"
        swap_line = (
            f" Somehow coughed up {one_swap_losses} {swap_word} too."
            if one_swap_losses > 0
            else ""
        )
        return (
            f"{display_name} earned \"{archetype['title']}\" after going {record_str} ({ap_str} All-Play, {luck_wins:+.2f} luck). "
            f"Stranded {bench_lost:.1f} points on the bench at {eff_pct:.1f}% efficiency.{swap_line}"
        )
    swap_word = "One-Swap Loss" if one_swap_losses == 1 else "One-Swap Losses"
    swap_line = (
        f" Including {one_swap_losses} {swap_word} left on the table."
        if one_swap_losses > 0
        else ""
    )
    return (
        f"{display_name} posted a {record_str} record ({ap_str} All-Play) at {eff_pct:.1f}% efficiency, "
        f"leaving {bench_lost:.1f} points on the bench ({luck_wins:+.2f} luck).{swap_line}"
    )


def _format_blurb(
    award_key: str,
    tone: str,
    manager: str,
    receipt: str,
    metric_value: float,
    season_count: int,
    streak: int,
) -> str:
    """Generate a concise, strictly grounded 1–2 sentence blurb in the requested tone."""
    repeat_note = (
        f" That's {season_count}x on the season." if season_count >= 2 else ""
    )
    streak_note = f" ({streak} weeks straight!)" if streak >= 2 else ""

    if award_key == "one_swap_loss":
        if tone == "chill":
            return f"{manager} came up just short — a single bench swap would have flipped the week ({receipt}).{repeat_note}{streak_note}"
        if tone == "savage":
            return f"{manager} coached themselves straight into an L ({receipt}).{repeat_note}{streak_note} Auto-set would have embarrassed them."
        return f"{manager} literally threw a free W in the trash with one brain-dead start/sit call: {receipt}.{repeat_note}{streak_note}"

    if award_key == "optimal_gap_leader":
        if tone == "chill":
            return f"{manager} left {metric_value:.2f} points on the bench this week — plenty of firepower waiting in reserve.{repeat_note}{streak_note}"
        if tone == "savage":
            return f"{manager} stranded {metric_value:.2f} points on the pine ({receipt}).{repeat_note}{streak_note} Hand the team over to a coin flip."
        return f"{manager} pissed away {metric_value:.2f} bench points ({receipt}).{repeat_note}{streak_note} Their bench would beat their starters."

    if award_key == "lowest_scorer":
        if tone == "chill":
            return f"Tough week for {manager} with {metric_value:.2f} points — nowhere to go but up.{repeat_note}{streak_note}"
        if tone == "savage":
            return f"{manager} dropped an embarrassing league-worst {metric_value:.2f} points ({receipt}).{repeat_note}{streak_note} Request a refund on your league dues."
        return f"{manager} put up a pathetic league-worst {metric_value:.2f} points ({receipt}).{repeat_note}{streak_note} Even bye weeks put up a better fight."

    if award_key == "ugly_win":
        if tone == "chill":
            return f"{manager} grinded out a win with {metric_value:.2f} points — sometimes surviving is enough.{repeat_note}"
        if tone == "savage":
            return f"{manager} committed daylight robbery, winning with just {metric_value:.2f} points ({receipt}).{repeat_note} Absolute Mickey Mouse win."
        return f"{manager} stole a disgusting, undeserved W on {metric_value:.2f} points ({receipt}).{repeat_note} Pure schedule welfare."

    if award_key == "asleep_at_the_wheel":
        if tone == "chill":
            return f"{manager} ran into a zero-point lineup spot ({receipt}).{repeat_note}"
        if tone == "savage":
            return f"{manager} left a dead body in the starting lineup ({receipt}).{repeat_note} Might as well hand the league free wins."
        return f"{manager} rolled out a literal goose egg ({receipt}).{repeat_note} Do they even know what day Sunday is?"

    if award_key == "faab_burn":
        if tone == "chill":
            return f"{manager} spent ${int(metric_value)} FAAB for a quiet debut ({receipt}).{repeat_note}"
        if tone == "savage":
            return f"{manager} flushed ${int(metric_value)} of FAAB straight down the toilet ({receipt}).{repeat_note} Hang that receipt in the Hall of Shame."
        return f"{manager} lit ${int(metric_value)} FAAB on fire for {receipt}.{repeat_note} Financial literacy in absolute shambles."

    if award_key == "schedule_victim":
        if tone == "chill":
            return f"Brutal schedule draw for {manager}: {receipt} and still took the L.{repeat_note}{streak_note}"
        if tone == "savage":
            return f"Fantasy gods hate {manager} — {receipt} and somehow still walked away 0-1 on the week.{repeat_note}{streak_note}"
        return f"Peak bad beat for {manager}: {receipt}, yet still walked out holding an L.{repeat_note}{streak_note}"

    if award_key == "heartbreaker":
        if tone == "chill":
            return f"{manager} lost by a razor-thin {metric_value:.2f} points ({receipt}).{repeat_note}"
        if tone == "savage":
            return f"{manager} got their soul snatched by {metric_value:.2f} points ({receipt}).{repeat_note} One stat correction away from a meltdown."
        return f"{manager} choked away a {metric_value:.2f}-point heartbreaker ({receipt}).{repeat_note}"

    if award_key == "top_scorer":
        return f"{manager} dogwalked the entire league with {metric_value:.2f} points ({receipt}).{repeat_note}{streak_note}"
    if award_key == "optimal_coach":
        return f"{manager} hit {metric_value:.1f}% lineup efficiency ({receipt}).{repeat_note}{streak_note}"
    if award_key == "clutch_win":
        return f"{manager} survived by {metric_value:.2f} points in the tightest finish of the week ({receipt}).{repeat_note}"
    if award_key == "waiver_gem":
        return f"{manager} robbed the waiver wire blind with {receipt}.{repeat_note}"
    if award_key == "one_man_army":
        if tone == "chill":
            return f"Monster carry job for {manager} — {receipt}.{repeat_note}"
        if tone == "savage":
            return f"{manager}'s entire bum roster rode shotgun while one player did all the work: {receipt}.{repeat_note}"
        return f"One player dragged {manager}'s sorry roster across the finish line: {receipt}.{repeat_note}"
    if award_key == "blowout_artist":
        if tone == "chill":
            return f"Dominant week from {manager} — {receipt}.{repeat_note}{streak_note}"
        if tone == "savage":
            return f"{manager} turned their matchup into a crime scene ({receipt}).{repeat_note}{streak_note} Somebody check on their opponent."
        return f"{manager} committed a public execution: {receipt}.{repeat_note}{streak_note} Call the mercy rule."
    if award_key == "bench_explosion":
        if tone == "chill":
            return f"Painful bench call for {manager} — {receipt}.{repeat_note}"
        if tone == "savage":
            return f"{manager} left a full-blown nuclear eruption rotting on the bench ({receipt}).{repeat_note} Fire the coach into the sun."
        return f"{manager} watched a generational eruption rot on the bench: {receipt}.{repeat_note} Fire the head coach immediately."
    if award_key == "bust_of_the_week":
        if tone == "chill":
            return f"Rough Sunday across the lineup for {manager}: {receipt}.{repeat_note}"
        if tone == "savage":
            return f"{manager}'s entire starting lineup pulled a disappearing act ({receipt}).{repeat_note} Pack it up until next August."
        return f"{manager}'s starters collectively shit the bed: {receipt}.{repeat_note} Not a single pulse on that roster."
    if award_key == "wasted_masterpiece":
        if tone == "chill":
            return f"Brutal waste of a huge performance for {manager}: {receipt}.{repeat_note}"
        if tone == "savage":
            return f"{receipt}.{repeat_note} That player deserves an immediate trade request to a competent manager."
        return f"{manager} dragged a 30+ point monster straight into an L: {receipt}.{repeat_note} Absolute roster malpractice."
    if award_key == "shootout_casualty":
        if tone == "chill":
            return f"Wild offensive track meet for {manager} — {receipt}.{repeat_note}"
        if tone == "savage":
            return f"{manager} brought a cannon to a gunfight and still got sent home in a bodybag ({receipt}).{repeat_note}"
        return f"Brutal track-meet loss for {manager}: {receipt}.{repeat_note} All those points just to hold an L."

    return f"{manager}: {receipt}."


def _build_weekly_verdict_card(
    rid: int,
    team_info: dict[str, Any],
    row: dict[str, Any] | None,
    week_rows: dict[int, dict[str, Any]],
    team_acc: dict[int, dict[str, Any]],
    week_median: float,
    tone: str,
) -> dict[str, Any]:
    """Build a grounded weekly profile card for a manager who earned no headline award that week."""
    manager = team_info["display_name"]

    if row is None or (row.get("margin") is None and float(row.get("actual") or 0.0) == 0.0):
        meta = WEEKLY_VERDICT_CATALOG["bye_week_rest"]
        receipt = "No active matchup scheduled this week (bye / bracket off-week)"
        blurb = (
            f"{manager} enjoyed a stress-free Sunday on the couch with no matchup on the slate."
            if tone != "savage"
            else f"{manager} spent Sunday watching RedZone stress-free — the only way to avoid a coaching blunder."
        )
        return {
            "award_key": "bye_week_rest",
            "polarity": meta["polarity"],
            "badge_title": meta["badge_title"],
            "emoji": meta["emoji"],
            "roster_id": rid,
            "team_name": team_info["team_name"],
            "display_name": manager,
            "avatar_url": team_info["avatar_url"],
            "badges": [],
            "stat_pills": ["Bye / Off-Week"],
            "receipt": receipt,
            "blurb": blurb,
            "also_earned": [],
            "is_headline_award": False,
            "weekly_points": 0.0,
        }

    actual = float(row.get("actual") or 0.0)
    eff = float(row.get("eff") or 0.0)
    bench_lost = float(row.get("bench_lost") or 0.0)
    ap_w = int(row.get("ap_wins") or 0)
    ap_l = int(row.get("ap_losses") or 0)
    ap_pct = float(row.get("ap_pct") or 0.0)
    margin = row.get("margin")
    opp_rid = row.get("opp_rid")
    opp_name = team_acc[opp_rid]["display_name"] if opp_rid in team_acc else "Opponent"
    opp_pts = float(week_rows[opp_rid]["actual"]) if opp_rid in week_rows else 0.0
    dud_swap = row.get("dud_swap")
    top_starter = row.get("top_starter")
    dud_starters = row.get("dud_starters") or []

    if margin is None:
        verdict_key = "bye_week_rest"
        receipt = f"Posted {actual:.2f} pts on a playoff bye ({eff:.1f}% efficiency, {ap_w}-{ap_l} All-Play)"
        stat_pills = [f"{actual:.2f} pts", f"{ap_w}-{ap_l} All-Play", f"{eff:.1f}% eff"]
        blurb = f"{manager} put up {actual:.2f} points while resting on a bye week ({eff:.1f}% lineup efficiency)."
    elif margin > 0:
        if bench_lost >= 18.0 and eff < 85.0:
            verdict_key = "left_points_win"
            swap_txt = f" ({dud_swap['receipt']})" if dud_swap else ""
            receipt = f"Beat {opp_name} {actual:.2f}–{opp_pts:.2f} despite leaving {bench_lost:.1f} pts on the bench{swap_txt}"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"-{bench_lost:.1f} bench pts"]
            if tone == "chill":
                blurb = f"{manager} still got the W over {opp_name} even with {bench_lost:.1f} points sitting on the bench."
            elif tone == "savage":
                blurb = f"{manager} tried their absolute hardest to choke this away ({eff:.1f}% eff, {bench_lost:.1f} bench pts) and still beat {opp_name}."
            else:
                blurb = f"{manager} failed upwards — pissed away {bench_lost:.1f} bench points and still stumbled past {opp_name}."
        elif margin >= 20.0:
            verdict_key = "blowout_win"
            receipt = f"Crushed {opp_name} {actual:.2f}–{opp_pts:.2f} (+{margin:.2f} pts, {ap_w}-{ap_l} All-Play)"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{ap_w}-{ap_l} All-Play"]
            if tone == "chill":
                blurb = f"{manager} rolled past {opp_name} by {margin:.1f} points — never even got sweaty."
            elif tone == "savage":
                blurb = f"{manager} put belt to ass on {opp_name} (+{margin:.1f} pts). Not even close."
            else:
                blurb = f"{manager} took {opp_name} behind the woodshed by {margin:.1f} points on {actual:.2f} total."
        elif actual >= week_median and opp_pts >= week_median and margin < 15.0:
            verdict_key = "shootout_survivor"
            receipt = f"Outgunned {opp_name} {actual:.2f}–{opp_pts:.2f} in a {actual + opp_pts:.1f}-pt shootout"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{actual + opp_pts:.1f} combined"]
            if tone == "chill":
                blurb = f"Entertaining track meet for {manager}, edging {opp_name} {actual:.2f}–{opp_pts:.2f}."
            elif tone == "savage":
                blurb = f"Both teams emptied the clip, and {manager} left {opp_name} face-down (+{margin:.1f})."
            else:
                blurb = f"{manager} outgunned {opp_name} in a high-scoring shootout ({actual:.2f}–{opp_pts:.2f})."
        elif top_starter and top_starter["pts"] >= 25.0 and top_starter["share"] >= 0.24:
            verdict_key = "star_powered_win"
            receipt = (
                f"{top_starter['name']} ({top_starter['pts']:.2f} pts, {top_starter['share'] * 100:.0f}%) "
                f"powered {actual:.2f}–{opp_pts:.2f} win over {opp_name}"
            )
            stat_pills = [f"{actual:.2f} pts", f"{top_starter['name']} {top_starter['pts']:.1f}", f"W by +{margin:.1f}"]
            if tone == "chill":
                blurb = f"{top_starter['name']} led the charge with {top_starter['pts']:.1f} points as {manager} beat {opp_name}."
            elif tone == "savage":
                blurb = f"{manager}'s whole bum roster got carried like a toddler by {top_starter['name']} ({top_starter['pts']:.1f} pts) past {opp_name}."
            else:
                blurb = f"{top_starter['name']} ({top_starter['pts']:.1f} pts) carried {manager}'s mid roster on their back past {opp_name}."
        elif actual < week_median and opp_pts < week_median:
            verdict_key = "mud_fight_win"
            receipt = f"Won a {actual:.2f}–{opp_pts:.2f} rock fight vs {opp_name} (median {week_median:.2f})"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{ap_w}-{ap_l} All-Play"]
            if tone == "chill":
                blurb = f"Low-scoring grind for {manager}, pulling out a {actual:.2f}–{opp_pts:.2f} win over {opp_name}."
            elif tone == "savage":
                blurb = f"Nobody deserved to win this {actual:.2f}–{opp_pts:.2f} eyesore, yet {manager} somehow crawled over {opp_name}."
            else:
                blurb = f"Two bad teams fighting in a trash can: {manager} somehow escaped {opp_name} {actual:.2f}–{opp_pts:.2f}."
        elif actual >= week_median and top_starter and top_starter["share"] <= 0.22:
            verdict_key = "balanced_attack"
            receipt = f"Beat {opp_name} {actual:.2f}–{opp_pts:.2f} with balanced scoring (top starter {top_starter['share'] * 100:.0f}%)"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{eff:.1f}% eff"]
            if tone == "chill":
                blurb = f"Total team effort from {manager} — every slot pitched in to beat {opp_name} ({actual:.2f} pts)."
            elif tone == "savage":
                blurb = f"Zero hero ball needed: {manager}'s entire starting lineup calmly dismantled {opp_name}."
            else:
                blurb = f"{manager} rode balanced depth across the board to handle {opp_name} {actual:.2f}–{opp_pts:.2f}."
        elif eff >= 90.0 or actual >= week_median:
            verdict_key = "sharp_win"
            receipt = f"Beat {opp_name} {actual:.2f}–{opp_pts:.2f} at {eff:.1f}% efficiency ({ap_w}-{ap_l} All-Play)"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{eff:.1f}% eff"]
            if tone == "chill":
                blurb = f"Clean, businesslike win for {manager} — {actual:.2f} points at {eff:.1f}% efficiency."
            elif tone == "savage":
                blurb = f"{manager} actually set a competent lineup ({eff:.1f}% eff) and sent {opp_name} packing."
            else:
                blurb = f"{manager} handled business against {opp_name} ({actual:.2f} pts, {eff:.1f}% efficiency)."
        else:
            verdict_key = "solid_win"
            extra = f", left {bench_lost:.1f} on bench" if bench_lost >= 10.0 else ""
            receipt = f"Defeated {opp_name} {actual:.2f}–{opp_pts:.2f} ({ap_w}-{ap_l} All-Play{extra})"
            stat_pills = [f"{actual:.2f} pts", f"W by +{margin:.1f}", f"{ap_w}-{ap_l} All-Play"]
            if tone == "chill":
                blurb = f"{manager} banked a {margin:.1f}-point win over {opp_name} — a W is a W."
            elif tone == "savage":
                blurb = f"Nothing impressive from {manager} ({actual:.2f} pts), just barely less pathetic than {opp_name}."
            else:
                blurb = f"Nothing to brag about from {manager} ({actual:.2f} pts), just barely enough to put away {opp_name}."
    elif margin == 0:
        verdict_key = "tough_draw"
        receipt = f"Tied {opp_name} {actual:.2f}–{opp_pts:.2f} ({ap_w}-{ap_l} All-Play)"
        stat_pills = [f"{actual:.2f} pts", "Tie", f"{ap_w}-{ap_l} All-Play"]
        blurb = f"{manager} deadlocked with {opp_name} at {actual:.2f} points apiece."
    else:
        loss_margin = abs(margin)
        if opp_pts >= week_median + 20.0:
            verdict_key = "opponent_popoff"
            receipt = f"Ran straight into {opp_name}'s {opp_pts:.2f} (+{opp_pts - week_median:.1f} above median) with {actual:.2f}"
            stat_pills = [f"{actual:.2f} pts", f"Opp {opp_pts:.1f}", f"L by {loss_margin:.1f}"]
            if tone == "chill":
                blurb = f"Not much {manager} could do — {opp_name} went nuclear for {opp_pts:.2f} points."
            elif tone == "savage":
                blurb = f"{manager} wandered straight into a woodchipper as {opp_name} dropped {opp_pts:.2f} straight on their forehead."
            else:
                blurb = f"{manager} walked straight into a crime scene — {opp_name} detonated for {opp_pts:.2f} on their head."
        elif actual >= week_median or ap_pct >= 45.0:
            verdict_key = "tough_draw"
            receipt = f"Scored {actual:.2f} ({ap_w}-{ap_l} All-Play), ran into {opp_name}'s {opp_pts:.2f}"
            stat_pills = [f"{actual:.2f} pts", f"L by {loss_margin:.1f}", f"{ap_w}-{ap_l} All-Play"]
            if tone == "chill":
                blurb = f"Tough luck for {manager} — {actual:.2f} points beats plenty of teams, just not {opp_name} this week."
            elif tone == "savage":
                blurb = f"{manager} dropped a solid {actual:.2f} and still got mugged by {opp_name}'s {opp_pts:.2f}."
            else:
                blurb = f"Wrong week to face {opp_name}: {manager} posted {actual:.2f} ({ap_w}-{ap_l} All-Play) and still took the L."
        elif loss_margin <= 12.0:
            verdict_key = "close_call_loss"
            receipt = f"Fell just short {actual:.2f}–{opp_pts:.2f} to {opp_name} (-{loss_margin:.2f} pts, {eff:.1f}% eff)"
            stat_pills = [f"{actual:.2f} pts", f"L by {loss_margin:.1f}", f"{eff:.1f}% eff"]
            if tone == "chill":
                blurb = f"Close one for {manager} — just {loss_margin:.1f} points shy of catching {opp_name}."
            elif tone == "savage":
                blurb = f"{manager} stayed just close enough to {opp_name} (-{loss_margin:.1f} pts) to make Sunday night hurt extra. Almost counts for nothing."
            else:
                blurb = f"Almost doesn't count in the standings: {manager} came up {loss_margin:.1f} points short against {opp_name}."
        elif bench_lost >= 12.0 and dud_swap:
            verdict_key = "bench_regret"
            receipt = f"{dud_swap['receipt']} in {actual:.2f}–{opp_pts:.2f} loss to {opp_name}"
            stat_pills = [f"{actual:.2f} pts", f"-{bench_lost:.1f} bench pts", f"{eff:.1f}% eff"]
            if tone == "chill":
                blurb = f"{manager} came up short against {opp_name} with {bench_lost:.1f} points waiting on the bench."
            elif tone == "savage":
                blurb = f"{manager} outcoached themselves into a {loss_margin:.1f}-point L while stranding {bench_lost:.1f} points on the pine ({eff:.1f}% eff)."
            else:
                blurb = f"{manager} left {bench_lost:.1f} points rotting on the bench and still acted surprised losing to {opp_name}."
        elif len(dud_starters) >= 2:
            verdict_key = "no_show_offense"
            dud_names = ", ".join(f"{d['name']} ({d['pts']:.1f})" for d in dud_starters[:2])
            receipt = f"{len(dud_starters)} skill starters under 6 pts ({dud_names}) in loss to {opp_name}"
            stat_pills = [f"{actual:.2f} pts", f"{len(dud_starters)} dud starters", f"L by {loss_margin:.1f}"]
            if tone == "chill":
                blurb = f"Too many quiet stat lines for {manager} — {dud_names} couldn't get rolling vs {opp_name}."
            elif tone == "savage":
                blurb = f"Half of {manager}'s starting lineup just went out there for light cardio ({dud_names}). Embarrassing."
            else:
                blurb = f"{manager}'s starters ran wind sprints all Sunday against {opp_name}: {dud_names} gave them nothing."
        elif loss_margin >= 25.0:
            verdict_key = "blowout_loss"
            receipt = f"Fell {actual:.2f}–{opp_pts:.2f} to {opp_name} (-{loss_margin:.2f} pts, {ap_w}-{ap_l} All-Play)"
            stat_pills = [f"{actual:.2f} pts", f"L by {loss_margin:.1f}", f"{ap_w}-{ap_l} All-Play"]
            if tone == "chill":
                blurb = f"One to flush for {manager} — {opp_name} pulled away early by {loss_margin:.1f} points."
            elif tone == "savage":
                blurb = f"{manager} got stuffed in a bodybag by {opp_name} (-{loss_margin:.1f} pts). Delete the app."
            else:
                blurb = f"{manager} got stuffed in a locker by {opp_name}, losing by {loss_margin:.1f} points on a pathetic {actual:.2f}."
        else:
            verdict_key = "cold_week"
            receipt = f"Lost {actual:.2f}–{opp_pts:.2f} to {opp_name} ({ap_w}-{ap_l} All-Play, {eff:.1f}% eff)"
            stat_pills = [f"{actual:.2f} pts", f"L by {loss_margin:.1f}", f"{eff:.1f}% eff"]
            if tone == "chill":
                blurb = f"Quiet Sunday for {manager} at {actual:.2f} points — tough to keep pace with {opp_name}."
            elif tone == "savage":
                blurb = f"{manager}'s bum roster never got off the bus ({actual:.2f} pts, {ap_w}-{ap_l} All-Play) in a soft loss to {opp_name}."
            else:
                blurb = f"{manager}'s offense never got off the bus: a lifeless {actual:.2f} points in a soft loss to {opp_name}."

    meta = WEEKLY_VERDICT_CATALOG[verdict_key]
    return {
        "award_key": verdict_key,
        "polarity": meta["polarity"],
        "badge_title": meta["badge_title"],
        "emoji": meta["emoji"],
        "roster_id": rid,
        "team_name": team_info["team_name"],
        "display_name": manager,
        "avatar_url": team_info["avatar_url"],
        "badges": [],
        "stat_pills": stat_pills,
        "receipt": receipt,
        "blurb": blurb,
        "also_earned": [],
        "is_headline_award": False,
        "weekly_points": round(actual, 2),
    }


def _build_group_chat_digest(
    league_name: str,
    week: int,
    cards: list[dict[str, Any]],
    markdown: bool = True,
) -> str:
    b = "**" if markdown else ""
    it = "*" if markdown else ""
    lines = [f"📰 {b}{league_name} — WEEK {week} SHAME & ACCOLADES ({len(cards)} MANAGERS){b}", ""]
    for card in cards:
        tags = f" [{' • '.join(card['badges'])}]" if card.get("badges") else ""
        also_list = card.get("also_earned") or []
        also_txt = (
            " + " + ", ".join(f"{a['emoji']} {a['short_label']}" for a in also_list)
            if also_list
            else ""
        )
        lines.append(
            f"{card['emoji']} {b}{card['badge_title']}{b} — {b}{card['display_name']}{b} ({it}{card['team_name']}{it}){tags}{also_txt}"
        )
        if card.get("stat_pills"):
            lines.append(f"📊 {' | '.join(card['stat_pills'])}")
        lines.append(f"🧾 {card['receipt']}")
        lines.append(card["blurb"])
        lines.append("")
    return "\n".join(lines).strip()


def _active_streaks(
    entries: list[dict[str, Any]],
    latest_week: int,
) -> dict[tuple[int, str], int]:
    """Compute active consecutive-week streaks ending at latest_week (length >= 2)."""
    weeks_by_pair: dict[tuple[int, str], set[int]] = defaultdict(set)
    for item in entries:
        weeks_by_pair[(int(item["roster_id"]), str(item["award_key"]))].add(int(item["week"]))

    streaks: dict[tuple[int, str], int] = {}
    for pair, wks in weeks_by_pair.items():
        run = 0
        cursor = latest_week
        while cursor in wks:
            run += 1
            cursor -= 1
        if run >= 2:
            streaks[pair] = run
    return streaks


def compute_season_wrapped(
    league_summary: dict[str, Any],
    standings: list[dict[str, Any]],
    weekly_data: dict[int, list[dict[str, Any]]],
    roster_positions: list[str],
    players_map: dict[str, dict[str, Any]],
    teams_by_roster: dict[int, dict[str, Any]],
    completed_weeks: int,
    weekly_transactions: dict[int, list[dict[str, Any]]] | None = None,
    tone: str = "roast",
) -> dict[str, Any]:
    """Compute weekly Shame & Accolades ledger entries, Season Wrapped slides, and Manager Cards."""
    safe_tone = tone if tone in VALID_TONES else "roast"
    league_name = league_summary.get("name") or "Fantasy League"
    season = str(league_summary.get("season") or "")
    regular_season_weeks = max(1, int(league_summary.get("playoff_week_start") or 15) - 1)

    team_acc: dict[int, dict[str, Any]] = {}
    for t in standings:
        rid = t.get("roster_id")
        if rid is None:
            continue
        rid = int(rid)
        games = int(t.get("wins") or 0) + int(t.get("losses") or 0) + int(t.get("ties") or 0)
        actual_win_pct = (
            ((int(t.get("wins") or 0) + 0.5 * int(t.get("ties") or 0)) / games) * 100.0
            if games > 0
            else 0.0
        )
        team_acc[rid] = {
            "roster_id": rid,
            "team_name": t.get("team_name") or f"Team {rid}",
            "display_name": t.get("display_name") or t.get("team_name") or f"Team {rid}",
            "avatar_url": t.get("avatar_url"),
            "rank": t.get("rank") or 99,
            "wins": int(t.get("wins") or 0),
            "losses": int(t.get("losses") or 0),
            "ties": int(t.get("ties") or 0),
            "actual_win_pct": round(actual_win_pct, 1),
            "actual_points": 0.0,
            "fpts_against": 0.0,
            "optimal_points": 0.0,
            "bench_points_lost": 0.0,
            "all_play_wins": 0.0,
            "all_play_losses": 0.0,
            "all_play_ties": 0.0,
            "best_week": None,
            "worst_week": None,
            "best_clutch_win": None,
            "worst_heartbreaker": None,
            "worst_start_mistake": None,
            "one_swap_losses": 0,
            "clutch_wins": 0,
            "clutch_losses": 0,
            "ugly_wins": 0,
            "schedule_victims": 0,
            "zero_starts": 0,
            "faab_burned_total": 0,
            "worst_faab_burn": None,
            "best_waiver_pickup": None,
            "waiver_starter_points": 0.0,
        }

    # Index completed waiver/FA transactions by week if available
    waivers_by_week: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if weekly_transactions:
        for wk, txs in weekly_transactions.items():
            for tx in txs or []:
                if isinstance(tx, dict) and tx.get("status") == "complete" and tx.get("type") in ("waiver", "free_agent"):
                    waivers_by_week[int(wk)].append(tx)

        best_pickups = compute_best_pickups(weekly_transactions, weekly_data, players_map, teams_by_roster)
        for p in best_pickups:
            rid = p.get("roster_id")
            if rid not in team_acc:
                continue
            team_acc[rid]["waiver_starter_points"] = round(
                team_acc[rid]["waiver_starter_points"] + float(p.get("starter_points") or 0.0), 2
            )
            cur_best = team_acc[rid]["best_waiver_pickup"]
            if cur_best is None or (p.get("starter_points") or 0.0) > (cur_best.get("starter_points") or 0.0):
                team_acc[rid]["best_waiver_pickup"] = p

    ledger_entries: list[dict[str, Any]] = []
    weekly_raw_items: dict[int, list[dict[str, Any]]] = {}
    weekly_rows_by_week: dict[int, dict[int, dict[str, Any]]] = {}
    weekly_medians: dict[int, float] = {}

    for week in range(1, completed_weeks + 1):
        entries = weekly_data.get(week, [])
        week_rows: dict[int, dict[str, Any]] = {}
        by_matchup: dict[int, list[int]] = defaultdict(list)

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rid = entry.get("roster_id")
            if rid is None or int(rid) not in team_acc:
                continue
            rid = int(rid)
            players_points = entry.get("players_points") or {}
            starters = [str(pid) for pid in (entry.get("starters") or []) if pid and pid != "0"]
            actual_wk = sum(float(players_points.get(pid) or 0.0) for pid in starters)
            if actual_wk == 0.0 and entry.get("points"):
                actual_wk = float(entry.get("points") or 0.0)
            actual_wk = round(actual_wk, 2)

            optimal_wk = compute_optimal_lineup_points(roster_positions, players_points, players_map)
            if optimal_wk < actual_wk:
                optimal_wk = actual_wk
            bench_lost = round(max(0.0, optimal_wk - actual_wk), 2)
            eff_wk = round((actual_wk / optimal_wk) * 100.0, 1) if optimal_wk > 0 else 0.0
            dud_swap = _find_best_dud_swap(roster_positions, entry, players_map)
            zeros = _find_zero_point_starters(entry, players_map) if actual_wk > 0 else []

            # Inspect top starter & sub-6pt skill duds for weekly awards and verdicts
            top_starter: dict[str, Any] | None = None
            dud_starters: list[dict[str, Any]] = []
            for spid in starters:
                s_name, s_pos = _player_meta(players_map, spid)
                s_pts = round(float(players_points.get(spid) or 0.0), 2)
                if top_starter is None or s_pts > top_starter["pts"]:
                    top_starter = {
                        "player_id": spid,
                        "name": s_name,
                        "pos": s_pos,
                        "pts": s_pts,
                        "share": round(s_pts / actual_wk, 3) if actual_wk > 0 else 0.0,
                    }
                if s_pos in SKILL_POSITIONS and s_pts < 6.0:
                    dud_starters.append({"player_id": spid, "name": s_name, "pos": s_pos, "pts": s_pts})
            dud_starters.sort(key=lambda d: d["pts"])

            week_rows[rid] = {
                "rid": rid,
                "entry": entry,
                "actual": actual_wk,
                "optimal": optimal_wk,
                "bench_lost": bench_lost,
                "eff": eff_wk,
                "dud_swap": dud_swap,
                "zeros": zeros,
                "top_starter": top_starter,
                "dud_starters": dud_starters,
                "margin": None,
                "opp_rid": None,
                "ap_wins": 0,
                "ap_losses": 0,
                "ap_pct": 0.0,
            }

            acc = team_acc[rid]
            acc["actual_points"] = round(acc["actual_points"] + actual_wk, 2)
            acc["optimal_points"] = round(acc["optimal_points"] + optimal_wk, 2)
            acc["bench_points_lost"] = round(acc["bench_points_lost"] + bench_lost, 2)
            if actual_wk > 0:
                if acc["best_week"] is None or actual_wk > acc["best_week"]["points"]:
                    acc["best_week"] = {"week": week, "points": actual_wk}
                if acc["worst_week"] is None or actual_wk < acc["worst_week"]["points"]:
                    acc["worst_week"] = {"week": week, "points": actual_wk}
            if dud_swap is not None:
                if acc["worst_start_mistake"] is None or dud_swap["swing"] > acc["worst_start_mistake"]["swing"]:
                    acc["worst_start_mistake"] = {"week": week, **dud_swap}

            mid = entry.get("matchup_id")
            if mid is not None:
                by_matchup[int(mid)].append(rid)

        if not week_rows:
            continue

        # Compute All-Play for this week
        rids_in_week = list(week_rows.keys())
        for r_a in rids_in_week:
            ap_w = ap_l = ap_t = 0
            pts_a = week_rows[r_a]["actual"]
            for r_b in rids_in_week:
                if r_a == r_b:
                    continue
                pts_b = week_rows[r_b]["actual"]
                if pts_a > pts_b:
                    ap_w += 1
                elif pts_a < pts_b:
                    ap_l += 1
                else:
                    ap_t += 1
            total_ap = ap_w + ap_l + ap_t
            week_rows[r_a]["ap_wins"] = ap_w
            week_rows[r_a]["ap_losses"] = ap_l
            week_rows[r_a]["ap_pct"] = round(((ap_w + 0.5 * ap_t) / total_ap) * 100.0, 1) if total_ap > 0 else 0.0

            acc = team_acc[r_a]
            acc["all_play_wins"] += ap_w
            acc["all_play_losses"] += ap_l
            acc["all_play_ties"] += ap_t

        # Compute matchup margins & accumulate points against
        for pair in by_matchup.values():
            if len(pair) != 2:
                continue
            r_a, r_b = pair
            margin_a = round(week_rows[r_a]["actual"] - week_rows[r_b]["actual"], 2)
            week_rows[r_a]["margin"] = margin_a
            week_rows[r_a]["opp_rid"] = r_b
            week_rows[r_b]["margin"] = -margin_a
            week_rows[r_b]["opp_rid"] = r_a
            team_acc[r_a]["fpts_against"] = round(team_acc[r_a]["fpts_against"] + week_rows[r_b]["actual"], 2)
            team_acc[r_b]["fpts_against"] = round(team_acc[r_b]["fpts_against"] + week_rows[r_a]["actual"], 2)

        week_items: list[dict[str, Any]] = []
        week_median = round(median([r["actual"] for r in week_rows.values()]), 2)

        def add_award(rid: int, award_key: str, metric_value: float, receipt: str, stat_pills: list[str], metadata: dict[str, Any] | None = None):
            meta = AWARD_CATALOG[award_key]
            t = team_acc[rid]
            entry_obj = {
                "week": week,
                "roster_id": rid,
                "team_name": t["team_name"],
                "display_name": t["display_name"],
                "avatar_url": t["avatar_url"],
                "award_key": award_key,
                "polarity": meta["polarity"],
                "badge_title": meta["badge_title"],
                "emoji": meta["emoji"],
                "short_label": meta["short_label"],
                "metric_value": round(float(metric_value), 2),
                "receipt": receipt,
                "stat_pills": stat_pills,
                "metadata": metadata or {},
            }
            ledger_entries.append(entry_obj)
            week_items.append(entry_obj)

        # 1. Top & Lowest Scorer
        positive_rows = [r for r in week_rows.values() if r["actual"] > 0]
        if positive_rows:
            top_row = max(positive_rows, key=lambda r: r["actual"])
            add_award(
                top_row["rid"],
                "top_scorer",
                top_row["actual"],
                f"Scored {top_row['actual']:.2f} pts (league median {week_median:.2f})",
                [f"{top_row['actual']:.2f} pts", f"+{top_row['actual'] - week_median:.1f} vs median"],
            )
            low_row = min(positive_rows, key=lambda r: r["actual"])
            if low_row["rid"] != top_row["rid"]:
                add_award(
                    low_row["rid"],
                    "lowest_scorer",
                    low_row["actual"],
                    f"Scored {low_row['actual']:.2f} pts (median {week_median:.2f})",
                    [f"{low_row['actual']:.2f} pts", f"-{max(0.0, week_median - low_row['actual']):.1f} vs median"],
                )

        # 2. Optimal Coach & Benchwarmer Crown
        opt_eligible = [r for r in week_rows.values() if r["optimal"] > 0 and r["eff"] >= 96.0]
        if opt_eligible:
            best_coach = max(opt_eligible, key=lambda r: (r["eff"], r["actual"]))
            add_award(
                best_coach["rid"],
                "optimal_coach",
                best_coach["eff"],
                f"{best_coach['actual']:.2f} / {best_coach['optimal']:.2f} optimal pts",
                [f"{best_coach['eff']:.1f}% efficiency", f"{best_coach['bench_lost']:.2f} left on bench"],
            )

        gap_eligible = [r for r in week_rows.values() if r["bench_lost"] >= 10.0]
        if gap_eligible:
            worst_gap = max(gap_eligible, key=lambda r: r["bench_lost"])
            dud_txt = worst_gap["dud_swap"]["receipt"] if worst_gap["dud_swap"] else f"{worst_gap['actual']:.2f} vs {worst_gap['optimal']:.2f} optimal"
            add_award(
                worst_gap["rid"],
                "optimal_gap_leader",
                worst_gap["bench_lost"],
                dud_txt,
                [f"-{worst_gap['bench_lost']:.2f} bench pts", f"{worst_gap['eff']:.1f}% efficiency"],
            )

        # 3. One-Swap Losses
        for row in week_rows.values():
            if row["margin"] is None or row["margin"] >= 0:
                continue
            swap = compute_one_swap_loss(roster_positions, row["entry"], players_map, row["margin"])
            if swap is not None:
                rid = row["rid"]
                opp_name = team_acc[row["opp_rid"]]["display_name"] if row["opp_rid"] in team_acc else "Opponent"
                team_acc[rid]["one_swap_losses"] += 1
                add_award(
                    rid,
                    "one_swap_loss",
                    swap["swing"],
                    f"{swap['receipt']} vs {opp_name}",
                    [f"Lost by {abs(row['margin']):.2f}", f"+{swap['swing']:.2f} swap swing"],
                    metadata={"loss_margin": abs(row["margin"]), **swap},
                )

        # 4. Schedule Victim, Heartbreaker, Clutch Win, Ugly Win
        losers = [r for r in week_rows.values() if r["margin"] is not None and r["margin"] < 0]
        winners = [r for r in week_rows.values() if r["margin"] is not None and r["margin"] > 0]

        victim_pool = [r for r in losers if r["ap_pct"] >= 50.0]
        if victim_pool:
            victim = max(victim_pool, key=lambda r: (r["ap_wins"], r["actual"]))
            opp_name = team_acc[victim["opp_rid"]]["display_name"] if victim["opp_rid"] in team_acc else "Opponent"
            team_acc[victim["rid"]]["schedule_victims"] += 1
            add_award(
                victim["rid"],
                "schedule_victim",
                victim["actual"],
                f"Scored {victim['actual']:.2f} ({victim['ap_wins']}-{victim['ap_losses']} All-Play), lost to {opp_name}",
                [f"{victim['actual']:.2f} pts", f"{victim['ap_wins']}-{victim['ap_losses']} All-Play"],
            )

        close_losers = [r for r in losers if abs(r["margin"]) <= 5.0]
        for r in losers:
            if abs(r["margin"]) <= 5.0:
                team_acc[r["rid"]]["clutch_losses"] += 1
                hb_cur = team_acc[r["rid"]]["worst_heartbreaker"]
                if hb_cur is None or abs(r["margin"]) < hb_cur["margin"]:
                    opp_name = team_acc[r["opp_rid"]]["display_name"] if r["opp_rid"] in team_acc else "Opponent"
                    team_acc[r["rid"]]["worst_heartbreaker"] = {"week": week, "margin": abs(r["margin"]), "opponent": opp_name}
        if close_losers:
            hb = min(close_losers, key=lambda r: abs(r["margin"]))
            opp_name = team_acc[hb["opp_rid"]]["display_name"] if hb["opp_rid"] in team_acc else "Opponent"
            add_award(
                hb["rid"],
                "heartbreaker",
                abs(hb["margin"]),
                f"Lost {hb['actual']:.2f} to {week_rows[hb['opp_rid']]['actual']:.2f} vs {opp_name}",
                [f"Lost by {abs(hb['margin']):.2f} pts"],
            )

        close_winners = [r for r in winners if r["margin"] <= 5.0]
        for r in winners:
            if r["margin"] <= 5.0:
                team_acc[r["rid"]]["clutch_wins"] += 1
                cw_cur = team_acc[r["rid"]]["best_clutch_win"]
                if cw_cur is None or r["margin"] < cw_cur["margin"]:
                    opp_name = team_acc[r["opp_rid"]]["display_name"] if r["opp_rid"] in team_acc else "Opponent"
                    team_acc[r["rid"]]["best_clutch_win"] = {"week": week, "margin": r["margin"], "opponent": opp_name}
        if close_winners:
            cw = min(close_winners, key=lambda r: r["margin"])
            opp_name = team_acc[cw["opp_rid"]]["display_name"] if cw["opp_rid"] in team_acc else "Opponent"
            add_award(
                cw["rid"],
                "clutch_win",
                cw["margin"],
                f"Edged {opp_name} {cw['actual']:.2f} to {week_rows[cw['opp_rid']]['actual']:.2f}",
                [f"Won by {cw['margin']:.2f} pts"],
            )

        fraud_pool = [r for r in winners if r["ap_pct"] <= 35.0 and r["actual"] > 0]
        if fraud_pool:
            fraud = min(fraud_pool, key=lambda r: (r["actual"], r["ap_wins"]))
            opp_name = team_acc[fraud["opp_rid"]]["display_name"] if fraud["opp_rid"] in team_acc else "Opponent"
            team_acc[fraud["rid"]]["ugly_wins"] += 1
            add_award(
                fraud["rid"],
                "ugly_win",
                fraud["actual"],
                f"Beat {opp_name} despite going {fraud['ap_wins']}-{fraud['ap_losses']} All-Play",
                [f"{fraud['actual']:.2f} pts", f"{fraud['ap_wins']}-{fraud['ap_losses']} All-Play"],
            )

        # 5. Asleep at the Wheel (0-pt skill starters / empty slots)
        for row in week_rows.values():
            if row["zeros"]:
                rid = row["rid"]
                team_acc[rid]["zero_starts"] += len(row["zeros"])
                names = ", ".join(f"{z['name']} ({z['position']})" for z in row["zeros"][:2])
                add_award(
                    rid,
                    "asleep_at_the_wheel",
                    float(len(row["zeros"])),
                    f"Started {names}",
                    [f"{len(row['zeros'])} zero-pt starter(s)"],
                )

        # 6. Waiver Gem & FAAB Burn for this week
        best_gem: dict[str, Any] | None = None
        worst_burn: dict[str, Any] | None = None
        for tx in waivers_by_week.get(week, []):
            bid = int((tx.get("settings") or {}).get("waiver_bid") or 0)
            for raw_pid, raw_rid in (tx.get("adds") or {}).items():
                if raw_rid is None or int(raw_rid) not in week_rows:
                    continue
                rid = int(raw_rid)
                pid = str(raw_pid)
                row = week_rows[rid]
                starters = {str(s) for s in (row["entry"].get("starters") or []) if s and s != "0"}
                pts = round(float((row["entry"].get("players_points") or {}).get(pid) or 0.0), 2)
                p_name, p_pos = _player_meta(players_map, pid)

                if pid in starters and pts >= 14.0:
                    if best_gem is None or pts > best_gem["pts"]:
                        best_gem = {"rid": rid, "name": p_name, "pos": p_pos, "pts": pts, "bid": bid}

                if bid >= 5 and ((pid not in starters and (row["margin"] or 0) < 0) or (pid in starters and pts < 4.0)):
                    team_acc[rid]["faab_burned_total"] += bid
                    burn_cur = team_acc[rid]["worst_faab_burn"]
                    if burn_cur is None or bid > burn_cur["bid"]:
                        team_acc[rid]["worst_faab_burn"] = {"week": week, "name": p_name, "bid": bid, "pts": pts, "started": pid in starters}
                    if worst_burn is None or bid > worst_burn["bid"]:
                        worst_burn = {"rid": rid, "name": p_name, "bid": bid, "pts": pts, "started": pid in starters}

        if best_gem is not None:
            bid_txt = f"${best_gem['bid']} FAAB" if best_gem["bid"] > 0 else "$0 FA"
            add_award(
                best_gem["rid"],
                "waiver_gem",
                best_gem["pts"],
                f"Added {best_gem['name']} ({bid_txt}) -> {best_gem['pts']:.2f} pts",
                [f"{best_gem['pts']:.2f} pts", bid_txt],
            )
        if worst_burn is not None:
            status_txt = f"scored {worst_burn['pts']:.2f}" if worst_burn["started"] else "sat on bench"
            add_award(
                worst_burn["rid"],
                "faab_burn",
                float(worst_burn["bid"]),
                f"${worst_burn['bid']} FAAB on {worst_burn['name']} ({status_txt})",
                [f"${worst_burn['bid']} burned", status_txt],
            )

        # 7. Extended Weekly Headline Awards (One-Man Army, Mercy Rule, Bench Volcano,
        #    Landmine Special, Wasted Masterpiece, Shootout Casualty)
        army_pool = [
            r for r in winners
            if r.get("top_starter")
            and r["top_starter"]["pts"] >= 32.0
            and r["top_starter"]["share"] >= 0.30
        ]
        if army_pool:
            hero = max(army_pool, key=lambda r: (r["top_starter"]["pts"], r["top_starter"]["share"]))
            ts = hero["top_starter"]
            add_award(
                hero["rid"],
                "one_man_army",
                ts["pts"],
                f"{ts['name']} ({ts['pos']}) exploded for {ts['pts']:.2f} pts ({ts['share'] * 100:.0f}% of team total)",
                [f"{ts['pts']:.2f} pts", f"{ts['share'] * 100:.0f}% of team"],
            )

        blowout_pool = [r for r in winners if r["margin"] >= 35.0]
        if blowout_pool:
            bo = max(blowout_pool, key=lambda r: r["margin"])
            opp_name = team_acc[bo["opp_rid"]]["display_name"] if bo["opp_rid"] in team_acc else "Opponent"
            opp_pts = week_rows[bo["opp_rid"]]["actual"] if bo["opp_rid"] in week_rows else 0.0
            add_award(
                bo["rid"],
                "blowout_artist",
                bo["margin"],
                f"Demolished {opp_name} {bo['actual']:.2f}–{opp_pts:.2f} (+{bo['margin']:.2f} pts)",
                [f"+{bo['margin']:.2f} margin", f"{bo['actual']:.2f} pts"],
            )

        volcano_pool = [
            r for r in week_rows.values()
            if r.get("dud_swap")
            and r["dud_swap"]["bench_points"] >= 25.0
            and r["dud_swap"]["swing"] >= 15.0
        ]
        if volcano_pool:
            volc = max(volcano_pool, key=lambda r: (r["dud_swap"]["bench_points"], r["dud_swap"]["swing"]))
            ds = volc["dud_swap"]
            add_award(
                volc["rid"],
                "bench_explosion",
                ds["bench_points"],
                f"Benched {ds['bench_name']} ({ds['bench_points']:.2f} pts) while starting {ds['starter_name']} ({ds['starter_points']:.2f})",
                [f"{ds['bench_points']:.2f} on bench", f"+{ds['swing']:.1f} missed"],
            )

        landmine_pool = [
            r for r in week_rows.values()
            if r["actual"] > 0 and len(r.get("dud_starters") or []) >= 3
        ]
        if landmine_pool:
            lm = max(
                landmine_pool,
                key=lambda r: (
                    len(r["dud_starters"]),
                    -sum(d["pts"] for d in r["dud_starters"]),
                ),
            )
            duds = lm["dud_starters"]
            names = ", ".join(f"{d['name']} ({d['pts']:.1f})" for d in duds[:3])
            add_award(
                lm["rid"],
                "bust_of_the_week",
                float(len(duds)),
                f"{len(duds)} skill starters under 6 pts: {names}",
                [f"{len(duds)} dud starters", f"{lm['actual']:.2f} team pts"],
            )

        wasted_pool = [
            r for r in losers
            if r.get("top_starter") and r["top_starter"]["pts"] >= 30.0
        ]
        if wasted_pool:
            wp = max(wasted_pool, key=lambda r: r["top_starter"]["pts"])
            ts = wp["top_starter"]
            opp_name = team_acc[wp["opp_rid"]]["display_name"] if wp["opp_rid"] in team_acc else "Opponent"
            add_award(
                wp["rid"],
                "wasted_masterpiece",
                ts["pts"],
                f"{ts['name']} ({ts['pos']}) dropped {ts['pts']:.2f} pts and still lost to {opp_name}",
                [f"{ts['pts']:.2f} pts wasted", f"L by {abs(wp['margin']):.1f}"],
            )

        shootout_pool = [
            r for r in losers
            if r["actual"] >= 120.0
            and r["opp_rid"] in week_rows
            and week_rows[r["opp_rid"]]["actual"] >= 125.0
        ]
        if shootout_pool:
            so = max(shootout_pool, key=lambda r: r["actual"] + week_rows[r["opp_rid"]]["actual"])
            opp_name = team_acc[so["opp_rid"]]["display_name"] if so["opp_rid"] in team_acc else "Opponent"
            opp_pts = week_rows[so["opp_rid"]]["actual"]
            combined = round(so["actual"] + opp_pts, 2)
            add_award(
                so["rid"],
                "shootout_casualty",
                combined,
                f"Lost a {combined:.1f}-pt barnburner {so['actual']:.2f}–{opp_pts:.2f} to {opp_name}",
                [f"{so['actual']:.2f} pts", f"{combined:.1f} combined"],
            )

        weekly_raw_items[week] = week_items
        weekly_rows_by_week[week] = week_rows
        weekly_medians[week] = week_median

    # Finalize per-team season aggregates + archetypes
    counts_by_team_award: dict[tuple[int, str], int] = defaultdict(int)
    totals_by_team: dict[int, dict[str, int]] = defaultdict(lambda: {"accolade": 0, "shame": 0, "cursed": 0})
    for item in ledger_entries:
        rid = int(item["roster_id"])
        counts_by_team_award[(rid, item["award_key"])] += 1
        totals_by_team[rid][item["polarity"]] += 1

    streaks_map = _active_streaks(ledger_entries, completed_weeks) if completed_weeks > 0 else {}

    # Precompute per-team metrics so archetypes are assigned uniquely across the league
    team_metrics_by_rid: dict[int, dict[str, Any]] = {}
    for rid, acc in team_acc.items():
        total_ap = acc["all_play_wins"] + acc["all_play_losses"] + acc["all_play_ties"]
        ap_pct = round(((acc["all_play_wins"] + 0.5 * acc["all_play_ties"]) / total_ap) * 100.0, 1) if total_ap > 0 else 0.0
        eff_pct = round((acc["actual_points"] / acc["optimal_points"]) * 100.0, 1) if acc["optimal_points"] > 0 else 0.0
        best_wk_pts = float(acc["best_week"]["points"]) if acc.get("best_week") else 0.0
        worst_wk_pts = float(acc["worst_week"]["points"]) if acc.get("worst_week") else 0.0
        counts = totals_by_team[rid]
        team_metrics_by_rid[rid] = {
            "actual_win_pct": acc["actual_win_pct"],
            "all_play_win_pct": ap_pct,
            "efficiency_pct": eff_pct,
            "luck_delta": acc["actual_win_pct"] - ap_pct,
            "shame_count": counts["shame"],
            "waiver_starter_points": acc["waiver_starter_points"],
            "bench_points_lost": acc["bench_points_lost"],
            "one_swap_losses": acc["one_swap_losses"],
            "schedule_victims": acc["schedule_victims"],
            "best_week_points": best_wk_pts,
            "score_swing": max(0.0, best_wk_pts - worst_wk_pts),
            "has_clutch_win": bool(acc.get("best_clutch_win")),
            "has_heartbreaker": bool(acc.get("worst_heartbreaker")),
            "clutch_losses": acc.get("clutch_losses") or 0,
            "faab_burned_total": acc.get("faab_burned_total") or 0,
            "zero_starts": acc.get("zero_starts") or 0,
            "fpts": acc.get("fpts") or acc["actual_points"],
            "fpts_against": acc.get("fpts_against") or 0.0,
        }
    unique_archetypes = assign_unique_manager_archetypes(team_metrics_by_rid)

    manager_cards: list[dict[str, Any]] = []
    ledger_leaderboard: list[dict[str, Any]] = []

    for rid, acc in sorted(team_acc.items(), key=lambda kv: kv[1]["rank"]):
        ap_pct = team_metrics_by_rid[rid]["all_play_win_pct"]
        eff_pct = team_metrics_by_rid[rid]["efficiency_pct"]
        expected_wins = round((ap_pct / 100.0) * completed_weeks, 2) if completed_weeks > 0 else 0.0
        luck_wins = round((acc["wins"] + 0.5 * acc["ties"]) - expected_wins, 2)

        counts = totals_by_team[rid]
        archetype = unique_archetypes[rid]

        flex_items: list[str] = []
        if acc["best_week"]:
            flex_items.append(f"Best Week: {acc['best_week']['points']:.2f} pts (Week {acc['best_week']['week']})")
        flex_items.append(f"Lineup Efficiency: {eff_pct:.1f}% ({acc['actual_points']:.1f} / {acc['optimal_points']:.1f} opt)")
        if acc["best_waiver_pickup"] and (acc["best_waiver_pickup"].get("starter_points") or 0) > 0:
            bp = acc["best_waiver_pickup"]
            flex_items.append(f"Top Waiver Add: {bp['name']} ({bp['starter_points']:.1f} starter pts)")
        elif acc["best_clutch_win"]:
            cw = acc["best_clutch_win"]
            flex_items.append(f"Clutch Win: Beat {cw['opponent']} by {cw['margin']:.2f} pts (Wk {cw['week']})")

        shame_items: list[str] = [
            f"{acc['bench_points_lost']:.2f} pts left on bench ({eff_pct:.1f}% efficiency)"
        ]
        if acc["one_swap_losses"] > 0:
            osl = acc["one_swap_losses"]
            shame_items.append(
                f"{osl} One-Swap {'Loss' if osl == 1 else 'Losses'} — lost solely to a bench choice"
            )
        if acc["worst_start_mistake"]:
            wm = acc["worst_start_mistake"]
            shame_items.append(f"Worst Mistake (Wk {wm['week']}): {wm['receipt']}")
        elif acc["worst_week"]:
            shame_items.append(f"Lowest Week: {acc['worst_week']['points']:.2f} pts (Week {acc['worst_week']['week']})")

        if acc["schedule_victims"] > 0:
            shame_items.append(f"Schedule Victim {acc['schedule_victims']}x (Luck: {luck_wins:+.2f} wins)")
        elif acc["worst_heartbreaker"]:
            hb = acc["worst_heartbreaker"]
            shame_items.append(f"Heartbreaker (Wk {hb['week']}): Lost by {hb['margin']:.2f} to {hb['opponent']}")

        record_str = f"{acc['wins']}-{acc['losses']}" + (f"-{acc['ties']}" if acc["ties"] else "")
        ap_str = f"{int(acc['all_play_wins'])}-{int(acc['all_play_losses'])}" + (
            f"-{int(acc['all_play_ties'])}" if acc["all_play_ties"] else ""
        )

        summary_blurb = _build_manager_fallback_blurb(
            display_name=acc["display_name"],
            record_str=record_str,
            ap_str=ap_str,
            eff_pct=eff_pct,
            bench_lost=acc["bench_points_lost"],
            one_swap_losses=acc["one_swap_losses"],
            luck_wins=luck_wins,
            archetype=archetype,
            tone=safe_tone,
        )

        clown_hist = _lookup_clown_history(
            league_id=str(league_summary.get("league_id") or ""),
            league_name=str(league_summary.get("name") or ""),
            display_name=acc["display_name"],
            team_name=acc["team_name"],
        )
        team_says_about_you = _build_team_says_about_you(
            roster_id=rid,
            display_name=acc["display_name"],
            team_name=acc["team_name"],
            rank=acc["rank"],
            total_teams=len(team_acc),
            record_str=record_str,
            eff_pct=eff_pct,
            bench_lost=acc["bench_points_lost"],
            one_swap_losses=acc["one_swap_losses"],
            luck_wins=luck_wins,
            waiver_pts=acc["waiver_starter_points"],
            archetype=archetype,
            season=str(league_summary.get("season") or ""),
            history=clown_hist,
        )

        manager_cards.append({
            "roster_id": rid,
            "team_name": acc["team_name"],
            "display_name": acc["display_name"],
            "avatar_url": acc["avatar_url"],
            "rank": acc["rank"],
            "record": record_str,
            "all_play_record": ap_str,
            "all_play_win_pct": ap_pct,
            "efficiency_pct": eff_pct,
            "luck_wins": luck_wins,
            "actual_points": acc["actual_points"],
            "bench_points_lost": acc["bench_points_lost"],
            "one_swap_losses": acc["one_swap_losses"],
            "archetype": archetype,
            "accolades": flex_items[:3],
            "shames": shame_items[:3],
            "team_says_about_you": team_says_about_you,
            "ledger_counts": dict(counts),
            "summary_blurb": summary_blurb,
            "ai_blurb": None,
            "blurb_source": "template",
        })

        team_streaks = [
            {"award_key": ak, "label": AWARD_CATALOG[ak]["short_label"], "weeks": wks}
            for (s_rid, ak), wks in streaks_map.items()
            if s_rid == rid
        ]
        team_award_breakdown = {
            ak: cnt for (c_rid, ak), cnt in counts_by_team_award.items() if c_rid == rid
        }
        ledger_leaderboard.append({
            "roster_id": rid,
            "team_name": acc["team_name"],
            "display_name": acc["display_name"],
            "avatar_url": acc["avatar_url"],
            "rank": acc["rank"],
            "accolade_count": counts["accolade"],
            "shame_count": counts["shame"],
            "cursed_count": counts["cursed"],
            "bench_points_lost": acc["bench_points_lost"],
            "one_swap_losses": acc["one_swap_losses"],
            "efficiency_pct": eff_pct,
            "luck_wins": luck_wins,
            "active_streaks": team_streaks,
            "counts_by_award": team_award_breakdown,
        })

    # Build 6 mirrored League-Wide Wrapped Slides (Accolade vs Shame)
    league_slides = _build_league_slides(manager_cards, team_acc, ledger_entries)

    # Hydrate weekly feed cards with running season counts, streaks, and tone-matched blurbs.
    # Guarantee EVERY manager in the league gets exactly one profile card per played week:
    # managers who earned 1+ headline awards get their highest-priority award as the primary
    # card (with any additional awards attached under also_earned), and managers who triggered
    # no headline awards receive a grounded contextual weekly verdict card.
    running_counts: dict[tuple[int, str], int] = defaultdict(int)
    running_streaks: dict[tuple[int, str], int] = defaultdict(int)
    weekly_feed: list[dict[str, Any]] = []

    for week in range(1, completed_weeks + 1):
        week_rows = weekly_rows_by_week.get(week)
        if not week_rows:
            continue
        week_median = weekly_medians.get(week, 0.0)
        items = weekly_raw_items.get(week, [])
        seen_this_week: set[tuple[int, str]] = set()
        hydrated_by_rid: dict[int, list[dict[str, Any]]] = defaultdict(list)

        for item in items:
            pair = (item["roster_id"], item["award_key"])
            running_counts[pair] += 1
            seen_this_week.add(pair)
            prev_pair = running_streaks.get(pair, 0)
            # Only carry streak if awarded in week - 1
            cur_streak = prev_pair + 1 if (week > 1 and any(x["roster_id"] == item["roster_id"] and x["award_key"] == item["award_key"] for x in weekly_raw_items.get(week - 1, []))) else 1
            running_streaks[pair] = cur_streak

            badges: list[str] = []
            cnt = running_counts[pair]
            if cnt >= 2:
                badges.append(f"{cnt}x This Season")
            if cur_streak >= 2:
                badges.append(f"{cur_streak}-Wk Streak")

            blurb = _format_blurb(
                award_key=item["award_key"],
                tone=safe_tone,
                manager=item["display_name"],
                receipt=item["receipt"],
                metric_value=item["metric_value"],
                season_count=cnt,
                streak=cur_streak,
            )
            rid = int(item["roster_id"])
            row_pts = round(float(week_rows[rid]["actual"]), 2) if rid in week_rows else 0.0
            hydrated_by_rid[rid].append({
                "award_key": item["award_key"],
                "polarity": item["polarity"],
                "badge_title": item["badge_title"],
                "short_label": item["short_label"],
                "emoji": item["emoji"],
                "roster_id": rid,
                "team_name": item["team_name"],
                "display_name": item["display_name"],
                "avatar_url": item["avatar_url"],
                "badges": badges,
                "stat_pills": item["stat_pills"],
                "receipt": item["receipt"],
                "blurb": blurb,
                "metric_value": item["metric_value"],
                "is_headline_award": True,
                "weekly_points": row_pts,
            })

        # Reset streak for pairs not seen this week
        for pair in list(running_streaks.keys()):
            if pair not in seen_this_week:
                running_streaks[pair] = 0

        cards: list[dict[str, Any]] = []
        league_id_str = str(league_summary.get("league_id") or "")
        for rid, team_info in team_acc.items():
            earned = hydrated_by_rid.get(rid)
            if earned:
                earned.sort(key=lambda c: HEADLINE_AWARD_PRIORITY.get(c["award_key"], 99))
                primary = dict(earned[0])
                primary_receipt = primary["receipt"]
                also_earned: list[dict[str, Any]] = []
                for extra in earned[1:]:
                    extra_receipt = extra["receipt"]
                    # Avoid duplicating the exact same player-swap string if Bench Blunder matches One-Swap Loss
                    if extra_receipt and extra_receipt in primary_receipt and extra.get("stat_pills"):
                        extra_receipt = " · ".join(extra["stat_pills"])
                    also_earned.append({
                        "award_key": extra["award_key"],
                        "polarity": extra["polarity"],
                        "badge_title": extra["badge_title"],
                        "short_label": extra["short_label"],
                        "emoji": extra["emoji"],
                        "receipt": extra_receipt,
                        "badges": extra["badges"],
                    })
                primary["also_earned"] = also_earned
                primary.pop("short_label", None)
                primary.pop("metric_value", None)
                card_obj = primary
            else:
                card_obj = _build_weekly_verdict_card(
                    rid=rid,
                    team_info=team_info,
                    row=week_rows.get(rid),
                    week_rows=week_rows,
                    team_acc=team_acc,
                    week_median=week_median,
                    tone=safe_tone,
                )

            clown_quip = _get_clown_weekly_quip(
                league_id=league_id_str,
                league_name=league_name,
                display_name=card_obj["display_name"],
                team_name=card_obj["team_name"],
                polarity=card_obj["polarity"],
                week=week,
                roster_id=rid,
                tone=safe_tone,
            )
            if clown_quip:
                base_blurb = card_obj["blurb"].rstrip()
                if base_blurb and base_blurb[-1] not in ".!?":
                    base_blurb += "."
                card_obj["blurb"] = f"{base_blurb} {clown_quip}"
            cards.append(card_obj)

        # Headline awards first (in dramatic priority order), then remaining managers by weekly score
        cards.sort(
            key=lambda c: (
                0 if c.get("is_headline_award") else 1,
                HEADLINE_AWARD_PRIORITY.get(c["award_key"], 99) if c.get("is_headline_award") else 99,
                -float(c.get("weekly_points") or 0.0),
                c["display_name"].lower(),
            )
        )

        if cards:
            weekly_feed.append({
                "week": week,
                "cards": cards,
                "group_chat_markdown": _build_group_chat_digest(league_name, week, cards, markdown=True),
                "group_chat_plain": _build_group_chat_digest(league_name, week, cards, markdown=False),
            })

    weekly_feed.reverse()

    total_pts = round(sum(c["actual_points"] for c in manager_cards), 2)
    total_bench = round(sum(c["bench_points_lost"] for c in manager_cards), 2)
    total_one_swaps = sum(c["one_swap_losses"] for c in manager_cards)
    avg_eff = round(sum(c["efficiency_pct"] for c in manager_cards) / len(manager_cards), 1) if manager_cards else 0.0

    return {
        "league_id": league_summary.get("league_id"),
        "league_name": league_name,
        "season": season,
        "completed_weeks": completed_weeks,
        "regular_season_weeks": regular_season_weeks,
        "tone": safe_tone,
        "headline_stats": {
            "total_points_scored": total_pts,
            "total_bench_points_wasted": total_bench,
            "total_one_swap_losses": total_one_swaps,
            "total_bad_beats": sum(c["ledger_counts"]["cursed"] for c in manager_cards),
            "total_accolades_awarded": sum(c["ledger_counts"]["accolade"] for c in manager_cards),
            "league_avg_efficiency_pct": avg_eff,
        },
        "league_slides": league_slides,
        "manager_cards": manager_cards,
        "ledger_leaderboard": sorted(
            ledger_leaderboard,
            key=lambda x: (x["shame_count"], x["bench_points_lost"]),
            reverse=True,
        ),
        "weekly_feed": weekly_feed,
        "ledger_entries": ledger_entries,
    }


def _build_league_slides(
    manager_cards: list[dict[str, Any]],
    team_acc: dict[int, dict[str, Any]],
    ledger_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not manager_cards:
        return []

    def card_side(card: dict[str, Any], title: str, stat: str, receipt: str, polarity: str) -> dict[str, Any]:
        return {
            "title": title,
            "polarity": polarity,
            "roster_id": card["roster_id"],
            "display_name": card["display_name"],
            "team_name": card["team_name"],
            "avatar_url": card["avatar_url"],
            "stat": stat,
            "receipt": receipt,
        }

    by_id = {c["roster_id"]: c for c in manager_cards}

    # 1. Coaching: Master Tactician vs Benchwarmer Crown
    best_coach = max(manager_cards, key=lambda c: (c["efficiency_pct"], c["actual_points"]))
    worst_coach = max(manager_cards, key=lambda c: (c["bench_points_lost"], c["one_swap_losses"]))
    worst_mistake = team_acc[worst_coach["roster_id"]].get("worst_start_mistake")
    worst_coach_receipt = (
        f"Wk {worst_mistake['week']}: {worst_mistake['receipt']}"
        if worst_mistake
        else f"{worst_coach['one_swap_losses']} One-Swap {'Loss' if worst_coach['one_swap_losses'] == 1 else 'Losses'}"
    )

    # 2. True Strength: The Juggernaut vs The Biggest Fraud
    juggernaut = max(manager_cards, key=lambda c: (c["all_play_win_pct"], c["actual_points"]))
    fraud = max(
        manager_cards,
        key=lambda c: (team_acc[c["roster_id"]]["actual_win_pct"] - c["all_play_win_pct"], team_acc[c["roster_id"]]["ugly_wins"]),
    )

    # 3. Clutch vs Cursed
    clutch_king = max(
        manager_cards,
        key=lambda c: (team_acc[c["roster_id"]]["clutch_wins"], -c["luck_wins"] if c["luck_wins"] < 0 else c["luck_wins"]),
    )
    cursed_king = min(manager_cards, key=lambda c: (c["luck_wins"], -team_acc[c["roster_id"]]["schedule_victims"]))

    # 4. Boom vs Bust (Single-week extremes)
    top_entries = [e for e in ledger_entries if e["award_key"] == "top_scorer"]
    low_entries = [e for e in ledger_entries if e["award_key"] == "lowest_scorer"]
    boom = max(top_entries, key=lambda e: e["metric_value"]) if top_entries else None
    bust = min(low_entries, key=lambda e: e["metric_value"]) if low_entries else None

    slides: list[dict[str, Any]] = [
        {
            "slide_id": "coaching",
            "category": "Lineup Coaching",
            "accolade": card_side(
                best_coach,
                "The Master Tactician",
                f"{best_coach['efficiency_pct']:.1f}% Efficiency",
                f"{best_coach['actual_points']:.1f} pts started · {best_coach['bench_points_lost']:.1f} left on bench",
                "accolade",
            ),
            "shame": card_side(
                worst_coach,
                "The Benchwarmer Crown",
                f"{worst_coach['bench_points_lost']:.1f} Bench Pts Wasted",
                worst_coach_receipt,
                "shame",
            ),
        },
        {
            "slide_id": "strength",
            "category": "Dominance vs. Schedule Luck",
            "accolade": card_side(
                juggernaut,
                "The Juggernaut",
                f"{juggernaut['all_play_record']} All-Play ({juggernaut['all_play_win_pct']:.1f}%)",
                f"Record {juggernaut['record']} · {juggernaut['actual_points']:.1f} total pts",
                "accolade",
            ),
            "shame": card_side(
                fraud,
                "The Biggest Fraud",
                f"Luck {fraud['luck_wins']:+.2f} Wins",
                f"Record {fraud['record']} despite {fraud['all_play_win_pct']:.1f}% All-Play",
                "shame",
            ),
        },
        {
            "slide_id": "clutch_cursed",
            "category": "Clutch vs. Cursed",
            "accolade": card_side(
                clutch_king,
                "Ice In Their Veins",
                f"{team_acc[clutch_king['roster_id']]['clutch_wins']} Clutch {'Win' if team_acc[clutch_king['roster_id']]['clutch_wins'] == 1 else 'Wins'}",
                (
                    f"Wk {team_acc[clutch_king['roster_id']]['best_clutch_win']['week']}: edged {team_acc[clutch_king['roster_id']]['best_clutch_win']['opponent']} by {team_acc[clutch_king['roster_id']]['best_clutch_win']['margin']:.2f}"
                    if team_acc[clutch_king["roster_id"]]["best_clutch_win"]
                    else f"Record {clutch_king['record']} · Luck {clutch_king['luck_wins']:+.2f}"
                ),
                "accolade",
            ),
            "shame": card_side(
                cursed_king,
                "The Schedule Victim",
                f"Luck {cursed_king['luck_wins']:+.2f} Wins",
                f"All-Play {cursed_king['all_play_record']} trapped in a {cursed_king['record']} record",
                "cursed",
            ),
        },
    ]

    if boom and bust:
        slides.append({
            "slide_id": "boom_bust",
            "category": "Single-Week Extremes",
            "accolade": card_side(
                by_id[boom["roster_id"]],
                "Nuclear Week",
                f"{boom['metric_value']:.2f} pts (Week {boom['week']})",
                boom["receipt"],
                "accolade",
            ),
            "shame": card_side(
                by_id[bust["roster_id"]],
                "The Toilet Trophy",
                f"{bust['metric_value']:.2f} pts (Week {bust['week']})",
                bust["receipt"],
                "shame",
            ),
        })

    # 5. Waivers & FAAB (only if any team has waiver/FAAB activity)
    waiver_leaders = [c for c in manager_cards if team_acc[c["roster_id"]]["waiver_starter_points"] > 0]
    burn_leaders = [c for c in manager_cards if team_acc[c["roster_id"]]["faab_burned_total"] > 0]
    if waiver_leaders or burn_leaders:
        sniper = max(manager_cards, key=lambda c: team_acc[c["roster_id"]]["waiver_starter_points"])
        burner = max(manager_cards, key=lambda c: team_acc[c["roster_id"]]["faab_burned_total"])
        bp = team_acc[sniper["roster_id"]]["best_waiver_pickup"]
        wb = team_acc[burner["roster_id"]]["worst_faab_burn"]
        slides.append({
            "slide_id": "waivers",
            "category": "Waivers & FAAB",
            "accolade": card_side(
                sniper,
                "Waiver Wire Sniper",
                f"{team_acc[sniper['roster_id']]['waiver_starter_points']:.1f} Waiver Starter Pts",
                f"Best add: {bp['name']} ({bp['starter_points']:.1f} pts)" if bp else "Consistent wire value",
                "accolade",
            ),
            "shame": card_side(
                burner,
                "The FAAB Graveyard",
                f"${team_acc[burner['roster_id']]['faab_burned_total']} FAAB Burned",
                (
                    f"Wk {wb['week']}: ${wb['bid']} on {wb['name']} ({wb['pts']:.1f} pts)"
                    if wb
                    else "Zero return on late-night bids"
                ),
                "shame",
            ),
        })

    # 6. Lineup Discipline: Ironman vs Asleep at the Wheel
    zero_offenders = [c for c in manager_cards if team_acc[c["roster_id"]]["zero_starts"] > 0]
    if zero_offenders:
        ironman = min(manager_cards, key=lambda c: (team_acc[c["roster_id"]]["zero_starts"], -c["efficiency_pct"]))
        asleep = max(manager_cards, key=lambda c: (team_acc[c["roster_id"]]["zero_starts"], c["bench_points_lost"]))
        slides.append({
            "slide_id": "discipline",
            "category": "Sunday Morning Discipline",
            "accolade": card_side(
                ironman,
                "Ironman Manager",
                f"{team_acc[ironman['roster_id']]['zero_starts']} Zero-Pt Starts",
                f"{ironman['efficiency_pct']:.1f}% efficiency across the season",
                "accolade",
            ),
            "shame": card_side(
                asleep,
                "Asleep at the Wheel",
                f"{team_acc[asleep['roster_id']]['zero_starts']} Zero-Pt / Empty Starts",
                "Left active zeroes in the lineup on game day",
                "shame",
            ),
        })

    return slides
