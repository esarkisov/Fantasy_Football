import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Avatar, PositionBadge, formatRecord } from './SharedUI.jsx';

export default function CommandPaletteModal({
  open,
  onClose,
  tabs,
  standings,
  topPlayersData,
  isSleeper,
  leagueId,
  theme,
  onNavigateTab,
  onSelectTeam,
  onSelectPlayer,
  onOpenCommish,
  onOpenRecap,
  onOpenSleeperLookup,
  onToggleTheme,
  onRefresh,
  onCopyLink,
  onSwitchRedraft,
  onSwitchDynasty,
}) {
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const [remoteState, setRemoteState] = useState({ query: '', results: [] });
  const [searchingPlayers, setSearchingPlayers] = useState(false);
  const inputRef = useRef(null);
  const listRef = useRef(null);

  useEffect(() => {
    if (open) {
      setQuery('');
      setActiveIndex(0);
      setRemoteState({ query: '', results: [] });
      setSearchingPlayers(false);
      window.setTimeout(() => {
        if (inputRef.current) inputRef.current.focus();
      }, 10);
    }
  }, [open]);

  // Live backend player search (works from any tab without visiting Top Players first)
  useEffect(() => {
    const trimmed = query.trim();
    if (!open || !isSleeper || trimmed.length < 2) {
      setRemoteState({ query: '', results: [] });
      setSearchingPlayers(false);
      return undefined;
    }
    const controller = new AbortController();
    const normQuery = trimmed.toLowerCase();
    setSearchingPlayers(true);
    const timer = window.setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: trimmed, limit: '10' });
        if (leagueId) params.set('league_id', leagueId);
        const res = await fetch(`/api/players/search?${params.toString()}`, {
          signal: controller.signal,
        });
        if (!res.ok) throw new Error('Search failed');
        const json = await res.json();
        if (!controller.signal.aborted) {
          setRemoteState({
            query: normQuery,
            results: Array.isArray(json.results) ? json.results : [],
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setRemoteState({ query: normQuery, results: [] });
        }
      } finally {
        if (!controller.signal.aborted) setSearchingPlayers(false);
      }
    }, 160);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, isSleeper, leagueId]);

  const allPlayers = useMemo(() => {
    const out = [];
    const seen = new Set();
    for (const grp of topPlayersData?.positions || []) {
      for (const p of grp.players || []) {
        if (!p.player_id || seen.has(p.player_id)) continue;
        seen.add(p.player_id);
        out.push({ ...p, position: p.position || grp.position });
      }
    }
    return out;
  }, [topPlayersData]);

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matches = (text) => !q || String(text || '').toLowerCase().includes(q);
    const result = [];

    // 1. Navigation tabs
    const navItems = [
      ...(tabs || []),
      { id: 'faq', label: 'FAQ & Metric Glossary', hubLabel: 'Help' },
    ];
    for (const tab of navItems) {
      if (matches(`${tab.label} ${tab.hubLabel || ''} ${tab.id}`)) {
        result.push({
          key: `tab-${tab.id}`,
          group: 'Navigation',
          title: tab.label,
          subtitle: tab.hubLabel || 'View',
          kind: 'tab',
          onSelect: () => {
            onNavigateTab(tab.id);
            onClose();
          },
        });
      }
    }

    // 2. Teams in active league
    for (const team of standings || []) {
      if (matches(`${team.team_name} ${team.display_name} ${team.username || ''}`)) {
        result.push({
          key: `team-${team.roster_id}`,
          group: 'Teams',
          title: team.team_name,
          subtitle: `#${team.rank} · ${formatRecord(team)} · ${team.display_name}`,
          avatarUrl: team.avatar_url,
          kind: 'team',
          onSelect: () => {
            onSelectTeam(team);
            onClose();
          },
        });
      }
    }

    // 3. Players (Sleeper-only since Player History endpoint is Sleeper-backed; filter strictly by q to avoid stale hits during debounce)
    if (isSleeper && q.length >= 2) {
      const hasFreshRemote = remoteState.query === q && remoteState.results.length > 0;
      const playerPool = hasFreshRemote ? remoteState.results : allPlayers;
      let playerCount = 0;
      for (const player of playerPool) {
        if (playerCount >= 10) break;
        const matched =
          hasFreshRemote ||
          matches(`${player.name} ${player.position} ${player.nfl_team || ''} ${player.owner_team || ''}`);
        if (matched) {
          playerCount += 1;
          result.push({
            key: `player-${player.player_id}`,
            group: 'Players',
            title: player.name,
            subtitle: `${player.nfl_team || 'FA'}${
              player.owner_team ? ` · ${player.owner_team}` : ''
            }${player.injury_status ? ` · ${player.injury_status}` : ''}${
              player.points != null ? ` · ${Number(player.points).toFixed(1)} pts` : ''
            }`,
            position: player.position,
            kind: 'player',
            onSelect: () => {
              onSelectPlayer(player);
              onClose();
            },
          });
        }
      }
    }

    // 4. Quick Actions
    const actions = [
      {
        key: 'act-commish',
        title: 'Ask The Commish',
        subtitle: 'Open the live league desk assistant',
        keywords: 'commish chat help lineup waiver roast',
        onSelect: () => {
          onClose();
          onOpenCommish();
        },
      },
      {
        key: 'act-recap',
        title: 'Open Tuesday Recap',
        subtitle: 'Weekly digest & group-chat summary',
        keywords: 'recap summary tuesday digest newsletter',
        onSelect: () => {
          onClose();
          onOpenRecap();
        },
      },
      ...(isSleeper
        ? [
            {
              key: 'act-lookup',
              title: 'Find My Sleeper Leagues',
              subtitle: 'Look up any Sleeper username & auto-pin your team',
              keywords: 'sleeper username find switch league',
              onSelect: () => {
                onClose();
                onOpenSleeperLookup();
              },
            },
            {
              key: 'act-redraft',
              title: 'Switch to Redraft League',
              subtitle: 'Open default Sleeper Redraft league',
              keywords: 'redraft switch league home',
              onSelect: () => {
                onClose();
                onSwitchRedraft();
              },
            },
            {
              key: 'act-dynasty',
              title: 'Switch to Dynasty League',
              subtitle: 'Open default Sleeper Dynasty league',
              keywords: 'dynasty switch league',
              onSelect: () => {
                onClose();
                onSwitchDynasty();
              },
            },
          ]
        : []),
      {
        key: 'act-theme',
        title: `Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Mode`,
        subtitle: 'Toggle dashboard appearance',
        keywords: 'theme dark light mode color appearance',
        onSelect: () => {
          onClose();
          onToggleTheme();
        },
      },
      {
        key: 'act-copy-link',
        title: 'Copy Shareable Link',
        subtitle: 'Copy direct URL for this league, season, and active tab',
        keywords: 'copy share link url bookmark',
        onSelect: () => {
          onClose();
          if (onCopyLink) onCopyLink();
        },
      },
      {
        key: 'act-refresh',
        title: 'Refresh Live Data',
        subtitle: 'Force-fetch latest scores, standings, and projections',
        keywords: 'refresh reload sync live update',
        onSelect: () => {
          onClose();
          onRefresh();
        },
      },
    ];

    for (const act of actions) {
      if (matches(`${act.title} ${act.subtitle} ${act.keywords}`)) {
        result.push({
          ...act,
          group: 'Quick Actions',
          kind: 'action',
        });
      }
    }

    return result;
  }, [
    query,
    tabs,
    standings,
    allPlayers,
    remoteState,
    isSleeper,
    theme,
    onNavigateTab,
    onSelectTeam,
    onSelectPlayer,
    onOpenCommish,
    onOpenRecap,
    onOpenSleeperLookup,
    onToggleTheme,
    onRefresh,
    onCopyLink,
    onSwitchRedraft,
    onSwitchDynasty,
    onClose,
  ]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActiveIndex((prev) => (items.length ? (prev + 1) % items.length : 0));
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActiveIndex((prev) =>
          items.length ? (prev - 1 + items.length) % items.length : 0
        );
      } else if (e.key === 'Enter') {
        const picked = items[activeIndex];
        if (picked) {
          e.preventDefault();
          picked.onSelect();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, items, activeIndex, onClose]);

  useEffect(() => {
    if (!listRef.current) return;
    const el = listRef.current.querySelector(`[data-cmd-idx="${activeIndex}"]`);
    if (el) {
      el.scrollIntoView({ block: 'nearest' });
    }
  }, [activeIndex]);

  if (!open) return null;

  const grouped = [];
  let runningIdx = 0;
  for (const item of items) {
    const last = grouped[grouped.length - 1];
    const entry = { ...item, flatIdx: runningIdx++ };
    if (!last || last.group !== item.group) {
      grouped.push({ group: item.group, items: [entry] });
    } else {
      last.items.push(entry);
    }
  }

  return (
    <div
      className="modal-backdrop cmd-palette-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="cmd-palette-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="Quick Search"
      >
        <div className="cmd-palette-input-row">
          <svg
            className="cmd-palette-search-icon"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            className="cmd-palette-input"
            placeholder="Jump to a tab, team, player, or action..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search tabs, teams, players, and actions"
          />
          <kbd className="cmd-kbd">ESC</kbd>
        </div>

        <div className="cmd-palette-list" ref={listRef} role="listbox">
          {grouped.length === 0 ? (
            <div className="cmd-palette-empty">
              No matches for "{query}". Try a tab name, manager, or action.
            </div>
          ) : (
            grouped.map((section) => (
              <div className="cmd-palette-group" key={section.group}>
                <div className="cmd-palette-group-label">{section.group}</div>
                {section.items.map((item) => {
                  const isActive = item.flatIdx === activeIndex;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      role="option"
                      aria-selected={isActive}
                      data-cmd-idx={item.flatIdx}
                      className={`cmd-palette-item ${isActive ? 'active' : ''}`}
                      onMouseEnter={() => setActiveIndex(item.flatIdx)}
                      onClick={item.onSelect}
                    >
                      <div className="cmd-palette-item-left">
                        {item.kind === 'team' ? (
                          <Avatar src={item.avatarUrl} name={item.title} />
                        ) : item.kind === 'player' ? (
                          <PositionBadge position={item.position} />
                        ) : (
                          <span className={`cmd-palette-dot cmd-dot-${item.kind}`} />
                        )}
                        <div className="cmd-palette-item-text">
                          <div className="cmd-palette-item-title">{item.title}</div>
                          {item.subtitle && (
                            <div className="cmd-palette-item-sub">{item.subtitle}</div>
                          )}
                        </div>
                      </div>
                      <span className="cmd-palette-enter">{isActive ? '↵' : ''}</span>
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        <div className="cmd-palette-footer">
          <span>
            <kbd className="cmd-kbd">↑</kbd> <kbd className="cmd-kbd">↓</kbd> Navigate
          </span>
          <span>
            <kbd className="cmd-kbd">↵</kbd> Open
          </span>
          {searchingPlayers ? (
            <span className="cmd-palette-hint">Searching NFL players...</span>
          ) : isSleeper ? (
            <span className="cmd-palette-hint">Type 2+ chars to search any NFL player</span>
          ) : (
            <span className="cmd-palette-hint">Search tabs, teams, or actions</span>
          )}
        </div>
      </div>
    </div>
  );
}
