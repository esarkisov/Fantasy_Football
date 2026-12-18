import React from 'react';
import { InfoTip, PlayerAvatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';

function TierBadge({ tier, flexTier }) {
  if (tier == null && flexTier == null) {
    return <span className="manager-name">—</span>;
  }
  const primary = tier ?? flexTier;
  const toneClass =
    primary <= 2 ? 'odds-high' : primary <= 5 ? 'odds-mid' : 'odds-low';
  return (
    <span
      className={`odds-pill ${toneClass}`}
      title={
        flexTier != null && tier != null
          ? `Positional Tier ${tier} · FLEX Tier ${flexTier}`
          : `Boris Chen Weekly Tier ${primary}`
      }
    >
      Tier {primary}
      {flexTier != null && tier != null ? ` (F${flexTier})` : ''}
    </span>
  );
}

export default function AdvisorView({
  standings,
  selectedRosterId,
  onChangeRosterId,
  advisorData,
  loading,
  error,
  onSelectPlayer,
  onAskCommish,
}) {
  const recommendedSitIds = new Set(
    (advisorData?.recommendations || [])
      .map((r) => r.sit_player?.player_id)
      .filter(Boolean)
  );
  const recommendedStartIds = new Set(
    (advisorData?.recommendations || [])
      .map((r) => r.start_player?.player_id)
      .filter(Boolean)
  );
  const reserveList = advisorData?.reserve || [];
  const readyToActivateCount = reserveList.filter((p) => p.ready_to_activate).length;
  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Start / Sit Lineup Advisor
              {advisorData?.week ? ` · Week ${advisorData.week}` : ''}
            </h2>
            <div className="manager-name">
              Combines live Sleeper Week {advisorData?.week || ''} projections (BYE &amp; Out = 0.0), Boris Chen Weekly Tiers
              {advisorData?.boris_scoring
                ? ` (${advisorData.boris_scoring.toUpperCase()})`
                : ''}
              , and empirical Floor–Ceiling
              {advisorData?.bye_teams?.length
                ? ` · BYE: ${advisorData.bye_teams.join(', ')}`
                : ''}
            </div>
          </div>
          {standings.length > 0 && (
            <select
              value={selectedRosterId || ''}
              onChange={(e) => onChangeRosterId(Number(e.target.value))}
              aria-label="Select Fantasy Team for Advisor"
            >
              {standings.map((t) => (
                <option key={t.roster_id} value={t.roster_id}>
                  {t.team_name} ({t.display_name})
                </option>
              ))}
            </select>
          )}
        </div>

        {error ? (
          <div className="error-banner">{error}</div>
        ) : loading && !advisorData ? (
          <SkeletonCard title="Analyzing lineup projections and Boris Chen tiers..." rows={6} />
        ) : !advisorData ? (
          <div className="empty-state">Select a team to inspect lineup recommendations.</div>
        ) : advisorData.recommendations?.length ? (
          <div className="recommendations-list">
            {advisorData.recommendations.map((rec, idx) => (
              <div className="swap-alert" key={idx}>
                <div>
                  <PositionBadge position={rec.slot} />{' '}
                  <strong>Start </strong>
                  <button
                    type="button"
                    className="player-link-btn"
                    onClick={() => onSelectPlayer(rec.start_player)}
                  >
                    {rec.start_player.name}
                  </button>{' '}
                  <span className="manager-name">
                    (
                    {rec.start_player.boris_tier != null
                      ? `Tier ${rec.start_player.boris_tier} · `
                      : ''}
                    {rec.start_player.projected_ppg.toFixed(1)} proj)
                  </span>{' '}
                  <strong>over </strong>
                  <button
                    type="button"
                    className="player-link-btn"
                    onClick={() => onSelectPlayer(rec.sit_player)}
                  >
                    {rec.sit_player.name}
                  </button>{' '}
                  <span className="manager-name">
                    (
                    {rec.sit_player.on_bye
                      ? 'BYE · '
                      : rec.sit_player.is_out
                      ? `${rec.sit_player.injury_status || 'OUT'} · `
                      : rec.sit_player.boris_tier != null
                      ? `Tier ${rec.sit_player.boris_tier} · `
                      : ''}
                    {rec.sit_player.projected_ppg.toFixed(1)} proj)
                  </span>
                </div>
                <div className="controls" style={{ gap: 6 }}>
                  {rec.sit_player.on_bye && (
                    <span className="odds-pill odds-low">Starter on BYE</span>
                  )}
                  {!rec.sit_player.on_bye && rec.sit_player.is_out && (
                    <span className="odds-pill odds-low">
                      Starter {rec.sit_player.injury_status || 'OUT'}
                    </span>
                  )}
                  {rec.tier_gain != null && rec.tier_gain >= 1 && !rec.sit_player.on_bye && !rec.sit_player.is_out && (
                    <span className="odds-pill odds-high">
                      +{rec.tier_gain} Boris Tier{rec.tier_gain === 1 ? '' : 's'}
                    </span>
                  )}
                  {rec.projected_gain >= 0.5 && (
                    <span className="odds-pill odds-mid">
                      +{rec.projected_gain.toFixed(1)} proj pts
                    </span>
                  )}
                  {onAskCommish && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-xs"
                      onClick={() =>
                        onAskCommish(
                          `For Week ${advisorData?.week || ''}, should I start ${rec.start_player.name} (${rec.start_player.projected_ppg.toFixed(1)} proj) over ${rec.sit_player.name} (${
                            rec.sit_player.on_bye
                              ? 'BYE'
                              : rec.sit_player.is_out
                              ? rec.sit_player.injury_status || 'OUT'
                              : `${rec.sit_player.projected_ppg.toFixed(1)} proj`
                          })? Give me a concise start/sit breakdown.`
                        )
                      }
                    >
                      Ask Commish
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="swap-alert swap-optimal">
            <span>
              Your current starters are already optimal by Boris Chen Weekly Tiers &amp; Projected PPG!
            </span>
          </div>
        )}
      </section>

      {advisorData && (
        <div className="advisor-split-grid">
          {[
            { title: 'Current Starters', kind: 'starters', list: advisorData.starters },
            { title: 'Bench Options', kind: 'bench', list: advisorData.bench },
          ].map((grp) => (
            <section className="card" key={grp.title}>
              <div className="card-header">
                <h2>{grp.title}</h2>
              </div>
              {!grp.list?.length ? (
                <div className="empty-state">No players in this group.</div>
              ) : (
                <div className="table-wrap">
                  <table className="advisor-table">
                    <thead>
                      <tr>
                        <th>Pos</th>
                        <th>Player</th>
                        <th className="num">
                          Boris Tier
                          <InfoTip
                            label="About Boris Chen Tier"
                            text="Live weekly consensus tier from borischen.co (lower is better; Tier 1 = elite must-start). F# in parentheses shows FLEX tier for RB/WR/TE."
                          />
                        </th>
                        <th className="num">
                          Floor–Ceil
                          <InfoTip
                            label="About Floor and Ceiling"
                            text="Projected PPG ± Career Weekly Standard Deviation across all synced active weeks."
                          />
                        </th>
                        <th className="num">
                          Wk Proj
                          <InfoTip
                            label="About Weekly Projection & Season Avg"
                            text="Top number is live Sleeper weekly projection under your league's rules (0.0 on BYE or Out/IR). Sub-label shows Season PPG average."
                          />
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {grp.list.map((player) => {
                        const isRecSit =
                          grp.kind === 'starters' && recommendedSitIds.has(player.player_id);
                        const isRecStart =
                          grp.kind === 'bench' && recommendedStartIds.has(player.player_id);
                        const rowCls = isRecSit
                          ? 'advisor-row-sit'
                          : isRecStart
                          ? 'advisor-row-start'
                          : '';
                        return (
                        <tr key={player.player_id} className={rowCls}>
                          <td>
                            <PositionBadge position={player.position} />
                          </td>
                          <td>
                            <div className="player-name-cell">
                              <PlayerAvatar
                                playerId={player.player_id}
                                name={player.name}
                                position={player.position}
                                nflTeam={player.nfl_team}
                                size="sm"
                              />
                              <div className="advisor-player-meta">
                                <div className="advisor-player-title">
                                  <button
                                    type="button"
                                    className="player-link-btn"
                                    onClick={() => onSelectPlayer(player)}
                                  >
                                    {player.name}
                                  </button>
                                  {isRecStart && (
                                    <span className="advisor-action-pill advisor-pill-start">
                                      START ↑
                                    </span>
                                  )}
                                  {isRecSit && (
                                    <span className="advisor-action-pill advisor-pill-sit">
                                      SIT ↓
                                    </span>
                                  )}
                                  {player.on_bye && (
                                    <span
                                      className="badge"
                                      style={{
                                        marginLeft: 6,
                                        padding: '1px 6px',
                                        fontSize: '0.68rem',
                                        fontWeight: 800,
                                        color: 'var(--gold)',
                                        borderColor: 'rgba(250, 204, 21, 0.5)',
                                        background: 'var(--gold-soft)',
                                      }}
                                    >
                                      BYE
                                    </span>
                                  )}
                                  {player.injury_status && (
                                    <span
                                      className="badge"
                                      style={{
                                        marginLeft: 6,
                                        padding: '1px 5px',
                                        fontSize: '0.7rem',
                                        color: 'var(--danger)',
                                        borderColor: 'var(--danger)',
                                      }}
                                    >
                                      {player.injury_status}
                                    </span>
                                  )}
                                </div>
                                {player.nfl_team && (
                                  <div className="nfl-team-tag">
                                    {player.nfl_team}
                                    {player.opponent && player.opponent !== 'BYE'
                                      ? ` vs ${player.opponent}`
                                      : ''}
                                  </div>
                                )}
                              </div>
                            </div>
                          </td>
                          <td className="num">
                            <TierBadge
                              tier={player.boris_tier}
                              flexTier={player.boris_flex_tier}
                            />
                          </td>
                          <td className="num manager-name">
                            {player.on_bye || player.is_out
                              ? '—'
                              : `${player.floor.toFixed(1)}–${player.ceiling.toFixed(1)}`}
                          </td>
                          <td className="num">
                            <div
                              className={
                                player.on_bye || player.is_out ? 'negative' : 'player-pts'
                              }
                            >
                              {player.projected_ppg.toFixed(1)}
                            </div>
                            <div className="advisor-avg-sub">
                              Avg {player.season_ppg.toFixed(1)}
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
          ))}
        </div>
      )}

      {advisorData && reserveList.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                IR / Reserve Stashes
                {readyToActivateCount > 0 && (
                  <span
                    className="odds-pill odds-high"
                    style={{ marginLeft: 10, verticalAlign: 'middle' }}
                  >
                    {readyToActivateCount} Ready to Activate
                  </span>
                )}
              </h2>
              <div className="manager-name">
                Players currently parked in your IR / Reserve slots
              </div>
            </div>
          </div>
          <div className="advisor-ir-grid">
            {reserveList.map((player) => (
              <div
                key={player.player_id}
                className={`advisor-ir-card ${
                  player.ready_to_activate ? 'advisor-ir-ready' : ''
                }`}
              >
                <div className="player-name-cell">
                  <PlayerAvatar
                    playerId={player.player_id}
                    name={player.name}
                    position={player.position}
                    nflTeam={player.nfl_team}
                    size="sm"
                  />
                  <div>
                    <div className="advisor-player-title">
                      <PositionBadge position={player.position} />
                      <button
                        type="button"
                        className="player-link-btn"
                        style={{ marginLeft: 5 }}
                        onClick={() => onSelectPlayer(player)}
                      >
                        {player.name}
                      </button>
                    </div>
                    <div className="nfl-team-tag">
                      {player.nfl_team || 'FA'}
                      {player.season_ppg > 0 ? ` · Avg ${player.season_ppg.toFixed(1)} PPG` : ''}
                    </div>
                  </div>
                </div>
                <div className="advisor-ir-right">
                  {player.ready_to_activate ? (
                    <span className="odds-pill odds-high">Ready to Activate</span>
                  ) : (
                    <span className="odds-pill odds-low">
                      {player.injury_status || 'IR'}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
