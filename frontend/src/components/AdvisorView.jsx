import React from 'react';
import { InfoTip } from './SharedUI.jsx';

export default function AdvisorView({
  standings,
  selectedRosterId,
  onChangeRosterId,
  advisorData,
  loading,
  error,
  onSelectPlayer,
}) {
  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Start / Sit Lineup Advisor</h2>
            <div className="manager-name">
              Compares your active starters against bench options using weighted Projected PPG &amp; floor/ceiling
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
          <div className="empty-state">Analyzing lineup projections...</div>
        ) : !advisorData ? (
          <div className="empty-state">Select a team to inspect lineup recommendations.</div>
        ) : advisorData.recommendations?.length ? (
          <div className="recommendations-list">
            {advisorData.recommendations.map((rec, idx) => (
              <div className="swap-alert" key={idx}>
                <div>
                  <span className="badge badge-accent">{rec.slot}</span>{' '}
                  <strong>Start </strong>
                  <button
                    type="button"
                    className="player-link-btn"
                    onClick={() => onSelectPlayer(rec.start_player)}
                  >
                    {rec.start_player.name}
                  </button>{' '}
                  <span className="manager-name">
                    ({rec.start_player.projected_ppg.toFixed(1)} proj)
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
                    ({rec.sit_player.projected_ppg.toFixed(1)} proj)
                  </span>
                </div>
                <span className="odds-pill odds-high">+{rec.projected_gain.toFixed(1)} proj pts</span>
              </div>
            ))}
          </div>
        ) : (
          <div className="swap-alert swap-optimal">
            <span>Your current starters are already optimal by Projected PPG!</span>
          </div>
        )}
      </section>

      {advisorData && (
        <div className="dashboard-grid">
          {[
            { title: 'Current Starters', list: advisorData.starters },
            { title: 'Bench Options', list: advisorData.bench },
          ].map((grp) => (
            <section className="card" key={grp.title}>
              <div className="card-header">
                <h2>{grp.title}</h2>
              </div>
              {!grp.list?.length ? (
                <div className="empty-state">No players in this group.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Pos</th>
                        <th>Player</th>
                        <th className="num">
                          Floor–Ceil
                          <InfoTip
                            label="About Floor and Ceiling"
                            text="Projected PPG ± Career Weekly Standard Deviation across all synced active weeks."
                          />
                        </th>
                        <th className="num">Season PPG</th>
                        <th className="num">
                          Proj PPG
                          <InfoTip
                            label="About Projected PPG"
                            text="Weighted rolling projection: 20% prior season PPG + 30% current season PPG + 50% last 4 active games (40%/60% if no prior season)."
                          />
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {grp.list.map((player) => (
                        <tr key={player.player_id}>
                          <td>
                            <span className="badge">{player.position}</span>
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
                          <td className="num manager-name">
                            {player.floor.toFixed(1)}–{player.ceiling.toFixed(1)}
                          </td>
                          <td className="num">{player.season_ppg.toFixed(1)}</td>
                          <td className="num player-pts">{player.projected_ppg.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
