import React from 'react';
import { Avatar, InfoTip, PlayerAvatar, PositionBadge, formatRecord } from './SharedUI.jsx';

export default function DashboardModals({
  scheduleModalOpen,
  onCloseSchedule,
  scheduleModel,
  selectedPlayer,
  onClosePlayer,
  playerHistory,
  playerHistoryLoading,
  playerHistoryError,
  selectedTeam,
  onCloseTeam,
  teamProfile,
  teamProfileLoading,
  teamProfileError,
  onSwitchToPlayer,
}) {
  return (
    <>
      {scheduleModalOpen && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="schedule-modal-title"
          onClick={onCloseSchedule}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h2 id="schedule-modal-title">Schedule Difficulty</h2>
                <div className="manager-name">
                  Ranked easiest to toughest by Points Against (League avg:{' '}
                  {scheduleModel.avgPA.toFixed(2)} PA)
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={onCloseSchedule}
              >
                Close
              </button>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Ease #</th>
                    <th>Team</th>
                    <th className="num">Record</th>
                    <th className="num">PA</th>
                    <th className="num">PA / Gm</th>
                    <th className="num">vs Avg PA</th>
                  </tr>
                </thead>
                <tbody>
                  {scheduleModel.teams.map((team) => (
                    <tr key={team.roster_id}>
                      <td>
                        <span
                          className={`rank-pill ${team.scheduleRank === 1 ? 'easiest-pill' : ''}`}
                        >
                          {team.scheduleRank}
                        </span>
                      </td>
                      <td>
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <div className="team-name">{team.team_name}</div>
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="num">{formatRecord(team)}</td>
                      <td className="num">{team.fpts_against.toFixed(2)}</td>
                      <td className="num">{team.paPerGame.toFixed(2)}</td>
                      <td className={`num ${team.vsAvgPA <= 0 ? 'positive' : 'negative'}`}>
                        {team.vsAvgPA >= 0
                          ? `+${team.vsAvgPA.toFixed(2)}`
                          : team.vsAvgPA.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {selectedPlayer && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="player-modal-title"
          onClick={onClosePlayer}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div className="player-name-cell" style={{ gap: 12 }}>
                <PlayerAvatar
                  playerId={playerHistory?.player?.player_id || selectedPlayer.player_id}
                  name={playerHistory?.player?.name || selectedPlayer.name}
                  position={playerHistory?.player?.position || selectedPlayer.position}
                  nflTeam={playerHistory?.player?.nfl_team || selectedPlayer.nfl_team}
                  size="lg"
                />
                <div>
                  <h2 id="player-modal-title">
                    {playerHistory?.player?.name || selectedPlayer.name}
                  </h2>
                  <div className="manager-name" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 4 }}>
                    <PositionBadge
                      position={playerHistory?.player?.position || selectedPlayer.position}
                    />
                    {playerHistory?.player?.depth_chart_order != null && (
                      <span>#{playerHistory.player.depth_chart_order}</span>
                    )}
                    {(playerHistory?.player?.nfl_team || selectedPlayer.nfl_team) && (
                      <span>· {playerHistory?.player?.nfl_team || selectedPlayer.nfl_team}</span>
                    )}
                    {playerHistory?.player?.injury_status && (
                      <span
                        className="badge"
                        style={{ color: 'var(--danger)', borderColor: 'var(--danger)' }}
                      >
                        {playerHistory.player.injury_status}
                      </span>
                    )}
                    {playerHistory?.player?.total_points != null && (
                      <span>· {playerHistory.player.total_points.toFixed(2)} season pts</span>
                    )}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={onClosePlayer}
              >
                Close
              </button>
            </div>

            {playerHistoryLoading ? (
              <div className="empty-state">Loading draft &amp; league history...</div>
            ) : playerHistoryError ? (
              <div className="error-banner">{playerHistoryError}</div>
            ) : playerHistory ? (
              <div className="player-history-sections">
                {playerHistory.career?.projected_ppg != null && (
                  <div className="history-block">
                    <h3>Projection &amp; Career Consistency</h3>
                    <div className="career-kpi-grid">
                      <div className="career-kpi">
                        <span className="manager-name">Proj. PPG</span>
                        <strong>{playerHistory.career.projected_ppg.toFixed(1)}</strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">Range (Floor–Ceil)</span>
                        <strong>
                          {playerHistory.career.floor.toFixed(1)}–
                          {playerHistory.career.ceiling.toFixed(1)}
                        </strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">Career PPG</span>
                        <strong>{playerHistory.career.career_ppg.toFixed(1)}</strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">
                          Boom ({playerHistory.career.boom_threshold ?? 20}+) / Bust (&lt;{playerHistory.career.bust_threshold ?? 8})
                        </span>
                        <strong>
                          {playerHistory.career.boom_pct.toFixed(0)}% /{' '}
                          {playerHistory.career.bust_pct.toFixed(0)}%
                        </strong>
                      </div>
                      {playerHistory.career.yoy_delta_pct != null && (
                        <div className="career-kpi">
                          <span className="manager-name">YoY PPG Trend</span>
                          <strong
                            className={
                              playerHistory.career.yoy_delta_pct >= 0 ? 'positive' : 'negative'
                            }
                          >
                            {playerHistory.career.yoy_delta_pct >= 0
                              ? `+${playerHistory.career.yoy_delta_pct.toFixed(1)}%`
                              : `${playerHistory.career.yoy_delta_pct.toFixed(1)}%`}
                          </strong>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {playerHistory.advanced?.summary && (() => {
                  const adv = playerHistory.advanced.summary;
                  return (
                    <div className="history-block">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                        <h3 style={{ margin: 0 }}>
                          nflverse Advanced Metrics ({adv.season})
                        </h3>
                        <InfoTip
                          label="About nflverse Advanced Metrics"
                          text="Open-source NFL usage and efficiency data from nflverse & ffopportunity: Snap %, Target Share, Air Yards, WOPR (Weighted Opportunity Rating), EPA (Expected Points Added), and Actual vs. Expected Fantasy Points."
                        />
                      </div>
                      <div className="career-kpi-grid">
                        {adv.avg_snap_pct != null && (
                          <div className="career-kpi">
                            <span className="manager-name">Snap % (Last 3)</span>
                            <strong>
                              {adv.avg_snap_pct.toFixed(1)}%
                              {adv.recent_snap_pct != null && (
                                <span
                                  className={
                                    adv.snap_trend > 2
                                      ? 'positive'
                                      : adv.snap_trend < -2
                                      ? 'negative'
                                      : 'manager-name'
                                  }
                                  style={{ marginLeft: 6, fontSize: '0.82rem' }}
                                >
                                  ({adv.recent_snap_pct.toFixed(0)}%)
                                </span>
                              )}
                            </strong>
                          </div>
                        )}
                        {adv.avg_target_share != null && (
                          <div className="career-kpi">
                            <span className="manager-name">Target Share</span>
                            <strong>
                              {adv.avg_target_share.toFixed(1)}%{' '}
                              <span className="manager-name" style={{ fontSize: '0.8rem' }}>
                                ({adv.receptions}/{adv.targets})
                              </span>
                            </strong>
                          </div>
                        )}
                        {(adv.air_yards > 0 || adv.avg_wopr != null) && (
                          <div className="career-kpi">
                            <span className="manager-name">Air Yards / WOPR</span>
                            <strong>
                              {adv.air_yards.toFixed(0)} yds
                              {adv.avg_wopr != null ? ` · ${adv.avg_wopr.toFixed(2)}` : ''}
                            </strong>
                          </div>
                        )}
                        <div className="career-kpi">
                          <span className="manager-name">Total EPA (Per Gm)</span>
                          <strong className={adv.total_epa >= 0 ? 'positive' : 'negative'}>
                            {adv.total_epa >= 0 ? '+' : ''}
                            {adv.total_epa.toFixed(1)}{' '}
                            <span className="manager-name" style={{ fontSize: '0.8rem' }}>
                              ({adv.epa_per_game >= 0 ? '+' : ''}
                              {adv.epa_per_game.toFixed(2)})
                            </span>
                          </strong>
                        </div>
                        {adv.expected_fp != null && adv.actual_fp != null && (
                          <div className="career-kpi">
                            <span className="manager-name">Actual vs Exp FP</span>
                            <strong>
                              {adv.actual_fp.toFixed(1)} / {adv.expected_fp.toFixed(1)}{' '}
                              <span
                                className={adv.fp_diff < 0 ? 'positive' : 'negative'}
                                style={{ fontSize: '0.8rem' }}
                                title={
                                  adv.fp_diff < 0
                                    ? 'Underperforming expected volume (Buy-Low candidate)'
                                    : 'Overperforming expected volume (Sell-High candidate)'
                                }
                              >
                                ({adv.fp_diff >= 0 ? '+' : ''}
                                {adv.fp_diff.toFixed(1)})
                              </span>
                            </strong>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })()}

                {playerHistory.career?.seasons?.length > 0 && (
                  <div className="history-block">
                    <h3>Season-by-Season Stats</h3>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Season</th>
                            <th className="num">Gm</th>
                            <th className="num">Total Pts</th>
                            <th className="num">PPG</th>
                            <th className="num">StDev</th>
                            <th className="num">Boom %</th>
                            <th className="num">Best Wk</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.career.seasons.map((s) => (
                            <tr key={s.season}>
                              <td className="team-name">{s.season}</td>
                              <td className="num">{s.games}</td>
                              <td className="num player-pts">{s.total_points.toFixed(2)}</td>
                              <td className="num">{s.ppg.toFixed(2)}</td>
                              <td className="num">±{s.stdev.toFixed(1)}</td>
                              <td className="num">{s.boom_pct.toFixed(0)}%</td>
                              <td className="num">
                                W{s.best_week} ({s.best_week_points.toFixed(1)})
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <div className="history-block">
                  <h3>Draft History</h3>
                  {playerHistory.draft?.length ? (
                    <div className="draft-cards">
                      {playerHistory.draft.map((pick) => (
                        <div className="draft-pick-card" key={`${pick.draft_id}-${pick.pick_no}`}>
                          <div className="team-cell">
                            <Avatar src={pick.avatar_url} name={pick.team_name} />
                            <div>
                              <div className="team-name">{pick.team_name}</div>
                              <div className="manager-name">Drafted by {pick.display_name}</div>
                            </div>
                          </div>
                          <div className="draft-badges">
                            <span className="badge badge-accent">Round {pick.round}</span>
                            {pick.pick_no != null && (
                              <span className="badge">Pick #{pick.pick_no}</span>
                            )}
                            {pick.season && <span className="badge">{pick.season}</span>}
                            {pick.draft_type && <span className="badge">{pick.draft_type}</span>}
                            {pick.is_keeper && <span className="badge">Keeper</span>}
                            {pick.amount && <span className="badge">${pick.amount}</span>}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="manager-name">
                      Undrafted in this league (Free Agent / Waiver Pickup)
                    </div>
                  )}
                </div>

                <div className="history-block">
                  <h3>League Transactions</h3>
                  {playerHistory.transactions?.length ? (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Week</th>
                            <th>Type</th>
                            <th>Details</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.transactions.map((tx) => (
                            <tr key={tx.transaction_id}>
                              <td>Week {tx.week}</td>
                              <td>
                                <span className="badge">
                                  {tx.type.replace('_', ' ')}
                                  {tx.waiver_bid != null ? ` ($${tx.waiver_bid})` : ''}
                                </span>
                              </td>
                              <td>
                                {tx.added_to_team && tx.dropped_from_team
                                  ? `${tx.dropped_from_team} → ${tx.added_to_team}`
                                  : tx.added_to_team
                                  ? `Added by ${tx.added_to_team}`
                                  : tx.dropped_from_team
                                  ? `Dropped by ${tx.dropped_from_team}`
                                  : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="manager-name">
                      No waiver, free agent, or trade activity recorded.
                    </div>
                  )}
                </div>

                {playerHistory.weekly_scores?.length > 0 && (
                  <div className="history-block">
                    <h3>Weekly Scoring Log</h3>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Week</th>
                            <th>Fantasy Team</th>
                            <th>Role</th>
                            <th className="num">Points</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.weekly_scores.map((wk) => (
                            <tr key={wk.week}>
                              <td>Week {wk.week}</td>
                              <td>{wk.fantasy_team}</td>
                              <td>{wk.started ? 'Starter' : 'Bench'}</td>
                              <td className="num player-pts">{wk.points.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      )}

      {selectedTeam && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="team-modal-title"
          onClick={onCloseTeam}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div className="team-cell">
                <Avatar src={selectedTeam.avatar_url} name={selectedTeam.team_name} size="lg" />
                <div>
                  <h2 id="team-modal-title">{selectedTeam.team_name}</h2>
                  <div className="manager-name">
                    {selectedTeam.display_name}
                    {teamProfile?.team
                      ? ` · ${formatRecord(teamProfile.team)} · ${teamProfile.team.fpts.toFixed(2)} PF`
                      : ''}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={onCloseTeam}
              >
                Close
              </button>
            </div>

            {teamProfileLoading ? (
              <div className="empty-state">Loading roster &amp; positional breakdown...</div>
            ) : teamProfileError ? (
              <div className="error-banner">{teamProfileError}</div>
            ) : teamProfile ? (
              <div className="player-history-sections">
                {teamProfile.positional_breakdown?.length > 0 && (
                  <div className="history-block">
                    <h3>Season Points by Position</h3>
                    <div className="pos-breakdown-grid">
                      {teamProfile.positional_breakdown.map((item) => (
                        <div className="pos-chip" key={item.position}>
                          <PositionBadge position={item.position} />
                          <strong>{item.points.toFixed(1)}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {[
                  { title: 'Current Starters', list: teamProfile.starters },
                  { title: 'Bench', list: teamProfile.bench },
                  { title: 'IR / Reserve', list: teamProfile.reserve },
                  { title: 'Taxi Squad', list: teamProfile.taxi },
                ]
                  .filter((grp) => grp.list?.length > 0)
                  .map((grp) => (
                    <div className="history-block" key={grp.title}>
                      <h3>{grp.title}</h3>
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Pos</th>
                              <th>Player</th>
                              <th className="num">Season Pts</th>
                            </tr>
                          </thead>
                          <tbody>
                            {grp.list.map((player) => (
                              <tr key={player.player_id}>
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
                                    <div>
                                      <button
                                        type="button"
                                        className="player-link-btn"
                                        onClick={() => onSwitchToPlayer(player)}
                                      >
                                        {player.name}
                                      </button>
                                      {player.nfl_team ? (
                                        <span className="nfl-team-tag"> · {player.nfl_team}</span>
                                      ) : null}
                                    </div>
                                  </div>
                                </td>
                                <td className="num player-pts">{player.points.toFixed(2)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
              </div>
            ) : null}
          </div>
        </div>
      )}
    </>
  );
}
