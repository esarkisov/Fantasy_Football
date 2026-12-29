/**
 * Pure fantasy football math and bracket layout helpers (shared by views and unit tests).
 */

export function normalCdf(z) {
  const sign = z < 0 ? -1 : 1;
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const poly =
    ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) *
    t;
  const erf = 1 - poly * Math.exp(-x * x);
  return 0.5 * (1 + sign * erf);
}

/**
 * Compute pre-game win probability percentages (clamped to [5, 95], summing to 100)
 * from two projected totals and their weekly scoring standard deviations.
 */
export function computeMatchupWinProb(projA, projB, sdA = 22, sdB = 22) {
  if (projA == null || projB == null) return null;
  const sigma = Math.hypot(Number(sdA) || 22, Number(sdB) || 22) || 31.1;
  const z = (Number(projA) - Number(projB)) / sigma;
  const probA = Math.max(5, Math.min(95, Math.round(normalCdf(z) * 100)));
  return { probA, probB: 100 - probA };
}

export const FLEX_ELIGIBLE = {
  FLEX: new Set(['RB', 'WR', 'TE']),
  SUPER_FLEX: new Set(['QB', 'RB', 'WR', 'TE']),
  REC_FLEX: new Set(['WR', 'TE']),
  WRRB_FLEX: new Set(['RB', 'WR']),
};

/**
 * Greedily fill required starter slots then FLEX slots to estimate optimal starter PPG.
 */
export function computeOptimalStarterPpg(players, rosterPositions) {
  const slots = (rosterPositions && rosterPositions.length
    ? rosterPositions
    : ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'K', 'DEF']
  ).filter((s) => !['BN', 'IR', 'TAXI'].includes(s));

  const exact = slots.filter((s) => !FLEX_ELIGIBLE[s]);
  const flex = slots.filter((s) => Boolean(FLEX_ELIGIBLE[s]));
  const pool = [...(players || [])]
    .filter((p) => p.position !== 'PICK')
    .sort((a, b) => (Number(b.projected_ppg || 0) - Number(a.projected_ppg || 0)) || (Number(b.fc_value || 0) - Number(a.fc_value || 0)));

  const used = new Set();
  let total = 0;

  for (const slot of exact) {
    const match = pool.find((p) => !used.has(p.player_id) && p.position === slot);
    if (match) {
      used.add(match.player_id);
      total += Number(match.projected_ppg || 0);
    }
  }
  for (const slot of flex) {
    const allowed = FLEX_ELIGIBLE[slot];
    const match = pool.find((p) => !used.has(p.player_id) && allowed.has(p.position));
    if (match) {
      used.add(match.player_id);
      total += Number(match.projected_ppg || 0);
    }
  }
  return Math.round(total * 100) / 100;
}

/**
 * Value bonus awarded to the side receiving fewer, higher-value pieces (2-for-1 / 3-for-1).
 */
export function consolidationBonus(receivingSide, sendingSide) {
  const recv = receivingSide || [];
  const send = sendingSide || [];
  const diff = send.length - recv.length;
  if (diff <= 0 || !recv.length) return 0;
  const topVal = Math.max(...recv.map((item) => Number(item.fc_value || 0)));
  return Math.round(Math.min(1800, diff * Math.max(250, topVal * 0.08)));
}

/**
 * Organize Sleeper winners_bracket rounds into a compact Playoff Bracket Spotlight model.
 * Keeps championship-path matches plus optional 3rd-place game, and computes round labels/weeks.
 */
export function buildBracketSpotlightModel(winnersBracket, playoffWeekStart = 15) {
  if (!Array.isArray(winnersBracket) || !winnersBracket.length) {
    return { rounds: [], championshipMatch: null, champion: null };
  }

  const startWeek = Math.max(1, Math.min(18, Number(playoffWeekStart) || 15));
  const sortedRounds = [...winnersBracket].sort((a, b) => Number(a.round) - Number(b.round));
  const totalRounds = sortedRounds.length;

  let championshipMatch = null;
  let champion = null;

  const rounds = sortedRounds
    .map((rnd, idx) => {
      const roundNum = Number(rnd.round) || idx + 1;
      const week = Math.min(18, startWeek + (roundNum - 1));
      const remainingFromEnd = totalRounds - 1 - idx;
      let label = `Round ${roundNum}`;
      if (remainingFromEnd === 0) label = 'Championship';
      else if (remainingFromEnd === 1) label = 'Semifinals';
      else if (remainingFromEnd === 2) label = 'Wild Card';

      const matches = (rnd.matches || [])
        .filter((m) => m.place == null || m.place <= 3)
        .map((m) => {
          const isChampionship = m.place === 1;
          const isThirdPlace = m.place === 3;
          const enriched = {
            ...m,
            week,
            isChampionship,
            isThirdPlace,
            matchLabel: isChampionship
              ? 'Championship'
              : isThirdPlace
              ? '3rd Place'
              : `${label} #${m.match_id}`,
          };
          if (isChampionship) {
            championshipMatch = enriched;
            if (m.winner_roster_id != null) {
              champion =
                [m.team1, m.team2].find(
                  (t) => t && Number(t.roster_id) === Number(m.winner_roster_id)
                ) || null;
            }
          }
          return enriched;
        });

      return {
        round: roundNum,
        week,
        label,
        matches,
      };
    })
    .filter((rnd) => rnd.matches.length > 0);

  return { rounds, championshipMatch, champion };
}
