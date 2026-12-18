import React, { useEffect, useRef, useState } from 'react';
import { Avatar, InfoTip, formatRecord } from './SharedUI.jsx';
import { readJsonResponse } from '../utils/http.js';

export default function PlayoffsView({
  playoffOdds,
  loading,
  error,
  standings,
  myRosterId,
  apiQuery,
  sourceHeaders,
  onSelectTeam,
}) {
  const [mode, setMode] = useState('odds'); // 'odds' | 'machine'
  const [machineData, setMachineData] = useState(null);
  const [machineLoading, setMachineLoading] = useState(false);
  const [machineError, setMachineError] = useState('');
  const [fromWeek, setFromWeek] = useState('');
  const [picks, setPicks] = useState({});
  const machineAbortRef = useRef(null);

  useEffect(
    () => () => {
      if (machineAbortRef.current) {
        machineAbortRef.current.abort();
        machineAbortRef.current = null;
      }
    },
    []
  );

  async function runMachine(nextFromWeek, nextPicks) {
    if (machineAbortRef.current) {
      machineAbortRef.current.abort();
    }
    const controller = new AbortController();
    machineAbortRef.current = controller;

    setMachineLoading(true);
    setMachineError('');
    try {
      const hasPicks = nextPicks && Object.keys(nextPicks).length > 0;
      const usePost = hasPicks;
      let url = `/api/playoffs/machine${apiQuery ? `?${apiQuery}` : ''}`;
      if (!usePost && nextFromWeek !== '' && nextFromWeek != null) {
        url += `${apiQuery ? '&' : '?'}from_week=${encodeURIComponent(nextFromWeek)}`;
      }
      const resp = await fetch(url, {
        method: usePost ? 'POST' : 'GET',
        signal: controller.signal,
        headers: {
          ...(sourceHeaders || {}),
          ...(usePost ? { 'Content-Type': 'application/json' } : {}),
        },
        ...(usePost
          ? {
              body: JSON.stringify({
                ...(nextFromWeek !== '' && nextFromWeek != null
                  ? { from_week: Number(nextFromWeek) }
                  : {}),
                picks: nextPicks,
              }),
            }
          : {}),
      });
      const data = await readJsonResponse(resp, 'Could not run What-If simulation');
      if (controller.signal.aborted) return;
      setMachineData(data);
      if (nextFromWeek === '' && data.from_week != null) {
        setFromWeek(String(data.from_week));
      }
    } catch (err) {
      if (err?.name === 'AbortError' || controller.signal.aborted) return;
      setMachineError(err.message || 'Simulation failed');
    } finally {
      if (machineAbortRef.current === controller) {
        machineAbortRef.current = null;
        setMachineLoading(false);
      }
    }
  }

  // Reset What-If picks and abort in-flight simulations whenever league changes
  useEffect(() => {
    if (machineAbortRef.current) {
      machineAbortRef.current.abort();
      machineAbortRef.current = null;
    }
    setMachineData(null);
    setMachineLoading(false);
    setMachineError('');
    setPicks({});
    setFromWeek('');
  }, [apiQuery]);

  useEffect(() => {
    if (mode === 'machine' && !machineData && !machineLoading) {
      runMachine('', {});
    }
  }, [mode, machineData, apiQuery]);

  function handleTogglePick(matchupKey, winnerRosterId) {
    const next = { ...picks };
    if (next[matchupKey] === winnerRosterId) {
      delete next[matchupKey];
    } else {
      next[matchupKey] = winnerRosterId;
    }
    setPicks(next);
    runMachine(fromWeek, next);
  }

  function handleClearPicks() {
    setPicks({});
    runMachine(fromWeek, {});
  }

  function handleChangeFromWeek(val) {
    setFromWeek(val);
    setPicks({});
    runMachine(val, {});
  }

  function handleMyTeamWinsOut() {
    if (!myRosterId || !machineData?.schedule?.length) return;
    const next = { ...picks };
    for (const wk of machineData.schedule) {
      for (const m of wk.matchups) {
        if (m.team_a.roster_id === myRosterId || m.team_b.roster_id === myRosterId) {
          next[m.key] = myRosterId;
        }
      }
    }
    setPicks(next);
    runMachine(fromWeek, next);
  }

  function handleApplyActuals() {
    if (!machineData?.schedule?.length) return;
    const next = {};
    for (const wk of machineData.schedule) {
      for (const m of wk.matchups) {
        if (m.actual_winner != null) {
          next[m.key] = m.actual_winner;
        }
      }
    }
    setPicks(next);
    runMachine(fromWeek, next);
  }

  const activeTeams =
    mode === 'machine' && machineData?.teams?.length
      ? machineData.teams
      : playoffOdds?.teams
      ? [...playoffOdds.teams].sort((a, b) => b.playoff_pct - a.playoff_pct || a.rank - b.rank)
      : [];

  const regWeeks = machineData?.regular_season_weeks || playoffOdds?.regular_season_weeks || 14;
  const fromWeekOptions = [];
  for (let wk = 0; wk < regWeeks; wk += 1) {
    fromWeekOptions.push(wk);
  }

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              {mode === 'machine' ? 'Interactive "What-If" Playoff Machine' : 'Playoff Probability'}
            </h2>
            <div className="manager-name">
              {mode === 'machine'
                ? machineData
                  ? machineData.is_time_machine
                    ? `Time-Machine Replay from Week ${machineData.from_week} · Click winners below to see how playoff odds shift across ${machineData.simulations.toLocaleString()} sims`
                    : `Click matchup winners across remaining weeks to see live playoff odds swing (${machineData.locked_count || 0} game${machineData.locked_count === 1 ? '' : 's'} locked)`
                  : 'Loading schedule and baseline odds...'
                : playoffOdds
                ? playoffOdds.remaining_weeks > 0
                  ? `${playoffOdds.simulations.toLocaleString()} Monte Carlo simulations across ${playoffOdds.remaining_weeks} remaining regular-season week(s) · Top ${playoffOdds.playoff_teams} qualify`
                  : `Regular season complete (${playoffOdds.regular_season_weeks} weeks) · Top ${playoffOdds.playoff_teams} qualify`
                : 'Simulating remaining regular-season matchups...'}
            </div>
          </div>

          <div className="controls">
            <div className="scope-toggle" role="group" aria-label="Playoff View Mode">
              <button
                type="button"
                className={`tab ${mode === 'odds' ? 'active' : ''}`}
                onClick={() => setMode('odds')}
              >
                Current Odds
              </button>
              <button
                type="button"
                className={`tab ${mode === 'machine' ? 'active' : ''}`}
                onClick={() => setMode('machine')}
              >
                What-If Machine
              </button>
            </div>
          </div>
        </div>

        {mode === 'machine' && (
          <div className="whatif-toolbar">
            <div className="controls" style={{ gap: 8 }}>
              <label className="whatif-select-wrap">
                <span className="manager-name">Simulate from after:</span>
                <select
                  value={fromWeek}
                  onChange={(e) => handleChangeFromWeek(e.target.value)}
                  aria-label="Simulate from after week"
                >
                  {fromWeekOptions.map((wk) => (
                    <option key={wk} value={String(wk)}>
                      {wk === 0 ? 'Preseason (Week 0)' : `Week ${wk}`}
                      {playoffOdds?.completed_weeks === wk ? ' (Current)' : ''}
                    </option>
                  ))}
                </select>
              </label>

              {myRosterId && machineData?.schedule?.length > 0 && (
                <button
                  type="button"
                  className="btn btn-xs"
                  onClick={handleMyTeamWinsOut}
                  disabled={machineLoading}
                >
                  My Team Wins Out
                </button>
              )}

              {machineData?.is_time_machine && (
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  onClick={handleApplyActuals}
                  disabled={machineLoading}
                >
                  Apply Actual Results
                </button>
              )}

              {Object.keys(picks).length > 0 && (
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  onClick={handleClearPicks}
                  disabled={machineLoading}
                >
                  Reset Picks ({Object.keys(picks).length})
                </button>
              )}
            </div>

            {machineLoading && (
              <span className="badge badge-accent">Recalculating 2,000 sims...</span>
            )}
          </div>
        )}

        {mode === 'machine' && machineError && (
          <div className="error-banner" style={{ marginTop: 10 }}>
            {machineError}
          </div>
        )}

        {mode === 'odds' && error ? (
          <div className="error-banner">{error}</div>
        ) : (mode === 'odds' && loading && !playoffOdds) ||
          (mode === 'machine' && machineLoading && !machineData) ? (
          <div className="empty-state">Running playoff simulations...</div>
        ) : !activeTeams.length ? (
          <div className="empty-state">No playoff projection data available.</div>
        ) : (
          <div className="table-wrap" style={{ marginTop: mode === 'machine' ? 12 : 0 }}>
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Team</th>
                  <th className="num">Record</th>
                  {mode === 'odds' && <th className="num">Avg / Wk</th>}
                  {mode === 'odds' && <th className="num">StDev</th>}
                  <th className="num">Proj. Wins</th>
                  <th className="num">Proj. PF</th>
                  <th className="num">
                    1st Seed %
                    <InfoTip
                      label="About 1st Seed %"
                      text="Share of 2,000 simulated regular-season finishes where this team claims the #1 overall seed."
                    />
                  </th>
                  {mode === 'machine' && <th className="num">Swing</th>}
                  <th>
                    Playoff Chance
                    <InfoTip
                      label="About Playoff Chance"
                      text="Share of 2,000 Monte Carlo simulations (using each team's weekly scoring mean, stdev, and remaining schedule) where this team qualifies for playoffs."
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                {activeTeams.map((team, idx) => {
                  const oddsClass =
                    team.playoff_pct >= 75
                      ? 'odds-high'
                      : team.playoff_pct >= 25
                      ? 'odds-mid'
                      : 'odds-low';
                  const fallbackStanding = standings.find((s) => s.roster_id === team.roster_id);
                  const isMine = myRosterId != null && team.roster_id === myRosterId;
                  const delta = team.playoff_delta ?? 0;
                  return (
                    <tr key={team.roster_id} className={isMine ? 'row-my-team' : ''}>
                      <td>
                        <span
                          className={`rank-pill ${
                            (mode === 'machine' ? idx + 1 : team.rank) === 1 ? 'rank-1' : ''
                          }`}
                        >
                          {mode === 'machine' ? idx + 1 : team.rank}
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
                      <td className="num">
                        {team.wins != null
                          ? formatRecord(team)
                          : fallbackStanding
                          ? formatRecord(fallbackStanding)
                          : '—'}
                      </td>
                      {mode === 'odds' && (
                        <td className="num">{team.avg_weekly_points.toFixed(1)}</td>
                      )}
                      {mode === 'odds' && (
                        <td className="num">±{team.weekly_stdev.toFixed(1)}</td>
                      )}
                      <td className="num">
                        {team.projected_wins.toFixed(1)}
                        {mode === 'machine' && Math.abs(team.wins_delta || 0) >= 0.1 && (
                          <span
                            className={`delta-inline ${team.wins_delta > 0 ? 'positive' : 'negative'}`}
                          >
                            {' '}
                            ({team.wins_delta > 0 ? '+' : ''}
                            {team.wins_delta.toFixed(1)})
                          </span>
                        )}
                      </td>
                      <td className="num">{team.projected_fpts.toFixed(1)}</td>
                      <td className="num">{team.top_seed_pct.toFixed(1)}%</td>
                      {mode === 'machine' && (
                        <td className="num">
                          {Math.abs(delta) >= 0.1 ? (
                            <span
                              className={`odds-pill ${delta > 0 ? 'odds-high' : 'odds-low'}`}
                              title={`Baseline: ${team.baseline_playoff_pct?.toFixed(1)}% → Scenario: ${team.playoff_pct.toFixed(1)}%`}
                            >
                              {delta > 0 ? '+' : ''}
                              {delta.toFixed(1)}%
                            </span>
                          ) : (
                            <span className="manager-name">—</span>
                          )}
                        </td>
                      )}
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

      {mode === 'machine' && machineData?.schedule?.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Pick Matchup Winners</h2>
              <div className="manager-name">
                Tap a team to lock them as the winner; tap again to return that matchup to Monte Carlo simulation.
              </div>
            </div>
          </div>

          <div className="whatif-weeks-stack">
            {machineData.schedule.map((wk) => (
              <div key={wk.week} className="whatif-week-block">
                <div className="whatif-week-title">
                  <span>Week {wk.week}</span>
                  <span className="manager-name">
                    {wk.matchups.filter((m) => picks[m.key] != null).length} / {wk.matchups.length} locked
                  </span>
                </div>
                <div className="whatif-games-grid">
                  {wk.matchups.map((m) => {
                    const picked = picks[m.key];
                    const aSelected = picked === m.team_a.roster_id;
                    const bSelected = picked === m.team_b.roster_id;
                    const involvesMe =
                      myRosterId != null &&
                      (m.team_a.roster_id === myRosterId || m.team_b.roster_id === myRosterId);
                    return (
                      <div
                        key={m.key}
                        className={`whatif-game-card ${involvesMe ? 'is-my-game' : ''}`}
                      >
                        <button
                          type="button"
                          className={`whatif-team-btn ${aSelected ? 'picked' : ''} ${
                            bSelected ? 'faded' : ''
                          }`}
                          onClick={() => handleTogglePick(m.key, m.team_a.roster_id)}
                        >
                          <div className="whatif-team-row">
                            <Avatar src={m.team_a.avatar_url} name={m.team_a.team_name} />
                            <div className="whatif-team-meta">
                              <div className="team-name">
                                {m.team_a.team_name}
                                {myRosterId === m.team_a.roster_id && (
                                  <span className="you-pill">YOU</span>
                                )}
                              </div>
                              <div className="manager-name">
                                {m.team_a.wins}-{m.team_a.losses}
                                {m.team_a.actual_points != null
                                  ? ` · Actual ${m.team_a.actual_points.toFixed(1)}`
                                  : ''}
                              </div>
                            </div>
                          </div>
                          {aSelected && <span className="whatif-win-tag">WIN</span>}
                        </button>

                        <div className="whatif-vs-divider">vs</div>

                        <button
                          type="button"
                          className={`whatif-team-btn ${bSelected ? 'picked' : ''} ${
                            aSelected ? 'faded' : ''
                          }`}
                          onClick={() => handleTogglePick(m.key, m.team_b.roster_id)}
                        >
                          <div className="whatif-team-row">
                            <Avatar src={m.team_b.avatar_url} name={m.team_b.team_name} />
                            <div className="whatif-team-meta">
                              <div className="team-name">
                                {m.team_b.team_name}
                                {myRosterId === m.team_b.roster_id && (
                                  <span className="you-pill">YOU</span>
                                )}
                              </div>
                              <div className="manager-name">
                                {m.team_b.wins}-{m.team_b.losses}
                                {m.team_b.actual_points != null
                                  ? ` · Actual ${m.team_b.actual_points.toFixed(1)}`
                                  : ''}
                              </div>
                            </div>
                          </div>
                          {bSelected && <span className="whatif-win-tag">WIN</span>}
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
