import React, { useEffect, useState } from 'react';
import { InfoTip } from './SharedUI.jsx';
import { readJsonResponse } from '../utils/http.js';

function windowBadgeClass(windowLabel) {
  if (windowLabel === 'Young Contender') return 'odds-high';
  if (windowLabel === 'Win-Now Contender') return 'odds-mid';
  if (windowLabel === 'Rebuilding') return 'odds-low';
  return '';
}

export default function DynastyView({
  dynastyLeagueId,
  onChangeDynastyLeagueId,
  onOpenInMainDashboard,
  dynastyData,
  loading,
  error,
  Avatar,
  onSelectPlayer,
  onSelectTeam,
}) {
  const [leagueInput, setLeagueInput] = useState(dynastyLeagueId);
  const [usernameInput, setUsernameInput] = useState('');
  const [seasonInput, setSeasonInput] = useState('2026');
  const [userLeagues, setUserLeagues] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState('');

  useEffect(() => {
    setLeagueInput(dynastyLeagueId);
  }, [dynastyLeagueId]);

  async function handleUsernameLookup(e) {
    e.preventDefault();
    const trimmed = usernameInput.trim();
    if (!trimmed) return;
    setLookupLoading(true);
    setLookupError('');
    try {
      const res = await fetch(
        `/api/user-leagues?username=${encodeURIComponent(trimmed)}&season=${encodeURIComponent(seasonInput)}`
      );
      const json = await readJsonResponse(res, 'User lookup failed');
      setUserLeagues(json);
    } catch (err) {
      setLookupError(err.message || 'Unable to look up Sleeper user');
    } finally {
      setLookupLoading(false);
    }
  }

  function handleLeagueSubmit(e) {
    e.preventDefault();
    const trimmed = leagueInput.trim();
    if (!trimmed) return;
    onChangeDynastyLeagueId(trimmed);
  }

  const league = dynastyData?.league;
  const teams = dynastyData?.teams || [];
  const futureSeasons = dynastyData?.future_seasons || [];
  const taxiTeams = teams.filter((t) => t.taxi_players?.length > 0);

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Dynasty League Lookup</h2>
            <div className="manager-name">
              Load any dynasty league by League ID or look up all leagues for a Sleeper username
            </div>
          </div>
          {league?.league_id && (
            <button
              type="button"
              className="btn btn-secondary modal-close"
              onClick={() => onOpenInMainDashboard(league.league_id)}
            >
              Open Full Dashboard for This League
            </button>
          )}
        </div>

        <div className="dynasty-lookup-grid">
          <form className="league-form" onSubmit={handleLeagueSubmit}>
            <input
              type="text"
              value={leagueInput}
              onChange={(e) => setLeagueInput(e.target.value)}
              placeholder="Dynasty League ID"
              aria-label="Dynasty League ID"
            />
            <button className="btn" type="submit" disabled={loading}>
              Load ID
            </button>
          </form>

          <form className="league-form" onSubmit={handleUsernameLookup}>
            <input
              type="text"
              value={usernameInput}
              onChange={(e) => setUsernameInput(e.target.value)}
              placeholder="Sleeper username..."
              aria-label="Sleeper Username"
            />
            <select
              value={seasonInput}
              onChange={(e) => setSeasonInput(e.target.value)}
              aria-label="Season Year"
            >
              {['2026', '2025', '2024', '2023'].map((yr) => (
                <option key={yr} value={yr}>
                  {yr}
                </option>
              ))}
            </select>
            <button className="btn btn-secondary" type="submit" disabled={lookupLoading}>
              {lookupLoading ? 'Searching...' : 'Find Leagues'}
            </button>
          </form>
        </div>

        {lookupError && <div className="error-banner" style={{ marginTop: 12 }}>{lookupError}</div>}

        {userLeagues && (
          <div className="user-leagues-results">
            <div className="manager-name" style={{ marginBottom: 8 }}>
              Found {userLeagues.leagues.length} league(s) for{' '}
              <strong>{userLeagues.user.display_name}</strong> ({userLeagues.season}):
            </div>
            {!userLeagues.leagues.length ? (
              <div className="manager-name">No NFL leagues found for that season.</div>
            ) : (
              <div className="snapshot-pills">
                {userLeagues.leagues.map((lg) => (
                  <button
                    type="button"
                    key={lg.league_id}
                    className={`snapshot-pill ${dynastyLeagueId === lg.league_id ? 'active' : ''}`}
                    onClick={() => {
                      setLeagueInput(lg.league_id);
                      onChangeDynastyLeagueId(lg.league_id);
                    }}
                  >
                    <div className="snapshot-pill-title">{lg.name}</div>
                    <div className="manager-name">
                      <span
                        className={`badge ${lg.league_type === 'dynasty' ? 'badge-accent' : ''}`}
                      >
                        {lg.league_type}
                      </span>{' '}
                      · {lg.total_rosters} teams · ID {lg.league_id}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {error ? (
        <div className="error-banner">{error}</div>
      ) : loading && !dynastyData ? (
        <div className="card empty-state">Loading dynasty rosters, ages, and future picks...</div>
      ) : !league ? null : (
        <>
          <section className="card">
            <div className="card-header">
              <div className="league-identity">
                <Avatar src={league.avatar_url} name={league.name || 'DY'} size="lg" />
                <div>
                  <h2>{league.name}</h2>
                  <div className="badges">
                    <span className="badge badge-accent">{league.league_type}</span>
                    <span className="badge">{league.season} Season</span>
                    <span className="badge">{league.total_rosters} Teams</span>
                    {league.taxi_slots > 0 && (
                      <span className="badge">{league.taxi_slots} Taxi Slots</span>
                    )}
                  </div>
                </div>
              </div>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Team</th>
                    <th className="num">Record</th>
                    <th>
                      Window
                      <InfoTip
                        label="About Competitive Window"
                        text="Top-half teams: Win-Now Contender (avg age ≥ 26.2) or Young Contender (< 26.2). Bottom-half: Rebuilding (avg age < 25.5 or extra 1sts) or Retooling."
                      />
                    </th>
                    <th className="num">Avg Age</th>
                    <th className="num">Starters Age</th>
                    <th className="num">&le;24 Core</th>
                    <th className="num">28+ Vets</th>
                    <th className="num">Future 1sts</th>
                    <th className="num">
                      Net Picks
                      <InfoTip
                        label="About Net Picks"
                        text="Total upcoming rookie picks owned minus the baseline league allocation across the displayed future drafts."
                      />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {teams.map((team) => (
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
                              onClick={() => onSelectTeam(team, league.league_id)}
                            >
                              {team.team_name}
                            </button>
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="num">
                        {team.wins}-{team.losses}
                        {team.ties > 0 ? `-${team.ties}` : ''}
                      </td>
                      <td>
                        <span className={`odds-pill ${windowBadgeClass(team.window)}`}>
                          {team.window}
                        </span>
                      </td>
                      <td className="num">{team.avg_age != null ? team.avg_age.toFixed(1) : '—'}</td>
                      <td className="num">
                        {team.starter_avg_age != null ? team.starter_avg_age.toFixed(1) : '—'}
                      </td>
                      <td className="num positive">{team.young_core}</td>
                      <td className="num">{team.veterans}</td>
                      <td className="num">{team.first_rounders}</td>
                      <td
                        className={`num ${
                          team.net_pick_delta > 0
                            ? 'positive'
                            : team.net_pick_delta < 0
                            ? 'negative'
                            : ''
                        }`}
                      >
                        {team.net_pick_delta > 0
                          ? `+${team.net_pick_delta}`
                          : team.net_pick_delta}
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
                <h2>Future Draft Pick Inventory</h2>
                <div className="manager-name">
                  Tracks every team&apos;s owned picks across upcoming rookie drafts (green = acquired via trade)
                </div>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Team</th>
                    {futureSeasons.map((yr) => (
                      <th key={yr}>{yr} Picks</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {teams.map((team) => (
                    <tr key={team.roster_id}>
                      <td>
                        <div className="team-name">{team.team_name}</div>
                        <div className="manager-name">{team.display_name}</div>
                      </td>
                      {futureSeasons.map((yr) => {
                        const yrPicks = team.picks_by_season?.[yr] || [];
                        return (
                          <td key={yr}>
                            {!yrPicks.length ? (
                              <span className="manager-name">None</span>
                            ) : (
                              <div className="pick-chips">
                                {yrPicks.map((pk, idx) => (
                                  <span
                                    key={idx}
                                    className={`badge ${!pk.is_own ? 'badge-accent' : ''}`}
                                    title={
                                      pk.is_own
                                        ? 'Own pick'
                                        : `Acquired from ${pk.original_team_name}`
                                    }
                                  >
                                    Rd {pk.round}
                                    {!pk.is_own ? ` (${pk.original_team_name.slice(0, 8)})` : ''}
                                  </span>
                                ))}
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {taxiTeams.length > 0 && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Taxi Squad Stashes</h2>
                  <div className="manager-name">Rookies and young prospects currently on Taxi</div>
                </div>
              </div>
              <div className="positions-grid">
                {taxiTeams.map((team) => (
                  <div className="position-card" key={team.roster_id}>
                    <div className="position-card-header">
                      <span className="team-name">{team.team_name}</span>
                      <span className="manager-name">{team.taxi_players.length} stashed</span>
                    </div>
                    <div className="trade-assets">
                      {team.taxi_players.map((p) => (
                        <div className="trade-asset-row" key={p.player_id}>
                          <span>
                            <button
                              type="button"
                              className="player-link-btn"
                              onClick={() => onSelectPlayer(p, league.league_id)}
                            >
                              {p.name}
                            </button>{' '}
                            <span className="manager-name">
                              ({p.position}
                              {p.nfl_team ? ` · ${p.nfl_team}` : ''})
                            </span>
                          </span>
                          <span className="manager-name">
                            {p.age ? `Age ${p.age}` : ''}
                            {p.years_exp != null ? ` · Yr ${p.years_exp}` : ''}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
