import React, { useState } from 'react';

export const FANTASY_SOURCES = [
  {
    id: 'sleeper',
    label: 'Sleeper',
    requiresSeason: false,
    placeholder: 'Sleeper League ID',
    hint: 'Full dashboard support (Redraft, Dynasty, Draft Grades, Trades, Waivers, Rivalries, Start/Sit).',
    authFields: [],
    supportedTabs: new Set([
      'standings',
      'matchups',
      'playoffs',
      'history',
      'players',
      'analytics',
      'compare',
      'draft',
      'trades',
      'trade-calc',
      'root-boo',
      'advisor',
      'tiers',
      'rivalries',
      'wrapped',
      'champions',
      'dynasty',
      'faq',
    ]),
  },
  {
    id: 'espn',
    label: 'ESPN',
    requiresSeason: true,
    placeholder: 'ESPN League ID (e.g. 12345678)',
    hint: 'Public ESPN leagues load with just League ID + Season. For private leagues, expand Private Auth to paste espn_s2 & SWID cookies.',
    authFields: [
      { key: 'espn_s2', header: 'X-ESPN-S2', label: 'espn_s2 Cookie', secret: true },
      { key: 'swid', header: 'X-ESPN-SWID', label: 'SWID Cookie (e.g. {XXXX-...})', secret: false },
    ],
    supportedTabs: new Set(['standings', 'matchups', 'playoffs', 'history', 'analytics', 'wrapped', 'faq']),
  },
  {
    id: 'yahoo',
    label: 'Yahoo',
    requiresSeason: false,
    placeholder: 'Yahoo League ID or Key (e.g. 123456 or nfl.l.123456)',
    hint: 'Yahoo Fantasy requires an OAuth 2.0 Bearer access token (sent via header only, never stored in the URL).',
    authFields: [
      { key: 'yahoo_token', header: 'X-YAHOO-TOKEN', label: 'OAuth Bearer Token', secret: true },
    ],
    supportedTabs: new Set(['standings', 'matchups', 'playoffs', 'history', 'analytics', 'wrapped', 'faq']),
  },
  {
    id: 'fleaflicker',
    label: 'FleaFlicker',
    requiresSeason: true,
    placeholder: 'FleaFlicker League ID (e.g. 312861)',
    hint: 'Official open public API — works right away with League ID + Season (no login or API key required).',
    authFields: [],
    supportedTabs: new Set(['standings', 'matchups', 'playoffs', 'history', 'analytics', 'wrapped', 'faq']),
  },
  {
    id: 'mfl',
    label: 'MyFantasyLeague',
    requiresSeason: true,
    placeholder: 'MFL League ID (e.g. 43210)',
    hint: 'Open for public MFL leagues with League ID + Season. Optional API Key for private leagues.',
    authFields: [
      { key: 'mfl_api_key', header: 'X-MFL-API-KEY', label: 'MFL API Key (optional)', secret: true },
    ],
    supportedTabs: new Set(['standings', 'matchups', 'playoffs', 'history', 'analytics', 'wrapped', 'faq']),
  },
  {
    id: 'archive',
    label: 'ESPN Archive (2013–2023)',
    requiresSeason: true,
    placeholder: '384444',
    hint: 'Published 2013–2023 ESPN archive for Clown Football for Clowns — instant loads, no login required.',
    authFields: [],
    supportedTabs: new Set([
      'standings',
      'matchups',
      'playoffs',
      'history',
      'players',
      'analytics',
      'rivalries',
      'wrapped',
      'champions',
      'faq',
    ]),
  },
];

export const SOURCE_MAP = Object.fromEntries(FANTASY_SOURCES.map((s) => [s.id, s]));

export function buildSourceHeaders(sourceId, authValues) {
  const cfg = SOURCE_MAP[sourceId];
  if (!cfg?.authFields?.length) return {};
  const headers = {};
  for (const field of cfg.authFields) {
    const val = (authValues[field.key] || '').trim();
    if (val) headers[field.header] = val;
  }
  return headers;
}

export default function SourceBar({
  source,
  leagueInput,
  onChangeLeagueInput,
  season,
  onChangeSeason,
  authValues,
  onChangeAuth,
  onSubmit,
  loading,
}) {
  const cfg = SOURCE_MAP[source];
  const [showAuth, setShowAuth] = useState(source === 'yahoo');

  if (!cfg || source === 'sleeper') return null;

  if (source === 'archive') {
    const archiveYears = [2023, 2022, 2021, 2020, 2019, 2018, 2017, 2016, 2015, 2014, 2013];
    return (
      <section className="card source-bar">
        <div className="source-bar-form">
          <div className="source-bar-main">
            <span className="badge badge-accent">Clown Football for Clowns · ESPN Archive</span>
            <div className="position-filters" style={{ marginBottom: 0 }}>
              {archiveYears.map((yr) => (
                <button
                  key={yr}
                  type="button"
                  className={`badge filter-pill ${season === yr ? 'active' : ''}`}
                  onClick={() => onChangeSeason(yr)}
                >
                  {yr}
                </button>
              ))}
            </div>
          </div>
          <div className="manager-name">{cfg.hint}</div>
        </div>
      </section>
    );
  }

  return (
    <section className="card source-bar">
      <form className="source-bar-form" onSubmit={onSubmit}>
        <div className="source-bar-main">
          <span className="badge badge-accent">{cfg.label} Source</span>
          <input
            type="text"
            value={leagueInput}
            onChange={(e) => onChangeLeagueInput(e.target.value)}
            placeholder={cfg.placeholder}
            aria-label={`${cfg.label} League ID`}
            style={{ minWidth: 250, flex: '1 1 240px' }}
          />
          {cfg.requiresSeason && (
            <select
              value={season}
              onChange={(e) => onChangeSeason(Number(e.target.value))}
              aria-label="Season Year"
            >
              {[2026, 2025, 2024, 2023, 2022, 2021, 2020, 2019, 2018, 2017, 2016, 2015, 2014, 2013].map((yr) => (
                <option key={yr} value={yr}>
                  {yr} Season
                </option>
              ))}
            </select>
          )}
          {cfg.authFields.length > 0 && (
            <button
              type="button"
              className="btn btn-secondary modal-close"
              onClick={() => setShowAuth((v) => !v)}
            >
              {showAuth ? 'Hide Auth' : source === 'yahoo' ? 'OAuth Token' : 'Private Auth'}
            </button>
          )}
          <button className="btn" type="submit" disabled={loading || !leagueInput.trim()}>
            {loading ? 'Loading...' : `Load ${cfg.label}`}
          </button>
        </div>

        <div className="manager-name">{cfg.hint}</div>

        {showAuth && cfg.authFields.length > 0 && (
          <div className="source-auth-grid">
            {cfg.authFields.map((field) => (
              <label key={field.key} className="source-auth-field">
                <span className="manager-name">{field.label}</span>
                <input
                  type={field.secret ? 'password' : 'text'}
                  value={authValues[field.key] || ''}
                  onChange={(e) => onChangeAuth(field.key, e.target.value)}
                  placeholder={field.label}
                  autoComplete="off"
                />
              </label>
            ))}
          </div>
        )}
      </form>
    </section>
  );
}
