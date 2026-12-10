import React, { useMemo, useState } from 'react';
import { InfoTip, SkeletonCard } from './SharedUI.jsx';

const TIER_ACCENTS = [
  '#22c55e',
  '#38bdf8',
  '#a78bfa',
  '#facc15',
  '#fb923c',
  '#f472b6',
  '#2dd4bf',
  '#94a3b8',
];

function formatInjuryBadge(status) {
  if (!status) return '';
  const map = {
    Questionable: 'Q',
    Doubtful: 'D',
    Out: 'O',
    'Injured Reserve': 'IR',
    IR: 'IR',
    PUP: 'PUP',
    'Physically Unable to Perform': 'PUP',
    Suspended: 'SUS',
    Sus: 'SUS',
    COV: 'COV',
    NA: 'NA',
  };
  if (map[status]) return map[status];
  return status.length > 4 ? status.slice(0, 3).toUpperCase() : status;
}

function formatUpdated(raw) {
  if (!raw) return null;
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function TiersView({
  tiersData,
  loading,
  error,
  scoring,
  onChangeScoring,
  standings = [],
  highlightRosterId,
  onChangeHighlightRosterId,
  onSelectPlayer,
}) {
  const [selectedPos, setSelectedPos] = useState('WR');
  const [ownerFilter, setOwnerFilter] = useState('all');

  const positions = tiersData?.positions || [];
  const activeBoard = useMemo(() => {
    if (!positions.length) return null;
    return positions.find((p) => p.position === selectedPos) || positions[0];
  }, [positions, selectedPos]);

  const filteredTiers = useMemo(() => {
    if (!activeBoard) return [];
    return activeBoard.tiers
      .map((tierObj) => {
        const players = tierObj.players.filter((pl) => {
          if (ownerFilter === 'fa') return !pl.owner_team;
          if (ownerFilter === 'mine' && highlightRosterId) {
            return pl.owner_roster_id === highlightRosterId;
          }
          return true;
        });
        return { ...tierObj, players };
      })
      .filter((t) => t.players.length > 0);
  }, [activeBoard, ownerFilter, highlightRosterId]);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !tiersData) {
    return <SkeletonCard title="Loading Boris Chen Weekly Tiers..." rows={7} />;
  }
  if (!tiersData?.available || !positions.length) {
    return (
      <div className="card empty-state">
        Boris Chen weekly tiers are currently unavailable. Try refreshing shortly.
      </div>
    );
  }

  const updatedLabel = formatUpdated(tiersData.last_updated);

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>
              Weekly Tiers (Boris Chen){' '}
              <InfoTip
                label="About Boris Chen Weekly Tiers"
                text="Live weekly Gaussian Mixture Model consensus tiers from borischen.co (FantasyPros ECR), overlaid with your league's rosters so you can spot Free Agents and your own players in every tier."
              />
            </h2>
            <div className="manager-name">
              Expert Consensus Tier Boards ·{' '}
              {updatedLabel ? `Updated ${updatedLabel} · ` : ''}
              Click any player for full stats &amp; nflverse metrics · Source:{' '}
              <a
                href="https://www.borischen.co/"
                target="_blank"
                rel="noopener noreferrer"
                className="player-link-btn"
              >
                borischen.co
              </a>
            </div>
          </div>

          <div className="controls">
            <div className="scope-toggle" role="group" aria-label="Scoring Format">
              {[
                { id: 'ppr', label: 'PPR' },
                { id: 'half', label: 'Half-PPR' },
                { id: 'std', label: 'Std' },
              ].map((fmt) => (
                <button
                  key={fmt.id}
                  type="button"
                  className={`tab ${(scoring || tiersData.scoring) === fmt.id ? 'active' : ''}`}
                  onClick={() => onChangeScoring(fmt.id)}
                >
                  {fmt.label}
                </button>
              ))}
            </div>

            {standings.length > 0 && (
              <select
                value={highlightRosterId || ''}
                onChange={(e) =>
                  onChangeHighlightRosterId(e.target.value ? Number(e.target.value) : null)
                }
                aria-label="Highlight Team on Tier Board"
              >
                <option value="">Highlight Team: None</option>
                {standings.map((t) => (
                  <option key={t.roster_id} value={t.roster_id}>
                    {t.team_name} ({t.display_name})
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        <div className="tiers-toolbar">
          <div className="position-filters" style={{ marginBottom: 0 }}>
            {positions.map((p) => (
              <button
                key={p.position}
                type="button"
                className={`badge filter-pill ${activeBoard?.position === p.position ? 'active' : ''}`}
                onClick={() => setSelectedPos(p.position)}
              >
                {p.position}
              </button>
            ))}
          </div>

          <div className="position-filters" style={{ marginBottom: 0 }}>
            {[
              { id: 'all', label: 'All Players' },
              { id: 'fa', label: 'Free Agents Only' },
              ...(highlightRosterId ? [{ id: 'mine', label: 'Highlighted Team Only' }] : []),
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                className={`badge filter-pill ${ownerFilter === f.id ? 'active' : ''}`}
                onClick={() => setOwnerFilter(f.id)}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        {!filteredTiers.length ? (
          <div className="empty-state" style={{ marginTop: 14 }}>
            No players match this filter in the {activeBoard?.position} tier board.
          </div>
        ) : (
          <div className="tier-board">
            {filteredTiers.map((tierObj) => {
              const accent = TIER_ACCENTS[(tierObj.tier - 1) % TIER_ACCENTS.length];
              return (
                <div
                  className="tier-row"
                  key={tierObj.tier}
                  style={{ '--tier-accent': accent }}
                >
                  <div className="tier-row-label">
                    <span className="tier-num">Tier {tierObj.tier}</span>
                    <span className="manager-name">{tierObj.players.length}</span>
                  </div>
                  <div className="tier-players-grid">
                    {tierObj.players.map((pl) => {
                      const isMine =
                        highlightRosterId != null && pl.owner_roster_id === highlightRosterId;
                      const isFa = !pl.owner_team;
                      const clickable = Boolean(pl.player_id);
                      return (
                        <button
                          type="button"
                          key={`${tierObj.tier}-${pl.rank}-${pl.name}`}
                          className={`tier-player-chip ${isMine ? 'is-mine' : ''} ${isFa ? 'is-fa' : ''}`}
                          disabled={!clickable}
                          onClick={() => {
                            if (clickable) onSelectPlayer(pl);
                          }}
                          title={
                            isFa
                              ? `${pl.name} — Available Free Agent`
                              : `${pl.name} — Rostered by ${pl.owner_team} (${pl.owner_display_name})`
                          }
                        >
                          <div className="tier-chip-top">
                            <span className="tier-chip-rank">#{pl.rank}</span>
                            <span className="tier-chip-name">{pl.name}</span>
                            {pl.nfl_team && (
                              <span className="tier-chip-nfl">{pl.nfl_team}</span>
                            )}
                            {pl.injury_status && (
                              <span
                                className="tier-chip-inj"
                                title={`Injury status: ${pl.injury_status}`}
                                aria-label={pl.injury_status}
                              >
                                {formatInjuryBadge(pl.injury_status)}
                              </span>
                            )}
                          </div>
                          <div className="tier-chip-owner">
                            {isMine ? (
                              <span className="tier-owner-mine">Your Roster</span>
                            ) : isFa ? (
                              <span className="tier-owner-fa">Free Agent</span>
                            ) : (
                              <span>{pl.owner_team}</span>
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
        )}
      </section>
    </div>
  );
}
