import React, { useEffect, useState } from 'react';
import { Avatar, InfoTip, PlayerAvatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';
import { readJsonResponse } from '../utils/http.js';

export default function RootAndBooView({
  savedSleeperUser,
  onSaveSleeperUser,
  onOpenLeague,
}) {
  const [usernameInput, setUsernameInput] = useState(savedSleeperUser?.username || '');
  const [activeUsername, setActiveUsername] = useState(savedSleeperUser?.username || '');
  const [season, setSeason] = useState('auto');
  const [week, setWeek] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [posFilter, setPosFilter] = useState('ALL');

  useEffect(() => {
    if (!activeUsername) return;
    const controller = new AbortController();

    async function loadHub() {
      setLoading(true);
      setError('');
      try {
        const params = new URLSearchParams({ username: activeUsername });
        if (season === 'auto') {
          params.set('season', '2026');
          params.set('auto_fallback', '1');
        } else {
          params.set('season', season);
        }
        if (week) params.set('week', String(week));

        const resp = await fetch(`/api/root-and-boo?${params.toString()}`, {
          signal: controller.signal,
        });
        const json = await readJsonResponse(resp, 'Failed to load Root & Boo Hub');
        setData(json);
        if (json.user && onSaveSleeperUser) {
          onSaveSleeperUser(json.user);
        }
      } catch (err) {
        if (err.name !== 'AbortError') {
          setError(err.message || 'Unable to load Root & Boo Hub');
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    loadHub();
    return () => controller.abort();
  }, [activeUsername, season, week]);

  function handleSubmit(e) {
    e.preventDefault();
    const cleaned = usernameInput.trim();
    if (!cleaned) return;
    setActiveUsername(cleaned);
  }

  const scoreboard = data?.scoreboard || [];
  const conflicts = data?.conflicts || [];
  const rootFor = (data?.root_for || []).filter(
    (p) => posFilter === 'ALL' || p.position === posFilter
  );
  const booAgainst = (data?.boo_against || []).filter(
    (p) => posFilter === 'ALL' || p.position === posFilter
  );

  const winCount = scoreboard.filter((s) => s.status === 'winning').length;
  const lossCount = scoreboard.filter((s) => s.status === 'losing').length;

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              &ldquo;Root &amp; Boo&rdquo; Sunday Multi-League Hub{' '}
              <InfoTip
                label="About Root & Boo Hub"
                text="Scans all of your Sleeper NFL leagues at once to show a single Sunday scoreboard, injured/empty starter alerts, every player you're cheering for, every player you're rooting against, and cross-league conflicts."
              />
            </h2>
            <div className="manager-name">
              One screen for every Sleeper league you play in — zero app-hopping on Sunday RedZone
            </div>
          </div>
        </div>

        <form className="lookup-form" onSubmit={handleSubmit}>
          <input
            type="text"
            value={usernameInput}
            onChange={(e) => setUsernameInput(e.target.value)}
            placeholder="Enter Sleeper username (e.g. acthecoolest)"
            aria-label="Sleeper Username for Root and Boo"
            style={{ flex: '1 1 220px' }}
          />
          <select
            value={season}
            onChange={(e) => setSeason(e.target.value)}
            aria-label="Season Year"
          >
            <option value="auto">Latest Season (Auto)</option>
            <option value="2026">2026 Season</option>
            <option value="2025">2025 Season</option>
            <option value="2024">2024 Season</option>
            <option value="2023">2023 Season</option>
          </select>
          <select
            value={week}
            onChange={(e) => setWeek(e.target.value)}
            aria-label="Week Override"
          >
            <option value="">Active Week (Auto)</option>
            {Array.from({ length: 18 }, (_, i) => i + 1).map((wk) => (
              <option key={wk} value={String(wk)}>
                Week {wk}
              </option>
            ))}
          </select>
          <button type="submit" className="btn" disabled={loading || !usernameInput.trim()}>
            {loading ? 'Scanning...' : 'Load My Sunday Hub'}
          </button>
        </form>

        {error && (
          <div className="error-banner" style={{ marginTop: 12 }}>
            {error}
          </div>
        )}

        {!activeUsername && !loading && (
          <div className="empty-state" style={{ marginTop: 12 }}>
            Type any Sleeper username above (or pick a quick try like{' '}
            <button
              type="button"
              className="player-link-btn"
              onClick={() => {
                setUsernameInput('acthecoolest');
                setActiveUsername('acthecoolest');
              }}
            >
              acthecoolest
            </button>
            ) to scan all leagues, check for injured/empty starters, and build your Sunday Root &amp; Boo sheet.
          </div>
        )}
      </section>

      {loading && !data && (
        <SkeletonCard title="Scanning all Sleeper leagues for Sunday matchups..." rows={6} />
      )}

      {data && (
        <>
          {/* Summary KPIs */}
          <section className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Manager</div>
              <div className="kpi-value">{data.user?.display_name}</div>
              <div className="kpi-sub">
                @{data.user?.username} · {data.season} Season
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Leagues Scanned</div>
              <div className="kpi-value">{data.league_count}</div>
              <div className="kpi-sub">
                {winCount} leading · {lossCount} trailing
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Starter Alerts</div>
              <div className={`kpi-value ${data.critical_alerts > 0 ? 'negative' : 'positive'}`}>
                {data.total_alerts}
              </div>
              <div className="kpi-sub">
                {data.critical_alerts > 0
                  ? `${data.critical_alerts} Out / IR / Empty`
                  : 'All starters healthy'}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Root / Boo Pool</div>
              <div className="kpi-value">
                {data.root_for.length} / {data.boo_against.length}
              </div>
              <div className="kpi-sub">
                {conflicts.length} cross-league conflict{conflicts.length === 1 ? '' : 's'}
              </div>
            </div>
          </section>

          {/* 1-Screen Multi-League Scoreboard */}
          <section className="card">
            <div className="card-header">
              <div>
                <h2>Multi-League Scoreboard</h2>
                <div className="manager-name">
                  Every active matchup + starter injury &amp; empty-slot warnings
                </div>
              </div>
            </div>

            {!scoreboard.length ? (
              <div className="empty-state">
                No NFL leagues found for @{data.user?.username} in {data.season}.
              </div>
            ) : (
              <div className="matchups-grid">
                {scoreboard.map((item) => (
                  <div className="matchup-card root-league-card" key={item.league_id}>
                    <div className="matchup-header">
                      <span className="root-league-title">
                        <Avatar src={item.avatar_url} name={item.league_name} />
                        <strong style={{ color: 'var(--text)' }}>{item.league_name}</strong>
                      </span>
                      <span className="badge">
                        Wk {item.week} · {item.league_type}
                      </span>
                    </div>

                    <div className={`matchup-team ${item.status === 'winning' ? 'winner' : ''} is-my-team`}>
                      <div>
                        <div className="team-name">
                          {item.my_team_name} <span className="you-pill">YOU</span>
                        </div>
                        <div className="manager-name">Record: {item.record}</div>
                      </div>
                      <div className="matchup-score">{item.my_points.toFixed(2)}</div>
                    </div>

                    <div className={`matchup-team ${item.status === 'losing' ? 'winner' : ''}`}>
                      <div>
                        <div className="team-name">{item.opp_team_name}</div>
                        <div className="manager-name">{item.opp_display_name || 'Opponent'}</div>
                      </div>
                      <div className="matchup-score">{item.opp_points.toFixed(2)}</div>
                    </div>

                    {item.starter_alerts?.length > 0 && (
                      <div className="root-alerts-box">
                        {item.starter_alerts.map((al, idx) => (
                          <span
                            key={`${al.player_id}-${idx}`}
                            className={`root-alert-pill ${al.severity === 'critical' ? 'is-critical' : 'is-warn'}`}
                          >
                            ⚠ {al.name}: {al.status}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="root-league-foot">
                      <span
                        className={`odds-pill ${
                          item.status === 'winning'
                            ? 'odds-high'
                            : item.status === 'losing'
                            ? 'odds-low'
                            : 'odds-mid'
                        }`}
                      >
                        {item.status === 'upcoming'
                          ? 'Upcoming'
                          : item.status === 'tied'
                          ? 'Tied'
                          : `${item.margin >= 0 ? '+' : ''}${item.margin.toFixed(1)} pts`}
                      </span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() => onOpenLeague(item.league_id, data.user)}
                      >
                        Open League →
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Conflict Watch */}
          {conflicts.length > 0 && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Cross-League Conflict Watch ({conflicts.length})</h2>
                  <div className="manager-name">
                    Players you are starting in one league while facing them in another
                  </div>
                </div>
              </div>
              <div className="root-conflicts-grid">
                {conflicts.map((c) => (
                  <div className="root-conflict-card" key={c.player_id}>
                    <div className="root-conflict-head">
                      <div className="player-name-cell">
                        <PlayerAvatar
                          playerId={c.player_id}
                          name={c.name}
                          position={c.position}
                          nflTeam={c.nfl_team}
                          size="sm"
                        />
                        <div>
                          <div className="team-name">
                            {c.name}{' '}
                            <PositionBadge position={c.position} />
                          </div>
                          <div className="manager-name">
                            {c.nfl_team || 'FA'} · Starting in {c.start_count} · Facing in {c.face_count}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`odds-pill ${
                          c.net_stake > 0 ? 'odds-high' : c.net_stake < 0 ? 'odds-low' : 'odds-mid'
                        }`}
                      >
                        {c.verdict}
                      </span>
                    </div>
                    <div className="root-conflict-lists">
                      <div className="manager-name">
                        <strong className="positive">Start:</strong>{' '}
                        {c.start_leagues.map((l) => l.league_name).join(', ')}
                      </div>
                      <div className="manager-name">
                        <strong className="negative">Facing:</strong>{' '}
                        {c.face_leagues.map((l) => l.league_name).join(', ')}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Root For vs. Boo / Root Against */}
          <section className="card">
            <div className="card-header">
              <div>
                <h2>RedZone Cheering Sheet</h2>
                <div className="manager-name">
                  Every starter across your leagues — sorted by how many leagues depend on them
                </div>
              </div>
              <div className="position-filters" style={{ marginBottom: 0 }}>
                {['ALL', 'QB', 'RB', 'WR', 'TE', 'K', 'DEF'].map((pos) => (
                  <button
                    key={pos}
                    type="button"
                    className={`badge filter-pill ${posFilter === pos ? 'active' : ''}`}
                    onClick={() => setPosFilter(pos)}
                  >
                    {pos === 'ALL' ? 'All Pos' : pos}
                  </button>
                ))}
              </div>
            </div>

            <div className="dashboard-grid">
              {[
                {
                  key: 'root',
                  title: `ROOT FOR (${rootFor.length})`,
                  tone: 'positive',
                  pillTone: 'odds-high',
                  list: rootFor,
                  empty: 'No started players found for this filter.',
                },
                {
                  key: 'boo',
                  title: `BOO / ROOT AGAINST (${booAgainst.length})`,
                  tone: 'negative',
                  pillTone: 'odds-low',
                  list: booAgainst,
                  empty: 'No opponent starters found for this filter.',
                },
              ].map((col) => (
                <div className="root-column" key={col.key}>
                  <div className={`root-column-head ${col.tone}`}>{col.title}</div>
                  {!col.list.length ? (
                    <div className="empty-state">{col.empty}</div>
                  ) : (
                    <div className="root-player-list">
                      {col.list.map((pl) => (
                        <div
                          className={`root-player-row ${pl.league_count >= 2 ? 'is-anchor' : ''}`}
                          key={`${col.key}-${pl.player_id}`}
                        >
                          <div className="player-name-cell" style={{ minWidth: 0 }}>
                            <PlayerAvatar
                              playerId={pl.player_id}
                              name={pl.name}
                              position={pl.position}
                              nflTeam={pl.nfl_team}
                              size="sm"
                            />
                            <div style={{ minWidth: 0 }}>
                              <div className="trade-player-title">
                                <PositionBadge position={pl.position} />
                                <span className="trade-player-name">{pl.name}</span>
                                {pl.nfl_team && (
                                  <span className="nfl-team-tag">{pl.nfl_team}</span>
                                )}
                                {pl.is_conflict && (
                                  <span className="badge" style={{ color: 'var(--gold)', borderColor: 'rgba(250,204,21,0.45)' }}>
                                    CONFLICT
                                  </span>
                                )}
                              </div>
                              <div className="manager-name root-league-tags">
                                {pl.leagues.map((l) => l.league_name).join(' · ')}
                              </div>
                            </div>
                          </div>
                          <div className="trade-player-val-col">
                            <span
                              className={`odds-pill ${
                                pl.league_count >= 2 ? col.pillTone : 'odds-mid'
                              }`}
                            >
                              {pl.league_count} {pl.league_count === 1 ? 'Lg' : 'Lgs'}
                            </span>
                            {pl.avg_points > 0 && (
                              <span className="manager-name" style={{ fontSize: '0.72rem', marginTop: 2 }}>
                                {pl.avg_points.toFixed(1)} pts
                              </span>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
