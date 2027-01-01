import React, { useEffect, useMemo, useState } from 'react';
import { Avatar, PositionBadge, SkeletonCard } from './SharedUI.jsx';
import {
  buildBracketSpotlightModel,
  computeMatchupWinProb,
} from '../utils/fantasyMath.js';

function PlayoffBracketSpotlight({
  league,
  bracketsData,
  selectedWeek,
  myRosterId,
  onChangeWeek,
  onOpenTeam,
  onCompareTeams,
  onAskCommish,
  onOpenFullBrackets,
}) {
  const playoffStart = Number(league?.playoff_week_start || 15);
  const model = useMemo(
    () => buildBracketSpotlightModel(bracketsData?.winners_bracket, playoffStart),
    [bracketsData, playoffStart]
  );

  if (!model.rounds.length) return null;

  return (
    <section className="card playoff-spotlight-card">
      <div className="card-header">
        <div>
          <h2 className="playoff-spotlight-title">
            <span aria-hidden="true">🏆</span> Playoff Bracket Spotlight
            {league?.status === 'post_season' && (
              <span className="badge badge-accent" style={{ marginLeft: 8 }}>
                Live Playoffs
              </span>
            )}
          </h2>
          <div className="manager-name">
            Winners Bracket (Weeks {playoffStart}–{playoffStart + model.rounds.length - 1}) · Click any round to jump to that week&apos;s box scores
          </div>
        </div>
        {onOpenFullBrackets && (
          <button
            type="button"
            className="btn btn-secondary modal-close"
            onClick={onOpenFullBrackets}
          >
            Full Brackets
          </button>
        )}
      </div>

      {model.champion && (
        <div className="playoff-champ-banner">
          <span className="playoff-champ-trophy" aria-hidden="true">🏆</span>
          <Avatar src={model.champion.avatar_url} name={model.champion.team_name} size="sm" />
          <span>
            <strong>{league?.season || ''} League Champion:</strong>{' '}
            <button
              type="button"
              className="player-link-btn"
              onClick={() => onOpenTeam && onOpenTeam(model.champion)}
            >
              {model.champion.team_name}
            </button>{' '}
            <span className="manager-name">({model.champion.display_name})</span>
          </span>
        </div>
      )}

      <div className="bracket-rounds playoff-spotlight-rounds">
        {model.rounds.map((rnd) => {
          const isCurrentRound = selectedWeek === rnd.week;
          return (
            <div
              className={`bracket-round-col playoff-spotlight-col ${isCurrentRound ? 'is-active-round' : ''}`}
              key={rnd.round}
            >
              <button
                type="button"
                className={`playoff-round-pill ${isCurrentRound ? 'active' : ''}`}
                onClick={() => onChangeWeek && onChangeWeek(rnd.week)}
                title={`View Week ${rnd.week} Matchups`}
              >
                <span>{rnd.label}</span>
                <span className="playoff-round-wk">Wk {rnd.week}</span>
              </button>

              {rnd.matches.map((match) => {
                const t1 = match.team1;
                const t2 = match.team2;
                const bothKnown = Boolean(t1 && t2);
                return (
                  <div
                    className={`matchup-card playoff-bracket-card ${
                      match.isChampionship ? 'is-championship' : ''
                    }`}
                    key={match.match_id}
                  >
                    <div className="matchup-header">
                      <span className={match.isChampionship ? 'playoff-champ-label' : ''}>
                        {match.isChampionship ? '🏆 Championship' : match.matchLabel}
                      </span>
                      <span>Wk {match.week}</span>
                    </div>

                    {[t1, t2].map((team, idx) => {
                      const isWinner =
                        team &&
                        match.winner_roster_id != null &&
                        Number(match.winner_roster_id) === Number(team.roster_id);
                      const isMine =
                        team &&
                        myRosterId != null &&
                        Number(team.roster_id) === Number(myRosterId);
                      return (
                        <div
                          className={`matchup-team ${isWinner ? 'winner' : ''} ${
                            isMine ? 'is-my-team' : ''
                          }`}
                          key={team?.roster_id ?? `tbd-${idx}`}
                        >
                          {team ? (
                            <div className="team-cell">
                              <Avatar src={team.avatar_url} name={team.team_name} />
                              <div>
                                <button
                                  type="button"
                                  className="player-link-btn"
                                  onClick={() => onOpenTeam && onOpenTeam(team)}
                                >
                                  {team.team_name}
                                </button>
                                <div className="manager-name">
                                  {team.rank != null ? `#${team.rank} · ` : ''}
                                  {team.display_name}
                                </div>
                              </div>
                            </div>
                          ) : (
                            <div className="manager-name">TBD</div>
                          )}
                          {isWinner && (
                            <span className="badge badge-accent">
                              {match.isChampionship ? 'Champ' : 'Win'}
                            </span>
                          )}
                        </div>
                      );
                    })}

                    {bothKnown && (onCompareTeams || onAskCommish) && (
                      <div className="matchup-card-footer playoff-bracket-footer">
                        {onCompareTeams && (
                          <button
                            type="button"
                            className="matchup-footer-btn"
                            onClick={() => onCompareTeams(t1.roster_id, t2.roster_id)}
                          >
                            Compare
                          </button>
                        )}
                        {onAskCommish && (
                          <button
                            type="button"
                            className="matchup-footer-btn matchup-roast-btn"
                            onClick={() =>
                              onAskCommish(
                                `Break down and roast the Week ${match.week} ${
                                  match.isChampionship ? 'Championship' : rnd.label
                                } playoff matchup between ${t1.team_name} and ${t2.team_name}. Who wins and why?`,
                                match.week
                              )
                            }
                          >
                            Roast Matchup
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export default function MatchupsView({
  selectedWeek,
  onChangeWeek,
  matchupsLoading,
  matchupsData,
  playoffByRosterId,
  myRosterId,
  league,
  bracketsData,
  onOpenTeam,
  onOpenRecap,
  onSelectPlayer,
  onAskCommish,
  onCompareTeams,
  onOpenFullBrackets,
}) {
  const [expandedIds, setExpandedIds] = useState({});

  useEffect(() => {
    setExpandedIds({});
  }, [selectedWeek, matchupsData?.league_id]);

  function toggleExpanded(matchupId) {
    setExpandedIds((prev) => ({ ...prev, [matchupId]: !prev[matchupId] }));
  }

  const playoffStart = Number(league?.playoff_week_start || 15);
  const showPlayoffSpotlight = Boolean(
    bracketsData?.winners_bracket?.length &&
      (league?.status === 'post_season' || selectedWeek >= playoffStart)
  );

  return (
    <div className="history-stack">
      {showPlayoffSpotlight && (
        <PlayoffBracketSpotlight
          league={league}
          bracketsData={bracketsData}
          selectedWeek={selectedWeek}
          myRosterId={myRosterId}
          onChangeWeek={onChangeWeek}
          onOpenTeam={onOpenTeam}
          onCompareTeams={onCompareTeams}
          onAskCommish={onAskCommish}
          onOpenFullBrackets={onOpenFullBrackets}
        />
      )}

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
              const probs = computeMatchupWinProb(
                tA.projected_points,
                tB.projected_points,
                playoffByRosterId[tA.roster_id]?.weekly_stdev || 22,
                playoffByRosterId[tB.roster_id]?.weekly_stdev || 22
              );
              if (probs) {
                winProbA = probs.probA;
                winProbB = probs.probB;
              }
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
    </div>
  );
}
