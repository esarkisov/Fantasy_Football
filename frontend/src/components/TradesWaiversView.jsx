import React, { useState } from 'react';
import { InfoTip } from './SharedUI.jsx';

export default function TradesWaiversView({
  tradesData,
  waiversData,
  loading,
  error,
  Avatar,
  onSelectPlayer,
}) {
  const [waiverPos, setWaiverPos] = useState('ALL');
  const [pickupFilter, setPickupFilter] = useState('ALL');
  const [pickupPage, setPickupPage] = useState(1);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !tradesData && !waiversData) {
    return <div className="card empty-state">Loading trade scorecard and waiver pickups...</div>;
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

  return (
    <div className="history-stack">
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
                              <span>
                                <button
                                  type="button"
                                  className="player-link-btn"
                                  onClick={() => onSelectPlayer(p)}
                                >
                                  {p.name}
                                </button>{' '}
                                <span className="manager-name">({p.position})</span>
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

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Available Free Agents (Waiver Wire Gems)</h2>
            <div className="manager-name">
              Highest-projected unrostered players currently available by position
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
                    <span className="badge badge-accent">{grp.position}</span>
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
                            </td>
                            <td className="num">{player.avg_points.toFixed(1)}</td>
                            <td className="num">
                              {player.projected_ppg != null ? player.projected_ppg.toFixed(1) : '—'}
                            </td>
                            <td className="num player-pts">{player.season_points.toFixed(1)}</td>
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
    </div>
  );
}
