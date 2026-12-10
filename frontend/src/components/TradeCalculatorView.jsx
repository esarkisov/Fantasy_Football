import React, { useEffect, useMemo, useState } from 'react';
import { Avatar, InfoTip, PlayerAvatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';

const FLEX_ELIGIBLE = {
  FLEX: new Set(['RB', 'WR', 'TE']),
  SUPER_FLEX: new Set(['QB', 'RB', 'WR', 'TE']),
  REC_FLEX: new Set(['WR', 'TE']),
  WRRB_FLEX: new Set(['RB', 'WR']),
};

function computeOptimalStarterPpg(players, rosterPositions) {
  const slots = (rosterPositions && rosterPositions.length
    ? rosterPositions
    : ['QB', 'RB', 'RB', 'WR', 'WR', 'TE', 'FLEX', 'K', 'DEF']
  ).filter((s) => !['BN', 'IR', 'TAXI'].includes(s));

  const exact = slots.filter((s) => !FLEX_ELIGIBLE[s]);
  const flex = slots.filter((s) => Boolean(FLEX_ELIGIBLE[s]));
  const pool = [...players]
    .filter((p) => p.position !== 'PICK')
    .sort((a, b) => (b.projected_ppg - a.projected_ppg) || (b.fc_value - a.fc_value));

  const used = new Set();
  let total = 0;

  for (const slot of exact) {
    const match = pool.find((p) => !used.has(p.player_id) && p.position === slot);
    if (match) {
      used.add(match.player_id);
      total += Number(match.projected_ppg || 0);
    }
  }
  for (const slot of flex) {
    const allowed = FLEX_ELIGIBLE[slot];
    const match = pool.find((p) => !used.has(p.player_id) && allowed.has(p.position));
    if (match) {
      used.add(match.player_id);
      total += Number(match.projected_ppg || 0);
    }
  }
  return Math.round(total * 100) / 100;
}

function consolidationBonus(receivingSide, sendingSide) {
  // When receiving fewer players than sending (e.g., getting 1 stud for 2-3 pieces),
  // free roster spots + stud consolidation carry real FantasyCalc-style market value.
  const diff = sendingSide.length - receivingSide.length;
  if (diff <= 0 || !receivingSide.length) return 0;
  const topVal = Math.max(...receivingSide.map((item) => item.fc_value || 0));
  return Math.round(Math.min(1800, diff * Math.max(250, topVal * 0.08)));
}

export default function TradeCalculatorView({
  data,
  loading,
  error,
  myRosterId,
  formatOverrides,
  onChangeFormat,
  onSelectPlayer,
}) {
  const teams = data?.teams || [];
  const picks = data?.picks || [];
  const rosterPositions = data?.roster_positions || [];

  const [teamAId, setTeamAId] = useState(null);
  const [teamBId, setTeamBId] = useState(null);
  const [sendAIds, setSendAIds] = useState([]);
  const [sendBIds, setSendBIds] = useState([]);
  const [sendAPicks, setSendAPicks] = useState([]);
  const [sendBPicks, setSendBPicks] = useState([]);
  const [searchA, setSearchA] = useState('');
  const [searchB, setSearchB] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!teams.length) return;
    const validIds = new Set(teams.map((t) => t.roster_id));
    let nextA = teamAId;
    if (!nextA || !validIds.has(nextA)) {
      nextA = myRosterId && validIds.has(myRosterId) ? myRosterId : teams[0].roster_id;
    }
    let nextB = teamBId;
    if (!nextB || !validIds.has(nextB) || nextB === nextA) {
      const other = teams.find((t) => t.roster_id !== nextA);
      nextB = other ? other.roster_id : nextA;
    }
    setTeamAId(nextA);
    setTeamBId(nextB);
  }, [teams, myRosterId]);

  const teamA = useMemo(() => teams.find((t) => t.roster_id === teamAId) || null, [teams, teamAId]);
  const teamB = useMemo(() => teams.find((t) => t.roster_id === teamBId) || null, [teams, teamBId]);

  function switchTeamA(rid) {
    setTeamAId(rid);
    setSendAIds([]);
    setSendAPicks([]);
    if (rid === teamBId) {
      const other = teams.find((t) => t.roster_id !== rid);
      if (other) {
        setTeamBId(other.roster_id);
        setSendBIds([]);
        setSendBPicks([]);
      }
    }
  }

  function switchTeamB(rid) {
    setTeamBId(rid);
    setSendBIds([]);
    setSendBPicks([]);
    if (rid === teamAId) {
      const other = teams.find((t) => t.roster_id !== rid);
      if (other) {
        setTeamAId(other.roster_id);
        setSendAIds([]);
        setSendAPicks([]);
      }
    }
  }

  function togglePlayer(list, setter, pid) {
    setter(list.includes(pid) ? list.filter((id) => id !== pid) : [...list, pid]);
  }

  function addPick(list, setter, pickId) {
    if (!pickId) return;
    const found = picks.find((p) => p.pick_id === pickId);
    if (!found) return;
    setter([...list, { ...found, instanceId: `${found.pick_id}-${Date.now()}-${Math.random()}` }]);
  }

  function removePick(list, setter, instanceId) {
    setter(list.filter((p) => p.instanceId !== instanceId));
  }

  function clearTrade() {
    setSendAIds([]);
    setSendBIds([]);
    setSendAPicks([]);
    setSendBPicks([]);
  }

  const evaluation = useMemo(() => {
    if (!teamA || !teamB) return null;
    const playersSentByA = teamA.players.filter((p) => sendAIds.includes(p.player_id));
    const playersSentByB = teamB.players.filter((p) => sendBIds.includes(p.player_id));

    const sideAOut = [...playersSentByA, ...sendAPicks];
    const sideBOut = [...playersSentByB, ...sendBPicks];

    const rawAOut = sideAOut.reduce((s, item) => s + (item.fc_value || 0), 0);
    const rawBOut = sideBOut.reduce((s, item) => s + (item.fc_value || 0), 0);

    // Bonus awarded to the side receiving the consolidated package (getting fewer pieces)
    const bonusForA = consolidationBonus(sideBOut, sideAOut);
    const bonusForB = consolidationBonus(sideAOut, sideBOut);

    const teamAGetsVal = rawBOut + bonusForA;
    const teamBGetsVal = rawAOut + bonusForB;
    const netForA = teamAGetsVal - teamBGetsVal;
    const maxSide = Math.max(teamAGetsVal, teamBGetsVal, 1);
    const pctDiff = (Math.abs(netForA) / maxSide) * 100;

    let verdict = 'Select players to evaluate a trade';
    let verdictTone = 'neutral';
    if (sideAOut.length || sideBOut.length) {
      if (pctDiff <= 8) {
        verdict = 'Fair Deal — Balanced Market Value';
        verdictTone = 'fair';
      } else if (pctDiff <= 18) {
        verdict = `Slight Edge to ${netForA > 0 ? teamA.team_name : teamB.team_name}`;
        verdictTone = 'slight';
      } else if (pctDiff <= 32) {
        verdict = `Clear Win for ${netForA > 0 ? teamA.team_name : teamB.team_name}`;
        verdictTone = 'clear';
      } else {
        verdict = `Lopsided — Huge Win for ${netForA > 0 ? teamA.team_name : teamB.team_name}`;
        verdictTone = 'lopsided';
      }
    }

    // Optimal starter PPG before vs after
    const aAfterRoster = [
      ...teamA.players.filter((p) => !sendAIds.includes(p.player_id)),
      ...playersSentByB,
    ];
    const bAfterRoster = [
      ...teamB.players.filter((p) => !sendBIds.includes(p.player_id)),
      ...playersSentByA,
    ];
    const aBeforePpg = computeOptimalStarterPpg(teamA.players, rosterPositions);
    const aAfterPpg = computeOptimalStarterPpg(aAfterRoster, rosterPositions);
    const bBeforePpg = computeOptimalStarterPpg(teamB.players, rosterPositions);
    const bAfterPpg = computeOptimalStarterPpg(bAfterRoster, rosterPositions);

    // League Value Rank before vs after
    const aNewTotalVal = teamA.total_value - rawAOut + rawBOut;
    const bNewTotalVal = teamB.total_value - rawBOut + rawAOut;
    const updatedTotals = teams
      .map((t) => ({
        roster_id: t.roster_id,
        val:
          t.roster_id === teamA.roster_id
            ? aNewTotalVal
            : t.roster_id === teamB.roster_id
            ? bNewTotalVal
            : t.total_value,
      }))
      .sort((x, y) => y.val - x.val);

    const aAfterRank = updatedTotals.findIndex((t) => t.roster_id === teamA.roster_id) + 1;
    const bAfterRank = updatedTotals.findIndex((t) => t.roster_id === teamB.roster_id) + 1;

    const aBarShare =
      teamAGetsVal + teamBGetsVal > 0
        ? Math.round((teamAGetsVal / (teamAGetsVal + teamBGetsVal)) * 100)
        : 50;

    return {
      sideAOut,
      sideBOut,
      rawAOut,
      rawBOut,
      bonusForA,
      bonusForB,
      teamAGetsVal,
      teamBGetsVal,
      netForA,
      verdict,
      verdictTone,
      aBarShare,
      aBeforePpg,
      aAfterPpg,
      aPpgDelta: Math.round((aAfterPpg - aBeforePpg) * 10) / 10,
      bBeforePpg,
      bAfterPpg,
      bPpgDelta: Math.round((bAfterPpg - bBeforePpg) * 10) / 10,
      aAfterRank,
      bAfterRank,
    };
  }, [teamA, teamB, sendAIds, sendBIds, sendAPicks, sendBPicks, rosterPositions, teams]);

  async function handleCopyPitch() {
    if (!evaluation || !teamA || !teamB) return;
    const aNames = evaluation.sideAOut.map((x) => x.name).join(' + ') || 'Nothing';
    const bNames = evaluation.sideBOut.map((x) => x.name).join(' + ') || 'Nothing';
    const text = [
      `🤝 Trade Proposal (${teamA.team_name} ⇄ ${teamB.team_name})`,
      `• ${teamA.team_name} sends: ${aNames} (${evaluation.rawAOut.toLocaleString()} val)`,
      `• ${teamB.team_name} sends: ${bNames} (${evaluation.rawBOut.toLocaleString()} val)`,
      `⚖️ Verdict: ${evaluation.verdict}`,
      `📈 Starter PPG Impact: ${teamA.team_name} ${evaluation.aPpgDelta >= 0 ? '+' : ''}${evaluation.aPpgDelta.toFixed(1)} · ${teamB.team_name} ${evaluation.bPpgDelta >= 0 ? '+' : ''}${evaluation.bPpgDelta.toFixed(1)}`,
      `(Values via FantasyCalc live market data)`,
    ].join('\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard fallback ignored
    }
  }

  if (error) return <div className="error-banner">{error}</div>;
  if (loading && !data) {
    return <SkeletonCard title="Loading FantasyCalc live market values..." rows={8} />;
  }
  if (!data?.teams?.length) {
    return <div className="card empty-state">No roster data available for the Trade Calculator.</div>;
  }

  const activeSettings = data.settings || {};
  const isDynasty = formatOverrides?.is_dynasty ?? activeSettings.is_dynasty ?? false;
  const numQbs = formatOverrides?.num_qbs ?? activeSettings.num_qbs ?? 1;
  const ppr = formatOverrides?.ppr ?? activeSettings.ppr ?? 1;

  const hasSelection = (evaluation?.sideAOut?.length || 0) + (evaluation?.sideBOut?.length || 0) > 0;

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Interactive Trade Calculator{' '}
              <InfoTip
                label="About Trade Calculator"
                text="Live market trade values pulled from FantasyCalc (derived from millions of real Sleeper trades), paired with your league's exact starting lineup slots to calculate before/after optimal Starter PPG and Roster Value Rank."
              />
            </h2>
            <div className="manager-name">
              Powered by FantasyCalc real-trade market values · Auto-detected league format (override below anytime)
            </div>
          </div>

          <div className="controls" style={{ gap: 8 }}>
            <div className="scope-toggle" role="group" aria-label="League Format">
              <button
                type="button"
                className={`tab ${!isDynasty ? 'active' : ''}`}
                onClick={() => onChangeFormat({ is_dynasty: false, num_qbs: numQbs, ppr })}
              >
                Redraft
              </button>
              <button
                type="button"
                className={`tab ${isDynasty ? 'active' : ''}`}
                onClick={() => onChangeFormat({ is_dynasty: true, num_qbs: numQbs, ppr })}
              >
                Dynasty
              </button>
            </div>

            <div className="scope-toggle" role="group" aria-label="QB Format">
              <button
                type="button"
                className={`tab ${numQbs === 1 ? 'active' : ''}`}
                onClick={() => onChangeFormat({ is_dynasty: isDynasty, num_qbs: 1, ppr })}
              >
                1QB
              </button>
              <button
                type="button"
                className={`tab ${numQbs === 2 ? 'active' : ''}`}
                onClick={() => onChangeFormat({ is_dynasty: isDynasty, num_qbs: 2, ppr })}
              >
                Superflex
              </button>
            </div>

            <div className="scope-toggle" role="group" aria-label="PPR Format">
              {[
                { val: 1, label: 'PPR' },
                { val: 0.5, label: 'Half' },
                { val: 0, label: 'Std' },
              ].map((opt) => (
                <button
                  key={opt.val}
                  type="button"
                  className={`tab ${Number(ppr) === opt.val ? 'active' : ''}`}
                  onClick={() => onChangeFormat({ is_dynasty: isDynasty, num_qbs: numQbs, ppr: opt.val })}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {!data.available && (
          <div className="error-banner" style={{ marginBottom: 12 }}>
            FantasyCalc API is temporarily unreachable — showing roster PPG comparison only.
          </div>
        )}

        {/* Trade Verdict & Fairness Meter */}
        {evaluation && teamA && teamB && (
          <div className={`trade-verdict-box tone-${evaluation.verdictTone}`}>
            <div className="trade-verdict-head">
              <div>
                <div className="trade-verdict-title">{evaluation.verdict}</div>
                {hasSelection && (
                  <div className="manager-name">
                    {teamA.team_name} receives{' '}
                    <strong>{evaluation.teamAGetsVal.toLocaleString()}</strong>
                    {evaluation.bonusForA > 0
                      ? ` (incl. +${evaluation.bonusForA.toLocaleString()} stud consolidation bonus)`
                      : ''}{' '}
                    vs. {teamB.team_name} receives{' '}
                    <strong>{evaluation.teamBGetsVal.toLocaleString()}</strong>
                    {evaluation.bonusForB > 0
                      ? ` (incl. +${evaluation.bonusForB.toLocaleString()} stud consolidation bonus)`
                      : ''}
                  </div>
                )}
              </div>

              {hasSelection && (
                <div className="controls" style={{ gap: 6 }}>
                  <button type="button" className="btn btn-xs" onClick={handleCopyPitch}>
                    {copied ? 'Copied Pitch!' : 'Copy Trade Pitch'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={clearTrade}
                  >
                    Clear
                  </button>
                </div>
              )}
            </div>

            {hasSelection && (
              <>
                <div className="trade-meter-wrap" aria-label="Trade Balance Meter">
                  <div className="trade-meter-labels">
                    <span>
                      {teamA.team_name} ({evaluation.aBarShare}%)
                    </span>
                    <span>Even (50/50)</span>
                    <span>
                      {teamB.team_name} ({100 - evaluation.aBarShare}%)
                    </span>
                  </div>
                  <div className="trade-meter-track">
                    <div
                      className="trade-meter-fill-a"
                      style={{ width: `${evaluation.aBarShare}%` }}
                    />
                    <div className="trade-meter-center-tick" />
                  </div>
                </div>

                <div className="trade-impact-grid">
                  {[
                    {
                      team: teamA,
                      sends: evaluation.sideAOut,
                      receives: evaluation.sideBOut,
                      netVal: evaluation.netForA,
                      beforePpg: evaluation.aBeforePpg,
                      afterPpg: evaluation.aAfterPpg,
                      ppgDelta: evaluation.aPpgDelta,
                      afterRank: evaluation.aAfterRank,
                    },
                    {
                      team: teamB,
                      sends: evaluation.sideBOut,
                      receives: evaluation.sideAOut,
                      netVal: -evaluation.netForA,
                      beforePpg: evaluation.bBeforePpg,
                      afterPpg: evaluation.bAfterPpg,
                      ppgDelta: evaluation.bPpgDelta,
                      afterRank: evaluation.bAfterRank,
                    },
                  ].map((side) => (
                    <div key={side.team.roster_id} className="trade-impact-card">
                      <div className="trade-impact-head">
                        <strong>{side.team.team_name} Gets</strong>
                        <span
                          className={`odds-pill ${
                            side.netVal > 200
                              ? 'odds-high'
                              : side.netVal < -200
                              ? 'odds-low'
                              : 'odds-mid'
                          }`}
                        >
                          {side.netVal >= 0 ? '+' : ''}
                          {side.netVal.toLocaleString()} val
                        </span>
                      </div>
                      <div className="trade-selected-chips">
                        {side.receives.length ? (
                          side.receives.map((item) => (
                            <span
                              key={item.instanceId || item.player_id}
                              className="trade-selected-chip"
                            >
                              <PositionBadge position={item.position} />
                              <span>{item.name}</span>
                              <span className="manager-name">
                                {item.fc_value.toLocaleString()}
                              </span>
                            </span>
                          ))
                        ) : (
                          <span className="manager-name">No assets selected yet</span>
                        )}
                      </div>
                      <div className="trade-impact-metrics">
                        <div>
                          <span className="manager-name">Starter PPG: </span>
                          <strong>
                            {side.beforePpg.toFixed(1)} → {side.afterPpg.toFixed(1)}
                          </strong>{' '}
                          <span
                            className={
                              side.ppgDelta > 0
                                ? 'positive'
                                : side.ppgDelta < 0
                                ? 'negative'
                                : 'manager-name'
                            }
                          >
                            ({side.ppgDelta >= 0 ? '+' : ''}
                            {side.ppgDelta.toFixed(1)})
                          </span>
                        </div>
                        <div>
                          <span className="manager-name">Value Rank: </span>
                          <strong>
                            #{side.team.value_rank} → #{side.afterRank}
                          </strong>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        {/* Dual Roster Picker */}
        <div className="trade-builder-grid">
          {[
            {
              label: 'Team A Sends',
              team: teamA,
              onSwitch: switchTeamA,
              selectedIds: sendAIds,
              setSelectedIds: setSendAIds,
              selectedPicks: sendAPicks,
              setSelectedPicks: setSendAPicks,
              search: searchA,
              setSearch: setSearchA,
            },
            {
              label: 'Team B Sends',
              team: teamB,
              onSwitch: switchTeamB,
              selectedIds: sendBIds,
              setSelectedIds: setSendBIds,
              selectedPicks: sendBPicks,
              setSelectedPicks: setSendBPicks,
              search: searchB,
              setSearch: setSearchB,
            },
          ].map((col) => {
            const q = col.search.trim().toLowerCase();
            const visiblePlayers = (col.team?.players || []).filter(
              (p) =>
                !q ||
                p.name.toLowerCase().includes(q) ||
                (p.position || '').toLowerCase().includes(q) ||
                (p.nfl_team || '').toLowerCase().includes(q)
            );
            return (
              <div className="trade-roster-panel" key={col.label}>
                <div className="trade-roster-header">
                  <span className="kpi-label" style={{ marginBottom: 0 }}>
                    {col.label}
                  </span>
                  <select
                    value={col.team?.roster_id || ''}
                    onChange={(e) => col.onSwitch(Number(e.target.value))}
                    aria-label={col.label}
                    style={{ width: '100%' }}
                  >
                    {teams.map((t) => (
                      <option key={t.roster_id} value={t.roster_id}>
                        {t.team_name} ({t.display_name}) — #{t.value_rank} Val
                      </option>
                    ))}
                  </select>
                </div>

                <div className="trade-roster-filters">
                  <input
                    type="text"
                    value={col.search}
                    onChange={(e) => col.setSearch(e.target.value)}
                    placeholder="Filter player, pos, or team..."
                    aria-label={`Filter ${col.label}`}
                    style={{ flex: 1, minWidth: 0 }}
                  />
                  {isDynasty && picks.length > 0 && (
                    <select
                      value=""
                      onChange={(e) => addPick(col.selectedPicks, col.setSelectedPicks, e.target.value)}
                      aria-label={`Add Dynasty Draft Pick for ${col.label}`}
                      style={{ maxWidth: 165 }}
                    >
                      <option value="">+ Add Draft Pick</option>
                      {picks.map((pk) => (
                        <option key={pk.pick_id} value={pk.pick_id}>
                          {pk.name} ({pk.fc_value.toLocaleString()})
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                {col.selectedPicks.length > 0 && (
                  <div className="trade-picks-tray">
                    {col.selectedPicks.map((pk) => (
                      <button
                        key={pk.instanceId}
                        type="button"
                        className="trade-pick-pill"
                        onClick={() => removePick(col.selectedPicks, col.setSelectedPicks, pk.instanceId)}
                        title="Click to remove pick"
                      >
                        <PositionBadge position="PICK" />
                        <span>{pk.name}</span>
                        <strong>{pk.fc_value.toLocaleString()}</strong>
                        <span>×</span>
                      </button>
                    ))}
                  </div>
                )}

                <div className="trade-player-list">
                  {visiblePlayers.map((pl) => {
                    const isChecked = col.selectedIds.includes(pl.player_id);
                    return (
                      <button
                        key={pl.player_id}
                        type="button"
                        className={`trade-player-row ${isChecked ? 'selected' : ''}`}
                        onClick={() => togglePlayer(col.selectedIds, col.setSelectedIds, pl.player_id)}
                      >
                        <div className="player-name-cell" style={{ minWidth: 0 }}>
                          <PlayerAvatar
                            playerId={pl.player_id}
                            name={pl.name}
                            position={pl.position}
                            nflTeam={pl.nfl_team}
                            size="sm"
                          />
                          <div style={{ minWidth: 0, textAlign: 'left' }}>
                            <div className="trade-player-title">
                              <PositionBadge position={pl.position} />
                              <span className="trade-player-name">{pl.name}</span>
                            </div>
                            <div className="manager-name">
                              {pl.nfl_team || 'FA'}
                              {pl.fc_pos_rank ? ` · ${pl.position}${pl.fc_pos_rank}` : ''}
                              {pl.projected_ppg > 0 ? ` · ${pl.projected_ppg.toFixed(1)} PPG` : ''}
                            </div>
                          </div>
                        </div>

                        <div className="trade-player-val-col">
                          <strong className="trade-val-num">
                            {pl.fc_value > 0 ? pl.fc_value.toLocaleString() : '—'}
                          </strong>
                          {pl.fc_trend !== 0 && (
                            <span
                              className={`trade-trend-tag ${pl.fc_trend > 0 ? 'positive' : 'negative'}`}
                            >
                              {pl.fc_trend > 0 ? `▲${pl.fc_trend}` : `▼${Math.abs(pl.fc_trend)}`}
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Market-Value Power Rankings */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>League Market-Value Power Rankings</h2>
            <div className="manager-name">
              Every team ranked by live FantasyCalc {isDynasty ? 'Dynasty' : 'Redraft'} roster value and optimal starting lineup PPG
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Val #</th>
                <th>Team</th>
                <th className="num">Total Value</th>
                <th className="num">Starter Value</th>
                <th className="num">Optimal PPG</th>
                <th>Top 3 Trade Assets</th>
              </tr>
            </thead>
            <tbody>
              {teams.map((t) => {
                const isMine = myRosterId != null && t.roster_id === myRosterId;
                return (
                  <tr key={t.roster_id} className={isMine ? 'row-my-team' : ''}>
                    <td>
                      <span className={`rank-pill ${t.value_rank === 1 ? 'rank-1' : ''}`}>
                        {t.value_rank}
                      </span>
                    </td>
                    <td>
                      <div className="team-cell">
                        <Avatar src={t.avatar_url} name={t.team_name} />
                        <div>
                          <div className="team-name">
                            {t.team_name}
                            {isMine && <span className="you-pill">YOU</span>}
                          </div>
                          <div className="manager-name">
                            {t.display_name} · #{t.rank} Standings
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="num player-pts">{t.total_value.toLocaleString()}</td>
                    <td className="num">{t.starter_value.toLocaleString()}</td>
                    <td className="num">{t.optimal_starter_ppg.toFixed(1)}</td>
                    <td>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                        {t.players.slice(0, 3).map((pl) => (
                          <button
                            key={pl.player_id}
                            type="button"
                            className="trade-top-asset-btn"
                            onClick={() => onSelectPlayer(pl)}
                          >
                            <PositionBadge position={pl.position} />
                            <span>{pl.name}</span>
                            <span className="manager-name">{pl.fc_value.toLocaleString()}</span>
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
