import React, { useMemo, useState } from 'react';
import { InfoTip, SkeletonCard } from './SharedUI.jsx';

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
            <button
              type="button"
              className="badge badge-accent"
              style={{ cursor: 'pointer', border: '1px solid var(--accent)' }}
              onClick={() => onSelectTeam(activeTeam)}
            >
              {activeTeam.team_name} →
            </button>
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
            const rawLabel = pt.display_name || pt.team_name || '';
            const shortLabel =
              rawLabel.length > 18 ? `${rawLabel.slice(0, 17)}…` : rawLabel;
            const anchorEnd = pt.cx > pad.left + plotW * 0.78;
            return (
              <g
                key={pt.roster_id}
                className="quadrant-point"
                onMouseEnter={() => setHoveredId(pt.roster_id)}
                onMouseLeave={() => setHoveredId(null)}
                onClick={() => {
                  if (window.matchMedia && window.matchMedia('(hover: none)').matches) {
                    if (hoveredId === pt.roster_id) onSelectTeam(pt);
                    else setHoveredId(pt.roster_id);
                  } else {
                    onSelectTeam(pt);
                  }
                }}
              >
                <circle cx={pt.cx} cy={pt.cy} r={14} fill="transparent" />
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
  const [sectionFilter, setSectionFilter] = useState('all');
  const [posDisplayMode, setPosDisplayMode] = useState('delta');

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !analyticsData) {
    return <SkeletonCard title="Calculating manager analytics..." rows={7} />;
  }
  if (!analyticsData?.teams?.length) {
    return <div className="card empty-state">No manager analytics available yet.</div>;
  }

  const byLuck = [...analyticsData.teams].sort((a, b) => b.luck_wins - a.luck_wins);
  const byEfficiency = [...analyticsData.teams].sort(
    (a, b) => b.coach_efficiency_pct - a.coach_efficiency_pct
  );
  const powerRankings = analyticsData.power_rankings || [];
  const positionalAdv = analyticsData.positional_advantage || null;
  const consistency = analyticsData.consistency || null;
  const remainingSos = analyticsData.remaining_sos || null;

  const standingsByRid = new Map((standings || []).map((s) => [s.roster_id, s]));
  const quadrantTeams = analyticsData.teams.map((t) => {
    const st = standingsByRid.get(t.roster_id);
    return {
      ...t,
      pf: Number(st?.fpts ?? t.actual_points ?? 0),
      pa: Number(st?.fpts_against ?? 0),
    };
  });

  const showSection = (id) => sectionFilter === 'all' || sectionFilter === id;

  return (
    <div className="history-stack">
      <div className="position-filters" style={{ marginBottom: 4 }}>
        {[
          { id: 'all', label: 'All Analytics' },
          { id: 'power', label: 'Power Rankings' },
          ...(remainingSos?.available ? [{ id: 'sos', label: 'Must-Win & SOS' }] : []),
          ...(positionalAdv?.available ? [{ id: 'positions', label: 'Positional & Trades' }] : []),
          ...(consistency?.available ? [{ id: 'consistency', label: 'Consistency & Volatility' }] : []),
          { id: 'luck', label: 'Quadrant, Luck & Coach' },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            className={`badge filter-pill ${sectionFilter === item.id ? 'active' : ''}`}
            onClick={() => setSectionFilter(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {showSection('power') && powerRankings.length > 0 && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                True Power Rankings{' '}
                <InfoTip
                  label="About True Power Rankings"
                  text="0–100 composite score blending Season All-Play Win % (40%), Last-3-Week Form PPG (30%), Season PPG (20%), and Actual Win % (10%). Week-over-week movement compares against the prior week."
                />
              </h2>
              <div className="manager-name">
                Composite momentum &amp; strength index ({analyticsData.completed_weeks} completed weeks)
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Power #</th>
                  <th>Team</th>
                  <th className="num">Power Score</th>
                  <th className="num">
                    vs. Standings
                    <InfoTip
                      label="About vs. Standings"
                      text="Difference between Actual Standings Rank and True Power Rank. Positive (+2) means stronger than their record; negative (−2) means overperforming their roster."
                    />
                  </th>
                  <th className="num">All-Play %</th>
                  <th className="num">Season PPG</th>
                  <th className="num">
                    Last 3 Wks
                    <InfoTip
                      label="About Recent Form"
                      text="Average points scored over the last 3 completed weeks, with trend vs. season average."
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                {powerRankings.map((team) => (
                  <tr key={team.roster_id}>
                    <td>
                      <span className={`rank-pill ${team.power_rank === 1 ? 'rank-1' : ''}`}>
                        {team.power_rank}
                      </span>
                      {team.rank_delta !== 0 && (
                        <span
                          className={`manager-name ${team.rank_delta > 0 ? 'positive' : 'negative'}`}
                          style={{ marginLeft: 6, fontWeight: 700 }}
                          title={`Last week: #${team.prev_power_rank}`}
                        >
                          {team.rank_delta > 0 ? `▲${team.rank_delta}` : `▼${Math.abs(team.rank_delta)}`}
                        </span>
                      )}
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
                          <div className="manager-name">
                            {team.display_name} · {team.wins}-{team.losses}
                            {team.ties > 0 ? `-${team.ties}` : ''}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="num">
                      <div className="power-score-cell">
                        <span className="power-score-val">{team.power_score.toFixed(1)}</span>
                        <div className="power-bar-track">
                          <div
                            className="power-bar-fill"
                            style={{ width: `${Math.max(4, Math.min(100, team.power_score))}%` }}
                          />
                        </div>
                      </div>
                    </td>
                    <td className="num">
                      <span
                        className={
                          team.rank_vs_standings > 0
                            ? 'positive'
                            : team.rank_vs_standings < 0
                            ? 'negative'
                            : 'manager-name'
                        }
                        style={{ fontWeight: 600 }}
                      >
                        #{team.standings_rank}{' '}
                        {team.rank_vs_standings > 0
                          ? `(+${team.rank_vs_standings})`
                          : team.rank_vs_standings < 0
                          ? `(${team.rank_vs_standings})`
                          : '(—)'}
                      </span>
                    </td>
                    <td className="num">{team.all_play_win_pct.toFixed(1)}%</td>
                    <td className="num">{team.season_ppg.toFixed(1)}</td>
                    <td className="num">
                      <strong>{team.recent_ppg.toFixed(1)}</strong>{' '}
                      <span
                        className={`manager-name ${
                          team.recent_trend >= 4
                            ? 'positive'
                            : team.recent_trend <= -4
                            ? 'negative'
                            : ''
                        }`}
                      >
                        ({team.recent_trend >= 0 ? `+${team.recent_trend.toFixed(1)}` : team.recent_trend.toFixed(1)})
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showSection('sos') && remainingSos?.available && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                Week {remainingSos.next_week} Must-Win Leverage &amp; Remaining SOS{' '}
                <InfoTip
                  label="About Must-Win Leverage & SOS"
                  text="Conditional Monte Carlo simulation testing how each team's playoff odds swing if they WIN vs. LOSE next week while all other matchups play out normally. Remaining SOS blends each upcoming opponent's season PPG (50%) and last-3-week PPG (50%)."
                />
              </h2>
              <div className="manager-name">
                {remainingSos.remaining_weeks} regular-season week
                {remainingSos.remaining_weeks === 1 ? '' : 's'} remaining · Sorted by highest Week{' '}
                {remainingSos.next_week} playoff odds swing
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Wk {remainingSos.next_week} Opp</th>
                  <th className="num">
                    Rem. SOS
                    <InfoTip
                      label="About Remaining SOS"
                      text="Average opponent strength (50% season PPG + 50% last-3-week PPG) across remaining regular-season games. #1 = toughest gauntlet."
                    />
                  </th>
                  <th className="num">Current %</th>
                  <th className="num">If Win</th>
                  <th className="num">If Loss</th>
                  <th className="num">
                    Swing
                    <InfoTip
                      label="About Playoff Leverage Swing"
                      text="If-Win Playoff % minus If-Loss Playoff %. Swings ≥ 25% are flagged as Must-Win matchups."
                    />
                  </th>
                  <th>Stakes</th>
                </tr>
              </thead>
              <tbody>
                {remainingSos.teams.map((team) => {
                  const stakesClass =
                    team.stakes === 'Must-Win'
                      ? 'odds-low'
                      : team.stakes === 'High Stakes'
                      ? 'odds-mid'
                      : team.stakes === 'Clinched'
                      ? 'odds-high'
                      : '';
                  const sosClass =
                    team.sos_label === 'Brutal' || team.sos_label === 'Tough'
                      ? 'negative'
                      : team.sos_label === 'Cakewalk' || team.sos_label === 'Favorable'
                      ? 'positive'
                      : 'manager-name';
                  return (
                    <tr key={team.roster_id}>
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
                            <div className="manager-name">
                              #{team.rank} · {team.wins}-{team.losses}
                              {team.ties > 0 ? `-${team.ties}` : ''}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td>
                        <div>{team.next_opponent || '—'}</div>
                        {team.next_opponent_ppg != null && (
                          <div className="manager-name">{team.next_opponent_ppg.toFixed(1)} opp PPG</div>
                        )}
                      </td>
                      <td className="num">
                        <div>{team.remaining_sos_ppg.toFixed(1)}</div>
                        <div className={`manager-name ${sosClass}`} style={{ fontWeight: 600 }}>
                          #{team.sos_rank} · {team.sos_label}
                        </div>
                      </td>
                      <td className="num">{team.current_playoff_pct.toFixed(1)}%</td>
                      <td className="num positive" style={{ fontWeight: 600 }}>
                        {team.win_playoff_pct.toFixed(1)}%
                      </td>
                      <td className="num negative">{team.loss_playoff_pct.toFixed(1)}%</td>
                      <td className="num" style={{ fontWeight: 700 }}>
                        {team.leverage_swing > 0 ? `${team.leverage_swing.toFixed(1)}%` : '0.0%'}
                      </td>
                      <td>
                        <span className={`odds-pill ${stakesClass}`}>{team.stakes}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showSection('positions') && positionalAdv?.available && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                Positional Advantage Matrix &amp; Trade-Match Finder{' '}
                <InfoTip
                  label="About Positional Advantage"
                  text="Compares each team's average points per starter slot started at QB, RB, WR, TE, K, and DEF against the league average (FLEX-neutral so starting 3 WRs doesn't artificially inflate WR or penalize RB)."
                />
              </h2>
              <div className="manager-name">
                Points per starter slot relative to league average (FLEX-neutral) · Highlights true positional edges &amp; trade partners
              </div>
            </div>
            <div className="scope-toggle" role="group" aria-label="Positional Display Mode">
              <button
                type="button"
                className={`tab ${posDisplayMode === 'delta' ? 'active' : ''}`}
                onClick={() => setPosDisplayMode('delta')}
              >
                +/− vs Avg
              </button>
              <button
                type="button"
                className={`tab ${posDisplayMode === 'avg' ? 'active' : ''}`}
                onClick={() => setPosDisplayMode('avg')}
              >
                Raw PPG
              </button>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  {positionalAdv.positions.map((pos) => (
                    <th className="num" key={pos}>
                      {pos}
                      <div className="manager-name" style={{ fontWeight: 500, fontSize: '0.7rem' }}>
                        avg {positionalAdv.league_avg[pos]?.toFixed(1)}
                      </div>
                    </th>
                  ))}
                  <th className="num">Net +/−</th>
                </tr>
              </thead>
              <tbody>
                {positionalAdv.teams.map((team) => (
                  <tr key={team.roster_id}>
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
                          <div className="manager-name">
                            {team.strongest_pos ? `Best: ${team.strongest_pos}` : ''}
                            {team.strongest_pos && team.weakest_pos ? ' · ' : ''}
                            {team.weakest_pos ? `Need: ${team.weakest_pos}` : ''}
                          </div>
                        </div>
                      </div>
                    </td>
                    {positionalAdv.positions.map((pos) => {
                      const cell = team.positions[pos];
                      const delta = cell?.delta ?? 0;
                      const heatClass =
                        delta >= 2.5
                          ? 'pos-heat-strong-pos'
                          : delta >= 0.75
                          ? 'pos-heat-pos'
                          : delta <= -2.5
                          ? 'pos-heat-strong-neg'
                          : delta <= -0.75
                          ? 'pos-heat-neg'
                          : '';
                      return (
                        <td
                          key={pos}
                          className={`num pos-heat-cell ${heatClass}`}
                          title={`${pos}: ${cell?.avg?.toFixed(2)} PPG (Rank #${cell?.rank}, ${delta >= 0 ? '+' : ''}${delta.toFixed(2)} vs avg)`}
                        >
                          <div style={{ fontWeight: 700 }}>
                            {posDisplayMode === 'delta'
                              ? `${delta >= 0 ? '+' : ''}${delta.toFixed(1)}`
                              : cell?.avg?.toFixed(1)}
                          </div>
                          <div className="manager-name" style={{ fontSize: '0.7rem' }}>
                            #{cell?.rank}
                          </div>
                        </td>
                      );
                    })}
                    <td
                      className={`num ${team.net_delta >= 0 ? 'positive' : 'negative'}`}
                      style={{ fontWeight: 700 }}
                    >
                      {team.net_delta >= 0 ? `+${team.net_delta.toFixed(1)}` : team.net_delta.toFixed(1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {positionalAdv.trade_matches?.length > 0 && (
            <div style={{ marginTop: 18 }}>
              <div className="card-header" style={{ marginBottom: 10, paddingBottom: 0, borderBottom: 'none' }}>
                <div>
                  <h3 style={{ margin: 0, fontSize: '0.96rem' }}>Auto-Detected Complementary Trade Matches</h3>
                  <div className="manager-name">
                    Pairs where one roster&apos;s positional surplus directly fills another&apos;s positional deficit
                  </div>
                </div>
              </div>
              <div className="trade-matches-grid">
                {positionalAdv.trade_matches.map((m, idx) => (
                  <div className="trade-match-card" key={`${m.team_a.roster_id}-${m.team_b.roster_id}-${idx}`}>
                    <div className="trade-match-top">
                      <span className="badge badge-accent">
                        {m.team_a.sends_pos} ↔ {m.team_b.sends_pos} Fit
                      </span>
                      <span className="manager-name">Synergy +{m.synergy_score.toFixed(1)}/wk</span>
                    </div>
                    <div className="trade-match-body">
                      <div className="trade-match-side">
                        <div className="team-name">{m.team_a.team_name}</div>
                        <div className="manager-name">
                          Sends <strong className="positive">{m.team_a.sends_pos}</strong> (#{m.team_a.sends_rank}, +{m.team_a.sends_delta.toFixed(1)}/wk)
                        </div>
                        <div className="manager-name">
                          Needs <strong className="negative">{m.team_a.needs_pos}</strong> (#{m.team_a.needs_rank}, {m.team_a.needs_delta.toFixed(1)}/wk)
                        </div>
                      </div>
                      <div className="trade-match-arrow">⇄</div>
                      <div className="trade-match-side">
                        <div className="team-name">{m.team_b.team_name}</div>
                        <div className="manager-name">
                          Sends <strong className="positive">{m.team_b.sends_pos}</strong> (#{m.team_b.sends_rank}, +{m.team_b.sends_delta.toFixed(1)}/wk)
                        </div>
                        <div className="manager-name">
                          Needs <strong className="negative">{m.team_b.needs_pos}</strong> (#{m.team_b.needs_rank}, {m.team_b.needs_delta.toFixed(1)}/wk)
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {showSection('consistency') && consistency?.available && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>
                Team Consistency &amp; Volatility Profile{' '}
                <InfoTip
                  label="About Consistency & Volatility"
                  text="Measures weekly floor vs. ceiling. Beat-Median % tracks how often a team finishes in the top half of weekly league scoring. Boom/Dud thresholds automatically adapt to ±15% of your league's average weekly score."
                />
              </h2>
              <div className="manager-name">
                League Avg {consistency.league_avg?.toFixed(1)} pts · Boom ≥ {consistency.boom_threshold} pts · Dud &lt;{' '}
                {consistency.dud_threshold} pts
              </div>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th className="num">Median</th>
                  <th className="num">Avg</th>
                  <th className="num">
                    StDev
                    <InfoTip
                      label="About StDev"
                      text="Weekly scoring standard deviation (and Coefficient of Variation % = StDev ÷ Avg). Tiers use scale-invariant CV (≤ 15% = Rock Solid, ≥ 21% = Boom-or-Bust) so they adapt cleanly to Standard, PPR, and Superflex leagues."
                    />
                  </th>
                  <th className="num">Beat Median</th>
                  <th className="num">Boom (≥{consistency.boom_threshold})</th>
                  <th className="num">Dud (&lt;{consistency.dud_threshold})</th>
                  <th className="num">Floor – Ceil</th>
                  <th>Profile</th>
                </tr>
              </thead>
              <tbody>
                {consistency.teams.map((team) => {
                  const tierClass =
                    team.tier === 'Rock Solid' || team.tier === 'Explosive Contender'
                      ? 'odds-high'
                      : team.tier === 'Steady'
                      ? 'odds-mid'
                      : 'odds-low';
                  return (
                    <tr key={team.roster_id}>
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
                      <td className="num" style={{ fontWeight: 700 }}>
                        {team.median_score.toFixed(1)}
                      </td>
                      <td className="num">{team.avg_score.toFixed(1)}</td>
                      <td className="num" title={team.cv_pct != null ? `CV: ${team.cv_pct}% of avg score` : undefined}>
                        ±{team.stdev.toFixed(1)}
                        {team.cv_pct != null && (
                          <div className="manager-name" style={{ fontSize: '0.68rem' }}>
                            {team.cv_pct.toFixed(0)}% CV
                          </div>
                        )}
                      </td>
                      <td className="num">
                        {team.beat_median_pct.toFixed(0)}%{' '}
                        <span className="manager-name">
                          ({team.beat_median_weeks}/{team.weeks})
                        </span>
                      </td>
                      <td className="num positive">
                        {team.boom_weeks} <span className="manager-name">({team.boom_pct.toFixed(0)}%)</span>
                      </td>
                      <td className="num negative">
                        {team.dud_weeks} <span className="manager-name">({team.dud_pct.toFixed(0)}%)</span>
                      </td>
                      <td className="num manager-name">
                        {team.floor.toFixed(1)} – {team.ceiling.toFixed(1)}
                      </td>
                      <td>
                        <span className={`odds-pill ${tierClass}`}>{team.tier}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showSection('luck') && (
        <>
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
        </>
      )}
    </div>
  );
}
