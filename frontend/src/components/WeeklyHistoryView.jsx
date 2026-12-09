import React, { useMemo } from 'react';
import PlayoffTrendChart from './PlayoffTrendChart.jsx';
import { Avatar, InfoTip, formatRecord, winPct } from './SharedUI.jsx';
import { downloadCsv } from '../utils/csv.js';

export default function WeeklyHistoryView({
  leagueId,
  weeklyHistory,
  loading,
  error,
  activeWeekObj,
  selectedWeek,
  onSelectWeek,
  onSelectTeam,
  seasonsData,
}) {
  const historyTrend = weeklyHistory?.trend || { weekKeys: [], teams: [] };
  const weeks = weeklyHistory?.weeks || [];
  const isEndOfSeason = selectedWeek === 'eos' && weeks.length > 0;

  const endOfSeasonSummary = useMemo(() => {
    if (!weeks.length) return null;
    const lastWeek = weeks[weeks.length - 1];
    const perTeamScores = new Map();
    let seasonHighWeek = null;

    for (const wk of weeks) {
      for (const t of wk.teams || []) {
        const pts = Number(t.week_points ?? 0);
        if (!perTeamScores.has(t.roster_id)) {
          perTeamScores.set(t.roster_id, {
            best: { week: wk.week, points: pts },
            worst: { week: wk.week, points: pts },
            games: 0,
            totalWeekPts: 0,
          });
        }
        const entry = perTeamScores.get(t.roster_id);
        entry.games += 1;
        entry.totalWeekPts += pts;
        if (pts > entry.best.points) entry.best = { week: wk.week, points: pts };
        if (pts < entry.worst.points) entry.worst = { week: wk.week, points: pts };

        if (!seasonHighWeek || pts > seasonHighWeek.points) {
          seasonHighWeek = {
            team_name: t.team_name,
            points: pts,
            week: wk.week,
          };
        }
      }
    }

    const teams = (lastWeek.teams || []).map((t) => {
      const stats = perTeamScores.get(t.roster_id);
      const gamesPlayed = Math.max(1, (t.wins || 0) + (t.losses || 0) + (t.ties || 0));
      const fpts = Number(t.fpts ?? 0);
      const fptsAgainst = Number(t.fpts_against ?? 0);
      return {
        ...t,
        avg_points: fpts / gamesPlayed,
        point_diff: fpts - fptsAgainst,
        best_week: stats?.best || null,
        worst_week: stats?.worst || null,
      };
    });

    const topScorer = teams.reduce(
      (best, t) => (!best || (t.fpts ?? 0) > (best.fpts ?? 0) ? t : best),
      null
    );

    const isCompleteSeason =
      weeklyHistory?.regular_season_weeks != null &&
      weeklyHistory?.completed_weeks >= weeklyHistory.regular_season_weeks;

    return {
      firstWeek: weeks[0].week,
      lastWeek: lastWeek.week,
      leaderName: lastWeek.leader_name || teams[0]?.team_name || null,
      topScorer,
      seasonHighWeek,
      isCompleteSeason,
      teams,
    };
  }, [weeks, weeklyHistory?.completed_weeks, weeklyHistory?.regular_season_weeks]);

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Weekly History &amp; Standings Progression</h2>
            <div className="manager-name">
              {weeklyHistory?.season ? `${weeklyHistory.season} Season · ` : ''}
              Toggle any completed week or End of Season to inspect scores, matchups, and full-season records
            </div>
          </div>
          {weeks.length > 0 && activeWeekObj && (
            <div className="controls">
              <button
                type="button"
                className="btn btn-secondary modal-close"
                disabled={!isEndOfSeason && activeWeekObj.week <= weeks[0].week}
                onClick={() => {
                  if (isEndOfSeason) {
                    onSelectWeek(weeks[weeks.length - 1].week);
                    return;
                  }
                  const idx = weeks.findIndex((w) => w.week === activeWeekObj.week);
                  if (idx > 0) onSelectWeek(weeks[idx - 1].week);
                }}
              >
                &larr; Prev Week
              </button>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                disabled={isEndOfSeason}
                onClick={() => {
                  const idx = weeks.findIndex((w) => w.week === activeWeekObj.week);
                  if (idx >= 0 && idx < weeks.length - 1) {
                    onSelectWeek(weeks[idx + 1].week);
                  } else {
                    onSelectWeek('eos');
                  }
                }}
              >
                {!isEndOfSeason && activeWeekObj.week >= weeks[weeks.length - 1].week
                  ? 'End of Season →'
                  : 'Next Week →'}
              </button>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() => {
                  if (isEndOfSeason && endOfSeasonSummary) {
                    downloadCsv(
                      `weekly-history-${weeklyHistory.season || leagueId}-end-of-season.csv`,
                      [
                        'Rank',
                        'Team',
                        'Manager',
                        'Wins',
                        'Losses',
                        'Ties',
                        'Win %',
                        'Total PF',
                        'Avg PF/Wk',
                        'Total PA',
                        'Pt Diff',
                        'Best Week',
                        'Worst Week',
                        'Playoff %',
                      ],
                      endOfSeasonSummary.teams.map((t) => [
                        t.rank,
                        t.team_name,
                        t.display_name,
                        t.wins,
                        t.losses,
                        t.ties,
                        winPct(t),
                        t.fpts.toFixed(2),
                        t.avg_points.toFixed(2),
                        t.fpts_against.toFixed(2),
                        t.point_diff.toFixed(2),
                        t.best_week ? `${t.best_week.points.toFixed(2)} (Wk ${t.best_week.week})` : '',
                        t.worst_week ? `${t.worst_week.points.toFixed(2)} (Wk ${t.worst_week.week})` : '',
                        t.playoff_pct ?? '',
                      ])
                    );
                    return;
                  }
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
                  );
                }}
              >
                Export CSV
              </button>
            </div>
          )}
        </div>

        {error && <div className="error-banner">{error}</div>}

        {loading ? (
          <div className="empty-state">Loading week-by-week history...</div>
        ) : !weeks.length ? (
          <div className="empty-state">No completed regular-season weeks found yet.</div>
        ) : (
          <>
            <div className="position-filters">
              {weeks.map((wk) => (
                <button
                  type="button"
                  key={wk.week}
                  className={`badge filter-pill ${!isEndOfSeason && activeWeekObj?.week === wk.week ? 'active' : ''}`}
                  onClick={() => onSelectWeek(wk.week)}
                >
                  Week {wk.week}
                </button>
              ))}
              <button
                type="button"
                className={`badge filter-pill ${isEndOfSeason ? 'active' : ''}`}
                onClick={() => onSelectWeek('eos')}
              >
                End of Season
              </button>
            </div>

            {isEndOfSeason && endOfSeasonSummary ? (
              <>
                <div className="badges" style={{ marginBottom: 14 }}>
                  <span className="badge badge-accent">
                    {endOfSeasonSummary.isCompleteSeason
                      ? `End of Season Final Standings (Weeks ${endOfSeasonSummary.firstWeek}–${endOfSeasonSummary.lastWeek})`
                      : `Full Season Totals Through Week ${endOfSeasonSummary.lastWeek}`}
                  </span>
                  {endOfSeasonSummary.leaderName && (
                    <span className="badge">#1 Seed: {endOfSeasonSummary.leaderName}</span>
                  )}
                  {endOfSeasonSummary.topScorer && (
                    <span className="badge">
                      Top Scorer: {endOfSeasonSummary.topScorer.team_name} (
                      {endOfSeasonSummary.topScorer.fpts.toFixed(2)} PF)
                    </span>
                  )}
                  {endOfSeasonSummary.seasonHighWeek && (
                    <span className="badge">
                      Season High Week: {endOfSeasonSummary.seasonHighWeek.team_name} (
                      {endOfSeasonSummary.seasonHighWeek.points.toFixed(2)} in Wk{' '}
                      {endOfSeasonSummary.seasonHighWeek.week})
                    </span>
                  )}
                </div>

                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Team</th>
                        <th className="num">Record</th>
                        <th className="num">Win %</th>
                        <th className="num">Total PF</th>
                        <th className="num">Avg PF/Wk</th>
                        <th className="num">Total PA</th>
                        <th className="num">Pt Diff</th>
                        <th className="num">Best / Worst Wk</th>
                        <th className="num">
                          Playoff %
                          <InfoTip
                            label="About Final Playoff %"
                            text="Final regular-season playoff probability (100% for clinched playoff teams, 0% for eliminated teams once the regular season is complete)."
                          />
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {endOfSeasonSummary.teams.map((team) => {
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
                            <td className="num">
                              <strong>{formatRecord(team)}</strong>
                            </td>
                            <td className="num">{winPct(team)}</td>
                            <td className="num">{team.fpts.toFixed(2)}</td>
                            <td className="num">{team.avg_points.toFixed(2)}</td>
                            <td className="num">{team.fpts_against.toFixed(2)}</td>
                            <td
                              className={`num ${
                                team.point_diff > 0
                                  ? 'positive'
                                  : team.point_diff < 0
                                  ? 'negative'
                                  : ''
                              }`}
                            >
                              {team.point_diff >= 0 ? '+' : ''}
                              {team.point_diff.toFixed(2)}
                            </td>
                            <td className="num">
                              {team.best_week && team.worst_week ? (
                                <span>
                                  <span className="positive">
                                    {team.best_week.points.toFixed(1)}
                                  </span>
                                  <span className="manager-name"> (W{team.best_week.week})</span>
                                  {' / '}
                                  <span className="negative">
                                    {team.worst_week.points.toFixed(1)}
                                  </span>
                                  <span className="manager-name"> (W{team.worst_week.week})</span>
                                </span>
                              ) : (
                                '—'
                              )}
                            </td>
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
            ) : (
              activeWeekObj && (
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
              )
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
