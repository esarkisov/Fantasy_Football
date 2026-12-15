import React from 'react';
import { Avatar, InfoTip, formatRecord, winPct } from './SharedUI.jsx';
import { downloadCsv } from '../utils/csv.js';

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
  onSort,
  onSelectTeam,
  onOpenRecap,
  onOpenPlayers,
}) {
  return (
    <div className="dashboard-grid">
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
                onClick={() =>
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
                  )
                }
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
            <table>
              <thead>
                <tr>
                  <th><button type="button" onClick={() => onSort('rank')}>#</button></th>
                  <th>Team</th>
                  <th className="num"><button type="button" onClick={() => onSort('wins')}>Record</button></th>
                  <th className="num">
                    Win %
                    <InfoTip
                      label="About Win %"
                      text="Actual winning percentage: (Wins + 0.5 × Ties) ÷ Games Played."
                    />
                  </th>
                  <th className="num"><button type="button" onClick={() => onSort('fpts')}>PF</button></th>
                  <th className="num"><button type="button" onClick={() => onSort('fpts_against')}>PA</button></th>
                  <th className="num"><button type="button" onClick={() => onSort('diff')}>Diff</button></th>
                  <th className="num">
                    <button type="button" onClick={() => onSort('playoff_pct')}>Playoff %</button>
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
  );
}
