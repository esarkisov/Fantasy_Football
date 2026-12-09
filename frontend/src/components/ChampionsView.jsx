import React from 'react';
import { Avatar, formatRecord } from './SharedUI.jsx';

export default function ChampionsView({
  seasonsData,
  loading,
  onSelectSeason,
  onSelectTeam,
}) {
  const seasons = seasonsData?.seasons || [];
  const allTime = seasonsData?.all_time || [];
  const completedSeasons = seasons.filter((s) => s.champion || s.champion_name);
  const inProgressSeasons = seasons.filter((s) => !s.champion && !s.champion_name);

  const reigning = completedSeasons[0] || null;
  const maxTitles = allTime.reduce((best, m) => Math.max(best, m.championships || 0), 0);
  const titleLeaders =
    maxTitles > 0 ? allTime.filter((m) => m.championships === maxTitles) : [];

  if (loading && !seasonsData) {
    return <div className="card empty-state">Loading past champions &amp; league history...</div>;
  }

  return (
    <div className="history-stack">
      {completedSeasons.length > 0 && (
        <section className="kpi-grid">
          <div className="kpi-card champion-kpi-card">
            <div className="kpi-label">Reigning Champion ({reigning.season})</div>
            <div className="kpi-value">{reigning.champion?.team_name || reigning.champion_name}</div>
            <div className="kpi-sub">
              {reigning.champion?.display_name || ''}
              {reigning.champion?.wins != null ? ` · ${formatRecord(reigning.champion)}` : ''}
              {reigning.champion?.fpts != null ? ` · ${reigning.champion.fpts.toFixed(1)} PF` : ''}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">Most Championships</div>
            <div className="kpi-value">
              {titleLeaders.length === 1
                ? titleLeaders[0].team_name
                : titleLeaders.length > 1
                ? `${titleLeaders.length}-Way Tie`
                : '—'}
            </div>
            <div className="kpi-sub">
              {maxTitles > 0
                ? `${maxTitles} ${maxTitles === 1 ? 'Title' : 'Titles'}${
                    titleLeaders.length > 1
                      ? ` (${titleLeaders.map((t) => t.display_name).join(', ')})`
                      : ` · ${titleLeaders[0].title_years?.join(', ') || ''}`
                  }`
                : 'No completed championships yet'}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">Seasons Tracked</div>
            <div className="kpi-value">{seasons.length}</div>
            <div className="kpi-sub">
              {completedSeasons.length} completed · {inProgressSeasons.length} in progress
            </div>
          </div>
        </section>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Past League Champions</h2>
            <div className="manager-name">
              Year-by-year winners crowned from each season&apos;s playoff championship bracket
            </div>
          </div>
        </div>

        {!completedSeasons.length ? (
          <div className="empty-state">
            No completed seasons with a crowned champion were found in this league&apos;s Sleeper
            history yet.
          </div>
        ) : (
          <div className="champions-grid">
            {completedSeasons.map((item) => {
              const champ = item.champion;
              return (
                <article className="champion-card" key={item.league_id}>
                  <div className="champion-card-top">
                    <span className="badge champion-year-badge">{item.season} Champion</span>
                    <button
                      type="button"
                      className="btn btn-secondary modal-close"
                      onClick={() => onSelectSeason(item.league_id)}
                    >
                      View {item.season}
                    </button>
                  </div>

                  <div className="champion-main">
                    <Avatar
                      src={champ?.avatar_url}
                      name={champ?.team_name || item.champion_name || 'Champ'}
                      size="lg"
                    />
                    <div>
                      {champ ? (
                        <button
                          type="button"
                          className="player-link-btn champion-team-name"
                          onClick={() => onSelectTeam(champ, item.league_id)}
                        >
                          {champ.team_name}
                        </button>
                      ) : (
                        <div className="champion-team-name">{item.champion_name}</div>
                      )}
                      <div className="manager-name">
                        {champ?.display_name || 'League Champion'}
                        {champ?.wins != null ? ` · ${formatRecord(champ)}` : ''}
                        {champ?.rank != null ? ` · #${champ.rank} Seed` : ''}
                      </div>
                      {champ?.fpts != null && (
                        <div className="manager-name">
                          {champ.fpts.toFixed(2)} PF · {champ.fpts_against?.toFixed(2) ?? '0.00'} PA
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="champion-meta">
                    {item.runner_up && (
                      <div className="champion-meta-row">
                        <span className="manager-name">2nd Place</span>
                        <span>
                          <strong>{item.runner_up.team_name}</strong>{' '}
                          <span className="manager-name">({item.runner_up.display_name})</span>
                        </span>
                      </div>
                    )}
                    {item.third_place && (
                      <div className="champion-meta-row">
                        <span className="manager-name">3rd Place</span>
                        <span>
                          <strong>{item.third_place.team_name}</strong>{' '}
                          <span className="manager-name">({item.third_place.display_name})</span>
                        </span>
                      </div>
                    )}
                    {item.top_scorer && (
                      <div className="champion-meta-row">
                        <span className="manager-name">Top PF</span>
                        <span>
                          <strong>{item.top_scorer.team_name}</strong>{' '}
                          <span className="manager-name">
                            ({item.top_scorer.fpts?.toFixed(1)} pts)
                          </span>
                        </span>
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {inProgressSeasons.length > 0 && (
          <div className="badges" style={{ marginTop: 14 }}>
            {inProgressSeasons.map((s) => (
              <span className="badge" key={s.league_id}>
                {s.season} Season In Progress
                {s.regular_season_leader ? ` · Current #1: ${s.regular_season_leader.team_name}` : ''}
              </span>
            ))}
          </div>
        )}
      </section>

      {allTime.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>All-Time Trophy Case</h2>
              <div className="manager-name">
                Championships, runner-up finishes, and career records across linked seasons
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Manager / Team</th>
                  <th className="num">Titles</th>
                  <th>Years Won</th>
                  <th className="num">2nd Place</th>
                  <th className="num">Seasons</th>
                  <th className="num">Career Record</th>
                  <th className="num">Win %</th>
                  <th className="num">Career PF</th>
                </tr>
              </thead>
              <tbody>
                {allTime.map((entry, idx) => (
                  <tr key={entry.owner_id || entry.team_name}>
                    <td>
                      <span className={`rank-pill ${idx === 0 && entry.championships > 0 ? 'rank-1' : ''}`}>
                        {idx + 1}
                      </span>
                    </td>
                    <td>
                      <div className="team-cell">
                        <Avatar src={entry.avatar_url} name={entry.team_name} />
                        <div>
                          <div className="team-name">{entry.team_name}</div>
                          <div className="manager-name">{entry.display_name}</div>
                        </div>
                      </div>
                    </td>
                    <td className="num">
                      {entry.championships > 0 ? (
                        <span className="badge champion-year-badge">{entry.championships}</span>
                      ) : (
                        '0'
                      )}
                    </td>
                    <td className="manager-name">
                      {entry.title_years?.length ? entry.title_years.join(', ') : '—'}
                    </td>
                    <td className="num">{entry.runner_ups ?? 0}</td>
                    <td className="num">{entry.seasons_played}</td>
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
