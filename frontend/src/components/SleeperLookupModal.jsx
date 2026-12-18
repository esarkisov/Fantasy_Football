import React, { useEffect, useRef, useState } from 'react';
import { Avatar } from './SharedUI.jsx';
import { readJsonResponse } from '../utils/http.js';

export default function SleeperLookupModal({
  open,
  onClose,
  initialUsername = '',
  onSelectLeague,
  onOpenRootAndBoo,
}) {
  const [username, setUsername] = useState(initialUsername);
  const [season, setSeason] = useState('auto');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const abortRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(
    () => () => {
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
      }
    },
    []
  );

  if (!open) return null;

  async function handleSearch(e) {
    e.preventDefault();
    const cleaned = username.trim();
    if (!cleaned) return;
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams({ username: cleaned });
      if (season === 'auto') {
        qs.set('season', '2026');
        qs.set('auto_fallback', '1');
      } else {
        qs.set('season', season);
      }
      const resp = await fetch(`/api/user-leagues?${qs.toString()}`, {
        signal: controller.signal,
      });
      const data = await readJsonResponse(resp, 'Could not find Sleeper user');
      if (controller.signal.aborted) return;
      setResult(data);
    } catch (err) {
      if (err?.name === 'AbortError' || controller.signal.aborted) return;
      setError(err.message || 'Lookup failed');
      setResult(null);
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setLoading(false);
      }
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sleeper-lookup-title"
      onClick={onClose}
    >
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <div>
            <h2 id="sleeper-lookup-title">Find My Sleeper Leagues</h2>
            <div className="manager-name">
              Enter any Sleeper username — no password required. Picking a league automatically pins your roster as “My Team”.
            </div>
          </div>
          <button type="button" className="btn btn-secondary modal-close" onClick={onClose}>
            Close
          </button>
        </div>

        <form className="lookup-form" onSubmit={handleSearch}>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Sleeper username (e.g. acthecoolest)"
            aria-label="Sleeper Username"
            autoFocus
            style={{ flex: '1 1 220px' }}
          />
          <select
            value={season}
            onChange={(e) => setSeason(e.target.value)}
            aria-label="Season Year"
          >
            <option value="auto">Latest Season (Auto)</option>
            <option value="2026">2026 Season</option>
            <option value="2025">2025 Season</option>
            <option value="2024">2024 Season</option>
            <option value="2023">2023 Season</option>
          </select>
          <button type="submit" className="btn" disabled={loading || !username.trim()}>
            {loading ? 'Searching...' : 'Find Leagues'}
          </button>
        </form>

        {error && <div className="error-banner" style={{ marginTop: 12 }}>{error}</div>}

        {result && (
          <div style={{ marginTop: 16 }}>
            <div className="lookup-user-banner">
              <Avatar src={result.user?.avatar_url} name={result.user?.display_name || username} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="team-name">{result.user?.display_name}</div>
                <div className="manager-name">
                  @{result.user?.username} · {result.season} NFL Season · {result.leagues?.length || 0} league
                  {result.leagues?.length === 1 ? '' : 's'}
                </div>
              </div>
              {onOpenRootAndBoo && (
                <button
                  type="button"
                  className="btn btn-xs"
                  onClick={() => {
                    onOpenRootAndBoo(result.user);
                    onClose();
                  }}
                >
                  Root &amp; Boo Hub →
                </button>
              )}
            </div>

            {!result.leagues?.length ? (
              <div className="empty-state">
                No NFL leagues found for {result.user?.display_name} in {result.season}. Try switching the season dropdown above.
              </div>
            ) : (
              <div className="lookup-leagues-grid">
                {result.leagues.map((lg) => (
                  <button
                    key={lg.league_id}
                    type="button"
                    className="lookup-league-card"
                    onClick={() => {
                      onSelectLeague(lg, result.user);
                      onClose();
                    }}
                  >
                    <Avatar src={lg.avatar_url} name={lg.name || lg.league_id} />
                    <div className="lookup-league-info">
                      <div className="team-name">{lg.name || `League ${lg.league_id}`}</div>
                      <div className="badges" style={{ marginTop: 4 }}>
                        <span className="badge badge-accent">{lg.league_type}</span>
                        <span className="badge">{lg.season}</span>
                        {lg.total_rosters && <span className="badge">{lg.total_rosters} Teams</span>}
                        {lg.status && <span className="badge">{lg.status.replace('_', ' ')}</span>}
                      </div>
                    </div>
                    <span className="lookup-league-arrow">Load →</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
