import React from 'react';
import { InfoTip, PlayerAvatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';
import { downloadCsv } from '../utils/csv.js';

export default function TopPlayersView({
  topPlayersData,
  topPlayersLoading,
  topPlayersError,
  playerScope,
  onChangeScope,
  playerWeek,
  onChangeWeek,
  selectedPosition,
  onChangePosition,
  playerPages,
  onChangePage,
  isSleeper,
  syncingSeasons,
  onSyncPastSeasons,
  league,
  leagueId,
  onSelectPlayer,
}) {
  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2>Highest Scoring Players by Position</h2>
          <div className="manager-name">
            {topPlayersData
              ? playerScope === 'season'
                ? `League scoring leaders across ${topPlayersData.weeks_evaluated} scored week(s)${
                    topPlayersData.synced_seasons?.length > 1
                      ? ` · ${topPlayersData.synced_seasons.length} seasons stored`
                      : ''
                  }`
                : `Week ${topPlayersData.week ?? playerWeek} positional leaders`
              : 'Calculated from your league scoring rules'}
          </div>
        </div>
        <div className="controls">
          {topPlayersData?.positions?.length > 0 && (
            <button
              type="button"
              className="btn btn-secondary modal-close"
              onClick={() => {
                const groups = topPlayersData.positions.filter(
                  (group) => selectedPosition === 'ALL' || group.position === selectedPosition
                );
                const scopeTag =
                  playerScope === 'season'
                    ? 'season'
                    : `week-${topPlayersData.week ?? playerWeek}`;
                const headers =
                  playerScope === 'season'
                    ? [
                        'Position',
                        'Rank',
                        'Player',
                        'NFL Team',
                        'Fantasy Team',
                        'Games',
                        'Avg PPG',
                        'Proj PPG',
                        'Total Points',
                        'YoY %',
                      ]
                    : [
                        'Position',
                        'Rank',
                        'Player',
                        'NFL Team',
                        'Fantasy Team',
                        'Role',
                        'Proj PPG',
                        'Week Points',
                      ];
                const rows = groups.flatMap((group) =>
                  group.players.map((p) =>
                    playerScope === 'season'
                      ? [
                          group.position,
                          p.rank,
                          p.name,
                          p.nfl_team || '',
                          p.fantasy_team || '',
                          p.games ?? '',
                          p.avg_points != null ? p.avg_points.toFixed(2) : '',
                          p.projected_ppg != null ? p.projected_ppg.toFixed(2) : '',
                          p.total_points.toFixed(2),
                          p.yoy_delta_pct != null ? `${p.yoy_delta_pct.toFixed(1)}%` : '',
                        ]
                      : [
                          group.position,
                          p.rank,
                          p.name,
                          p.nfl_team || '',
                          p.fantasy_team || '',
                          p.starter_weeks > 0 ? 'Starter' : 'Bench',
                          p.projected_ppg != null ? p.projected_ppg.toFixed(2) : '',
                          p.total_points.toFixed(2),
                        ]
                  )
                );
                downloadCsv(
                  `top-players-${league?.season || leagueId}-${scopeTag}-${selectedPosition.toLowerCase()}.csv`,
                  headers,
                  rows
                );
              }}
            >
              Export CSV
            </button>
          )}
          {isSleeper && (
            <>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={onSyncPastSeasons}
                disabled={syncingSeasons || topPlayersLoading}
              >
                {syncingSeasons ? 'Syncing...' : 'Sync Past Seasons'}
              </button>
              <div className="scope-toggle">
                <button
                  type="button"
                  className={`tab ${playerScope === 'season' ? 'active' : ''}`}
                  onClick={() => onChangeScope('season')}
                >
                  Season
                </button>
                <button
                  type="button"
                  className={`tab ${playerScope === 'week' ? 'active' : ''}`}
                  onClick={() => onChangeScope('week')}
                >
                  Single Week
                </button>
              </div>
              {playerScope === 'week' && (
                <select
                  value={playerWeek}
                  onChange={(e) => onChangeWeek(Number(e.target.value))}
                  aria-label="Select Player Stats Week"
                >
                  {Array.from({ length: 18 }, (_, idx) => idx + 1).map((wk) => (
                    <option key={wk} value={wk}>
                      Week {wk}
                    </option>
                  ))}
                </select>
              )}
            </>
          )}
        </div>
      </div>

      {topPlayersData?.positions?.length > 0 && (
        <div className="position-filters">
          <button
            type="button"
            className={`badge filter-pill ${selectedPosition === 'ALL' ? 'active' : ''}`}
            onClick={() => onChangePosition('ALL')}
          >
            All Positions
          </button>
          {topPlayersData.positions.map((group) => (
            <button
              type="button"
              key={group.position}
              className={`badge filter-pill ${selectedPosition === group.position ? 'active' : ''}`}
              onClick={() => onChangePosition(group.position)}
            >
              {group.position}
            </button>
          ))}
        </div>
      )}

      {topPlayersError ? (
        <div className="error-banner">{topPlayersError}</div>
      ) : topPlayersLoading && !topPlayersData ? (
        <SkeletonCard title="Loading positional player leaders..." rows={8} />
      ) : !topPlayersData?.positions?.length ? (
        <div className="empty-state">No player scoring data found for this selection.</div>
      ) : (
        <div className="positions-grid">
          {topPlayersData.positions
            .filter((group) => selectedPosition === 'ALL' || group.position === selectedPosition)
            .map((group) => {
              const pageSize = 10;
              const totalPlayers = group.players.length;
              const totalPages = Math.max(1, Math.ceil(totalPlayers / pageSize));
              const currentPage = Math.min(playerPages[group.position] || 1, totalPages);
              const startIdx = (currentPage - 1) * pageSize;
              const visiblePlayers = group.players.slice(startIdx, startIdx + pageSize);
              const rangeLabel = `${startIdx + 1}–${startIdx + visiblePlayers.length} of ${totalPlayers}`;

              return (
                <div className="position-card" key={group.position}>
                  <div className="position-card-header">
                    <PositionBadge position={group.position} />
                    <span className="manager-name">{rangeLabel}</span>
                  </div>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>#</th>
                          <th>Player</th>
                          <th className="num">{playerScope === 'season' ? 'Avg' : 'Role'}</th>
                          <th className="num">
                            Proj
                            <InfoTip
                              label="About Projected PPG"
                              text="Weighted rolling projection: 20% prior season + 30% current season + 50% last 4 active games (40%/60% if no prior season)."
                            />
                          </th>
                          <th className="num">Pts</th>
                        </tr>
                      </thead>
                      <tbody>
                        {visiblePlayers.map((player) => (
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
                                  position={group.position}
                                  nflTeam={player.nfl_team}
                                  size="sm"
                                />
                                <div>
                                  <div className="team-name">
                                    {isSleeper ? (
                                      <button
                                        type="button"
                                        className="player-link-btn"
                                        onClick={() => onSelectPlayer(player)}
                                      >
                                        {player.name}
                                      </button>
                                    ) : (
                                      <span>{player.name}</span>
                                    )}
                                    {player.nfl_team ? (
                                      <span className="nfl-team-tag"> · {player.nfl_team}</span>
                                    ) : null}
                                  </div>
                                  <div className="manager-name">
                                    {player.fantasy_team}
                                    {playerScope === 'season' && player.games > 0
                                      ? ` · ${player.games} gm`
                                      : ''}
                                    {player.yoy_delta_pct != null && (
                                      <span className={player.yoy_delta_pct >= 0 ? ' positive' : ' negative'}>
                                        {' '}
                                        · {player.yoy_delta_pct >= 0 ? '▲' : '▼'}
                                        {Math.abs(player.yoy_delta_pct).toFixed(0)}% YoY
                                      </span>
                                    )}
                                  </div>
                                </div>
                              </div>
                            </td>
                            <td className="num">
                              {playerScope === 'season'
                                ? player.avg_points.toFixed(1)
                                : player.starter_weeks > 0
                                ? 'Starter'
                                : 'Bench'}
                            </td>
                            <td className="num">
                              {player.projected_ppg != null ? player.projected_ppg.toFixed(1) : '—'}
                            </td>
                            <td className="num player-pts">{player.total_points.toFixed(2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {totalPages > 1 && (
                    <div className="pagination-bar">
                      <button
                        type="button"
                        className="page-btn"
                        disabled={currentPage <= 1}
                        onClick={() => onChangePage(group.position, currentPage - 1)}
                      >
                        Prev
                      </button>
                      <div className="page-numbers">
                        {Array.from({ length: totalPages }, (_, idx) => idx + 1).map((pageNum) => (
                          <button
                            type="button"
                            key={pageNum}
                            className={`page-btn ${pageNum === currentPage ? 'active' : ''}`}
                            onClick={() => onChangePage(group.position, pageNum)}
                          >
                            {pageNum}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        className="page-btn"
                        disabled={currentPage >= totalPages}
                        onClick={() => onChangePage(group.position, currentPage + 1)}
                      >
                        Next
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
        </div>
      )}
    </section>
  );
}
