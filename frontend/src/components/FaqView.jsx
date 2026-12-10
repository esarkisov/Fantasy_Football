import React, { useMemo, useState } from 'react';

const FAQ_ITEMS = [
  {
    id: 'playoff-odds',
    category: 'Standings & Playoffs',
    question: 'How is Playoff % (Playoff Probability) calculated?',
    summary: '2,000-trial Monte Carlo simulation using weekly scoring averages, volatility, and remaining matchups.',
    details: [
      'Each team’s completed regular-season weeks are used to calculate its scoring average (mean) and week-to-week volatility (standard deviation, with a floor of 8.0 pts when 2+ games exist, or 12.0+ fallback early in the year).',
      'For every remaining regular-season week before playoffs start, the simulator draws a score for each team from a normal distribution around its mean/stdev (clamped at 0) and plays out the actual scheduled Sleeper matchups.',
      'Tiebreakers match Sleeper’s standard order (Wins → Ties → Total Points For). Playoff % is the share of the 2,000 simulated seasons in which a team finishes in the playoff spots (and 1st Seed % tracks finishing #1 overall). When no regular-season weeks remain, odds lock to 100% or 0%.',
    ],
    example: {
      title: 'Example (3 weeks left, top 6 make playoffs)',
      text: 'Team A is 7–4 averaging 124.0 pts/wk (stdev 18.0), while Team B is 6–5 averaging 112.0 pts/wk (stdev 22.0). Across 2,000 simulated finishes of Weeks 12–14, Team A lands in the top 6 in 1,840 trials (92.0% Playoff %) and takes the #1 seed 420 times (21.0% 1st Seed %), with 9.1 Projected Wins.',
    },
    context:
      'Because the simulator uses your real remaining schedule plus a fixed random seed (42), percentages stay stable on refresh and reward high-scoring teams even when stuck in a logjam—if two 6–6 teams share the same record, the higher-scoring roster keeps a big edge in tiebreakers.',
  },
  {
    id: 'schedule-difficulty',
    category: 'Standings & Playoffs',
    question: 'How do Toughest & Easiest Schedule work?',
    summary: 'Ranks teams by total Points Against (PA) and shows how far each sits above or below the league average.',
    details: [
      'Points Against (PA) is the cumulative fantasy points opponents have scored against your team across completed games.',
      'The cards at the top of Standings highlight the #1 Toughest Schedule (highest PA) and #1 Easiest Schedule (lowest PA). Clicking either card opens the full league table sorted from hardest to easiest, including PA/Game and +/- vs League Avg PA.',
    ],
    example: {
      title: 'Example (10-team league, 11 weeks)',
      text: 'Suppose the league average PA is 1,320.0 pts (120.0/gm). If opponents scored 1,463.0 pts against you (133.0/gm), your schedule is +143.0 pts vs Avg (Toughest). Meanwhile, a team with 1,199.0 PA sits at −121.0 pts vs Avg (Easiest).',
    },
    context:
      'In head-to-head fantasy football, schedule luck swings multiple wins per season. Comparing PA alongside Points For (PF) explains why a top-3 scoring team might sit 5–6 while a middle-of-the-pack roster is 8–3.',
  },
  {
    id: 'luck-index',
    category: 'Analytics & Luck',
    question: 'What are All-Play Record and the Luck Index?',
    summary: 'Strips out matchup-pairing luck by comparing your weekly score against every other team in the league.',
    details: [
      'Each completed week, your actual starter score is compared head-to-head against every other roster in the league (so in an N-team league, there are N − 1 All-Play matchups per week).',
      'All-Play Win % = (All-Play Wins + 0.5 × All-Play Ties) ÷ Total All-Play Matchups. Multiplying All-Play Win % by weeks played gives Expected Wins.',
      'Luck Index (+/-) = Actual Wins (counting ties as 0.5) − Expected Wins.',
    ],
    example: {
      title: 'Example (10-team league over 10 weeks)',
      text: 'In Week 6, you score 128.4 pts—3rd highest out of 10 teams—going 7–2 in All-Play that week. Over 10 weeks, say your combined All-Play record is 54–36 (60.0%), giving you 0.60 × 10 = 6.0 Expected Wins. If your real record is 8–2, your Luck Index is +2.0 wins; if it is 4–6, your Luck Index is −2.0 wins.',
    },
    context:
      'All-Play is the cleanest measure of true roster strength independent of schedule. A negative Luck Index (−1.5 or worse) usually signals a strong team that keeps losing high-scoring shootouts, making them a prime rebound candidate if playoffs are still in reach.',
  },
  {
    id: 'coach-efficiency',
    category: 'Analytics & Luck',
    question: 'How is Coach Efficiency (Optimal Max PF) calculated?',
    summary: 'Compares the starter points you actually scored against the highest-scoring legal lineup on your roster.',
    details: [
      'For every completed week, the optimizer looks at every player on your roster (starters and bench) and builds the maximum legal lineup for your league’s starting slots—filling strict single-position slots (QB, RB, WR, TE, K, DEF) before multi-position FLEX / SUPER_FLEX slots.',
      'Bench Pts Left = Optimal Max PF − Actual Starter PF.',
      'Efficiency % = (Actual Starter PF ÷ Optimal Max PF) × 100. Color badges highlight ≥ 88% in green, 80%–87.9% in blue, and < 80% in red.',
    ],
    example: {
      title: 'Example (Single-week lineup check)',
      text: 'Suppose your starters score 118.5 pts, including a WR3 in your FLEX who scores 9.5 pts while a bench WR scores 24.0 pts. Swapping them raises Optimal Max PF to 133.0 pts. You left 14.5 Bench Pts on your bench, giving a Coach Efficiency of 118.5 ÷ 133.0 = 89.1% (green).',
    },
    context:
      'No manager hits 100% every week in hindsight, because boom weeks from deep bench stashes aren’t predictable. Elite lineup management typically lives in the 88%+ range; dropping below 80% usually points to leaving clear weekly starters on the bench or overlooking late inactive updates.',
  },
  {
    id: 'power-rankings-consistency-sos',
    category: 'Analytics & Luck',
    question: 'How do True Power Rankings, Positional Advantage, Consistency, and Must-Win Leverage work?',
    summary: 'Four team-strength models inside Analytics & Luck covering momentum, trade fits, floor/ceiling, and next-week playoff stakes.',
    details: [
      'True Power Rankings (0–100): Min-max normalized blend of Season All-Play Win % (40%), Last-3-Week PPG (30%), Season PPG (20%), and Actual Win % (10%), with week-over-week movement compared against the prior week.',
      'Positional Advantage Matrix & Trade Matches: Compares each team’s average weekly starter points at QB, RB, WR, TE, K, and DEF against the league average. Auto-detected trade matches pair teams whose positional surplus (+/wk) directly fills another roster’s positional deficit (−/wk).',
      'Consistency & Volatility: Tracks Median Score, StDev (spread), % of weeks beating that week’s league median, and dynamic Boom (≥ +15% above league avg) / Dud (< −15% below league avg) rates.',
      'Must-Win Leverage & Remaining SOS: Runs conditional Monte Carlo simulations forcing a Win vs. Loss in next week’s matchup (while all other league games simulate normally) to measure the exact Playoff % swing. Remaining SOS blends each upcoming opponent’s season PPG (50%) and last-3-week PPG (50%).',
    ],
    example: {
      title: 'Example (Must-Win Leverage Swing)',
      text: 'If a 6–7 bubble team makes the playoffs in 78% of simulations when they WIN Week 14, but only 14% when they LOSE Week 14, their Leverage Swing is 64.0% → flagged as a Must-Win matchup.',
    },
    context:
      'Together, these four views answer the biggest late-season questions: who is peaking right now, who makes a logical trade partner before the deadline, which contenders have a safe floor vs. wild volatility, and whose season is on the line this Sunday.',
  },
  {
    id: 'boris-chen-tiers',
    category: 'Analytics & Luck',
    question: 'How do Boris Chen Weekly Tiers and the upgraded Start / Sit Advisor work?',
    summary: 'Pulls live weekly consensus tiers from borischen.co, overlays your league rosters, and combines tiers with Projected PPG for Start/Sit swaps.',
    details: [
      'Weekly Tiers (borischen.co) clusters FantasyPros Expert Consensus Rankings (ECR) using a Gaussian Mixture Model into natural performance tiers (Tier 1 = elite must-starts, Tier 2 = strong starters, etc.) across QB, RB, WR, TE, FLEX, K, and DEF.',
      'Your league’s scoring format (PPR, Half-PPR, or Standard) is automatically detected from Sleeper scoring_settings, and every player chip shows whether they are on Your Roster, rostered by another team, or an available Free Agent.',
      'Start / Sit Advisor checks both Boris Chen Weekly Tiers (using FLEX tiers for FLEX slots and positional tiers for QB/RB/WR/TE/K/DEF) and your league’s weighted Projected PPG—flagging swaps when a bench player sits in a strictly better Boris Chen tier or holds a clear projection edge.',
    ],
    example: {
      title: 'Example (Tier-backed Start / Sit swap)',
      text: 'If your starting FLEX WR is ranked in Boris Chen FLEX Tier 5 (11.2 proj PPG) while a bench RB is ranked in FLEX Tier 2 (14.6 proj PPG), the advisor flags: Start Bench RB over Starter WR (+3 Boris Tiers · +3.4 proj pts).',
    },
    context:
      'Expert consensus tiers reflect the upcoming week’s exact NFL matchups, injuries, and Vegas totals—complementing our historical rolling PPG projection so you never get burned by starting a player on a bad matchup or returning from injury.',
  },
  {
    id: 'draft-grades',
    category: 'Drafts & Players',
    question: 'How do Manager Draft Grades, Steals, and Busts work?',
    summary: 'Grades every draft pick by comparing where they were drafted at their position vs. where they finished.',
    details: [
      'Each pick gets a Drafted Positional Rank (e.g., the 12th WR selected = WR12) and is compared against their Actual Season Positional Rank in your league’s scoring.',
      'Value Score = Drafted Positional Rank − Actual Positional Rank. If a drafted player finishes the season with no recorded scoring rank, they are assigned a −15 Value Score fallback.',
      'Manager Draft Grade computes a position-weighted average Value Score across all picks by that manager (RB/WR = 1.25×, QB/TE = 1.0×, K/DEF = 0.45×) so core skill-position hits and misses matter more than late kickers/defenses: A+ (≥ 12), A (≥ 7), B+ (≥ 3), B (≥ 0), C+ (≥ −4), C (≥ −8), D (< −8).',
      'Biggest Draft Steals filter to Round 3+ picks with positive season points; Biggest Draft Busts filter to Rounds 1–6.',
    ],
    example: {
      title: 'Example (WR steal vs. RB bust)',
      text: 'Draft a WR in Round 6 as the 25th WR off the board (WR25) who finishes #8 among WRs (WR8) → Value Score = 25 − 8 = +17 (Steal). Draft an RB in Round 1 as RB3 who finishes RB22 → Value Score = 3 − 22 = −19 (Bust). If a manager’s 15 picks average +7.4 Value Score, they earn an A grade.',
    },
    context:
      'Comparing positional draft rank rather than raw overall pick number keeps QBs, TEs, RBs, and WRs on an equal footing. Filtering Steals to Round 3+ highlights true mid/late-round league winners, while limiting Busts to Rounds 1–6 focuses on misses that hurt core capital (you can also switch Draft Report seasons to review 2024 and 2025).',
  },
  {
    id: 'player-projections',
    category: 'Drafts & Players',
    question: 'How are Projected PPG, Floor/Ceiling, and Boom/Bust % calculated?',
    summary: 'Weighted rolling projection blending prior season, current season, and recent 4-week form across active games.',
    details: [
      'Only active weeks where a player scored non-zero points are counted so bye weeks and inactive games do not drag averages down.',
      'Proj. PPG blends 20% prior season PPG + 30% current season PPG + 50% last 4 active games (if no prior season is synced, it weights 40% current season + 60% last 4 games; if only historical seasons exist, 65% latest season + 35% last 4 games).',
      'Floor = max(0, Proj. PPG − Career Weekly Stdev) and Ceiling = Proj. PPG + Career Weekly Stdev across all synced active weeks.',
      'Boom % = share of active weeks with ≥ 20.0 pts; Bust % = share of active weeks under 8.0 pts.',
    ],
    example: {
      title: 'Example (Multi-season RB projection)',
      text: 'An RB averaged 14.0 PPG last season, averages 16.0 PPG this season, and 20.0 PPG over his last 4 active games, with a Career Stdev of 5.5 pts. Proj. PPG = (0.20 × 14.0) + (0.30 × 16.0) + (0.50 × 20.0) = 17.6 PPG, giving a 12.1 Floor and 23.1 Ceiling. Across 20 active weeks with six 20+ games and three < 8 games, Boom % = 30.0% and Bust % = 15.0%.',
    },
    context:
      'Weighting 50% on the last 4 active games lets breakout usage or scheme changes show up quickly while keeping prior-year sample size as an anchor. Floor/Ceiling and Boom/Bust % help with roster construction: pick high-Floor players when favored, and high-Ceiling/Boom players when projected as an underdog.',
  },
  {
    id: 'trades-pickups',
    category: 'Trades, Waivers & Start/Sit',
    question: 'How are Trade Scorecard winners, Best Pickups, and Start/Sit Advisor scored?',
    summary: 'Measures post-transaction output while the player is actually on the acquiring roster, plus projected swap gains.',
    details: [
      'Trade Scorecard sums each acquired player’s points from the trade week through the rest of the season while on the receiving team’s roster. The side with more post-trade player points is flagged as the points leader, with draft picks and FAAB shown alongside.',
      'Best Waiver & Free Agency Pickups sum a player’s points from the pickup week until they are next dropped by that manager (or season end), tracking both Total Post-Pickup Pts and Starter Pts (weeks actually started).',
      'Start / Sit Advisor checks every eligible bench-for-starter swap and recommends a move whenever a bench player’s Proj. PPG beats an active starter by at least +0.5 PPG.',
    ],
    example: {
      title: 'Example (Week 5 trade & Week 4 waiver add)',
      text: 'In Week 5, Team A sends RB Smith to Team B for WR Jones + $15 FAAB. From Week 5 onward, WR Jones scores 114.2 pts for Team A while RB Smith scores 88.6 pts for Team B → Team A leads +25.6 pts on the scorecard. Separately, if Team B added WR Lee in Week 4 and dropped him in Week 11, only Lee’s Weeks 4–11 points on Team B count toward his Best Pickups rank.',
    },
    context:
      'Counting only post-transaction points while rostered avoids giving a manager credit for points scored earlier in the season on someone else’s team or after being dropped. For Trade Scorecard, remember to factor in future draft picks and FAAB when evaluating dynasty or deadline deals.',
  },
  {
    id: 'dynasty-history',
    category: 'Dynasty & History',
    question: 'How do Dynasty Windows, Pick Inventory, and H2H Rivalries work?',
    summary: 'Follows multi-season Sleeper league history, future rookie pick ownership, and roster age curves.',
    details: [
      'Head-to-Head Rivalry Matrix and All-Time Records follow Sleeper’s previous_league_id chain backward across seasons and group teams by manager owner_id, so team renames remain unified.',
      'In Dynasty Hub, Future Draft Pick Inventory initializes each team’s upcoming rookie rounds (default 3 rounds, or higher if league settings/traded picks specify more) and applies all traded future picks.',
      'Competitive Window uses standings rank, average roster age (excluding DEF), and future 1st-round pick capital: Top-half teams are Win-Now Contender (avg age ≥ 26.2) or Young Contender (< 26.2); bottom-half teams are Rebuilding (avg age < 25.5 or more 1st-round picks than upcoming draft years) or Retooling.',
    ],
    example: {
      title: 'Example (12-team Dynasty window tags)',
      text: 'Team #3 overall with an average roster age of 24.8 is tagged Young Contender, while Team #2 with avg age 27.1 is Win-Now Contender. Team #10 holding four 1st-round picks across the next 3 rookie drafts (or an avg age of 24.6) is tagged Rebuilding, whereas a #9 team with 3 own picks and avg age 26.8 lands in Retooling.',
    },
    context:
      'Grouping rivalries by Sleeper owner_id keeps your multi-year record intact even if friends rebrand their team every August. In Dynasty Hub, Net Pick Delta shows at a glance which teams are buying championships vs. stockpiling future rookie capital.',
  },
  {
    id: 'awards-snapshots-cache',
    category: 'League Awards & Data',
    question: 'How do League Awards, Weekly History, and Data Refresh work?',
    summary: 'Tracks weekly superlatives, builds week-by-week standings progression live, and serves a 5-minute cache.',
    details: [
      'League Awards scan every completed week for single-week High Score, Low Score, Biggest Blowout (largest matchup margin), Closest Nail-Biter (smallest non-tie margin), Worst Bench Blunder (largest Optimal Max PF − Actual Starter PF gap in a week), and Longest Win Streak.',
      'History replays every completed regular-season week directly from Sleeper matchup data so you can toggle Week 1 through the latest week and inspect weekly scores, rank swings, cumulative standings, and simulated Playoff % trends.',
      'API responses are cached on the server for 5 minutes (300 seconds) so multiple friends browsing at once get instant loads. Clicking Refresh forces a live reload from Sleeper (?refresh=1) and updates the cache.',
    ],
    example: {
      title: 'Example (Bench Blunder & Weekly History toggle)',
      text: 'If a manager’s starters score 96.0 pts in Week 8 while their legal optimal lineup would have scored 134.5 pts, that 38.5-pt gap stands as their Week 8 bench blunder—if it’s the biggest single-week gap league-wide, it takes Worst Bench Blunder. In History, clicking Week 4 lets you see who sat in 1st place and what everyone’s Playoff % was after Week 4.',
    },
    context:
      'The 5-minute server cache keeps the hosted app snappy when the whole league checks standings after Monday Night Football while staying gentle on Sleeper’s API rate limits. Running Sync Past Seasons clears the cache automatically so newly synced player logs appear immediately.',
  },
  {
    id: 'what-if-playoff-machine',
    category: 'Playoffs & Standings',
    question: 'How does the Interactive "What-If" Playoff Machine work?',
    summary: 'Locks your picked winners across remaining (or replayed) weeks and reruns 2,000 Monte Carlo simulations live.',
    details: [
      'Click any team in a scheduled matchup to lock them as the winner; unpicked games continue to simulate via each team’s weekly scoring mean and standard deviation.',
      'Shows live Playoff % Swing (Scenario vs. Baseline), 1st Seed %, and Projected Wins delta for every team in the league.',
      'Includes a "My Team Wins Out" shortcut when your roster is pinned, plus Time-Machine mode ("Simulate from after Week N") so you can replay late-season races even on completed seasons.',
    ],
    context:
      'Built for late-season playoff chaos — instantly test tiebreakers, clinching paths, and exactly which league mates you need to root against.',
  },
  {
    id: 'trade-calculator-fantasycalc',
    category: 'Trades & Lineup Tools',
    question: 'How does the Interactive Trade Calculator value players and picks?',
    summary: 'Combines live FantasyCalc crowdsourced market values with your league’s exact starter slots and optimal PPG.',
    details: [
      'Pulls real-time player and Dynasty draft-pick values from FantasyCalc (derived from millions of real Sleeper trades), automatically matched to your league’s Redraft/Dynasty, 1QB/Superflex, PPR/Half/Std, and team-count settings.',
      'Applies a transparent stud consolidation adjustment on uneven packages (e.g., 2-for-1 or 3-for-1) to reflect free roster-spot value.',
      'Calculates Before vs. After Optimal Starter Lineup PPG and League Market-Value Power Rank for both teams, with a one-click "Copy Trade Pitch" for Sleeper chat.',
    ],
    context:
      'Market value tells you whether a deal is fair in the abstract; Starter PPG delta tells you whether it actually makes your Sunday starting lineup better.',
  },
  {
    id: 'tuesday-recap',
    category: 'League Awards & Data',
    question: 'What is the One-Click Tuesday League Recap?',
    summary: 'Generates a shareable weekly newsletter (copy-paste text + downloadable PNG card) for any completed week.',
    details: [
      'Automatically spotlights Weekly MVP, Toilet Bowl, Closest Nail-Biter, Biggest Blowout, Bench Blunder of the Week, Standings Risers/Fallers, Next Week’s Game of the Week, and the full scoreboard.',
      'Available from Standings, Weekly Matchups, and Season Wrapped with both Copy for League Chat (Sleeper/Discord/iMessage) and Download PNG Card.',
    ],
  },
  {
    id: 'root-boo-finder-trending',
    category: 'Trades & Lineup Tools',
    question: 'How do Root & Boo Hub, Auto Trade Finder, and Live Trending Waiver Radar work?',
    summary: 'Three live in-season tools built for multi-league Sundays, automated trade discovery, and fast waiver reaction.',
    details: [
      'Root & Boo Sunday Hub scans all of a Sleeper user’s active NFL leagues in parallel to show a 1-screen scoreboard, Out/IR/Empty starter alerts, ROOT FOR players, BOO opponent players, and Cross-League Conflicts.',
      'Auto Trade Finder (inside Trade Calculator) scans every league mate’s roster using live FantasyCalc values + optimal Starter PPG to generate realistic 1-for-1, 2-for-1, and 1-for-2 win-win offers you can tweak in the builder or copy to Sleeper chat.',
      'Live Trending Waiver Radar (top of Trades & Waivers) pulls real-time 24h/48h/7d Sleeper nationwide add/drop spikes, filters down to available Free Agents in your league, overlays Boris Chen weekly tiers, and flags any player on your roster being mass-dropped.',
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
        item.details.some((d) => d.toLowerCase().includes(q)) ||
        (item.example &&
          (item.example.title.toLowerCase().includes(q) ||
            item.example.text.toLowerCase().includes(q))) ||
        (item.context && item.context.toLowerCase().includes(q))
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
              Plain-English formulas, worked examples, and context for every metric on the dashboard
            </div>
          </div>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search metrics (e.g. luck, draft, playoff, example)..."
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
                {item.example && (
                  <div className="faq-callout faq-example">
                    <div className="faq-callout-label">{item.example.title}</div>
                    <p>{item.example.text}</p>
                  </div>
                )}
                {item.context && (
                  <div className="faq-callout faq-context">
                    <div className="faq-callout-label">Why It Matters &amp; Context</div>
                    <p>{item.context}</p>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
