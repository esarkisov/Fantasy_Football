"""Modular fantasy football analytics package."""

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
from .transactions import compute_best_pickups, compute_trade_scorecard

__all__ = [
    "NON_STARTER_SLOTS",
    "SLOT_ELIGIBILITY",
    "compute_best_pickups",
    "compute_draft_report",
    "compute_dynasty_overview",
    "compute_h2h_matrix",
    "compute_league_awards",
    "compute_manager_analytics",
    "compute_optimal_lineup_points",
    "compute_player_career_projection",
    "compute_start_sit_advice",
    "compute_trade_scorecard",
    "compute_weekly_standings_progression",
    "format_bracket_rounds",
    "score_to_letter_grade",
]
