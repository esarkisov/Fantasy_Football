import React, { useState } from 'react';
import { InfoTip } from './SharedUI.jsx';

function BracketTree({ title, rounds, Avatar }) {
  if (!rounds?.length) {
    return (
      <section className="card">
        <div className="card-header">
          <h2>{title}</h2>
        </div>
        <div className="empty-state">No bracket matches available yet.</div>
      </section>
    );
  }

  return (
    <section className="card">
      <div className="card-header">
        <h2>{title}</h2>
      </div>
      <div className="bracket-rounds">
        {rounds.map((rnd) => (
          <div className="bracket-round-col" key={rnd.round}>
            <div className="bracket-round-title">Round {rnd.round}</div>
            {rnd.matches.map((match) => (
              <div className="matchup-card" key={match.match_id}>
                <div className="matchup-header">
                  <span>Match #{match.match_id}</span>
                  {match.place ? <span>For #{match.place} Place</span> : null}
                </div>
                {[match.team1, match.team2].map((team, idx) => {
                  const isWinner = team && match.winner_roster_id === team.roster_id;
                  return (
                    <div
                      className={`matchup-team ${isWinner ? 'winner' : ''}`}
                      key={idx}
                    >
                      {team ? (
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <div className="team-name">{team.team_name}</div>
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      ) : (
                        <div className="manager-name">TBD</div>
                      )}
                      {isWinner && <span className="badge badge-accent">Win</span>}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}

export default function DraftBracketsView({
  draftData,
  bracketsData,
  loading,
  error,
  selectedDraftLeagueId,
  onChangeDraftSeason,
  Avatar,
  onSelectPlayer,
}) {
  const [boardPage, setBoardPage] = useState(1);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !draftData && !bracketsData) {
    return <div className="card empty-state">Loading draft report and playoff brackets...</div>;
  }

  const seasons = draftData?.seasons || [];
  const isCombined = selectedDraftLeagueId === 'all';
  const picks = draftData?.picks || [];
  const rounds = Array.from(new Set(picks.map((p) => p.round).filter((r) => r > 0))).sort(
    (a, b) => a - b
  );
  const totalPages = Math.max(1, rounds.length);
  const safePage = Math.min(boardPage, totalPages);
  const currentRound = rounds[safePage - 1];
  const visiblePicks =
    currentRound != null ? picks.filter((p) => p.round === currentRound) : picks;

  return (
    <div className="history-stack">
      <div className="dashboard-grid">
        <BracketTree
          title="Winners Bracket"
          rounds={bracketsData?.winners_bracket}
          Avatar={Avatar}
        />
        <BracketTree
          title="Losers / Consolation Bracket"
          rounds={bracketsData?.losers_bracket}
          Avatar={Avatar}
        />
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Manager Draft Grades
              {draftData?.draft?.season ? ` · ${draftData.draft.season}` : ''}
            </h2>
            <div className="manager-name">
              VORP over expected draft-slot value, weighted by draft capital &amp; positional importance
            </div>
          </div>
          {seasons.length > 1 && (
            <div className="controls">
              <div className="position-filters" style={{ marginBottom: 0 }}>
                <button
                  type="button"
                  className={`badge filter-pill ${isCombined ? 'active' : ''}`}
                  disabled={loading}
                  onClick={() => {
                    setBoardPage(1);
                    onChangeDraftSeason('all');
                  }}
                >
                  All Seasons
                </button>
                {seasons.map((s) => (
                  <button
                    type="button"
                    key={s.league_id}
                    className={`badge filter-pill ${
                      selectedDraftLeagueId === s.league_id ? 'active' : ''
                    }`}
                    disabled={loading}
                    onClick={() => {
                      setBoardPage(1);
                      onChangeDraftSeason(s.league_id);
                    }}
                  >
                    {s.season}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
        {!draftData?.manager_grades?.length ? (
          <div className="empty-state">No draft data found for this league.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Manager</th>
                  <th className="num">Picks</th>
                  <th className="num">Drafted Pts</th>
                  <th>Best Pick</th>
                  <th className="num">
                    Avg Value
                    <InfoTip
                      label="About Average Draft Value"
                      text="Capital- and position-weighted average VORP surplus vs. expected output for each draft slot (early rounds carry more weight; RB/WR 1.25×, QB/TE 1.0×, K/DEF 0.45×). Round 1 superstars can earn big positive scores while 0-pt early busts grade strictly worse than mediocre starters."
                    />
                  </th>
                  <th className="num">
                    Grade
                    <InfoTip
                      label="About Draft Grade"
                      text="Letter grade from weighted VORP Value Score: A+ (≥ 4.0), A (≥ 2.2), B+ (≥ 0.8), B (≥ −0.6), C+ (≥ −2.0), C (≥ −3.5), D (< −3.5)."
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                {draftData.manager_grades.map((mgr) => (
                  <tr key={mgr.team_name}>
                    <td>
                      <div className="team-cell">
                        <Avatar src={mgr.avatar_url} name={mgr.team_name} />
                        <div>
                          <div className="team-name">{mgr.team_name}</div>
                          <div className="manager-name">{mgr.display_name}</div>
                        </div>
                      </div>
                    </td>
                    <td className="num">{mgr.picks_count}</td>
                    <td className="num">{mgr.total_points.toFixed(1)}</td>
                    <td>
                      <span className="team-name">{mgr.best_pick.name}</span>{' '}
                      <span className="manager-name">
                        ({mgr.best_pick.season ? `${mgr.best_pick.season} · ` : ''}Rd{' '}
                        {mgr.best_pick.round})
                      </span>
                    </td>
                    <td className={`num ${mgr.avg_value >= 0 ? 'positive' : 'negative'}`}>
                      {mgr.avg_value >= 0 ? `+${mgr.avg_value.toFixed(1)}` : mgr.avg_value.toFixed(1)}
                    </td>
                    <td className="num">
                      <span
                        className={`odds-pill ${
                          mgr.grade.startsWith('A')
                            ? 'odds-high'
                            : mgr.grade.startsWith('B')
                            ? 'odds-mid'
                            : 'odds-low'
                        }`}
                      >
                        {mgr.grade}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {draftData?.steals?.length > 0 && (
        <div className="dashboard-grid">
          <section className="card">
            <div className="card-header">
              <h2>Biggest Draft Steals (Rd 3+)</h2>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Player</th>
                    <th>Drafted By</th>
                    <th className="num">Pts</th>
                    <th className="num">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {draftData.steals.map((pick) => (
                    <tr key={`${pick.season || ''}-${pick.pick_no}-${pick.player_id}`}>
                      <td>
                        <button
                          type="button"
                          className="player-link-btn"
                          onClick={() => onSelectPlayer(pick)}
                        >
                          {pick.name}
                        </button>
                        <div className="manager-name">
                          {pick.season && isCombined ? `${pick.season} · ` : ''}
                          {pick.position} · Rd {pick.round} (Pick #{pick.pick_no})
                        </div>
                      </td>
                      <td>{pick.team_name}</td>
                      <td className="num">{pick.season_points.toFixed(1)}</td>
                      <td className="num positive">+{pick.value_score.toFixed(0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <h2>Biggest Draft Busts (Rd 1–6)</h2>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Player</th>
                    <th>Drafted By</th>
                    <th className="num">Pts</th>
                    <th className="num">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {draftData.busts.map((pick) => (
                    <tr key={`${pick.season || ''}-${pick.pick_no}-${pick.player_id}`}>
                      <td>
                        <button
                          type="button"
                          className="player-link-btn"
                          onClick={() => onSelectPlayer(pick)}
                        >
                          {pick.name}
                        </button>
                        <div className="manager-name">
                          {pick.season && isCombined ? `${pick.season} · ` : ''}
                          {pick.position} · Rd {pick.round} (Pick #{pick.pick_no})
                        </div>
                      </td>
                      <td>{pick.team_name}</td>
                      <td className="num">{pick.season_points.toFixed(1)}</td>
                      <td className="num negative">{pick.value_score.toFixed(0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {picks.length > 0 && (
        <section className="card">
          <div className="card-header">
            <h2>
              Full Draft Board
              {currentRound != null ? ` · Round ${currentRound}` : ''}
            </h2>
            <span className="manager-name">
              {visiblePicks.length} picks in Round {currentRound ?? 1} ({picks.length} total)
            </span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Pick</th>
                  <th>Player</th>
                  <th>Drafted By</th>
                  <th className="num">Pos Rank</th>
                  <th className="num">Season Pts</th>
                </tr>
              </thead>
              <tbody>
                {visiblePicks.map((pick) => (
                  <tr key={`${pick.season || ''}-${pick.pick_no}-${pick.player_id}`}>
                    <td>
                      {pick.season && isCombined ? `${pick.season} · ` : ''}
                      Rd {pick.round} · #{pick.pick_no}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="player-link-btn"
                        onClick={() => onSelectPlayer(pick)}
                      >
                        {pick.name}
                      </button>
                      <div className="manager-name">
                        {pick.position}
                        {pick.nfl_team ? ` · ${pick.nfl_team}` : ''}
                      </div>
                    </td>
                    <td>{pick.team_name}</td>
                    <td className="num">
                      {pick.actual_pos_rank ? `${pick.position}${pick.actual_pos_rank}` : '—'}
                    </td>
                    <td className="num player-pts">{pick.season_points.toFixed(1)}</td>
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
                disabled={safePage <= 1}
                onClick={() => setBoardPage(safePage - 1)}
              >
                Prev
              </button>
              <div className="page-numbers">
                {rounds.map((rnd, idx) => {
                  const pageNum = idx + 1;
                  return (
                    <button
                      type="button"
                      key={rnd}
                      className={`page-btn ${pageNum === safePage ? 'active' : ''}`}
                      onClick={() => setBoardPage(pageNum)}
                    >
                      Rd {rnd}
                    </button>
                  );
                })}
              </div>
              <button
                type="button"
                className="page-btn"
                disabled={safePage >= totalPages}
                onClick={() => setBoardPage(safePage + 1)}
              >
                Next
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
