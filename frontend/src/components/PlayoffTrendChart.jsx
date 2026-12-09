import React from 'react';

const LINE_COLORS = [
  '#22c55e',
  '#38bdf8',
  '#facc15',
  '#f87171',
  '#a78bfa',
  '#fb923c',
  '#2dd4bf',
  '#f472b6',
  '#94a3b8',
  '#4ade80',
  '#60a5fa',
  '#eab308',
];

export default function PlayoffTrendChart({ weekKeys, teams }) {
  if (!weekKeys?.length || !teams?.length) return null;

  const width = 720;
  const height = 240;
  const padLeft = 42;
  const padRight = 20;
  const padTop = 16;
  const padBottom = 30;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const xForIdx = (idx) => {
    if (weekKeys.length === 1) return padLeft + plotW / 2;
    return padLeft + (idx / (weekKeys.length - 1)) * plotW;
  };
  const yForPct = (pct) => padTop + (1 - Math.max(0, Math.min(100, pct)) / 100) * plotH;

  return (
    <div className="trend-chart-wrap">
      <svg viewBox={`0 0 ${width} ${height}`} className="trend-svg" role="img" aria-label="Playoff odds trend chart">
        {[0, 25, 50, 75, 100].map((tick) => {
          const y = yForPct(tick);
          return (
            <g key={tick}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="var(--border)" strokeDasharray="3 3" />
              <text x={padLeft - 8} y={y + 4} textAnchor="end" fill="var(--muted)" fontSize="10">
                {tick}%
              </text>
            </g>
          );
        })}

        {weekKeys.map((wk, idx) => (
          <text
            key={wk.key}
            x={xForIdx(idx)}
            y={height - 8}
            textAnchor="middle"
            fill="var(--muted)"
            fontSize="10"
          >
            {wk.label}
          </text>
        ))}

        {teams.map((team, tIdx) => {
          const color = LINE_COLORS[tIdx % LINE_COLORS.length];
          const points = weekKeys
            .map((wk, idx) => {
              const entry = team.byWeek[wk.key];
              if (entry?.playoff_pct == null) return null;
              return { x: xForIdx(idx), y: yForPct(entry.playoff_pct), pct: entry.playoff_pct };
            })
            .filter(Boolean);

          if (!points.length) return null;
          const polyline = points.map((p) => `${p.x},${p.y}`).join(' ');

          return (
            <g key={team.roster_id}>
              {points.length > 1 && (
                <polyline fill="none" stroke={color} strokeWidth="2.2" points={polyline} />
              )}
              {points.map((p, idx) => (
                <circle key={idx} cx={p.x} cy={p.y} r="3.5" fill={color}>
                  <title>{`${team.team_name}: ${p.pct.toFixed(1)}%`}</title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>

      <div className="trend-legend">
        {teams.map((team, idx) => (
          <span className="trend-legend-item" key={team.roster_id}>
            <i className="legend-dot" style={{ background: LINE_COLORS[idx % LINE_COLORS.length] }} />
            {team.team_name}
          </span>
        ))}
      </div>
    </div>
  );
}
