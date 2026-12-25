import React, { useState } from 'react';
import { InfoTip, PlayerAvatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';

export default function TradesWaiversView({
  tradesData,
  waiversData,
  buyLowSellHighData,
  trendingData,
  trendingLoading,
  trendingHours,
  onChangeTrendingHours,
  myRosterId,
  loading,
  error,
  Avatar,
  onSelectPlayer,
}) {
  const [sectionTab, setSectionTab] = useState('waivers'); // 'waivers' | 'history' | 'targets'
  const [waiverPos, setWaiverPos] = useState('ALL');
  const [pickupFilter, setPickupFilter] = useState('ALL');
  const [pickupPage, setPickupPage] = useState(1);
  const [blshPos, setBlshPos] = useState('ALL');
  const [trendMode, setTrendMode] = useState('add'); // 'add' | 'drop'
  const [trendOnlyFa, setTrendOnlyFa] = useState(true);
  const [trendPos, setTrendPos] = useState('ALL');

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !tradesData && !waiversData) {
    return <SkeletonCard title="Loading trade scorecard and waiver pickups..." rows={6} />;
  }

  const trades = tradesData?.trades || [];
  const allPickups = tradesData?.pickups || [];
  const filteredPickups = allPickups.filter(
    (p) => pickupFilter === 'ALL' || p.type === pickupFilter
  );
  const pickupPageSize = 10;
  const pickupTotalPages = Math.max(1, Math.ceil(filteredPickups.length / pickupPageSize));
  const safePickupPage = Math.min(pickupPage, pickupTotalPages);
  const visiblePickups = filteredPickups.slice(
    (safePickupPage - 1) * pickupPageSize,
    safePickupPage * pickupPageSize
  );
  const waiverPositions = waiversData?.positions || [];

  const rawTrendList =
    trendMode === 'add'
      ? trendOnlyFa
        ? trendingData?.available_adds || []
        : trendingData?.all_adds || []
      : trendingData?.all_drops || [];
  const visibleTrendList = rawTrendList.filter(
    (p) => trendPos === 'ALL' || p.position === trendPos
  );
  const myDropWatch =
    myRosterId != null
      ? (trendingData?.all_drops || []).filter((p) => p.owner_roster_id === myRosterId)
      : [];

  function formatTrendCount(n) {
    if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
    return String(n);
  }

  return (
    <div className="history-stack">
      <div className="analytics-subnav" role="tablist" aria-label="Trades and Waivers sections">
        <button
          type="button"
          role="tab"
          aria-selected={sectionTab === 'waivers'}
          className={`filter-pill ${sectionTab === 'waivers' ? 'active' : ''}`}
          onClick={() => setSectionTab('waivers')}
        >
          Waiver Wire ({trendingData?.available_adds_count ?? 0} Trending)
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={sectionTab === 'history'}
          className={`filter-pill ${sectionTab === 'history' ? 'active' : ''}`}
          onClick={() => setSectionTab('history')}
        >
          Trade History &amp; Pickups ({trades.length} Trades)
        </button>
        {buyLowSellHighData?.available && (
          <button
            type="button"
            role="tab"
            aria-selected={sectionTab === 'targets'}
            className={`filter-pill ${sectionTab === 'targets' ? 'active' : ''}`}
            onClick={() => setSectionTab('targets')}
          >
            Buy-Low / Sell-High (nflverse)
          </button>
        )}
      </div>

      {/* Live Trending Waiver Radar */}
      {sectionTab === 'waivers' && (
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Live Trending Waiver Radar{' '}
              <InfoTip
                label="About Live Trending Waiver Radar"
                text="Live nationwide Sleeper waiver add/drop velocity over the last 24h, 48h, or 7 days — automatically filtered against your league's rosters and overlaid with Boris Chen Weekly Tiers so you spot hot Free Agents before league mates."
              />
            </h2>
            <div className="manager-name">
              Real-time Sleeper add/drop spikes filtered to your league&apos;s wire
              {trendingData
                ? ` · ${trendingData.available_adds_count} trending Free Agent${trendingData.available_adds_count === 1 ? '' : 's'} available now`
                : ''}
            </div>
          </div>

          <div className="controls" style={{ gap: 8 }}>
            <div className="scope-toggle" role="group" aria-label="Trending Direction">
              <button
                type="button"
                className={`tab ${trendMode === 'add' ? 'active' : ''}`}
                onClick={() => setTrendMode('add')}
              >
                Most Added
              </button>
              <button
                type="button"
                className={`tab ${trendMode === 'drop' ? 'active' : ''}`}
                onClick={() => setTrendMode('drop')}
              >
                Most Dropped
              </button>
            </div>

            {onChangeTrendingHours && (
              <div className="scope-toggle" role="group" aria-label="Lookback Window">
                {[
                  { hrs: 24, label: '24h' },
                  { hrs: 48, label: '48h' },
                  { hrs: 168, label: '7d' },
                ].map((opt) => (
                  <button
                    key={opt.hrs}
                    type="button"
                    className={`tab ${(trendingHours || 24) === opt.hrs ? 'active' : ''}`}
                    onClick={() => onChangeTrendingHours(opt.hrs)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {myDropWatch.length > 0 && (
          <div className="trend-drop-watch">
            <span className="badge" style={{ color: 'var(--danger)', borderColor: 'var(--danger)' }}>
              Drop Watch · On Your Roster
            </span>
            <span className="manager-name">
              Being mass-dropped across Sleeper right now:{' '}
              {myDropWatch.slice(0, 4).map((p, idx) => (
                <React.Fragment key={p.player_id}>
                  {idx > 0 ? ', ' : ''}
                  <button
                    type="button"
                    className="player-link-btn"
                    onClick={() => onSelectPlayer(p)}
                  >
                    {p.name}
                  </button>{' '}
                  (-{formatTrendCount(p.count)})
                </React.Fragment>
              ))}
            </span>
          </div>
        )}

        <div className="tiers-toolbar" style={{ marginBottom: 12 }}>
          <div className="position-filters" style={{ marginBottom: 0 }}>
            {['ALL', 'QB', 'RB', 'WR', 'TE', 'K', 'DEF'].map((pos) => (
              <button
                key={pos}
                type="button"
                className={`badge filter-pill ${trendPos === pos ? 'active' : ''}`}
                onClick={() => setTrendPos(pos)}
              >
                {pos === 'ALL' ? 'All Pos' : pos}
              </button>
            ))}
          </div>

          {trendMode === 'add' && (
            <div className="position-filters" style={{ marginBottom: 0 }}>
              <button
                type="button"
                className={`badge filter-pill ${trendOnlyFa ? 'active' : ''}`}
                onClick={() => setTrendOnlyFa(true)}
              >
                Free Agents Only ({trendingData?.available_adds_count ?? 0})
              </button>
              <button
                type="button"
                className={`badge filter-pill ${!trendOnlyFa ? 'active' : ''}`}
                onClick={() => setTrendOnlyFa(false)}
              >
                All Trending ({trendingData?.all_adds?.length ?? 0})
              </button>
            </div>
          )}
        </div>

        {trendingLoading && !trendingData ? (
          <div className="empty-state">Scanning live Sleeper waiver wire trends...</div>
        ) : !visibleTrendList.length ? (
          <div className="empty-state">
            No trending {trendMode === 'add' ? 'adds' : 'drops'} match this filter right now.
          </div>
        ) : (
          <div className="trending-radar-grid">
            {visibleTrendList.slice(0, 18).map((pl) => {
              const isMine = myRosterId != null && pl.owner_roster_id === myRosterId;
              return (
                <button
                  key={`${trendMode}-${pl.player_id}`}
                  type="button"
                  className={`trending-player-card ${pl.is_fa ? 'is-fa' : ''} ${isMine ? 'is-mine' : ''}`}
                  onClick={() => onSelectPlayer(pl)}
                >
                  <div className="player-name-cell" style={{ minWidth: 0, flex: 1 }}>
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
                        {pl.injury_status && (
                          <span className="tier-chip-inj">{pl.injury_status[0]}</span>
                        )}
                      </div>
                      <div className="manager-name" style={{ marginTop: 2 }}>
                        {pl.nfl_team || 'FA'} ·{' '}
                        {pl.is_fa ? (
                          <span className="positive" style={{ fontWeight: 700 }}>
                            Free Agent
                          </span>
                        ) : isMine ? (
                          <span className="positive" style={{ fontWeight: 700 }}>
                            Your Roster
                          </span>
                        ) : (
                          <span>{pl.owner_team}</span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="trade-player-val-col">
                    <span
                      className={`odds-pill ${trendMode === 'add' ? 'odds-high' : 'odds-low'}`}
                    >
                      {trendMode === 'add' ? '+' : '-'}
                      {formatTrendCount(pl.count)}
                    </span>
                    {pl.boris_tier != null && (
                      <span className="manager-name" style={{ fontSize: '0.7rem', marginTop: 3 }}>
                        Boris T{pl.boris_tier}
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>
      )}

      {sectionTab === 'history' && (
      <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Trade Scorecard</h2>
            <div className="manager-name">
              Compares total fantasy points scored by each side after the trade occurred
            </div>
          </div>
        </div>

        {!trades.length ? (
          <div className="empty-state">No completed trades found in this league yet.</div>
        ) : (
          <div className="trades-list">
            {trades.map((trade) => (
              <div className="trade-card" key={trade.transaction_id}>
                <div className="matchup-header">
                  <span>Week {trade.week} Trade</span>
                  {trade.winner_roster_id != null && (
                    <span className="badge badge-accent">Edge Based on Post-Trade Pts</span>
                  )}
                </div>
                <div className="trade-sides-grid">
                  {trade.sides.map((side) => {
                    const isWinner = trade.winner_roster_id === side.roster_id;
                    return (
                      <div
                        className={`trade-side ${isWinner ? 'winner' : ''}`}
                        key={side.roster_id}
                      >
                        <div className="trade-side-header">
                          <div className="team-cell">
                            <Avatar src={side.avatar_url} name={side.team_name} />
                            <div>
                              <div className="team-name">{side.team_name}</div>
                              <div className="manager-name">{side.display_name}</div>
                            </div>
                          </div>
                          <div className="matchup-score player-pts">
                            {side.post_trade_points.toFixed(1)} pts
                          </div>
                        </div>

                        <div className="trade-assets">
                          {side.players_received.map((p) => (
                            <div className="trade-asset-row" key={p.player_id}>
                              <span className="player-name-cell">
                                <PlayerAvatar
                                  playerId={p.player_id}
                                  name={p.name}
                                  position={p.position}
                                  nflTeam={p.nfl_team}
                                  size="xs"
                                />
                                <button
                                  type="button"
                                  className="player-link-btn"
                                  onClick={() => onSelectPlayer(p)}
                                >
                                  {p.name}
                                </button>
                                <PositionBadge position={p.position} />
                              </span>
                              <span className="manager-name">
                                {p.post_trade_points.toFixed(1)} pts
                              </span>
                            </div>
                          ))}
                          {side.picks_received.map((pk, idx) => (
                            <div className="trade-asset-row" key={idx}>
                              <span className="badge">
                                {pk.season} Rd {pk.round} Pick
                              </span>
                            </div>
                          ))}
                          {side.faab_received > 0 && (
                            <div className="trade-asset-row">
                              <span className="badge">${side.faab_received} FAAB</span>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Best Waiver Wire &amp; Free Agency Pickups</h2>
            <div className="manager-name">
              Completed waiver claims and free-agent additions ranked by points scored after pickup
            </div>
          </div>
          {allPickups.length > 0 && (
            <div className="controls">
              <div className="position-filters" style={{ marginBottom: 0 }}>
                {[
                  { key: 'ALL', label: 'All Pickups' },
                  { key: 'waiver', label: 'Waiver Claims' },
                  { key: 'free_agent', label: 'Free Agency' },
                ].map((opt) => (
                  <button
                    type="button"
                    key={opt.key}
                    className={`badge filter-pill ${pickupFilter === opt.key ? 'active' : ''}`}
                    onClick={() => {
                      setPickupFilter(opt.key);
                      setPickupPage(1);
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {!filteredPickups.length ? (
          <div className="empty-state">No completed waiver or free-agent pickups found.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Player</th>
                    <th>Picked Up By</th>
                    <th>Type</th>
                    <th className="num">
                      Starter Pts
                      <InfoTip
                        label="About Starter Pts"
                        text="Fantasy points scored by this player only in weeks the acquiring manager started them in their active lineup (excludes bench weeks)."
                      />
                    </th>
                    <th className="num">
                      Post-Pickup Pts
                      <InfoTip
                        label="About Post-Pickup Pts"
                        text="Total fantasy points scored by this player while on the acquiring manager's roster (starting lineup + bench) from the pickup week until dropped or season end."
                      />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visiblePickups.map((pickup, idx) => {
                    const displayRank = (safePickupPage - 1) * pickupPageSize + idx + 1;
                    return (
                      <tr key={`${pickup.transaction_id}-${pickup.player_id}`}>
                        <td>
                          <span className={`rank-pill ${displayRank === 1 ? 'rank-1' : ''}`}>
                            {displayRank}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="player-link-btn"
                            onClick={() => onSelectPlayer(pickup)}
                          >
                            {pickup.name}
                          </button>
                          <div className="manager-name">
                            {pickup.position}
                            {pickup.nfl_team ? ` · ${pickup.nfl_team}` : ''} · Added Wk {pickup.week}
                          </div>
                        </td>
                        <td>
                          <div className="team-cell">
                            <Avatar src={pickup.avatar_url} name={pickup.team_name} />
                            <div>
                              <div className="team-name">{pickup.team_name}</div>
                              <div className="manager-name">{pickup.display_name}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span
                            className={`badge ${pickup.type === 'waiver' ? 'badge-accent' : ''}`}
                          >
                            {pickup.type === 'waiver'
                              ? `Waiver${pickup.waiver_bid != null ? ` ($${pickup.waiver_bid})` : ''}`
                              : 'Free Agent'}
                          </span>
                        </td>
                        <td className="num">{pickup.starter_points.toFixed(1)}</td>
                        <td className="num player-pts">{pickup.post_pickup_points.toFixed(2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {pickupTotalPages > 1 && (
              <div className="pagination-bar">
                <button
                  type="button"
                  className="page-btn"
                  disabled={safePickupPage <= 1}
                  onClick={() => setPickupPage(safePickupPage - 1)}
                >
                  Prev
                </button>
                <span className="manager-name">
                  {(safePickupPage - 1) * pickupPageSize + 1}–
                  {(safePickupPage - 1) * pickupPageSize + visiblePickups.length} of{' '}
                  {filteredPickups.length} pickups (Page {safePickupPage} of {pickupTotalPages})
                </span>
                <button
                  type="button"
                  className="page-btn"
                  disabled={safePickupPage >= pickupTotalPages}
                  onClick={() => setPickupPage(safePickupPage + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </section>
      </>
      )}

      {sectionTab === 'targets' && buyLowSellHighData?.available && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                Buy-Low &amp; Sell-High Trade Targets{' '}
                <InfoTip
                  label="About Buy-Low / Sell-High"
                  text="Powered by nflverse & ffopportunity Expected Fantasy Points (xFP). Compares a player's actual fantasy points against expected points based on their real targets, carries, air yards, and field position. Negative Diff = underperforming volume (Buy-Low). Positive Diff = overperforming volume (Sell-High)."
                />
              </h2>
              <div className="manager-name">
                {buyLowSellHighData.season} nflverse Expected Fantasy Points (xFP) vs. Actual Points
              </div>
            </div>
            <div className="controls">
              <div className="position-filters" style={{ marginBottom: 0 }}>
                {['ALL', 'QB', 'RB', 'WR', 'TE'].map((pos) => (
                  <button
                    type="button"
                    key={pos}
                    className={`badge filter-pill ${blshPos === pos ? 'active' : ''}`}
                    onClick={() => setBlshPos(pos)}
                  >
                    {pos === 'ALL' ? 'All Pos' : pos}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="positions-grid">
            {[
              {
                key: 'buy_low',
                title: 'Buy-Low Candidates (Due for Positive Regression)',
                badge: 'BUY LOW',
                rows: (buyLowSellHighData.buy_low || []).filter(
                  (p) => blshPos === 'ALL' || p.position === blshPos
                ),
              },
              {
                key: 'sell_high',
                title: 'Sell-High Candidates (Overperforming Volume)',
                badge: 'SELL HIGH',
                rows: (buyLowSellHighData.sell_high || []).filter(
                  (p) => blshPos === 'ALL' || p.position === blshPos
                ),
              },
            ].map((panel) => (
              <div className="position-card" key={panel.key}>
                <div className="position-card-header">
                  <span
                    className={`badge ${panel.key === 'buy_low' ? 'badge-accent' : ''}`}
                  >
                    {panel.badge}
                  </span>
                  <span className="manager-name">{panel.title}</span>
                </div>
                {!panel.rows.length ? (
                  <div className="empty-state">No {blshPos} candidates found.</div>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Player</th>
                          <th>Owner</th>
                          <th className="num">Act</th>
                          <th className="num">Exp</th>
                          <th className="num">Diff</th>
                          <th className="num">Usage</th>
                        </tr>
                      </thead>
                      <tbody>
                        {panel.rows.slice(0, 8).map((p) => (
                          <tr key={`${panel.key}-${p.gsis_id}`}>
                            <td>
                              <div className="player-name-cell">
                                <PlayerAvatar
                                  playerId={p.player_id}
                                  name={p.name}
                                  position={p.position}
                                  nflTeam={p.nfl_team}
                                  size="sm"
                                />
                                <div>
                                  <button
                                    type="button"
                                    className="player-link-btn"
                                    onClick={() => onSelectPlayer(p)}
                                  >
                                    {p.name}
                                  </button>
                                  <div className="manager-name" style={{ display: 'flex', alignItems: 'center', gap: 5, marginTop: 2 }}>
                                    <PositionBadge position={p.position} />
                                    <span>
                                      {p.nfl_team ? `${p.nfl_team} · ` : ''}
                                      {p.games}g
                                    </span>
                                  </div>
                                </div>
                              </div>
                            </td>
                            <td>
                              {p.owner_team ? (
                                <span className="manager-name">{p.owner_team}</span>
                              ) : (
                                <span className="badge">Free Agent</span>
                              )}
                            </td>
                            <td className="num">{p.actual_fp.toFixed(1)}</td>
                            <td className="num">{p.expected_fp.toFixed(1)}</td>
                            <td
                              className={`num ${
                                panel.key === 'buy_low' ? 'positive' : 'negative'
                              }`}
                              style={{ fontWeight: 700 }}
                            >
                              {p.fp_diff >= 0 ? `+${p.fp_diff.toFixed(1)}` : p.fp_diff.toFixed(1)}
                            </td>
                            <td className="num manager-name">
                              {p.avg_snap_pct != null ? `${p.avg_snap_pct.toFixed(0)}% snap` : ''}
                              {p.avg_snap_pct != null && p.avg_target_share != null ? ' · ' : ''}
                              {p.avg_target_share != null
                                ? `${p.avg_target_share.toFixed(0)}% tgt`
                                : ''}
                              {p.avg_snap_pct == null && p.avg_target_share == null ? '—' : ''}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {sectionTab === 'waivers' && (
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Available Free Agents (Waiver Wire Gems)</h2>
            <div className="manager-name">
              Highest-projected unrostered players with nflverse Snap % &amp; Target Share trends
            </div>
          </div>
        </div>

        {waiverPositions.length > 0 && (
          <div className="position-filters">
            <button
              type="button"
              className={`badge filter-pill ${waiverPos === 'ALL' ? 'active' : ''}`}
              onClick={() => setWaiverPos('ALL')}
            >
              All Positions
            </button>
            {waiverPositions.map((grp) => (
              <button
                type="button"
                key={grp.position}
                className={`badge filter-pill ${waiverPos === grp.position ? 'active' : ''}`}
                onClick={() => setWaiverPos(grp.position)}
              >
                {grp.position}
              </button>
            ))}
          </div>
        )}

        {!waiverPositions.length ? (
          <div className="empty-state">No unrostered scoring free agents found.</div>
        ) : (
          <div className="positions-grid">
            {waiverPositions
              .filter((grp) => waiverPos === 'ALL' || grp.position === waiverPos)
              .map((grp) => (
                <div className="position-card" key={grp.position}>
                  <div className="position-card-header">
                    <PositionBadge position={grp.position} />
                    <span className="manager-name">Top {grp.players.length} Available</span>
                  </div>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>#</th>
                          <th>Player</th>
                          <th className="num">Avg</th>
                          <th className="num">Proj</th>
                          <th className="num">Season</th>
                          <th className="num">
                            Usage
                            <InfoTip
                              label="About Waiver Usage"
                              text="nflverse offensive Snap % (with last-3-game trend) and Target Share % to help spot waiver wire volume breakouts."
                            />
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {grp.players.slice(0, 10).map((player) => (
                          <tr key={player.player_id}>
                            <td>
                              <span className={`rank-pill ${player.rank === 1 ? 'rank-1' : ''}`}>
                                {player.rank}
                              </span>
                            </td>
                            <td>
                              <div className="player-name-cell">
                                <PlayerAvatar
                                  playerId={player.player_id}
                                  name={player.name}
                                  position={grp.position}
                                  nflTeam={player.nfl_team}
                                  size="sm"
                                />
                                <div>
                                  <button
                                    type="button"
                                    className="player-link-btn"
                                    onClick={() => onSelectPlayer(player)}
                                  >
                                    {player.name}
                                  </button>
                                  {player.nfl_team && (
                                    <span className="nfl-team-tag"> · {player.nfl_team}</span>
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
                              </div>
                            </td>
                            <td className="num">{player.avg_points.toFixed(1)}</td>
                            <td className="num">
                              {player.projected_ppg != null ? player.projected_ppg.toFixed(1) : '—'}
                            </td>
                            <td className="num player-pts">{player.season_points.toFixed(1)}</td>
                            <td className="num manager-name">
                              {player.recent_snap_pct != null || player.avg_snap_pct != null ? (
                                <span>
                                  {(player.recent_snap_pct ?? player.avg_snap_pct).toFixed(0)}% snap
                                  {player.snap_trend != null && Math.abs(player.snap_trend) >= 5 && (
                                    <span
                                      className={player.snap_trend > 0 ? 'positive' : 'negative'}
                                      style={{ marginLeft: 4, fontWeight: 700 }}
                                      title={`Season avg ${player.avg_snap_pct?.toFixed(0)}% vs Last 3 wks ${player.recent_snap_pct?.toFixed(0)}%`}
                                    >
                                      {player.snap_trend > 0 ? '▲' : '▼'}
                                    </span>
                                  )}
                                  {player.avg_target_share != null
                                    ? ` · ${player.avg_target_share.toFixed(0)}% tgt`
                                    : ''}
                                  {player.recent_fp_avg != null
                                    ? ` · L3 ${player.recent_fp_avg.toFixed(1)}`
                                    : ''}
                                </span>
                              ) : player.avg_target_share != null ? (
                                `${player.avg_target_share.toFixed(0)}% tgt${player.recent_fp_avg != null ? ` · L3 ${player.recent_fp_avg.toFixed(1)}` : ''}`
                              ) : player.recent_fp_avg != null ? (
                                `L3 ${player.recent_fp_avg.toFixed(1)} pts`
                              ) : (
                                '—'
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
          </div>
        )}
      </section>
      )}
    </div>
  );
}
