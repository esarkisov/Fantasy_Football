import React from 'react';
import { formatRecord } from './SharedUI.jsx';

export default function StandingsKpiStrip({
  kpis,
  league,
  standingsCount,
  playoffOdds,
  onOpenScheduleModal,
}) {
  if (!kpis) return null;
  return (
    <section className="kpi-grid">
      <div className="kpi-card">
        <div className="kpi-label">1st Place</div>
        <div className="kpi-value" title={kpis.leader.team_name}>
          {kpis.leader.team_name}
        </div>
        <div className="kpi-sub">
          {formatRecord(kpis.leader)} · {kpis.leader.fpts.toFixed(2)} PF
        </div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Points Leader</div>
        <div className="kpi-value" title={kpis.topScorer.team_name}>
          {kpis.topScorer.team_name}
        </div>
        <div className="kpi-sub">{kpis.topScorer.fpts.toFixed(2)} pts scored</div>
      </div>
      <button
        type="button"
        className="kpi-card kpi-card-interactive"
        onClick={onOpenScheduleModal}
      >
        <div className="kpi-label">Toughest Schedule</div>
        <div className="kpi-value" title={kpis.toughestSchedule.team_name}>
          {kpis.toughestSchedule.team_name}
        </div>
        <div className="kpi-sub">{kpis.toughestSchedule.fpts_against.toFixed(2)} pts against</div>
      </button>
      <button
        type="button"
        className="kpi-card kpi-card-interactive"
        onClick={onOpenScheduleModal}
      >
        <div className="kpi-label">Easiest Schedule</div>
        <div className="kpi-value" title={kpis.easiestSchedule.team_name}>
          {kpis.easiestSchedule.team_name}
        </div>
        <div className="kpi-sub">{kpis.easiestSchedule.fpts_against.toFixed(2)} pts against</div>
      </button>
      <div className="kpi-card">
        <div className="kpi-label">Playoffs Start</div>
        <div className="kpi-value">
          {league?.playoff_week_start ? `Week ${league.playoff_week_start}` : '—'}
        </div>
        <div className="kpi-sub">
          {league?.playoff_teams
            ? `${league.playoff_teams} Playoff Teams`
            : `${league?.total_rosters || standingsCount} Teams`}
          {playoffOdds?.remaining_weeks != null
            ? playoffOdds.remaining_weeks === 0
              ? ' · Regular Season Final'
              : ` · ${playoffOdds.remaining_weeks} Wk${playoffOdds.remaining_weeks === 1 ? '' : 's'} Left`
            : ''}
        </div>
      </div>
    </section>
  );
}
