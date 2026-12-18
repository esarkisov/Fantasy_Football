import React, { useEffect, useState } from 'react';
import { Avatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';

function normalCdf(z) {
  const sign = z < 0 ? -1 : 1;
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const poly =
    ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) *
    t;
  const erf = 1 - poly * Math.exp(-x * x);
  return 0.5 * (1 + sign * erf);
}

export default function MatchupsView({
  selectedWeek,
  onChangeWeek,
  matchupsLoading,
  matchupsData,
  playoffByRosterId,
  myRosterId,
  onOpenTeam,
  onOpenRecap,
  onSelectPlayer,
  onAskCommish,
  onCompareTeams,
}) {
  const [expandedIds, setExpandedIds] = useState({});

  useEffect(() => {
    setExpandedIds({});
  }, [selectedWeek, matchupsData?.league_id]);

  function toggleExpanded(matchupId) {
    setExpandedIds((prev) => ({ ...prev, [matchupId]: !prev[matchupId] }));
  }
  return (
    <section className="card">
      <div className="card-header">
        <h2>Week {selectedWeek} Matchups</h2>
        <div className="controls" style={{ gap: 8 }}>
          <button
            type="button"
            className="btn modal-close"
            onClick={onOpenRecap}
          >
            Tuesday Recap
          </button>
          <select
            value={selectedWeek}
            onChange={(e) => onChangeWeek(Number(e.target.value))}
            aria-label="Select Week"
          >
            {Array.from({ length: 18 }, (_, idx) => idx + 1).map((week) => (
              <option key={week} value={week}>
                Week {week}
              </option>
            ))}
          </select>
        </div>
      </div>

      {matchupsLoading ? (
        <SkeletonCard title={`Loading Week ${selectedWeek} matchups...`} rows={6} />
      ) : !matchupsData?.matchups?.length ? (
        <div className="empty-state">No matchups scheduled for Week {selectedWeek}.</div>
      ) : (
        <div className="matchups-grid">
          {matchupsData.matchups.map((matchup) => {
            const topScore = matchup.teams[0]?.points ?? 0;
            const secondScore = matchup.teams[1]?.points ?? 0;
            const hasActualScores = matchup.teams.some((t) => (t.points ?? 0) > 0);
            const hasWinner = hasActualScores && matchup.teams.length > 1 && topScore > secondScore;

            let winProbA = null;
            let winProbB = null;
            if (
              !hasActualScores &&
              matchup.teams.length === 2 &&
              matchup.teams[0]?.projected_points != null &&
              matchup.teams[1]?.projected_points != null
            ) {
              const tA = matchup.teams[0];
              const tB = matchup.teams[1];
              const sdA = playoffByRosterId[tA.roster_id]?.weekly_stdev || 22;
              const sdB = playoffByRosterId[tB.roster_id]?.weekly_stdev || 22;
              const sigma = Math.hypot(sdA, sdB) || 31.1;
              const z = (tA.projected_points - tB.projected_points) / sigma;
              winProbA = Math.max(5, Math.min(95, Math.round(normalCdf(z) * 100)));
              winProbB = 100 - winProbA;
            }

            return (
              <div className="matchup-card" key={matchup.matchup_id}>
                <div className="matchup-header">
                  <span>Matchup #{matchup.matchup_id}</span>
                  {hasWinner ? (
                    <span>
                      Margin: {(topScore - secondScore).toFixed(2)} pts
                      {matchup.projected_total != null
                        ? ` · Proj O/U: ${matchup.projected_total.toFixed(1)}`
                        : ''}
                    </span>
                  ) : matchup.projected_total != null ? (
                    <span>
                      Proj Total: {matchup.projected_total.toFixed(1)} pts
                      {matchup.projected_margin != null
                        ? ` · Spread: ${matchup.projected_margin.toFixed(1)}`
                        : ''}
                    </span>
                  ) : null}
                </div>
                {matchup.teams.map((team, idx) => (
                  <div
                    className={`matchup-team ${hasWinner && idx === 0 ? 'winner' : ''} ${
                      myRosterId != null && team.roster_id === myRosterId ? 'is-my-team' : ''
                    }`}
                    key={team.roster_id}
                  >
                    <div className="team-cell">
                      <Avatar src={team.avatar_url} name={team.team_name} />
                      <div>
                        <button
                          type="button"
                          className="player-link-btn"
                          onClick={() => onOpenTeam(team)}
                        >
                          {team.team_name}
                        </button>
                        {myRosterId != null && team.roster_id === myRosterId && (
                          <span className="you-pill">YOU</span>
                        )}
                        <div className="manager-name">
                          {team.display_name}
                          {team.wins != null ? ` (${team.wins}-${team.losses})` : ''}
                        </div>
                      </div>
                    </div>
                    <div className="matchup-score-col">
                      {hasActualScores ? (
                        <>
                          <div className="matchup-score">{team.points.toFixed(2)}</div>
                          {team.projected_points != null && (
                            <div className="matchup-proj-sub">
                              Proj {team.projected_points.toFixed(1)}
                            </div>
                          )}
                        </>
                      ) : team.projected_points != null ? (
                        <>
                          <div className="matchup-score matchup-score-proj">
                            {team.projected_points.toFixed(2)}
                          </div>
                          <div className="matchup-proj-sub">Proj Total</div>
                        </>
                      ) : (
                        <div className="matchup-score">{team.points.toFixed(2)}</div>
                      )}
                    </div>
                  </div>
                ))}
                {winProbA != null && winProbB != null && (
                  <div
                    className="matchup-prob-wrap"
                    title="Pre-game win probability from projected totals and team scoring volatility"
                  >
                    <div className="matchup-prob-labels">
                      <span className={winProbA >= winProbB ? 'positive' : 'manager-name'}>
                        {matchup.teams[0].team_name}: <strong>{winProbA}%</strong>
                      </span>
                      <span className={winProbB > winProbA ? 'positive' : 'manager-name'}>
                        <strong>{winProbB}%</strong> · {matchup.teams[1].team_name}
                      </span>
                    </div>
                    <div className="matchup-prob-track">
                      <div className="matchup-prob-fill-a" style={{ width: `${winProbA}%` }} />
                      <div className="matchup-prob-fill-b" style={{ width: `${winProbB}%` }} />
                    </div>
                  </div>
                )}

                {(() => {
                  const hasLineups = matchup.teams.some(
                    (t) => Array.isArray(t.starters) && t.starters.length > 0
                  );
                  const isExpanded = Boolean(expandedIds[matchup.matchup_id]);
                  const teamA = matchup.teams[0];
                  const teamB = matchup.teams[1];
                  return (
                    <>
                      <div className="matchup-card-footer">
                        {hasLineups ? (
                          <button
                            type="button"
                            className="matchup-footer-btn"
                            onClick={() => toggleExpanded(matchup.matchup_id)}
                            aria-expanded={isExpanded}
                          >
                            {isExpanded ? 'Hide Lineups ▲' : 'View Lineups ▼'}
                          </button>
                        ) : (
                          <span />
                        )}
                        <div className="matchup-footer-right">
                          {onCompareTeams && teamA && teamB && (
                            <button
                              type="button"
                              className="matchup-footer-btn"
                              onClick={() => onCompareTeams(teamA.roster_id, teamB.roster_id)}
                              title="Open full Head-to-Head Team Comparison"
                            >
                              Compare
                            </button>
                          )}
                          {onAskCommish && teamA && teamB && (
                            <button
                              type="button"
                              className="matchup-footer-btn matchup-roast-btn"
                              onClick={() =>
                                onAskCommish(
                                  `Break down and roast the Week ${selectedWeek} matchup between ${teamA.team_name} (${
                                    hasActualScores
                                      ? `${teamA.points.toFixed(1)} pts`
                                      : teamA.projected_points != null
                                      ? `${teamA.projected_points.toFixed(1)} proj`
                                      : '0.0'
                                  }) and ${teamB.team_name} (${
                                    hasActualScores
                                      ? `${teamB.points.toFixed(1)} pts`
                                      : teamB.projected_points != null
                                      ? `${teamB.projected_points.toFixed(1)} proj`
                                      : '0.0'
                                  }). Who wins and why?`
                                )
                              }
                            >
                              Roast Matchup
                            </button>
                          )}
                        </div>
                      </div>

                      {hasLineups && isExpanded && (
                        <div className="matchup-lineups-grid">
                          {matchup.teams.map((team) => (
                            <div className="matchup-lineup-col" key={`lu-${team.roster_id}`}>
                              <div className="matchup-lineup-head">{team.team_name}</div>
                              <ul className="matchup-lineup-list">
                                {(team.starters || []).map((st, sIdx) => (
                                  <li
                                    className="matchup-starter-row"
                                    key={`${team.roster_id}-${st.player_id}-${sIdx}`}
                                  >
                                    <div className="matchup-starter-left">
                                      <PositionBadge position={st.position} />
                                      {onSelectPlayer ? (
                                        <button
                                          type="button"
                                          className="player-link-btn matchup-starter-name"
                                          onClick={() => onSelectPlayer(st)}
                                        >
                                          {st.name}
                                        </button>
                                      ) : (
                                        <span className="matchup-starter-name">{st.name}</span>
                                      )}
                                      {st.nfl_team && (
                                        <span className="matchup-starter-nfl">{st.nfl_team}</span>
                                      )}
                                    </div>
                                    <div className="matchup-starter-pts">
                                      {hasActualScores ? (
                                        <span>{Number(st.points || 0).toFixed(1)}</span>
                                      ) : st.projected_points != null ? (
                                        <span className="manager-name">
                                          {Number(st.projected_points).toFixed(1)}
                                        </span>
                                      ) : (
                                        <span className="manager-name">—</span>
                                      )}
                                    </div>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  );
                })()}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
