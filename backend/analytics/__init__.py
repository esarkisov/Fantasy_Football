"""Modular fantasy football analytics package."""

from .advanced import (
    compute_consistency_profile,
    compute_positional_advantage,
    compute_power_rankings,
    compute_remaining_sos_and_leverage,
    draw_locked_matchup_scores,
    estimate_team_scoring_distributions,
)
from .commish import ask_the_commish
from .drafts import compute_draft_report, format_bracket_rounds, score_to_letter_grade
from .dynasty import compute_dynasty_overview
from .history import (
    compute_h2h_matrix,
    compute_league_awards,
    compute_weekly_standings_progression,
)
from .lineups import (
    NON_STARTER_SLOTS,
    SLOT_ELIGIBILITY,
    compute_manager_analytics,
    compute_optimal_lineup_points,
    compute_start_sit_advice,
)
from .players import compute_player_career_projection
from .recap import build_tuesday_recap
from .root_and_boo import build_root_and_boo_hub
from .transactions import compute_best_pickups, compute_trade_scorecard
from .llm_wrapped import generate_manager_wrapped_blurbs, resolve_llm_config
from .wrapped import (
    classify_manager_archetype,
    compute_one_swap_loss,
    compute_season_wrapped,
)

__all__ = [
    "NON_STARTER_SLOTS",
    "SLOT_ELIGIBILITY",
    "ask_the_commish",
    "build_root_and_boo_hub",
    "build_tuesday_recap",
    "classify_manager_archetype",
    "compute_best_pickups",
    "compute_consistency_profile",
    "compute_draft_report",
    "compute_dynasty_overview",
    "compute_h2h_matrix",
    "compute_league_awards",
    "compute_manager_analytics",
    "compute_one_swap_loss",
    "compute_optimal_lineup_points",
    "compute_player_career_projection",
    "compute_positional_advantage",
    "compute_power_rankings",
    "compute_remaining_sos_and_leverage",
    "compute_season_wrapped",
    "compute_start_sit_advice",
    "compute_trade_scorecard",
    "compute_weekly_standings_progression",
    "draw_locked_matchup_scores",
    "estimate_team_scoring_distributions",
    "format_bracket_rounds",
    "generate_manager_wrapped_blurbs",
    "resolve_llm_config",
    "score_to_letter_grade",
]
