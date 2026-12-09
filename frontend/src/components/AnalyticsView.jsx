import React from 'react';
import { InfoTip } from './SharedUI.jsx';

export default function AnalyticsView({
  analyticsData,
  loading,
  error,
  Avatar,
  onSelectTeam,
}) {
  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !analyticsData) {
    return <div className="card empty-state">Calculating coach efficiency and all-play luck...</div>;
  }
  if (!analyticsData?.teams?.length) {
    return <div className="card empty-state">No manager analytics available yet.</div>;
  }

  const byLuck = [...analyticsData.teams].sort((a, b) => b.luck_wins - a.luck_wins);
  const byEfficiency = [...analyticsData.teams].sort(
    (a, b) => b.coach_efficiency_pct - a.coach_efficiency_pct
  );

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>All-Play Record &amp; Luck Index</h2>
            <div className="manager-name">
              Compares actual wins against expected wins if every team played all opponents each week ({analyticsData.completed_weeks} completed weeks)
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Team</th>
                <th className="num">Actual</th>
                <th className="num">All-Play</th>
                <th className="num">
                  All-Play %
                  <InfoTip
                    label="About All-Play %"
                    text="Schedule-neutral win rate: percentage of all matchups you'd win if you played every team in the league each week (50% = average)."
                  />
                </th>
                <th className="num">
                  Exp. Wins
                  <InfoTip
                    label="About Expected Wins"
                    text="All-Play % multiplied by completed weeks — the number of wins your weekly scoring normally earns with an average schedule."
                  />
                </th>
                <th className="num">
                  Luck (+/-)
                  <InfoTip
                    label="About Luck Index"
                    text="Actual Wins minus Expected Wins. Positive (+) means favorable matchup timing; negative (−) means frequently running into weekly high-scorers."
                  />
                </th>
              </tr>
            </thead>
            <tbody>
              {byLuck.map((team) => (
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
                    {team.actual_wins}-{team.actual_losses}
                    {team.actual_ties > 0 ? `-${team.actual_ties}` : ''}
                  </td>
                  <td className="num">
                    {team.all_play_wins}-{team.all_play_losses}
                    {team.all_play_ties > 0 ? `-${team.all_play_ties}` : ''}
                  </td>
                  <td className="num">{team.all_play_win_pct.toFixed(1)}%</td>
                  <td className="num">{team.expected_wins.toFixed(2)}</td>
                  <td className={`num ${team.luck_wins >= 0 ? 'positive' : 'negative'}`}>
                    {team.luck_wins >= 0 ? `+${team.luck_wins.toFixed(2)}` : team.luck_wins.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Coach Rating (Optimal Lineup Efficiency)</h2>
            <div className="manager-name">
              Actual starter points vs. maximum possible optimal lineup points
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Coach #</th>
                <th>Team</th>
                <th className="num">Actual PF</th>
                <th className="num">
                  Optimal Max PF
                  <InfoTip
                    label="About Optimal Max PF"
                    text="Highest total starter points you could have scored across completed weeks using the best legal lineup on your roster."
                  />
                </th>
                <th className="num">Bench Pts Left</th>
                <th className="num">
                  Efficiency
                  <InfoTip
                    label="About Coach Efficiency"
                    text="(Actual Starter PF ÷ Optimal Max PF) × 100. Green ≥ 88%, Blue 80%–87.9%, Red < 80%."
                  />
                </th>
              </tr>
            </thead>
            <tbody>
              {byEfficiency.map((team, idx) => (
                <tr key={team.roster_id}>
                  <td>
                    <span className={`rank-pill ${idx === 0 ? 'rank-1' : ''}`}>{idx + 1}</span>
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
                  <td className="num">{team.actual_points.toFixed(2)}</td>
                  <td className="num">{team.optimal_points.toFixed(2)}</td>
                  <td className="num negative">-{team.bench_points_lost.toFixed(2)}</td>
                  <td className="num">
                    <span
                      className={`odds-pill ${
                        team.coach_efficiency_pct >= 88
                          ? 'odds-high'
                          : team.coach_efficiency_pct >= 80
                          ? 'odds-mid'
                          : 'odds-low'
                      }`}
                    >
                      {team.coach_efficiency_pct.toFixed(1)}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
