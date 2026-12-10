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
