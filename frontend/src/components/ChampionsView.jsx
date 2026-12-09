import React from 'react';
import { Avatar, formatRecord } from './SharedUI.jsx';

const REDRAFT_LEAGUE_ID = '1389533742569127936';

// Historical trophy plaque winners for Clown Football for Clowns (2013–2025)
const TROPHY_HISTORY = [
  {
    season: '2025',
    team_name: 'Constipation Connection',
    display_name: 'Emil Sarkisov',
    canonical_manager: 'Emil Sarkisov',
  },
  {
    season: '2024',
    team_name: 'Team Chatfield',
    display_name: 'Kevin Chatfield',
    canonical_manager: 'Kevin Chatfield',
  },
  {
    season: '2023',
    team_name: 'COMPETITIVE PUNISHMENT',
    display_name: 'Bart "Molbork" Gasiewski',
    canonical_manager: 'Bart Gasiewski',
  },
  {
    season: '2022',
    team_name: "Ja' Marroquai",
    display_name: 'Scotty B',
    canonical_manager: 'Scott Bartlett',
  },
  {
    season: '2021',
    team_name: 'd1ck Pillzerian',
    display_name: 'Kevin Meyer',
    canonical_manager: 'Kevin Meyer',
  },
  {
    season: '2020',
    team_name: 'Theilen Myself',
    display_name: 'Kevin Meyer',
    canonical_manager: 'Kevin Meyer',
  },
  {
    season: '2019',
    team_name: 'SHOW ME THE MONEY!',
    display_name: 'Jared Campbell',
    canonical_manager: 'Jared Campbell',
  },
  {
    season: '2018',
    team_name: 'The Tundra',
    display_name: 'AC Money',
    canonical_manager: 'AC Money',
  },
  {
    season: '2017',
    team_name: 'Dez Pacito',
    display_name: 'Matt Sanchez',
    canonical_manager: 'Matt Sanchez',
  },
  {
    season: '2016',
    team_name: 'San Francisco 4th and 9ers',
    display_name: 'Tom Barber',
    canonical_manager: 'Tom Barber',
  },
  {
    season: '2015',
    team_name: 'Oakland Bay Sharks',
    display_name: 'AC Money',
    canonical_manager: 'AC Money',
  },
  {
    season: '2014',
    team_name: 'Vaguely Unimpressive',
    display_name: 'Bart Gasiewski',
    canonical_manager: 'Bart Gasiewski',
  },
  {
    season: '2013',
    team_name: 'Romo Phobia',
    display_name: 'Scott Bartlett',
    canonical_manager: 'Scott Bartlett',
  },
];

