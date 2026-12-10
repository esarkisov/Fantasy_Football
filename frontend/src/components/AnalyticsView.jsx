import React, { useMemo, useState } from 'react';
import { InfoTip } from './SharedUI.jsx';

function ScoringQuadrantChart({ teams, onSelectTeam }) {
  const [hoveredId, setHoveredId] = useState(null);

  const chartModel = useMemo(() => {
    const valid = teams.filter((t) => Number.isFinite(t.pf) && Number.isFinite(t.pa) && (t.pf > 0 || t.pa > 0));
    if (valid.length < 2) return null;

    const pfs = valid.map((t) => t.pf);
    const pas = valid.map((t) => t.pa);
    const avgPf = pfs.reduce((a, b) => a + b, 0) / pfs.length;
    const avgPa = pas.reduce((a, b) => a + b, 0) / pas.length;

    const pfSpan = Math.max(40, Math.max(...pfs) - Math.min(...pfs));
    const paSpan = Math.max(40, Math.max(...pas) - Math.min(...pas));
    const minPf = Math.min(...pfs) - pfSpan * 0.14;
    const maxPf = Math.max(...pfs) + pfSpan * 0.14;
    const minPa = Math.min(...pas) - paSpan * 0.16;
    const maxPa = Math.max(...pas) + paSpan * 0.16;

    const width = 760;
    const height = 380;
    const pad = { top: 28, right: 28, bottom: 44, left: 60 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const scaleX = (pf) => pad.left + ((pf - minPf) / (maxPf - minPf)) * plotW;
    const scaleY = (pa) => pad.top + plotH - ((pa - minPa) / (maxPa - minPa)) * plotH;

    return {
      width,
      height,
      pad,
      plotW,
      plotH,
      avgPf,
      avgPa,
      avgX: scaleX(avgPf),
      avgY: scaleY(avgPa),
      points: valid.map((t) => ({
        ...t,
        cx: scaleX(t.pf),
        cy: scaleY(t.pa),
      })),
    };
  }, [teams]);

  if (!chartModel) return null;

  const activeTeam = chartModel.points.find((p) => p.roster_id === hoveredId) || null;
  const { width, height, pad, plotW, plotH, avgX, avgY, avgPf, avgPa } = chartModel;

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2>
            Scoring vs. Schedule Quadrant (PF vs. PA){' '}
            <InfoTip
              label="About PF vs. PA Quadrant"
              text="Plots each team's Points For (horizontal) against Points Against (vertical) with dashed league-average crosshairs. Hover any dot for details or click to open that team's profile."
            />
          </h2>
          <div className="manager-name">
            League Avg: {avgPf.toFixed(1)} PF · {avgPa.toFixed(1)} PA · Click any dot to inspect roster
          </div>
        </div>
        {activeTeam && (
          <div className="badges" style={{ marginTop: 0 }}>
            <span className="badge badge-accent">{activeTeam.team_name}</span>
            <span className="badge">
              {activeTeam.actual_wins}-{activeTeam.actual_losses}
              {activeTeam.actual_ties > 0 ? `-${activeTeam.actual_ties}` : ''}
            </span>
            <span className="badge">{activeTeam.pf.toFixed(1)} PF</span>
            <span className="badge">{activeTeam.pa.toFixed(1)} PA</span>
            <span className="badge">
              Luck {activeTeam.luck_wins >= 0 ? `+${activeTeam.luck_wins.toFixed(2)}` : activeTeam.luck_wins.toFixed(2)}
            </span>
          </div>
        )}
      </div>

      <div className="quadrant-chart-wrap">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="quadrant-svg"
          role="img"
          aria-label="Points For versus Points Against quadrant scatter plot"
        >
          {/* Plot border */}
          <rect
            x={pad.left}
            y={pad.top}
            width={plotW}
            height={plotH}
            rx="8"
            className="quadrant-bg"
          />

          {/* Quadrant labels */}
          <text x={pad.left + 12} y={pad.top + 20} className="quadrant-label quadrant-label-bad">
            REBUILDING (Low PF · Hard PA)
          </text>
          <text
            x={pad.left + plotW - 12}
            y={pad.top + 20}
            textAnchor="end"
            className="quadrant-label quadrant-label-cursed"
          >
            CURSED (High PF · Hard PA)
          </text>
          <text
            x={pad.left + 12}
            y={pad.top + plotH - 12}
            className="quadrant-label quadrant-label-lucky"
          >
            LUCKY (Low PF · Easy PA)
          </text>
          <text
            x={pad.left + plotW - 12}
            y={pad.top + plotH - 12}
            textAnchor="end"
            className="quadrant-label quadrant-label-good"
          >
            JUGGERNAUTS (High PF · Easy PA)
          </text>

          {/* League average crosshairs */}
          <line x1={avgX} y1={pad.top} x2={avgX} y2={pad.top + plotH} className="quadrant-avg-line" />
          <line x1={pad.left} y1={avgY} x2={pad.left + plotW} y2={avgY} className="quadrant-avg-line" />

          {/* Axis labels */}
          <text
            x={pad.left + plotW / 2}
            y={height - 10}
            textAnchor="middle"
            className="quadrant-axis-label"
          >
            Points For (PF) →
          </text>
          <text
            x={16}
            y={pad.top + plotH / 2}
            textAnchor="middle"
            transform={`rotate(-90 16 ${pad.top + plotH / 2})`}
            className="quadrant-axis-label"
          >
            Points Against (PA) →
          </text>

          {/* Team dots */}
          {chartModel.points.map((pt) => {
            const isHovered = hoveredId === pt.roster_id;
            const dotClass =
              pt.luck_wins >= 0.75
                ? 'quadrant-dot-pos'
                : pt.luck_wins <= -0.75
                ? 'quadrant-dot-neg'
                : 'quadrant-dot-neutral';
            const shortLabel =
              (pt.display_name || pt.team_name || '').length > 14
                ? `${(pt.display_name || pt.team_name).slice(0, 13)}…`
                : pt.display_name || pt.team_name;
            const anchorEnd = pt.cx > pad.left + plotW * 0.78;
            return (
              <g
                key={pt.roster_id}
                className="quadrant-point"
                onMouseEnter={() => setHoveredId(pt.roster_id)}
                onMouseLeave={() => setHoveredId(null)}
                onClick={() => onSelectTeam(pt)}
              >
                <circle
                  cx={pt.cx}
                  cy={pt.cy}
                  r={isHovered ? 8.5 : 6.5}
                  className={`quadrant-dot ${dotClass} ${isHovered ? 'is-hovered' : ''}`}
                />
                <text
                  x={anchorEnd ? pt.cx - 10 : pt.cx + 10}
                  y={pt.cy + 4}
                  textAnchor={anchorEnd ? 'end' : 'start'}
                  className={`quadrant-point-label ${isHovered ? 'is-hovered' : ''}`}
                >
                  {shortLabel}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </section>
  );
}

export default function AnalyticsView({
  analyticsData,
  standings = [],
  loading,
  error,
  Avatar,
  onSelectTeam,
}) {
  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !analyticsData) {
    return <div className="card empty-state">Calculating coach efficiency and all-play luck...</div>;
  }
  if (!analyticsData?.teams?.length) {
    return <div className="card empty-state">No manager analytics available yet.</div>;
  }

  const byLuck = [...analyticsData.teams].sort((a, b) => b.luck_wins - a.luck_wins);
  const byEfficiency = [...analyticsData.teams].sort(
    (a, b) => b.coach_efficiency_pct - a.coach_efficiency_pct
  );

  const standingsByRid = new Map((standings || []).map((s) => [s.roster_id, s]));
  const quadrantTeams = analyticsData.teams.map((t) => {
    const st = standingsByRid.get(t.roster_id);
    return {
      ...t,
      pf: Number(st?.fpts ?? t.actual_points ?? 0),
      pa: Number(st?.fpts_against ?? 0),
    };
  });

  return (
    <div className="history-stack">
      <ScoringQuadrantChart teams={quadrantTeams} onSelectTeam={onSelectTeam} />

      <section className="card">
        <div className="card-header">
          <div>
            <h2>All-Play Record &amp; Luck Index</h2>
            <div className="manager-name">
              Compares actual wins against expected wins if every team played all opponents each week ({analyticsData.completed_weeks} completed weeks)
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Team</th>
                <th className="num">Actual</th>
                <th className="num">All-Play</th>
                <th className="num">
                  All-Play %
                  <InfoTip
                    label="About All-Play %"
                    text="Schedule-neutral win rate: percentage of all matchups you'd win if you played every team in the league each week (50% = average)."
                  />
                </th>
                <th className="num">
                  Exp. Wins
                  <InfoTip
                    label="About Expected Wins"
                    text="All-Play % multiplied by completed weeks — the number of wins your weekly scoring normally earns with an average schedule."
                  />
                </th>
                <th className="num">
                  Luck (+/-)
                  <InfoTip
                    label="About Luck Index"
                    text="Actual Wins minus Expected Wins. Positive (+) means favorable matchup timing; negative (−) means frequently running into weekly high-scorers."
                  />
                </th>
              </tr>
            </thead>
            <tbody>
              {byLuck.map((team) => (
                <tr key={team.roster_id}>
                  <td>
                    <span className={`rank-pill ${team.rank === 1 ? 'rank-1' : ''}`}>
                      {team.rank}
                    </span>
                  </td>
                  <td>
                    <div className="team-cell">
                      <Avatar src={team.avatar_url} name={team.team_name} />
                      <div>
                        <button
                          type="button"
                          className="player-link-btn"
                          onClick={() => onSelectTeam(team)}
                        >
                          {team.team_name}
                        </button>
                        <div className="manager-name">{team.display_name}</div>
                      </div>
                    </div>
                  </td>
                  <td className="num">
                    {team.actual_wins}-{team.actual_losses}
                    {team.actual_ties > 0 ? `-${team.actual_ties}` : ''}
                  </td>
                  <td className="num">
                    {team.all_play_wins}-{team.all_play_losses}
                    {team.all_play_ties > 0 ? `-${team.all_play_ties}` : ''}
                  </td>
                  <td className="num">{team.all_play_win_pct.toFixed(1)}%</td>
                  <td className="num">{team.expected_wins.toFixed(2)}</td>
                  <td className={`num ${team.luck_wins >= 0 ? 'positive' : 'negative'}`}>
                    {team.luck_wins >= 0 ? `+${team.luck_wins.toFixed(2)}` : team.luck_wins.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Coach Rating (Optimal Lineup Efficiency)</h2>
            <div className="manager-name">
              Actual starter points vs. maximum possible optimal lineup points
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Coach #</th>
                <th>Team</th>
                <th className="num">Actual PF</th>
                <th className="num">
                  Optimal Max PF
                  <InfoTip
                    label="About Optimal Max PF"
                    text="Highest total starter points you could have scored across completed weeks using the best legal lineup on your roster."
                  />
                </th>
                <th className="num">Bench Pts Left</th>
                <th className="num">
                  Efficiency
                  <InfoTip
                    label="About Coach Efficiency"
                    text="(Actual Starter PF ÷ Optimal Max PF) × 100. Green ≥ 88%, Blue 80%–87.9%, Red < 80%."
                  />
                </th>
              </tr>
            </thead>
            <tbody>
              {byEfficiency.map((team, idx) => (
                <tr key={team.roster_id}>
                  <td>
                    <span className={`rank-pill ${idx === 0 ? 'rank-1' : ''}`}>{idx + 1}</span>
                  </td>
                  <td>
                    <div className="team-cell">
                      <Avatar src={team.avatar_url} name={team.team_name} />
                      <div>
                        <button
                          type="button"
                          className="player-link-btn"
                          onClick={() => onSelectTeam(team)}
                        >
                          {team.team_name}
                        </button>
                        <div className="manager-name">{team.display_name}</div>
                      </div>
                    </div>
                  </td>
                  <td className="num">{team.actual_points.toFixed(2)}</td>
                  <td className="num">{team.optimal_points.toFixed(2)}</td>
                  <td className="num negative">-{team.bench_points_lost.toFixed(2)}</td>
                  <td className="num">
                    <span
                      className={`odds-pill ${
                        team.coach_efficiency_pct >= 88
                          ? 'odds-high'
                          : team.coach_efficiency_pct >= 80
                          ? 'odds-mid'
                          : 'odds-low'
                      }`}
                    >
                      {team.coach_efficiency_pct.toFixed(1)}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
