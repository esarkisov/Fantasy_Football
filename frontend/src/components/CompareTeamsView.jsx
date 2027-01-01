import React, { useEffect, useState } from 'react';
import {
  Avatar,
  InfoTip,
  PlayerAvatar,
  PositionBadge,
  SkeletonCard,
  formatRecord,
} from './SharedUI.jsx';
import { readJsonResponse } from '../utils/http.js';

function MetricCompareRow({ label, aVal, bVal, aDisplay, bDisplay, lowerIsBetter = false }) {
  const numA = Number(aVal ?? 0);
  const numB = Number(bVal ?? 0);
  const aWins = lowerIsBetter ? numA < numB : numA > numB;
  const bWins = lowerIsBetter ? numB < numA : numB > numA;
  const absSum = Math.abs(numA) + Math.abs(numB);
  let shareA = 50;
  if (absSum > 0) {
    if (numA >= 0 && numB >= 0) {
      shareA = Math.max(8, Math.min(92, Math.round((numA / (numA + numB)) * 100)));
    } else {
      const shiftedA = numA - Math.min(numA, numB) + 1;
      const shiftedB = numB - Math.min(numA, numB) + 1;
      shareA = Math.max(8, Math.min(92, Math.round((shiftedA / (shiftedA + shiftedB)) * 100)));
    }
  }

  return (
    <div className="compare-metric-row">
      <div className={`compare-metric-val compare-val-left ${aWins ? 'compare-winner-a' : ''}`}>
        {aDisplay}
      </div>
      <div className="compare-metric-center">
        <div className="compare-metric-label">{label}</div>
        <div className="compare-bar-track">
          <div className="compare-bar-a" style={{ width: `${shareA}%` }} />
          <div className="compare-bar-b" style={{ width: `${100 - shareA}%` }} />
        </div>
      </div>
      <div className={`compare-metric-val compare-val-right ${bWins ? 'compare-winner-b' : ''}`}>
        {bDisplay}
      </div>
    </div>
  );
}

function StarterMiniCell({ player, align = 'left', onSelectPlayer }) {
  if (!player) {
    return (
      <div className={`compare-starter-cell compare-align-${align}`}>
        <span className="manager-name">Empty Slot</span>
      </div>
    );
  }
  return (
    <div className={`compare-starter-cell compare-align-${align}`}>
      <div className="compare-starter-main">
        {align === 'left' && (
          <PlayerAvatar
            playerId={player.player_id}
            name={player.name}
            position={player.position}
            nflTeam={player.nfl_team}
            size="sm"
          />
        )}
        <div className="compare-starter-info">
          <div className="compare-starter-name-row">
            <button
              type="button"
              className="player-link-btn"
              onClick={() => onSelectPlayer && onSelectPlayer(player)}
            >
              {player.name}
            </button>
            {player.on_bye && (
              <span className="badge compare-bye-tag">BYE</span>
            )}
            {player.injury_status && (
              <span className="badge compare-inj-tag">{player.injury_status}</span>
            )}
          </div>
          <div className="nfl-team-tag">
            {player.nfl_team || 'FA'}
            {player.opponent && player.opponent !== 'BYE' ? ` vs ${player.opponent}` : ''}
            {player.boris_tier != null ? ` · Tier ${player.boris_tier}` : ''}
            {player.fc_value > 0 ? ` · ${player.fc_value.toLocaleString()} val` : ''}
          </div>
        </div>
        {align === 'right' && (
          <PlayerAvatar
            playerId={player.player_id}
            name={player.name}
            position={player.position}
            nflTeam={player.nfl_team}
            size="sm"
          />
        )}
      </div>
      <div
        className={`compare-starter-proj ${
          player.on_bye || player.is_out ? 'negative' : 'player-pts'
        }`}
      >
        {Number(player.projected_ppg || 0).toFixed(1)}
      </div>
    </div>
  );
}

