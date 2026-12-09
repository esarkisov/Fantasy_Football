import React, { useMemo, useState } from 'react';

const FAQ_ITEMS = [
  {
    id: 'playoff-odds',
    category: 'Standings & Playoffs',
    question: 'How is Playoff % (Playoff Probability) calculated?',
    summary: '2,000-trial Monte Carlo simulation using weekly scoring averages, volatility, and remaining matchups.',
    details: [
      'Each team’s completed-week scores are used to compute its weekly scoring average (mean) and consistency (standard deviation).',
      'For every remaining regular-season week before playoffs start, the simulator samples scores from each team’s distribution and plays out the actual scheduled Sleeper matchups.',
      'Tiebreakers match Sleeper’s standard rules (Wins → Ties → Total Points For). Playoff % is the share of the 2,000 simulated seasons in which a team finishes inside the top playoff spots (plus 1st Seed %). Once the regular season finishes, odds lock to 100% or 0%.',
    ],
  },
  {
    id: 'schedule-difficulty',
    category: 'Standings & Playoffs',
    question: 'How do Toughest & Easiest Schedule work?',
    summary: 'Ranks teams by total Points Against (PA) and compares them to the league average.',
    details: [
      'Points Against (PA) measures how many total fantasy points opponents have scored against your team over the season.',
      'Click either the Toughest Schedule or Easiest Schedule card at the top to open the full league breakdown showing PA, PA per game, and how far above or below the league average PA each team sits.',
    ],
  },
  {
    id: 'luck-index',
    category: 'Analytics & Luck',
    question: 'What are All-Play Record and the Luck Index?',
    summary: 'Strips out matchup timing luck by comparing your weekly score against every team in the league.',
    details: [
      'Every completed week, your team’s score is matched up against every other team in the league. In a 10-team league, finishing 3rd-highest in points for the week gives you a 7–2 All-Play record that week.',
      'All-Play % is your true schedule-neutral win rate. Multiplying All-Play % by weeks played gives Expected Wins.',
      'Luck (+/-) = Actual Wins − Expected Wins. Positive (+) means you’ve won more games than your weekly scoring rank normally earns; negative (−) means you’ve frequently run into weekly high-scorers.',
    ],
  },
  {
    id: 'coach-efficiency',
    category: 'Analytics & Luck',
    question: 'How is Coach Efficiency (Optimal Max PF) calculated?',
    summary: 'Compares your actual starter points against the highest-scoring legal lineup you could have set.',
    details: [
      'For each completed week, the model inspects every player on your roster (starters and bench) and builds the maximum possible score that fits your league’s starting slots (filling strict single-position slots like QB/RB/WR/TE/K/DEF before FLEX and SUPER_FLEX spots).',
      'Bench Pts Left = Optimal Max PF − Actual Starter PF.',
      'Efficiency % = (Actual Starter PF ÷ Optimal Max PF) × 100. Badges highlight ≥ 88% in green, 80%–87.9% in blue, and < 80% in red.',
    ],
  },
  {
    id: 'draft-grades',
    category: 'Drafts & Players',
    question: 'How do Manager Draft Grades, Steals, and Busts work?',
    summary: 'Compares where a player was drafted at their position against where they actually finished in points.',
    details: [
      'Every pick is assigned a Drafted Positional Rank (for example, the 12th WR selected = WR12) and compared against their Actual Season Positional Rank in your league’s scoring.',
      'Value Score = Drafted Positional Rank − Actual Positional Rank. Drafted as WR25 and finishing WR8 equals +17; drafted as RB3 and finishing RB22 equals −19. Unscored/injured picks receive a −15 fallback penalty.',
      'Manager Grade averages Value Score across all of a manager’s picks: A+ (≥ 12), A (≥ 7), B+ (≥ 3), B (≥ 0), C+ (≥ −4), C (≥ −8), D (< −8).',
      'Biggest Draft Steals look at Round 3+ picks with positive points; Biggest Draft Busts look at Rounds 1–6.',
    ],
  },
  {
    id: 'player-projections',
    category: 'Drafts & Players',
    question: 'How are Projected PPG, Floor/Ceiling, and Boom/Bust % calculated?',
    summary: 'Weighted rolling projection blending prior season, current season, and recent 4-week form.',
    details: [
      'Proj. PPG blends 20% prior season PPG + 30% current season PPG + 50% last 4 active games (or 40% current season + 60% last 4 games if no prior season data exists).',
      'Floor and Ceiling represent Proj. PPG ± Career Weekly Standard Deviation across all active games stored for that player.',
      'Boom % is the percentage of active weeks a player scored 20+ fantasy points; Bust % is the percentage of active weeks under 8 points.',
    ],
  },
  {
    id: 'trades-pickups',
    category: 'Trades, Waivers & Start/Sit',
    question: 'How are Trade Scorecard winners and Best Pickups scored?',
    summary: 'Counts only the points scored for the acquiring team after the transaction occurred.',
    details: [
      'Trade Scorecard totals the fantasy points scored by each acquired player while on the receiving team’s roster from the trade week onward (draft picks and FAAB are also listed for context).',
      'Best Waiver & Free Agency Pickups sum each player’s points from the week they were added until the end of the season (or until dropped by that team), separated into Total Post-Pickup Pts and Starter Pts.',
      'Start / Sit Advisor checks whether any active bench player has a Projected PPG at least +0.5 points higher than an eligible current starter.',
    ],
  },
  {
    id: 'dynasty-history',
    category: 'Dynasty & History',
    question: 'How do Dynasty Windows, Head-to-Head Rivalries, and History work?',
    summary: 'Combines multi-season Sleeper chains, future traded picks, and weekly snapshots.',
    details: [
      'Head-to-Head Rivalry Matrix and All-Time Records walk Sleeper’s previous_league_id chain backward across past seasons, grouping teams by manager owner_id so team renames stay linked.',
      'In Dynasty Hub, Future Draft Pick Inventory tracks every team’s upcoming rookie draft rounds alongside traded picks. Competitive Window (Win-Now Contender, Young Contender, Retooling, Rebuilding) blends standings rank, average roster age, and future 1st-round picks.',
      'Weekly snapshots and synced past seasons are saved in SQLite so historical trends load quickly and stay preserved.',
    ],
  },
];

