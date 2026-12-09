import React from 'react';
import { Avatar, InfoTip, formatRecord } from './SharedUI.jsx';

export default function PlayoffsView({
  playoffOdds,
  loading,
  error,
  standings,
  onSelectTeam,
}) {
  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2>Playoff Probability</h2>
          <div className="manager-name">
            {playoffOdds
              ? playoffOdds.remaining_weeks > 0
                ? `${playoffOdds.simulations.toLocaleString()} Monte Carlo simulations across ${playoffOdds.remaining_weeks} remaining regular-season week(s) · Top ${playoffOdds.playoff_teams} qualify`
                : `Regular season complete (${playoffOdds.regular_season_weeks} weeks) · Top ${playoffOdds.playoff_teams} qualify`
              : 'Simulating remaining regular-season matchups...'}
          </div>
        </div>
      </div>

      {error ? (
        <div className="error-banner">{error}</div>
      ) : loading && !playoffOdds ? (
        <div className="empty-state">Running playoff simulations...</div>
      ) : !playoffOdds?.teams?.length ? (
        <div className="empty-state">No playoff projection data available.</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Team</th>
                <th className="num">Record</th>
                <th className="num">Avg / Wk</th>
                <th className="num">StDev</th>
                <th className="num">Proj. Wins</th>
                <th className="num">Proj. PF</th>
                <th className="num">
                  1st Seed %
                  <InfoTip
                    label="About 1st Seed %"
                    text="Share of 2,000 simulated regular-season finishes where this team claims the #1 overall seed."
                  />
                </th>
                <th>
                  Playoff Chance
                  <InfoTip
                    label="About Playoff Chance"
                    text="Share of 2,000 Monte Carlo simulations (using each team's weekly scoring mean, stdev, and remaining Sleeper schedule) where this team qualifies for playoffs."
                  />
                </th>
              </tr>
            </thead>
            <tbody>
              {[...playoffOdds.teams]
                .sort((a, b) => (b.playoff_pct - a.playoff_pct) || (a.rank - b.rank))
                .map((team) => {
                  const oddsClass =
                    team.playoff_pct >= 75
                      ? 'odds-high'
                      : team.playoff_pct >= 25
                      ? 'odds-mid'
                      : 'odds-low';
                  const fallbackStanding = standings.find((s) => s.roster_id === team.roster_id);
                  return (
                    <tr key={team.roster_id}>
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
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="num">
                        {team.wins != null
                          ? formatRecord(team)
                          : fallbackStanding
                          ? formatRecord(fallbackStanding)
                          : '—'}
                      </td>
                      <td className="num">{team.avg_weekly_points.toFixed(1)}</td>
                      <td className="num">±{team.weekly_stdev.toFixed(1)}</td>
                      <td className="num">{team.projected_wins.toFixed(1)}</td>
                      <td className="num">{team.projected_fpts.toFixed(1)}</td>
                      <td className="num">{team.top_seed_pct.toFixed(1)}%</td>
                      <td>
                        <div className="odds-bar-cell">
                          <div className="bar-track odds-track">
                            <div
                              className={`bar-fill-odds ${oddsClass}`}
                              style={{ width: `${team.playoff_pct}%` }}
                            />
                          </div>
                          <span className={`odds-pill ${oddsClass}`}>
                            {team.playoff_pct.toFixed(1)}%
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