export default function CompareTeamsView({
  leagueId,
  standings,
  myRosterId,
  initialRosterA,
  initialRosterB,
  onSelectPlayer,
  onSelectTeam,
  onOpenTradeCalc,
  onAskCommish,
}) {
  const [rosterA, setRosterA] = useState(null);
  const [rosterB, setRosterB] = useState(null);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setData(null);
    setError('');
  }, [leagueId]);

  // Initialize / sync default pair whenever standings or external matchup compare pair changes
  useEffect(() => {
    if (!standings?.length || standings.length < 2) {
      setRosterA(null);
      setRosterB(null);
      return;
    }
    const valid = new Set(standings.map((t) => t.roster_id));
    if (
      initialRosterA != null &&
      initialRosterB != null &&
      initialRosterA !== initialRosterB &&
      valid.has(initialRosterA) &&
      valid.has(initialRosterB)
    ) {
      setRosterA(initialRosterA);
      setRosterB(initialRosterB);
      return;
    }
    setRosterA((prevA) => {
      if (prevA != null && valid.has(prevA)) return prevA;
      return myRosterId != null && valid.has(myRosterId)
        ? myRosterId
        : standings[0].roster_id;
    });
  }, [standings, myRosterId, initialRosterA, initialRosterB, leagueId]);

  useEffect(() => {
    if (!standings?.length || standings.length < 2 || rosterA == null) return;
    const valid = new Set(standings.map((t) => t.roster_id));
    setRosterB((prevB) => {
      if (prevB != null && valid.has(prevB) && prevB !== rosterA) return prevB;
      const other = standings.find((t) => t.roster_id !== rosterA);
      return other ? other.roster_id : null;
    });
  }, [standings, rosterA]);

  useEffect(() => {
    if (!leagueId || rosterA == null || rosterB == null || rosterA === rosterB) {
      return undefined;
    }
    const controller = new AbortController();
    async function loadCompare() {
      setLoading(true);
      setError('');
      try {
        const qs = new URLSearchParams({
          league_id: leagueId,
          roster_a: String(rosterA),
          roster_b: String(rosterB),
        });
        const resp = await fetch(`/api/compare?${qs.toString()}`, {
          signal: controller.signal,
        });
        const json = await readJsonResponse(resp, 'Failed to compare teams');
        if (!controller.signal.aborted) setData(json);
      } catch (err) {
        if (err?.name !== 'AbortError' && !controller.signal.aborted) {
          setError(err.message || 'Unable to load team comparison');
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    loadCompare();
    return () => controller.abort();
  }, [leagueId, rosterA, rosterB]);

  function handleChangeA(nextId) {
    const num = Number(nextId);
    if (num === rosterB) {
      setRosterB(rosterA);
    }
    setRosterA(num);
  }

  function handleChangeB(nextId) {
    const num = Number(nextId);
    if (num === rosterA) {
      setRosterA(rosterB);
    }
    setRosterB(num);
  }

  function handleSwap() {
    setRosterA(rosterB);
    setRosterB(rosterA);
  }

  if (!standings || standings.length < 2) {
    return (
      <div className="card empty-state">
        Need at least two teams in the league to run a head-to-head comparison.
      </div>
    );
  }

  const teamA = data?.team_a;
  const teamB = data?.team_b;
  const h2h = data?.h2h;
  const tally = data?.slot_tally;
  const winProb = data?.win_probability;

  function handleAskCommishCompare() {
    if (!onAskCommish || !teamA || !teamB) return;
    const h2hSummary = h2h?.total_games
      ? `All-time H2H is ${teamA.team_name} ${h2h.a_wins}-${h2h.b_wins}${h2h.ties ? `-${h2h.ties}` : ''} over ${h2h.seasons_counted} season(s).`
      : 'They have no prior H2H matchups on record.';
    onAskCommish(
      `Compare ${teamA.team_name} (#${teamA.rank}, ${formatRecord(teamA)}, ${teamA.fpts.toFixed(1)} PF, Week ${data.week} proj ${teamA.projected_starter_total.toFixed(1)}) vs ${teamB.team_name} (#${teamB.rank}, ${formatRecord(teamB)}, ${teamB.fpts.toFixed(1)} PF, Week ${data.week} proj ${teamB.projected_starter_total.toFixed(1)}). ${h2hSummary} Starter slot edge is ${tally?.a_wins ?? 0}-${tally?.b_wins ?? 0}. Who has the better roster and who wins head-to-head this week?`
    );
  }

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Head-to-Head Team Comparison{' '}
              <InfoTip
                label="About Team Comparison"
                text="Compares any two rosters side-by-side across all-time H2H history, season efficiency & luck, live Week N starter projections, Boris Chen tiers, and FantasyCalc market trade value."
              />
            </h2>
            <div className="manager-name">
              Pick any two managers for a full Tale of the Tape, starter-by-starter matchup, and positional trade synergy check
            </div>
          </div>

          <div className="controls" style={{ gap: 8 }}>
            {onAskCommish && teamA && teamB && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleAskCommishCompare}
              >
                Ask Commish Who Wins
              </button>
            )}
            {onOpenTradeCalc && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={onOpenTradeCalc}
              >
                Open Trade Calculator
              </button>
            )}
          </div>
        </div>

        <div className="compare-picker-bar">
          <div className="compare-picker-col">
            <label htmlFor="compare-team-a" className="compare-picker-label compare-label-a">
              Team A
            </label>
            <select
              id="compare-team-a"
              value={rosterA ?? ''}
              onChange={(e) => handleChangeA(e.target.value)}
            >
              {standings.map((t) => (
                <option key={t.roster_id} value={t.roster_id}>
                  #{t.rank} {t.team_name} ({formatRecord(t)})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="btn btn-secondary compare-swap-btn"
            onClick={handleSwap}
            title="Swap Team A and Team B"
            aria-label="Swap Team A and Team B"
          >
            ⇄ Swap
          </button>

          <div className="compare-picker-col">
            <label htmlFor="compare-team-b" className="compare-picker-label compare-label-b">
              Team B
            </label>
            <select
              id="compare-team-b"
              value={rosterB ?? ''}
              onChange={(e) => handleChangeB(e.target.value)}
            >
              {standings.map((t) => (
                <option key={t.roster_id} value={t.roster_id}>
                  #{t.rank} {t.team_name} ({formatRecord(t)})
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {error ? (
        <div className="error-banner">{error}</div>
      ) : loading && !data ? (
        <SkeletonCard title="Building Head-to-Head Tale of the Tape..." rows={7} />
      ) : !teamA || !teamB ? null : (
        <>
          {/* Hero Matchup & Win Probability */}
          <section className="card compare-hero-card">
            <div className="compare-hero-grid">
              <div className="compare-hero-side compare-hero-left">
                <Avatar src={teamA.avatar_url} name={teamA.team_name} size="lg" />
                <div>
                  <button
                    type="button"
                    className="player-link-btn compare-hero-name"
                    onClick={() => onSelectTeam && onSelectTeam(teamA)}
                  >
                    {teamA.team_name}
                  </button>
                  <div className="manager-name">
                    {teamA.display_name} · #{teamA.rank} ({formatRecord(teamA)})
                  </div>
                  <div className="compare-hero-badges">
                    {teamA.playoff_pct != null && (
                      <span className="odds-pill odds-high">
                        {teamA.playoff_pct.toFixed(1)}% Playoffs
                      </span>
                    )}
                    <span className="badge">
                      Wk {data.week} Proj {teamA.projected_starter_total.toFixed(1)}
                    </span>
                    {teamA.bye_or_out_starters > 0 && (
                      <span className="odds-pill odds-low">
                        {teamA.bye_or_out_starters} BYE/OUT Starter
                        {teamA.bye_or_out_starters === 1 ? '' : 's'}
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="compare-hero-center">
                <div className="compare-h2h-tag">
                  ALL-TIME H2H ({h2h.seasons_counted} Season{h2h.seasons_counted === 1 ? '' : 's'})
                </div>
                <div className="compare-h2h-score">
                  <span className={h2h.a_wins > h2h.b_wins ? 'compare-winner-a' : ''}>
                    {h2h.a_wins}
                  </span>
                  <span className="compare-h2h-dash">–</span>
                  <span className={h2h.b_wins > h2h.a_wins ? 'compare-winner-b' : ''}>
                    {h2h.b_wins}
                  </span>
                  {h2h.ties > 0 && <span className="compare-h2h-ties">({h2h.ties}T)</span>}
                </div>
                <div className="manager-name">
                  {data.season} Season: {h2h.season_a_wins}–{h2h.season_b_wins}
                  {h2h.season_ties > 0 ? `–${h2h.season_ties}` : ''}
                </div>
              </div>

              <div className="compare-hero-side compare-hero-right">
                <div style={{ textAlign: 'right' }}>
                  <button
                    type="button"
                    className="player-link-btn compare-hero-name"
                    onClick={() => onSelectTeam && onSelectTeam(teamB)}
                  >
                    {teamB.team_name}
                  </button>
                  <div className="manager-name">
                    {teamB.display_name} · #{teamB.rank} ({formatRecord(teamB)})
                  </div>
                  <div className="compare-hero-badges compare-badges-right">
                    {teamB.bye_or_out_starters > 0 && (
                      <span className="odds-pill odds-low">
                        {teamB.bye_or_out_starters} BYE/OUT Starter
                        {teamB.bye_or_out_starters === 1 ? '' : 's'}
                      </span>
                    )}
                    <span className="badge">
                      Wk {data.week} Proj {teamB.projected_starter_total.toFixed(1)}
                    </span>
                    {teamB.playoff_pct != null && (
                      <span className="odds-pill odds-mid">
                        {teamB.playoff_pct.toFixed(1)}% Playoffs
                      </span>
                    )}
                  </div>
                </div>
                <Avatar src={teamB.avatar_url} name={teamB.team_name} size="lg" />
              </div>
            </div>

            {winProb && (
              <div className="compare-winprob-wrap">
                <div className="matchup-prob-labels">
                  <span className={winProb.a_pct >= winProb.b_pct ? 'compare-winner-a' : 'manager-name'}>
                    {teamA.team_name} Win Prob: <strong>{winProb.a_pct}%</strong>
                  </span>
                  <span className="manager-name">Week {data.week} Head-to-Head Model</span>
                  <span className={winProb.b_pct > winProb.a_pct ? 'compare-winner-b' : 'manager-name'}>
                    <strong>{winProb.b_pct}%</strong> : {teamB.team_name}
                  </span>
                </div>
                <div className="compare-bar-track compare-winprob-track">
                  <div className="compare-bar-a" style={{ width: `${winProb.a_pct}%` }} />
                  <div className="compare-bar-b" style={{ width: `${winProb.b_pct}%` }} />
                </div>
              </div>
            )}
          </section>

          {/* Tale of the Tape Metrics */}
          <section className="card">
            <div className="card-header">
              <h2>Tale of the Tape</h2>
              <div className="chart-legend">
                <span>
                  <i className="legend-dot" style={{ background: 'var(--accent)' }} />
                  {teamA.team_name}
                </span>
                <span>
                  <i className="legend-dot" style={{ background: 'var(--secondary)' }} />
                  {teamB.team_name}
                </span>
              </div>
            </div>
            <div className="compare-metrics-list">
              <MetricCompareRow
                label="Points For (PF)"
                aVal={teamA.fpts}
                bVal={teamB.fpts}
                aDisplay={teamA.fpts.toFixed(2)}
                bDisplay={teamB.fpts.toFixed(2)}
              />
              <MetricCompareRow
                label="Points Against (PA · Lower Easier)"
                aVal={teamA.fpts_against}
                bVal={teamB.fpts_against}
                aDisplay={teamA.fpts_against.toFixed(2)}
                bDisplay={teamB.fpts_against.toFixed(2)}
                lowerIsBetter
              />
              <MetricCompareRow
                label="Point Differential"
                aVal={teamA.point_diff}
                bVal={teamB.point_diff}
                aDisplay={`${teamA.point_diff >= 0 ? '+' : ''}${teamA.point_diff.toFixed(2)}`}
                bDisplay={`${teamB.point_diff >= 0 ? '+' : ''}${teamB.point_diff.toFixed(2)}`}
              />
              <MetricCompareRow
                label="All-Play Win %"
                aVal={teamA.all_play_win_pct}
                bVal={teamB.all_play_win_pct}
                aDisplay={`${Number(teamA.all_play_win_pct || 0).toFixed(1)}%`}
                bDisplay={`${Number(teamB.all_play_win_pct || 0).toFixed(1)}%`}
              />
              <MetricCompareRow
                label="Coach Efficiency %"
                aVal={teamA.efficiency_pct}
                bVal={teamB.efficiency_pct}
                aDisplay={`${Number(teamA.efficiency_pct || 0).toFixed(1)}%`}
                bDisplay={`${Number(teamB.efficiency_pct || 0).toFixed(1)}%`}
              />
              <MetricCompareRow
                label="Luck (Wins vs Expected)"
                aVal={teamA.luck_wins}
                bVal={teamB.luck_wins}
                aDisplay={`${teamA.luck_wins >= 0 ? '+' : ''}${Number(teamA.luck_wins || 0).toFixed(2)}`}
                bDisplay={`${teamB.luck_wins >= 0 ? '+' : ''}${Number(teamB.luck_wins || 0).toFixed(2)}`}
              />
              <MetricCompareRow
                label="Weekly Scoring Avg (± StDev)"
                aVal={teamA.avg_weekly_points}
                bVal={teamB.avg_weekly_points}
                aDisplay={`${Number(teamA.avg_weekly_points || 0).toFixed(1)} ±${Number(teamA.weekly_stdev || 0).toFixed(0)}`}
                bDisplay={`${Number(teamB.avg_weekly_points || 0).toFixed(1)} ±${Number(teamB.weekly_stdev || 0).toFixed(0)}`}
              />
              {data.fc_available && (teamA.total_fc_value > 0 || teamB.total_fc_value > 0) && (
                <MetricCompareRow
                  label="Roster Trade Value (FantasyCalc)"
                  aVal={teamA.total_fc_value}
                  bVal={teamB.total_fc_value}
                  aDisplay={teamA.total_fc_value.toLocaleString()}
                  bDisplay={teamB.total_fc_value.toLocaleString()}
                />
              )}
            </div>
          </section>

          {/* Starter-by-Starter Slot Matchups */}
          <section className="card">
            <div className="card-header">
              <div>
                <h2>Starter-by-Starter Matchup · Week {data.week}</h2>
                <div className="manager-name">
                  Projected starter totals: {teamA.team_name}{' '}
                  <strong>{teamA.projected_starter_total.toFixed(1)}</strong> vs{' '}
                  {teamB.team_name} <strong>{teamB.projected_starter_total.toFixed(1)}</strong>
                </div>
              </div>
              {tally && (
                <div className="controls" style={{ gap: 6 }}>
                  <span className="odds-pill odds-high">
                    {teamA.team_name}: {tally.a_wins} slot{tally.a_wins === 1 ? '' : 's'}
                  </span>
                  <span className="odds-pill odds-mid">
                    {teamB.team_name}: {tally.b_wins} slot{tally.b_wins === 1 ? '' : 's'}
                  </span>
                </div>
              )}
            </div>

            <div className="table-wrap">
              <table className="compare-starters-table">
                <thead>
                  <tr>
                    <th>{teamA.team_name}</th>
                    <th className="compare-slot-th">Slot</th>
                    <th style={{ textAlign: 'right' }}>{teamB.team_name}</th>
                    <th className="num">Edge</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.starter_matchups || []).map((row, idx) => (
                    <tr key={`${row.slot}-${idx}`}>
                      <td>
                        <StarterMiniCell
                          player={row.player_a}
                          align="left"
                          onSelectPlayer={onSelectPlayer}
                        />
                      </td>
                      <td className="compare-slot-td">
                        <PositionBadge position={row.slot} />
                      </td>
                      <td>
                        <StarterMiniCell
                          player={row.player_b}
                          align="right"
                          onSelectPlayer={onSelectPlayer}
                        />
                      </td>
                      <td className="num">
                        {row.edge === 'a' ? (
                          <span className="odds-pill odds-high">
                            +{Math.abs(row.proj_diff).toFixed(1)} A
                          </span>
                        ) : row.edge === 'b' ? (
                          <span className="odds-pill odds-mid">
                            +{Math.abs(row.proj_diff).toFixed(1)} B
                          </span>
                        ) : (
                          <span className="manager-name">Even</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Positional Strength & All-Time H2H Game Log */}
          <div className="advisor-split-grid">
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Positional Strength &amp; Trade Synergy</h2>
                  <div className="manager-name">
                    Spot complementary strengths across roster groups
                  </div>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Pos</th>
                      <th className="num">{teamA.team_name}</th>
                      <th className="num">{teamB.team_name}</th>
                      <th className="num">Edge</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data.positional_breakdown || []).map((row) => (
                      <tr key={row.position}>
                        <td>
                          <PositionBadge position={row.position} />
                        </td>
                        <td className="num">
                          <div className={row.edge === 'a' ? 'compare-winner-a' : ''}>
                            {data.fc_available && (row.a_fc_value > 0 || row.b_fc_value > 0)
                              ? `${row.a_fc_value.toLocaleString()} val`
                              : `${row.a_starter_proj.toFixed(1)} proj`}
                          </div>
                          <div className="advisor-avg-sub">
                            {row.a_count} rostered · {row.a_starter_proj.toFixed(1)} start proj
                          </div>
                        </td>
                        <td className="num">
                          <div className={row.edge === 'b' ? 'compare-winner-b' : ''}>
                            {data.fc_available && (row.a_fc_value > 0 || row.b_fc_value > 0)
                              ? `${row.b_fc_value.toLocaleString()} val`
                              : `${row.b_starter_proj.toFixed(1)} proj`}
                          </div>
                          <div className="advisor-avg-sub">
                            {row.b_count} rostered · {row.b_starter_proj.toFixed(1)} start proj
                          </div>
                        </td>
                        <td className="num">
                          {row.edge === 'a' ? (
                            <span className="odds-pill odds-high">Team A</span>
                          ) : row.edge === 'b' ? (
                            <span className="odds-pill odds-mid">Team B</span>
                          ) : (
                            <span className="manager-name">Even</span>
                          )}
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
                  <h2>All-Time Head-to-Head History</h2>
                  <div className="manager-name">
                    {h2h.total_games > 0
                      ? `${h2h.total_games} meeting${h2h.total_games === 1 ? '' : 's'} · Total pts: ${h2h.a_pts_for.toFixed(1)} – ${h2h.b_pts_for.toFixed(1)}`
                      : 'No regular-season meetings recorded across linked seasons yet'}
                  </div>
                </div>
              </div>
              {!h2h.games?.length ? (
                <div className="empty-state">
                  These two managers haven&apos;t played a completed H2H game across the linked Sleeper seasons yet.
                </div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Game</th>
                        <th className="num">{teamA.team_name}</th>
                        <th className="num">{teamB.team_name}</th>
                        <th className="num">Result</th>
                      </tr>
                    </thead>
                    <tbody>
                      {h2h.games.map((g, idx) => {
                        const margin = Math.abs(g.a_pts - g.b_pts).toFixed(1);
                        return (
                          <tr key={`${g.season}-${g.week}-${idx}`}>
                            <td style={{ whiteSpace: 'nowrap' }}>
                              {g.season} · Wk {g.week}
                            </td>
                            <td className={`num ${g.winner === 'a' ? 'compare-winner-a' : ''}`}>
                              {g.a_pts.toFixed(2)}
                            </td>
                            <td className={`num ${g.winner === 'b' ? 'compare-winner-b' : ''}`}>
                              {g.b_pts.toFixed(2)}
                            </td>
                            <td className="num" style={{ whiteSpace: 'nowrap' }}>
                              {g.winner === 'a' ? (
                                <span
                                  className="odds-pill odds-high"
                                  title={`${teamA.team_name} won by ${margin}`}
                                >
                                  A +{margin}
                                </span>
                              ) : g.winner === 'b' ? (
                                <span
                                  className="odds-pill odds-mid"
                                  title={`${teamB.team_name} won by ${margin}`}
                                >
                                  B +{margin}
                                </span>
                              ) : (
                                <span className="manager-name">Tie</span>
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
          </div>
        </>
      )}
    </div>
  );
}