export default function FaqView() {
  const [query, setQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('ALL');

  const categories = useMemo(
    () => ['ALL', ...Array.from(new Set(FAQ_ITEMS.map((item) => item.category)))],
    []
  );

  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    return FAQ_ITEMS.filter((item) => {
      if (selectedCategory !== 'ALL' && item.category !== selectedCategory) return false;
      if (!q) return true;
      return (
        item.question.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.details.some((d) => d.toLowerCase().includes(q))
      );
    });
  }, [query, selectedCategory]);

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>FAQ &amp; How Analytics Are Calculated</h2>
            <div className="manager-name">
              Plain-English guide to every metric, projection, and grade on the dashboard
            </div>
          </div>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search metrics (e.g. luck, draft, playoff)..."
            aria-label="Search FAQ"
            style={{ minWidth: 260 }}
          />
        </div>

        <div className="position-filters">
          {categories.map((cat) => (
            <button
              type="button"
              key={cat}
              className={`badge filter-pill ${selectedCategory === cat ? 'active' : ''}`}
              onClick={() => setSelectedCategory(cat)}
            >
              {cat === 'ALL' ? 'All Topics' : cat}
            </button>
          ))}
        </div>

        {!filteredItems.length ? (
          <div className="empty-state">No FAQ topics match &ldquo;{query}&rdquo;.</div>
        ) : (
          <div className="faq-grid">
            {filteredItems.map((item) => (
              <article className="faq-card" key={item.id}>
                <div className="faq-card-top">
                  <span className="badge badge-accent">{item.category}</span>
                </div>
                <h3>{item.question}</h3>
                <p className="faq-summary">{item.summary}</p>
                <ul className="faq-list">
                  {item.details.map((line, idx) => (
                    <li key={idx}>{line}</li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
