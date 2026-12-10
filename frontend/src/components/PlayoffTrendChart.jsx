import React, { useState } from 'react';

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
  const [hoveredPoint, setHoveredPoint] = useState(null);
  const [hoveredRosterId, setHoveredRosterId] = useState(null);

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

  const activeRosterId = hoveredPoint?.rosterId ?? hoveredRosterId;

  // Compute percentage coordinates inside the responsive SVG container for the floating popup
  const tooltipStyle = hoveredPoint
    ? {
        left: `${(hoveredPoint.x / width) * 100}%`,
        top: `${(hoveredPoint.y / height) * 100}%`,
      }
    : null;
  const flipX = hoveredPoint ? hoveredPoint.x > width * 0.72 : false;
  const flipY = hoveredPoint ? hoveredPoint.y < height * 0.32 : false;

  return (
    <div className="trend-chart-wrap">
      <div
        className="trend-svg-stage"
        onMouseLeave={() => {
          setHoveredPoint(null);
          setHoveredRosterId(null);
        }}
        onClick={(e) => {
          if (e.target.tagName === 'svg') {
            setHoveredPoint(null);
            setHoveredRosterId(null);
          }
        }}
      >
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="trend-svg"
          role="img"
          aria-label="Playoff odds trend chart"
        >
          {[0, 25, 50, 75, 100].map((tick) => {
            const y = yForPct(tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke="var(--border)"
                  strokeDasharray="3 3"
                />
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
              fill={hoveredPoint?.weekKey === wk.key ? 'var(--text)' : 'var(--muted)'}
              fontWeight={hoveredPoint?.weekKey === wk.key ? '700' : '400'}
              fontSize="10"
            >
              {wk.label}
            </text>
          ))}

          {hoveredPoint && (
            <line
              x1={hoveredPoint.x}
              y1={padTop}
              x2={hoveredPoint.x}
              y2={height - padBottom}
              stroke="var(--muted)"
              strokeOpacity="0.4"
              strokeDasharray="3 3"
            />
          )}

          {teams.map((team, tIdx) => {
            const color = LINE_COLORS[tIdx % LINE_COLORS.length];
            const points = weekKeys
              .map((wk, idx) => {
                const entry = team.byWeek[wk.key];
                if (entry?.playoff_pct == null) return null;
                return {
                  x: xForIdx(idx),
                  y: yForPct(entry.playoff_pct),
                  pct: entry.playoff_pct,
                  weekKey: wk.key,
                  weekLabel: wk.label,
                  wins: entry.wins,
                  losses: entry.losses,
                  ties: entry.ties,
                  rank: entry.rank,
                };
              })
              .filter(Boolean);

            if (!points.length) return null;
            const polyline = points.map((p) => `${p.x},${p.y}`).join(' ');
            const isDimmed = activeRosterId != null && activeRosterId !== team.roster_id;
            const isFocused = activeRosterId === team.roster_id;

            return (
              <g
                key={team.roster_id}
                style={{
                  opacity: isDimmed ? 0.18 : 1,
                  transition: 'opacity 0.15s ease',
                }}
              >
                {points.length > 1 && (
                  <polyline
                    fill="none"
                    stroke={color}
                    strokeWidth={isFocused ? '3.2' : '2.2'}
                    points={polyline}
                  />
                )}
                {points.map((p) => {
                  const isPointHovered =
                    hoveredPoint?.rosterId === team.roster_id &&
                    hoveredPoint?.weekKey === p.weekKey;
                  return (
                    <g key={p.weekKey} className="trend-point-group">
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r={isPointHovered ? '6' : isFocused ? '4.2' : '3.5'}
                        fill={color}
                        stroke={isPointHovered ? 'var(--bg)' : 'none'}
                        strokeWidth={isPointHovered ? '2' : '0'}
                      />
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r="13"
                        fill="transparent"
                        className="trend-hit-target"
                        onMouseEnter={() =>
                          setHoveredPoint({
                            rosterId: team.roster_id,
                            teamName: team.team_name,
                            color,
                            x: p.x,
                            y: p.y,
                            pct: p.pct,
                            weekKey: p.weekKey,
                            weekLabel: p.weekLabel,
                            wins: p.wins,
                            losses: p.losses,
                            ties: p.ties,
                            rank: p.rank,
                          })
                        }
                        onClick={(e) => {
                          e.stopPropagation();
                          setHoveredPoint((prev) =>
                            prev?.rosterId === team.roster_id && prev?.weekKey === p.weekKey
                              ? null
                              : {
                                  rosterId: team.roster_id,
                                  teamName: team.team_name,
                                  color,
                                  x: p.x,
                                  y: p.y,
                                  pct: p.pct,
                                  weekKey: p.weekKey,
                                  weekLabel: p.weekLabel,
                                  wins: p.wins,
                                  losses: p.losses,
                                  ties: p.ties,
                                  rank: p.rank,
                                }
                          );
                        }}
                        onMouseLeave={() => setHoveredPoint(null)}
                      />
                    </g>
                  );
                })}
              </g>
            );
          })}
        </svg>

        {hoveredPoint && tooltipStyle && (
          <div
            className={`trend-tooltip ${flipX ? 'flip-x' : ''} ${flipY ? 'flip-y' : ''}`}
            style={tooltipStyle}
            role="tooltip"
          >
            <div className="trend-tooltip-head">
              <i className="legend-dot" style={{ background: hoveredPoint.color }} />
              <strong>{hoveredPoint.teamName}</strong>
            </div>
            <div className="trend-tooltip-body">
              <span>{hoveredPoint.weekLabel} Playoff Odds</span>
              <strong>{hoveredPoint.pct.toFixed(1)}%</strong>
            </div>
            {hoveredPoint.wins != null && hoveredPoint.losses != null && (
              <div className="trend-tooltip-meta">
                Record: {hoveredPoint.wins}-{hoveredPoint.losses}
                {hoveredPoint.ties > 0 ? `-${hoveredPoint.ties}` : ''}
                {hoveredPoint.rank != null ? ` · #${hoveredPoint.rank}` : ''}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="trend-legend">
        {teams.map((team, idx) => {
          const isFocused = activeRosterId === team.roster_id;
          const isDimmed = activeRosterId != null && !isFocused;
          return (
            <button
              type="button"
              className={`trend-legend-item trend-legend-btn ${isFocused ? 'active' : ''}`}
              style={{ opacity: isDimmed ? 0.45 : 1 }}
              key={team.roster_id}
              onMouseEnter={() => setHoveredRosterId(team.roster_id)}
              onMouseLeave={() => setHoveredRosterId(null)}
              onClick={() =>
                setHoveredRosterId((prev) => (prev === team.roster_id ? null : team.roster_id))
              }
            >
              <i className="legend-dot" style={{ background: LINE_COLORS[idx % LINE_COLORS.length] }} />
              {team.team_name}
            </button>
          );
        })}
      </div>
    </div>
  );
}
