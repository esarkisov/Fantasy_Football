import React from 'react';
import { Avatar, InfoTip, formatRecord, winPct } from './SharedUI.jsx';
import { downloadCsv } from '../utils/csv.js';

function SortIndicator({ sortBy, colKey }) {
  const isActive = sortBy?.key === colKey;
  if (!isActive) {
    return (
      <span className="sort-arrow" aria-hidden="true">
        ⇅
      </span>
    );
  }
  return (
    <span className="sort-arrow active" aria-hidden="true">
      {sortBy.dir === 'asc' ? '▲' : '▼'}
    </span>
  );
}

export default function StandingsView({
  standings,
  sortedStandings,
  league,
  leagueId,
  activeSourceCfg,
  playoffByRosterId,
  playoffsLoading,
  myRosterId,
  maxPoints,
  sortBy,
  myMatchup,
  myAdvisorAlerts,
  selectedWeek,
  onSort,
  onSelectTeam,
  onOpenRecap,
  onOpenPlayers,
  onOpenAdvisor,
  onOpenTradeCalc,
  onOpenCommish,
  onOpenMatchups,
  onToast,
}) {
  const myTeam =
    myRosterId != null ? standings.find((t) => t.roster_id === myRosterId) || null : null;
  const myOdds = myTeam ? playoffByRosterId[myTeam.roster_id] : null;
  const myPct = myOdds?.playoff_pct;
  const myOddsClass =
    myPct == null ? '' : myPct >= 75 ? 'odds-high' : myPct >= 25 ? 'odds-mid' : 'odds-low';

  return (
    <div className="standings-stack">
      {myTeam && (
        <section className="my-week-strip" aria-label="My Week Command Center">
          <div className="my-week-left">
            <Avatar src={myTeam.avatar_url} name={myTeam.team_name} size="lg" />
            <div className="my-week-identity">
              <div className="my-week-title-row">
                <span className="you-pill" style={{ marginLeft: 0 }}>
                  MY WEEK
                </span>
                <button
                  type="button"
                  className="player-link-btn my-week-team-name"
                  onClick={() => onSelectTeam(myTeam)}
                >
                  {myTeam.team_name}
                </button>
                <span className="my-week-meta">
                  #{myTeam.rank} · {formatRecord(myTeam)}
                </span>
                {myPct != null && (
                  <span className={`odds-pill ${myOddsClass}`}>
                    {myPct.toFixed(1)}% Playoff Odds
                  </span>
                )}
              </div>

              <div className="my-week-sub-row">
                {myMatchup ? (
                  <button
                    type="button"
                    className="my-week-matchup-chip"
                    onClick={onOpenMatchups}
                    title="Open Weekly Matchups"
                  >
                    <span className="my-week-wk">Wk {myMatchup.week || selectedWeek}</span>
                    <span>
                      vs <strong>{myMatchup.opponent?.team_name || 'TBD'}</strong>
                    </span>
                    {myMatchup.hasScores ? (
                      <span
                        className={
                          myMatchup.myPoints > myMatchup.oppPoints
                            ? 'positive'
                            : myMatchup.myPoints < myMatchup.oppPoints
                            ? 'negative'
                            : ''
                        }
                      >
                        {myMatchup.myPoints.toFixed(1)} – {myMatchup.oppPoints.toFixed(1)}
                      </span>
                    ) : myMatchup.myProj != null && myMatchup.oppProj != null ? (
                      <span className="manager-name">
                        Proj {myMatchup.myProj.toFixed(1)} – {myMatchup.oppProj.toFixed(1)}
                      </span>
                    ) : null}
                  </button>
                ) : (
                  <span className="manager-name">
                    {myTeam.fpts.toFixed(2)} PF · {myTeam.fpts_against.toFixed(2)} PA
                  </span>
                )}

                {Array.isArray(myAdvisorAlerts) && myAdvisorAlerts.length > 0 && (
                  <button
                    type="button"
                    className="my-week-alert-pill"
                    onClick={onOpenAdvisor}
                    title="Jump to Start / Sit Advisor to replace BYE or OUT starters"
                  >
                    <span aria-hidden="true">!</span>
                    <span>
                      {myAdvisorAlerts.length} Starter Alert
                      {myAdvisorAlerts.length === 1 ? '' : 's'}:{' '}
                      {myAdvisorAlerts
                        .slice(0, 2)
                        .map((a) => `${a.name} (${a.reason})`)
                        .join(', ')}
                      {myAdvisorAlerts.length > 2 ? ` +${myAdvisorAlerts.length - 2}` : ''}
                    </span>
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="my-week-actions">
            {activeSourceCfg.supportedTabs.has('advisor') && (
              <button type="button" className="btn btn-sm" onClick={onOpenAdvisor}>
                Fix Lineup
              </button>
            )}
            {activeSourceCfg.supportedTabs.has('trade-calc') && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={onOpenTradeCalc}
              >
                Find Trade
              </button>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onOpenCommish}
            >
              Ask Commish
            </button>
          </div>
        </section>
      )}

      <div className="dashboard-grid standings-grid">
      <section className="card">
        <div className="card-header">
          <h2>League Standings</h2>
          {standings.length > 0 && (
            <div className="controls">
              <button
                type="button"
                className="btn modal-close"
                onClick={onOpenRecap}
              >
                Tuesday Recap
              </button>
              {activeSourceCfg.supportedTabs.has('players') && (
                <button
                  type="button"
                  className="btn btn-secondary modal-close"
                  onClick={onOpenPlayers}
                >
                  Player Totals by Position &rarr;
                </button>
              )}
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() => {
                  downloadCsv(
                    `standings-${league?.season || 'league'}-${leagueId}.csv`,
                    ['Rank', 'Team', 'Manager', 'Wins', 'Losses', 'Ties', 'PF', 'PA', 'Playoff %'],
                    sortedStandings.map((t) => [
                      t.rank,
                      t.team_name,
                      t.display_name,
                      t.wins,
                      t.losses,
                      t.ties,
                      t.fpts.toFixed(2),
                      t.fpts_against.toFixed(2),
                      playoffByRosterId[t.roster_id]?.playoff_pct ?? '',
                    ])
                  );
                  if (onToast) onToast('Exported standings to CSV');
                }}
              >
                Export CSV
              </button>
            </div>
          )}
        </div>
        {standings.length === 0 ? (
          <div className="empty-state">No rosters found for this league.</div>
        ) : (
          <div className="table-wrap">
            <table className="standings-table">
              <thead>
                <tr>
                  <th className={sortBy?.key === 'rank' ? 'sorted-col' : ''}>
                    <button type="button" onClick={() => onSort('rank')}>
                      # <SortIndicator sortBy={sortBy} colKey="rank" />
                    </button>
                  </th>
                  <th>Team</th>
                  <th className={`num ${sortBy?.key === 'wins' ? 'sorted-col' : ''}`}>
                    <button type="button" onClick={() => onSort('wins')}>
                      Record <SortIndicator sortBy={sortBy} colKey="wins" />
                    </button>
                  </th>
                  <th className="num">
                    Win %
                    <InfoTip
                      label="About Win %"
                      text="Actual winning percentage: (Wins + 0.5 × Ties) ÷ Games Played."
                    />
                  </th>
                  <th className={`num ${sortBy?.key === 'fpts' ? 'sorted-col' : ''}`}>
                    <button type="button" onClick={() => onSort('fpts')}>
                      PF <SortIndicator sortBy={sortBy} colKey="fpts" />
                    </button>
                  </th>
                  <th className={`num ${sortBy?.key === 'fpts_against' ? 'sorted-col' : ''}`}>
                    <button type="button" onClick={() => onSort('fpts_against')}>
                      PA <SortIndicator sortBy={sortBy} colKey="fpts_against" />
                    </button>
                  </th>
                  <th className={`num ${sortBy?.key === 'diff' ? 'sorted-col' : ''}`}>
                    <button type="button" onClick={() => onSort('diff')}>
                      Diff <SortIndicator sortBy={sortBy} colKey="diff" />
                    </button>
                  </th>
                  <th className={`num ${sortBy?.key === 'playoff_pct' ? 'sorted-col' : ''}`}>
                    <button type="button" onClick={() => onSort('playoff_pct')}>
                      Playoff % <SortIndicator sortBy={sortBy} colKey="playoff_pct" />
                    </button>
                    <InfoTip
                      label="About Playoff %"
                      text="Share of 2,000 Monte Carlo simulations of the remaining regular season where this team finishes in a playoff spot."
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                {sortedStandings.map((team) => {
                  const diff = team.fpts - team.fpts_against;
                  const odds = playoffByRosterId[team.roster_id];
                  const pct = odds?.playoff_pct;
                  const oddsClass =
                    pct == null
                      ? ''
                      : pct >= 75
                      ? 'odds-high'
                      : pct >= 25
                      ? 'odds-mid'
                      : 'odds-low';
                  const isMine = myRosterId != null && team.roster_id === myRosterId;
                  return (
                    <tr key={team.roster_id} className={isMine ? 'row-my-team' : ''}>
                      <td>
                        <span className={`rank-pill ${team.rank === 1 ? 'rank-1' : ''}`}>
                          {team.rank}
                        </span>
                      </td>
                      <td>
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <button
                              type="button"
                              className="player-link-btn"
                              onClick={() => onSelectTeam(team)}
                            >
                              {team.team_name}
                            </button>
                            {isMine && <span className="you-pill">YOU</span>}
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="num">{formatRecord(team)}</td>
                      <td className="num">{winPct(team)}</td>
                      <td className="num">{team.fpts.toFixed(2)}</td>
                      <td className="num">{team.fpts_against.toFixed(2)}</td>
                      <td className={`num ${diff >= 0 ? 'positive' : 'negative'}`}>
                        {diff >= 0 ? `+${diff.toFixed(2)}` : diff.toFixed(2)}
                      </td>
                      <td className="num">
                        {playoffsLoading && pct == null ? (
                          <span className="manager-name">...</span>
                        ) : pct == null ? (
                          <span className="manager-name">—</span>
                        ) : (
                          <span className={`odds-pill ${oddsClass}`}>{pct.toFixed(1)}%</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <h2>Points For vs. Against</h2>
          <div className="chart-legend">
            <span><i className="legend-dot" style={{ background: 'var(--accent)' }} />PF</span>
            <span><i className="legend-dot" style={{ background: 'var(--secondary)' }} />PA</span>
          </div>
        </div>
        <div className="bar-list">
          {standings.map((team) => (
            <div key={team.roster_id}>
              <div className="bar-row-header">
                <span>{team.team_name}</span>
                <span>{team.fpts.toFixed(1)} / {team.fpts_against.toFixed(1)}</span>
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill-pf"
                  style={{ width: `${(team.fpts / maxPoints) * 100}%` }}
                />
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill-pa"
                  style={{ width: `${(team.fpts_against / maxPoints) * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>
      </div>
    </div>
  );
}
