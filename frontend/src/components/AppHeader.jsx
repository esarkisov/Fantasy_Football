import React, { useEffect, useRef, useState } from 'react';
import { Avatar } from './SharedUI.jsx';
import { FANTASY_SOURCES } from './SourceBar.jsx';
import { DEFAULT_LEAGUE_ID } from '../utils/dashboardConfig.js';

export function HubIcon({ id }) {
  if (id === 'league') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
        <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
        <path d="M4 22h16" />
        <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
        <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
        <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
      </svg>
    );
  }
  if (id === 'tools') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 20V10" />
        <path d="M18 20V4" />
        <path d="M6 20v-4" />
        <circle cx="12" cy="7" r="2" />
        <circle cx="6" cy="13" r="2" />
        <circle cx="18" cy="4" r="2" />
      </svg>
    );
  }
  if (id === 'analytics') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 3v18h18" />
        <path d="m19 9-5 5-4-4-3 3" />
      </svg>
    );
  }
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20" />
      <path d="M8 7h6" />
      <path d="M8 11h8" />
    </svg>
  );
}

export default function AppHeader({
  league,
  activeSourceCfg,
  source,
  isSleeper,
  leagueId,
  dynastyLeagueId,
  seasonsData,
  standings,
  myRosterId,
  isHomeView,
  loading,
  matchupsLoading,
  hasActiveLeague,
  activeTab,
  theme,
  onGoHome,
  onChangeMyRosterId,
  onSelectLeagueId,
  onChangeSource,
  onOpenCmdPalette,
  onOpenSleeperLookup,
  onCopyShareLink,
  onForceRefresh,
  onToggleFaq,
  onToggleTheme,
  onToast,
}) {
  const [leagueMenuOpen, setLeagueMenuOpen] = useState(false);
  const leagueMenuRef = useRef(null);

  useEffect(() => {
    if (!leagueMenuOpen) return undefined;
    const onPointerDown = (e) => {
      if (leagueMenuRef.current && !leagueMenuRef.current.contains(e.target)) {
        setLeagueMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setLeagueMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [leagueMenuOpen]);

  return (
    <header className="topbar">
      <div className="league-identity">
        <button
          type="button"
          className="player-link-btn"
          onClick={onGoHome}
          title="Return to Home (Sleeper Redraft Standings)"
          aria-label="Return to Home"
          style={{ padding: 0, lineHeight: 0 }}
        >
          <Avatar src={league?.avatar_url} name={league?.name || activeSourceCfg.label} size="lg" />
        </button>
        <div>
          <button
            type="button"
            className="player-link-btn"
            onClick={onGoHome}
            title="Return to Home (Sleeper Redraft Standings)"
            style={{ textAlign: 'left', padding: 0 }}
          >
            <h1>{league?.name || `${activeSourceCfg.label} Fantasy Dashboard`}</h1>
          </button>
          <div className="badges">
            <span className="badge badge-accent">{activeSourceCfg.label}</span>
            {league?.season && <span className="badge">{league.season} Season</span>}
            {league?.league_type && <span className="badge">{league.league_type}</span>}
            {league?.status && <span className="badge">{league.status.replace('_', ' ')}</span>}
            {league?.nfl_state?.week && (
              <span className="badge">NFL Week {league.nfl_state.week}</span>
            )}
            {league?.total_rosters && <span className="badge">{league.total_rosters} Teams</span>}
          </div>
        </div>
      </div>

      <div className="controls topbar-controls">
        {standings.length > 0 && (
          <select
            className="my-team-select"
            value={myRosterId || ''}
            onChange={(e) => onChangeMyRosterId(e.target.value)}
            aria-label="Pin My Team"
            title="Pin your team to highlight it across Standings, Matchups, Tiers, Advisor, Playoffs, and Trade Calculator"
          >
            <option value="">My Team: None</option>
            {standings.map((t) => (
              <option key={t.roster_id} value={t.roster_id}>
                ★ {t.team_name}
              </option>
            ))}
          </select>
        )}
        {isSleeper && (
          <div className="scope-toggle" role="group" aria-label="Quick League Switcher">
            <button
              type="button"
              className={`tab ${leagueId === DEFAULT_LEAGUE_ID ? 'active' : ''}`}
              onClick={() => {
                onSelectLeagueId(DEFAULT_LEAGUE_ID);
                onToast('Switched to Redraft');
              }}
            >
              Redraft
            </button>
            <button
              type="button"
              className={`tab ${leagueId === dynastyLeagueId ? 'active' : ''}`}
              onClick={() => {
                onSelectLeagueId(dynastyLeagueId);
                onToast('Switched to Dynasty');
              }}
            >
              Dynasty
            </button>
          </div>
        )}
        {isSleeper && seasonsData?.seasons?.length > 1 && (
          <select
            value={leagueId}
            onChange={(e) => onSelectLeagueId(e.target.value)}
            aria-label="Select Season"
          >
            {seasonsData.seasons.map((s) => (
              <option key={s.league_id} value={s.league_id}>
                {s.season} Season
              </option>
            ))}
          </select>
        )}

        <button
          type="button"
          className="btn btn-secondary cmd-k-trigger"
          onClick={onOpenCmdPalette}
          title="Quick Search (⌘K or Ctrl+K)"
          aria-label="Quick Search"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <span className="cmd-k-label">Search</span>
          <kbd className="cmd-kbd">⌘K</kbd>
        </button>

        <div className="league-menu-wrap" ref={leagueMenuRef}>
          <button
            type="button"
            className={`btn btn-secondary league-menu-btn ${leagueMenuOpen ? 'open' : ''}`}
            onClick={() => setLeagueMenuOpen((prev) => !prev)}
            aria-expanded={leagueMenuOpen}
            aria-haspopup="menu"
            title="Switch fantasy platform or look up Sleeper leagues"
          >
            <span>Switch League</span>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m6 9 6 6 6-6" />
            </svg>
          </button>
          {leagueMenuOpen && (
            <div className="league-popover" role="menu">
              <div className="league-popover-section">
                <label htmlFor="topbar-source-select" className="league-popover-label">
                  Platform / Archive
                </label>
                <select
                  id="topbar-source-select"
                  value={source}
                  onChange={(e) => {
                    onChangeSource(e.target.value);
                    setLeagueMenuOpen(false);
                  }}
                  aria-label="Select Fantasy Source"
                >
                  {FANTASY_SOURCES.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>
              {isSleeper && (
                <button
                  type="button"
                  className="btn league-popover-action"
                  onClick={() => {
                    setLeagueMenuOpen(false);
                    onOpenSleeperLookup();
                  }}
                >
                  Find My Sleeper Leagues
                </button>
              )}
              <button
                type="button"
                className="btn btn-secondary league-popover-action"
                onClick={() => {
                  setLeagueMenuOpen(false);
                  onCopyShareLink();
                }}
              >
                Copy Shareable Link
              </button>
              {!isHomeView && (
                <button
                  type="button"
                  className="btn btn-secondary league-popover-action"
                  onClick={() => {
                    setLeagueMenuOpen(false);
                    onGoHome();
                  }}
                >
                  Back to Default League
                </button>
              )}
            </div>
          )}
        </div>

        <div className="topbar-icon-group">
          <button
            className="btn btn-secondary btn-icon"
            type="button"
            onClick={onForceRefresh}
            disabled={loading || matchupsLoading || !hasActiveLeague}
            aria-label="Refresh live data"
            title="Refresh live data"
          >
            <svg
              className={loading || matchupsLoading ? 'spin-icon' : ''}
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
              <path d="M3 3v5h5" />
              <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
              <path d="M16 16h5v5" />
            </svg>
          </button>
          <button
            className={`btn btn-compact-faq ${activeTab === 'faq' ? '' : 'btn-secondary'}`}
            type="button"
            onClick={onToggleFaq}
            aria-label="FAQ and Metric Glossary"
            title="FAQ & Metric Glossary"
          >
            FAQ
          </button>
          <button
            className="btn btn-secondary btn-icon"
            type="button"
            onClick={onToggleTheme}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
          >
            {theme === 'dark' ? (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2" />
                <path d="M12 20v2" />
                <path d="m4.93 4.93 1.41 1.41" />
                <path d="m17.66 17.66 1.41 1.41" />
                <path d="M2 12h2" />
                <path d="M20 12h2" />
                <path d="m6.34 17.66-1.41 1.41" />
                <path d="m19.07 4.93-1.41 1.41" />
              </svg>
            ) : (
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
              </svg>
            )}
          </button>
        </div>
      </div>
    </header>
  );
}

export function PrimaryNav({
  visibleHubs,
  currentHubId,
  activeHub,
  activeTab,
  onSelectHub,
  onSelectTab,
}) {
  return (
    <nav className="nav-grouped" aria-label="Primary Navigation">
      <div className="nav-hub-bar" role="tablist">
        {visibleHubs.map((hub) => {
          const isSelected = currentHubId === hub.id;
          return (
            <button
              key={hub.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              className={`nav-hub-btn ${isSelected ? 'active' : ''}`}
              onClick={() => onSelectHub(hub)}
            >
              <HubIcon id={hub.id} />
              <span>{hub.label}</span>
            </button>
          );
        })}
      </div>
      {activeTab !== 'faq' && activeHub && activeHub.tabs.length > 0 && (
        <div className="nav-sub-bar" role="tablist" aria-label={`${activeHub.label} views`}>
          {activeHub.tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              className={`nav-sub-pill ${activeTab === tab.id ? 'active' : ''}`}
              onClick={() => onSelectTab(activeHub.id, tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}
    </nav>
  );
}

export function MobileBottomNav({ visibleHubs, currentHubId, onSelectHub }) {
  return (
    <nav className="mobile-bottom-nav" aria-label="Mobile Navigation">
      {visibleHubs.map((hub) => {
        const isSelected = currentHubId === hub.id;
        return (
          <button
            key={hub.id}
            type="button"
            className={`mobile-bottom-btn ${isSelected ? 'active' : ''}`}
            aria-current={isSelected ? 'page' : undefined}
            onClick={() => onSelectHub(hub)}
          >
            <HubIcon id={hub.id} />
            <span>{hub.shortLabel || hub.label}</span>
          </button>
        );
      })}
    </nav>
  );
}
