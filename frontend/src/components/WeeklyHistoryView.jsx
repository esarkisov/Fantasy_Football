import React from 'react';
import PlayoffTrendChart from './PlayoffTrendChart.jsx';
import { Avatar, InfoTip, formatRecord } from './SharedUI.jsx';
import { downloadCsv } from '../utils/csv.js';

export default function WeeklyHistoryView({
  leagueId,
  weeklyHistory,
  loading,
  error,
  activeWeekObj,
  onSelectWeek,
  onSelectTeam,
  seasonsData,
}) {
  const historyTrend = weeklyHistory?.trend || { weekKeys: [], teams: [] };

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Weekly History &amp; Standings Progression</h2>
            <div className="manager-name">
              {weeklyHistory?.season ? `${weeklyHistory.season} Season · ` : ''}
              Toggle any completed week to inspect weekly scores, matchups, and standings
            </div>
          </div>
          {weeklyHistory?.weeks?.length > 0 && activeWeekObj && (
            <div className="controls">
              <button
                type="button"
                className="btn btn-secondary modal-close"
                disabled={activeWeekObj.week <= weeklyHistory.weeks[0].week}
                onClick={() => {
                  const idx = weeklyHistory.weeks.findIndex((w) => w.week === activeWeekObj.week);
                  if (idx > 0) onSelectWeek(weeklyHistory.weeks[idx - 1].week);
                }}
              >
                &larr; Prev Week
              </button>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                disabled={
                  activeWeekObj.week >=
                  weeklyHistory.weeks[weeklyHistory.weeks.length - 1].week
                }
                onClick={() => {
                  const idx = weeklyHistory.weeks.findIndex((w) => w.week === activeWeekObj.week);
                  if (idx >= 0 && idx < weeklyHistory.weeks.length - 1) {
                    onSelectWeek(weeklyHistory.weeks[idx + 1].week);
                  }
                }}
              >
                Next Week &rarr;
              </button>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() =>
                  downloadCsv(
                    `weekly-history-${weeklyHistory.season || leagueId}-week-${activeWeekObj.week}.csv`,
                    [
                      'Rank',
                      'Team',
                      'Manager',
                      `Week ${activeWeekObj.week} Pts`,
                      'Matchup Result',
                      'Opponent',
                      'Wins',
                      'Losses',
                      'Ties',
                      'Cumulative PF',
                      'Cumulative PA',
                      'Playoff %',
                    ],
                    activeWeekObj.teams.map((t) => [
                      t.rank,
                      t.team_name,
                      t.display_name,
                      t.week_points.toFixed(2),
                      t.week_result,
                      t.opponent_name || 'BYE',
                      t.wins,
                      t.losses,
                      t.ties,
                      t.fpts.toFixed(2),
                      t.fpts_against.toFixed(2),
                      t.playoff_pct ?? '',
                    ])
                  )
                }
              >
                Export CSV
              </button>
            </div>
          )}
        </div>

        {error && <div className="error-banner">{error}</div>}

        {loading ? (
          <div className="empty-state">Loading week-by-week history...</div>
        ) : !weeklyHistory?.weeks?.length ? (
          <div className="empty-state">No completed regular-season weeks found yet.</div>
        ) : (
          <>
            <div className="position-filters">
              {weeklyHistory.weeks.map((wk) => (
                <button
                  type="button"
                  key={wk.week}
                  className={`badge filter-pill ${activeWeekObj?.week === wk.week ? 'active' : ''}`}
                  onClick={() => onSelectWeek(wk.week)}
                >
                  Week {wk.week}
                </button>
              ))}
            </div>

            {activeWeekObj && (
              <>
                <div className="badges" style={{ marginBottom: 14 }}>
                  <span className="badge badge-accent">
                    Standings Through Week {activeWeekObj.week}
                  </span>
                  {activeWeekObj.leader_name && (
                    <span className="badge">1st Place: {activeWeekObj.leader_name}</span>
                  )}
                  {activeWeekObj.top_scorer && (
                    <span className="badge">
                      Week {activeWeekObj.week} High Score: {activeWeekObj.top_scorer.team_name} (
                      {activeWeekObj.top_scorer.points.toFixed(2)})
                    </span>
                  )}
                </div>

                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Team</th>
                        <th className="num">Wk {activeWeekObj.week} Pts</th>
                        <th>Wk {activeWeekObj.week} Matchup</th>
                        <th className="num">Record</th>
                        <th className="num">PF</th>
                        <th className="num">PA</th>
                        <th className="num">
                          Playoff %
                          <InfoTip
                            label="About Weekly Playoff %"
                            text="Simulated playoff probability as of this specific week, based on cumulative standings through this week and remaining schedule."
                          />
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeWeekObj.teams.map((team) => {
                        const oddsClass =
                          team.playoff_pct == null
                            ? ''
                            : team.playoff_pct >= 70
                            ? 'odds-high'
                            : team.playoff_pct >= 30
                            ? 'odds-mid'
                            : 'odds-low';
                        return (
                          <tr key={team.roster_id}>
                            <td>
                              <span className={`rank-pill ${team.rank === 1 ? 'rank-1' : ''}`}>
                                {team.rank}
                              </span>
                              {team.rank_change !== 0 && (
                                <span
                                  className={`manager-name ${
                                    team.rank_change > 0 ? 'positive' : 'negative'
                                  }`}
                                  style={{ marginLeft: 6, fontWeight: 700 }}
                                >
                                  {team.rank_change > 0
                                    ? `▲${team.rank_change}`
                                    : `▼${Math.abs(team.rank_change)}`}
                                </span>
                              )}
                            </td>
                            <td>
                              <button
                                type="button"
                                className="team-cell player-link-btn"
                                onClick={() => onSelectTeam(team)}
                              >
                                <Avatar src={team.avatar_url} name={team.team_name} />
                                <div>
                                  <div className="team-name">{team.team_name}</div>
                                  <div className="manager-name">{team.display_name}</div>
                                </div>
                              </button>
                            </td>
                            <td className="num">{team.week_points.toFixed(2)}</td>
                            <td>
                              {team.opponent_name ? (
                                <span>
                                  <strong
                                    className={
                                      team.week_result === 'W'
                                        ? 'positive'
                                        : team.week_result === 'L'
                                        ? 'negative'
                                        : ''
                                    }
                                  >
                                    {team.week_result}
                                  </strong>{' '}
                                  vs {team.opponent_name} (
                                  {team.opponent_points?.toFixed(2) ?? '0.00'})
                                </span>
                              ) : (
                                <span className="manager-name">BYE</span>
                              )}
                            </td>
                            <td className="num">{formatRecord(team)}</td>
                            <td className="num">{team.fpts.toFixed(2)}</td>
                            <td className="num">{team.fpts_against.toFixed(2)}</td>
                            <td className="num">
                              {team.playoff_pct != null ? (
                                <span className={`odds-pill ${oddsClass}`}>
                                  {team.playoff_pct.toFixed(1)}%
                                </span>
                              ) : (
                                '—'
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </section>

      {historyTrend.weekKeys.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Playoff % Trend Across Weeks</h2>
              <div className="manager-name">
                Tracks how each team&apos;s simulated playoff odds evolved week by week
              </div>
            </div>
          </div>
          <PlayoffTrendChart weekKeys={historyTrend.weekKeys} teams={historyTrend.teams} />
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  {historyTrend.weekKeys.map((wk) => (
                    <th className="num" key={wk.key}>
                      {wk.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {historyTrend.teams.map((team) => (
                  <tr key={team.roster_id}>
                    <td className="team-name">{team.team_name}</td>
                    {historyTrend.weekKeys.map((wk) => {
                      const entry = team.byWeek[wk.key];
                      return (
                        <td className="num" key={wk.key}>
                          {entry?.playoff_pct != null ? `${entry.playoff_pct.toFixed(1)}%` : '—'}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {seasonsData?.all_time?.length > 0 && seasonsData.seasons.length > 1 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>All-Time League Records ({seasonsData.seasons.length} Seasons)</h2>
              <div className="manager-name">
                Career totals chained across linked Sleeper seasons
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Manager / Team</th>
                  <th className="num">Seasons</th>
                  <th className="num">Titles</th>
                  <th className="num">Career Record</th>
                  <th className="num">Win %</th>
                  <th className="num">Career PF</th>
                </tr>
              </thead>
              <tbody>
                {seasonsData.all_time.map((entry) => (
                  <tr key={entry.owner_id || entry.team_name}>
                    <td>
                      <div className="team-cell">
                        <Avatar src={entry.avatar_url} name={entry.team_name} />
                        <div>
                          <div className="team-name">{entry.team_name}</div>
                          <div className="manager-name">{entry.display_name}</div>
                        </div>
                      </div>
                    </td>
                    <td className="num">{entry.seasons_played}</td>
                    <td className="num">{entry.championships}</td>
                    <td className="num">
                      {entry.wins}-{entry.losses}
                      {entry.ties > 0 ? `-${entry.ties}` : ''}
                    </td>
                    <td className="num">{entry.win_pct.toFixed(1)}%</td>
                    <td className="num">{entry.fpts.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
