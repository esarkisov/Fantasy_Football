import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

export function InfoTip({ text, label = 'More info' }) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState(null);
  const btnRef = useRef(null);

  function updatePosition() {
    const el = btnRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const tooltipWidth = 260;
    const margin = 12;
    let left = rect.left + rect.width / 2 - tooltipWidth / 2;
    left = Math.max(margin, Math.min(window.innerWidth - tooltipWidth - margin, left));
    const showAbove = rect.bottom + 130 > window.innerHeight && rect.top > 130;
    const top = showAbove ? rect.top - 8 : rect.bottom + 8;
    setCoords({ left, top, showAbove });
  }

  useEffect(() => {
    if (!open) return;
    updatePosition();
    function handleOutside(e) {
      if (btnRef.current && !btnRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    function handleKey(e) {
      if (e.key === 'Escape') setOpen(false);
    }
    function handleScroll() {
      setOpen(false);
    }
    window.addEventListener('mousedown', handleOutside);
    window.addEventListener('keydown', handleKey);
    window.addEventListener('scroll', handleScroll, true);
    return () => {
      window.removeEventListener('mousedown', handleOutside);
      window.removeEventListener('keydown', handleKey);
      window.removeEventListener('scroll', handleScroll, true);
    };
  }, [open]);

  return (
    <span
      className="info-tip-wrap"
      onMouseEnter={() => {
        updatePosition();
        setOpen(true);
      }}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        ref={btnRef}
        type="button"
        className="info-tip-btn"
        aria-label={label}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation();
          updatePosition();
          setOpen((prev) => !prev);
        }}
        onFocus={() => {
          updatePosition();
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
      >
        ?
      </button>
      {open &&
        coords &&
        createPortal(
          <div
            className={`info-tip-popover ${coords.showAbove ? 'above' : ''}`}
            role="tooltip"
            style={{ left: coords.left, top: coords.top }}
          >
            {text}
          </div>,
          document.body
        )}
    </span>
  );
}

export function Avatar({ src, name, size = 'md' }) {
  const safeSrc =
    typeof src === 'string' && src.startsWith('http://')
      ? `https://${src.slice(7)}`
      : src;
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [safeSrc]);

  const initials = (name || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('');

  const sizeClass = size === 'lg' ? 'avatar avatar-lg' : 'avatar';

  if (!safeSrc || failed) {
    return <span className={`${sizeClass} avatar-fallback`}>{initials || '?'}</span>;
  }

  return <img className={sizeClass} src={safeSrc} alt={name} onError={() => setFailed(true)} />;
}

const POS_CLASS_MAP = {
  QB: 'pos-qb',
  RB: 'pos-rb',
  WR: 'pos-wr',
  TE: 'pos-te',
  K: 'pos-k',
  DEF: 'pos-def',
  DST: 'pos-def',
  FLEX: 'pos-flex',
  SUPER_FLEX: 'pos-flex',
  PICK: 'pos-pick',
};

export function PositionBadge({ position, className = '' }) {
  const pos = (position || '').toUpperCase();
  if (!pos) return null;
  const tone = POS_CLASS_MAP[pos] || 'pos-other';
  return <span className={`pos-badge ${tone} ${className}`.trim()}>{pos}</span>;
}

export function getPlayerHeadshotUrl(playerId, position, nflTeam) {
  const pid = playerId != null ? String(playerId).trim() : '';
  const pos = (position || '').toUpperCase();
  if (pos === 'DEF' || pos === 'DST') {
    const teamCode = (nflTeam || pid || '').toLowerCase();
    if (/^[a-z]{2,3}$/.test(teamCode)) {
      return `https://sleepercdn.com/images/team_logos/nfl/${teamCode}.png`;
    }
    return null;
  }
  if (/^\d+$/.test(pid)) {
    return `https://sleepercdn.com/content/nfl/players/thumb/${pid}.jpg`;
  }
  return null;
}

export function PlayerAvatar({ playerId, name, position, nflTeam, size = 'sm' }) {
  const src = getPlayerHeadshotUrl(playerId, position, nflTeam);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  const pos = (position || '').toUpperCase();
  const tone = POS_CLASS_MAP[pos] || 'pos-other';
  const initials = (name || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');

  if (!src || failed) {
    return (
      <span className={`player-avatar player-avatar-${size} player-avatar-fallback ${tone}`}>
        {initials || pos || '?'}
      </span>
    );
  }

  return (
    <img
      className={`player-avatar player-avatar-${size} ${pos === 'DEF' ? 'player-avatar-logo' : ''}`}
      src={src}
      alt={name || 'Player'}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

export function formatRecord(team) {
  return team.ties > 0
    ? `${team.wins}-${team.losses}-${team.ties}`
    : `${team.wins}-${team.losses}`;
}

export function winPct(team) {
  const games = team.wins + team.losses + team.ties;
  if (games === 0) return '0.0%';
  return `${(((team.wins + team.ties * 0.5) / games) * 100).toFixed(1)}%`;
}

export function SkeletonCard({ title = 'Loading...', rows = 6 }) {
  return (
    <section className="card skeleton-card" aria-busy="true" aria-label={title}>
      <div className="skeleton-header">
        <div className="skeleton-line skeleton-title" />
        <div className="skeleton-line skeleton-sub" />
      </div>
      <div className="skeleton-rows">
        {Array.from({ length: rows }, (_, idx) => (
          <div className="skeleton-row" key={idx}>
            <div className="skeleton-avatar" />
            <div className="skeleton-line skeleton-name" />
            <div className="skeleton-line skeleton-stat" />
            <div className="skeleton-line skeleton-stat short" />
          </div>
        ))}
      </div>
    </section>
  );
}
