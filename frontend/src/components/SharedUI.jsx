import React, { useEffect, useState } from 'react';

export function Avatar({ src, name, size = 'md' }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  const initials = (name || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('');

  const sizeClass = size === 'lg' ? 'avatar avatar-lg' : 'avatar';

  if (!src || failed) {
    return <span className={`${sizeClass} avatar-fallback`}>{initials || '?'}</span>;
  }

  return <img className={sizeClass} src={src} alt={name} onError={() => setFailed(true)} />;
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