export default function ChampionsView({
  league,
  leagueId,
  seasonsData,
  espnArchiveData,
  loading,
  onSelectSeason,
  onSelectSeasonPlayers,
  onSelectArchiveSeason,
  onSelectArchivePlayers,
  onSelectTeam,
}) {
  const seasons = seasonsData?.seasons || [];
  const allTime = seasonsData?.all_time || [];
  const espnArchiveSeasons = espnArchiveData?.seasons || [];
  const espnArchiveAllTime = espnArchiveData?.all_time || [];

  const isRedraftTrophyLeague =
    leagueId === REDRAFT_LEAGUE_ID ||
    leagueId === '384444' ||
    seasons.some((s) => s.league_id === REDRAFT_LEAGUE_ID) ||
    (league?.name || '').toLowerCase().includes('clown') ||
    (league?.name || '').toLowerCase().includes('dummies');

  // Map Sleeper and ESPN Archive seasons by year so live/archived stats merge cleanly
  const sleeperBySeason = new Map(seasons.map((s) => [String(s.season), s]));
  const archiveBySeason = new Map(espnArchiveSeasons.map((s) => [String(s.season), s]));

  const mergedCompleted = [];
  const seenSeasons = new Set();

  for (const s of seasons) {
    const yr = String(s.season || '');
    if (s.champion || s.champion_name) {
      const plaque = isRedraftTrophyLeague
        ? TROPHY_HISTORY.find((t) => t.season === yr)
        : null;
      mergedCompleted.push({
        ...s,
        season: yr,
        source: 'sleeper',
        plaque_team_name: plaque?.team_name || null,
        plaque_manager: plaque?.display_name || null,
        canonical_manager:
          plaque?.canonical_manager || s.champion?.display_name || s.champion_name,
      });
      seenSeasons.add(yr);
    }
  }

  if (isRedraftTrophyLeague) {
    for (const plaque of TROPHY_HISTORY) {
      if (seenSeasons.has(plaque.season)) continue;
      const matchingSleeper = sleeperBySeason.get(plaque.season);
      const matchingArchive = archiveBySeason.get(plaque.season);
      const backing = matchingSleeper || matchingArchive;
      mergedCompleted.push({
        league_id: matchingSleeper?.league_id || matchingArchive?.league_id || `trophy-${plaque.season}`,
        season: plaque.season,
        name: backing?.name || 'Clown Football for Clowns',
        status: 'complete',
        source: matchingSleeper ? 'sleeper' : matchingArchive ? 'archive' : 'trophy',
        champion_name: plaque.team_name,
        champion: backing?.champion || {
          team_name: plaque.team_name,
          display_name: plaque.display_name,
          avatar_url: null,
        },
        plaque_team_name: plaque.team_name,
        plaque_manager: plaque.display_name,
        canonical_manager: plaque.canonical_manager,
        runner_up: backing?.runner_up || null,
        third_place: backing?.third_place || null,
        top_scorer: backing?.top_scorer || null,
      });
      seenSeasons.add(plaque.season);
    }
  }

  mergedCompleted.sort((a, b) => Number(b.season || 0) - Number(a.season || 0));

  const inProgressSeasons = seasons.filter(
    (s) => !seenSeasons.has(String(s.season || ''))
  );

  // Build championship roll leaderboard across all completed seasons
  const titleRollMap = new Map();
  for (const item of mergedCompleted) {
    const mgr =
      item.canonical_manager ||
      item.champion?.display_name ||
      item.champion_name ||
      'Unknown';
    if (!titleRollMap.has(mgr)) {
      titleRollMap.set(mgr, {
        manager: mgr,
        titles: 0,
        years: [],
        teams: [],
      });
    }
    const row = titleRollMap.get(mgr);
    row.titles += 1;
    row.years.push(item.season);
    const tName = item.plaque_team_name || item.champion?.team_name || item.champion_name;
    if (tName && !row.teams.includes(tName)) {
      row.teams.push(tName);
    }
  }

  const titleRoll = Array.from(titleRollMap.values()).sort(
    (a, b) => b.titles - a.titles || Number(b.years[0] || 0) - Number(a.years[0] || 0)
  );

  const reigning = mergedCompleted[0] || null;
  const maxTitles = titleRoll[0]?.titles || 0;
  const titleLeaders =
    maxTitles > 0 ? titleRoll.filter((m) => m.titles === maxTitles) : [];

  if (loading && !seasonsData && !isRedraftTrophyLeague) {
    return <div className="card empty-state">Loading past champions &amp; league history...</div>;
  }

  return (
    <div className="history-stack">
      {mergedCompleted.length > 0 && (
        <section className="kpi-grid">
          <div className="kpi-card champion-kpi-card">
            <div className="kpi-label">Reigning Champion ({reigning.season})</div>
            <div className="kpi-value">
              {reigning.plaque_team_name || reigning.champion?.team_name || reigning.champion_name}
            </div>
            <div className="kpi-sub">
              {reigning.plaque_manager || reigning.champion?.display_name || ''}
              {reigning.champion?.wins != null ? ` · ${formatRecord(reigning.champion)}` : ''}
              {reigning.champion?.fpts != null ? ` · ${reigning.champion.fpts.toFixed(1)} PF` : ''}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">Most Championships</div>
            <div className="kpi-value">
              {titleLeaders.length === 1
                ? titleLeaders[0].manager
                : titleLeaders.length > 1
                ? `${titleLeaders.length}-Way Tie (${maxTitles}x)`
                : '—'}
            </div>
            <div className="kpi-sub">
              {maxTitles > 0
                ? titleLeaders.length > 1
                  ? titleLeaders.map((t) => t.manager).join(' · ')
                  : `${maxTitles} Titles (${titleLeaders[0].years.join(', ')})`
                : 'No completed championships yet'}
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">League History</div>
            <div className="kpi-value">
              {mergedCompleted.length} {mergedCompleted.length === 1 ? 'Champion' : 'Champions'}
            </div>
            <div className="kpi-sub">
              {mergedCompleted[mergedCompleted.length - 1]?.season}–{mergedCompleted[0]?.season}
              {inProgressSeasons.length > 0 ? ` · ${inProgressSeasons[0].season} in progress` : ''}
            </div>
          </div>
        </section>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Past League Champions
              {isRedraftTrophyLeague ? ' · Clown Football for Clowns' : ''}
            </h2>
            <div className="manager-name">
              Click any past season to open its full standings, or jump straight to player totals by
              position
            </div>
          </div>
        </div>

        {!mergedCompleted.length ? (
          <div className="empty-state">
            No completed seasons with a crowned champion were found in this league&apos;s history
            yet.
          </div>
        ) : (
          <div className="champions-grid">
            {mergedCompleted.map((item) => {
              const champ = item.champion;
              const teamLabel =
                item.plaque_team_name || champ?.team_name || item.champion_name;
              const managerLabel = item.plaque_manager || champ?.display_name || 'Champion';
              const hasSleeperSeason =
                item.source === 'sleeper' && !String(item.league_id).startsWith('trophy-');

              const canOpenSeason = hasSleeperSeason || (item.source === 'archive' && Boolean(onSelectArchiveSeason));
              const openStandings = () => {
                if (hasSleeperSeason) onSelectSeason(item.league_id);
                else if (item.source === 'archive' && onSelectArchiveSeason) {
                  onSelectArchiveSeason(item.season);
                }
              };
              const openPlayers = (e) => {
                e.stopPropagation();
                if (hasSleeperSeason && onSelectSeasonPlayers) onSelectSeasonPlayers(item.league_id);
                else if (item.source === 'archive' && onSelectArchivePlayers) {
                  onSelectArchivePlayers(item.season);
                }
              };

              return (
                <article
                  className={`champion-card ${canOpenSeason ? 'champion-card-interactive' : ''}`}
                  key={`${item.season}-${item.league_id}`}
                  role={canOpenSeason ? 'button' : undefined}
                  tabIndex={canOpenSeason ? 0 : undefined}
                  onClick={canOpenSeason ? openStandings : undefined}
                  onKeyDown={
                    canOpenSeason
                      ? (e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            openStandings();
                          }
                        }
                      : undefined
                  }
                >
                  <div className="champion-card-top">
                    <span className="badge champion-year-badge">{item.season} Champion</span>
                    {canOpenSeason ? (
                      <div className="controls" style={{ gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-secondary modal-close"
                          onClick={(e) => {
                            e.stopPropagation();
                            openStandings();
                          }}
                        >
                          Standings
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary modal-close"
                          onClick={openPlayers}
                        >
                          Players
                        </button>
                      </div>
                    ) : (
                      <span className="badge">Trophy Archive</span>
                    )}
                  </div>

                  <div className="champion-main">
                    <Avatar src={champ?.avatar_url} name={teamLabel || 'Champ'} size="lg" />
                    <div>
                      {hasSleeperSeason && champ?.roster_id != null ? (
                        <button
                          type="button"
                          className="player-link-btn champion-team-name"
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectTeam(champ, item.league_id);
                          }}
                        >
                          {teamLabel}
                        </button>
                      ) : (
                        <div className="champion-team-name">{teamLabel}</div>
                      )}
                      <div className="manager-name" style={{ fontWeight: 600 }}>
                        {managerLabel}
                      </div>
                      {champ?.wins != null && (
                        <div className="manager-name">
                          {formatRecord(champ)}
                          {champ.rank != null ? ` · #${champ.rank} Seed` : ''}
                          {champ.fpts != null ? ` · ${champ.fpts.toFixed(1)} PF` : ''}
                        </div>
                      )}
                    </div>
                  </div>

                  {(item.runner_up || item.third_place || item.top_scorer) && (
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
                  )}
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
                {s.regular_season_leader
                  ? ` · Current #1: ${s.regular_season_leader.team_name}`
                  : ''}
              </span>
            ))}
          </div>
        )}
      </section>

      {titleRoll.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Championship Trophy Leaderboard</h2>
              <div className="manager-name">
                All-time title count across all {mergedCompleted.length} crowned seasons
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Champion</th>
                  <th className="num">Titles</th>
                  <th>Years Won</th>
                  <th>Winning Team Name(s)</th>
                </tr>
              </thead>
              <tbody>
                {titleRoll.map((row, idx) => (
                  <tr key={row.manager}>
                    <td>
                      <span className={`rank-pill ${row.titles === maxTitles ? 'rank-1' : ''}`}>
                        {idx + 1}
                      </span>
                    </td>
                    <td className="team-name">{row.manager}</td>
                    <td className="num">
                      <span className="badge champion-year-badge">{row.titles}</span>
                    </td>
                    <td className="manager-name">{row.years.join(', ')}</td>
                    <td className="manager-name">{row.teams.join(' · ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {isRedraftTrophyLeague && espnArchiveAllTime.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>ESPN-Era All-Time Standings (2013–2023 · {espnArchiveSeasons.length} Seasons)</h2>
              <div className="manager-name">
                Career wins, losses, points, and titles published from ESPN league #384444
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
                  <th className="num">2nd</th>
                  <th className="num">Seasons</th>
                  <th className="num">Career Record</th>
                  <th className="num">Win %</th>
                  <th className="num">Career PF</th>
                  <th className="num">Career PA</th>
                </tr>
              </thead>
              <tbody>
                {espnArchiveAllTime.map((entry, idx) => (
                  <tr key={entry.owner_id || entry.display_name}>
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
                    <td className="num">{entry.runner_ups ?? 0}</td>
                    <td className="num">{entry.seasons_played}</td>
                    <td className="num">
                      {entry.wins}-{entry.losses}
                      {entry.ties > 0 ? `-${entry.ties}` : ''}
                    </td>
                    <td className="num">{entry.win_pct.toFixed(1)}%</td>
                    <td className="num">{entry.fpts.toFixed(2)}</td>
                    <td className="num">{entry.fpts_against.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {allTime.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Sleeper-Era All-Time Standings ({seasons.length} Linked Seasons)</h2>
              <div className="manager-name">
                Career wins, losses, and points tracked across linked Sleeper seasons
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Manager / Team</th>
                  <th className="num">Sleeper Titles</th>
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
