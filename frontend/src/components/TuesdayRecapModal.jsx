import React, { useEffect, useState } from 'react';
import { readJsonResponse } from '../utils/http.js';
import { SkeletonCard } from './SharedUI.jsx';

function wrapText(ctx, text, maxWidth) {
  const words = (text || '').split(/\s+/);
  const lines = [];
  let line = '';
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && line) {
      lines.push(line);
      line = w;
    } else {
      line = test;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function downloadRecapPng(recap) {
  const canvas = document.createElement('canvas');
  const width = 1080;
  const rows = [];

  if (recap.high_scorer) {
    rows.push({
      tag: 'WEEKLY MVP',
      accent: '#22c55e',
      text: `${recap.high_scorer.team_name} — ${recap.high_scorer.points.toFixed(1)} pts`,
    });
  }
  if (recap.low_scorer) {
    rows.push({
      tag: 'TOILET BOWL',
      accent: '#f87171',
      text: `${recap.low_scorer.team_name} — ${recap.low_scorer.points.toFixed(1)} pts`,
    });
  }
  if (recap.closest_game) {
    rows.push({
      tag: 'NAIL-BITER',
      accent: '#38bdf8',
      text: `${recap.closest_game.winner.team_name} escaped ${recap.closest_game.loser.team_name} ${recap.closest_game.winner.points.toFixed(1)}–${recap.closest_game.loser.points.toFixed(1)} (by ${recap.closest_game.margin.toFixed(1)})`,
    });
  }
  if (recap.biggest_blowout && recap.biggest_blowout.matchup_id !== recap.closest_game?.matchup_id) {
    rows.push({
      tag: 'BIGGEST BLOWOUT',
      accent: '#fb923c',
      text: `${recap.biggest_blowout.winner.team_name} crushed ${recap.biggest_blowout.loser.team_name} ${recap.biggest_blowout.winner.points.toFixed(1)}–${recap.biggest_blowout.loser.points.toFixed(1)} (+${recap.biggest_blowout.margin.toFixed(1)})`,
    });
  }
  if (recap.bench_blunder) {
    const swap = recap.bench_blunder.worst_swap;
    rows.push({
      tag: 'BENCH BLUNDER',
      accent: '#facc15',
      text: `${recap.bench_blunder.team_name} left ${recap.bench_blunder.points_wasted.toFixed(1)} pts on the bench${swap ? ` (${swap.benched_name} ${swap.benched_pts.toFixed(1)} over ${swap.started_name} ${swap.started_pts.toFixed(1)})` : ''}`,
    });
  }
  if (recap.riser) {
    rows.push({
      tag: 'BIGGEST RISER',
      accent: '#22c55e',
      text: `${recap.riser.team_name} jumped #${recap.riser.prev_rank} → #${recap.riser.curr_rank} (+${recap.riser.delta})`,
    });
  }
  if (recap.faller) {
    rows.push({
      tag: 'BIGGEST FALLER',
      accent: '#f87171',
      text: `${recap.faller.team_name} dropped #${recap.faller.prev_rank} → #${recap.faller.curr_rank} (${recap.faller.delta})`,
    });
  }
  if (recap.game_of_next_week) {
    const g = recap.game_of_next_week;
    rows.push({
      tag: `WEEK ${g.week} GAME OF THE WEEK`,
      accent: '#a78bfa',
      text: `#${g.team_a.rank} ${g.team_a.team_name} (${g.team_a.wins}-${g.team_a.losses}) vs. #${g.team_b.rank} ${g.team_b.team_name} (${g.team_b.wins}-${g.team_b.losses})`,
    });
  }

  const height = 270 + rows.length * 108 + 70;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  // Dark gradient background
  const grad = ctx.createLinearGradient(0, 0, width, height);
  grad.addColorStop(0, '#090f1d');
  grad.addColorStop(1, '#111a2e');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, width, height);

  // Top accent bar
  ctx.fillStyle = '#22c55e';
  ctx.fillRect(0, 0, width, 10);

  // Header
  ctx.fillStyle = '#22c55e';
  ctx.font = '700 22px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
  ctx.fillText(`WEEK ${recap.week} TUESDAY RECEIPTS · ${recap.season || ''}`, 56, 74);

  ctx.fillStyle = '#f8fafc';
  ctx.font = '800 44px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
  ctx.fillText(recap.league_name || 'Fantasy League', 56, 130);

  ctx.fillStyle = '#94a3b8';
  ctx.font = '600 22px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
  ctx.fillText(`League Average Score: ${recap.league_avg.toFixed(1)} pts`, 56, 172);

  // Divider
  ctx.strokeStyle = '#1e293b';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(56, 202);
  ctx.lineTo(width - 56, 202);
  ctx.stroke();

  let y = 232;
  for (const row of rows) {
    // Card background
    ctx.fillStyle = '#141c2e';
    ctx.beginPath();
    ctx.roundRect(56, y, width - 112, 92, 12);
    ctx.fill();
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Left accent strip
    ctx.fillStyle = row.accent;
    ctx.beginPath();
    ctx.roundRect(56, y, 8, 92, [12, 0, 0, 12]);
    ctx.fill();

    ctx.fillStyle = row.accent;
    ctx.font = '800 17px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
    ctx.fillText(row.tag, 84, y + 32);

    ctx.fillStyle = '#f8fafc';
    ctx.font = '600 23px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
    const wrapped = wrapText(ctx, row.text, width - 170);
    ctx.fillText(wrapped[0] || '', 84, y + 66);
    if (wrapped[1]) {
      ctx.font = '600 18px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
      ctx.fillStyle = '#cbd5e1';
      ctx.fillText(wrapped[1], 84, y + 86);
    }
    y += 108;
  }

  ctx.fillStyle = '#64748b';
  ctx.font = '600 18px -apple-system, BlinkMacSystemFont, Inter, sans-serif';
  ctx.fillText('Generated by Fantasy Football Dashboard · Tuesday Receipts', 56, height - 28);

  const link = document.createElement('a');
  link.download = `week-${recap.week}-tuesday-receipts.png`;
  link.href = canvas.toDataURL('image/png');
  link.click();
}

export default function TuesdayRecapModal({
  open,
  onClose,
  apiQuery,
  sourceHeaders,
  initialWeek,
}) {
  const [selectedWeek, setSelectedWeek] = useState(initialWeek || '');
  const [recap, setRecap] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return undefined;
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError('');
      try {
        const params = new URLSearchParams(apiQuery || '');
        if (selectedWeek) params.set('week', String(selectedWeek));
        const qs = params.toString();
        const resp = await fetch(`/api/recap${qs ? `?${qs}` : ''}`, {
          headers: sourceHeaders || {},
          signal: controller.signal,
        });
        const data = await readJsonResponse(resp, 'Could not generate Tuesday Recap');
        if (controller.signal.aborted) return;
        setRecap(data);
      } catch (err) {
        if (err?.name !== 'AbortError' && !controller.signal.aborted) {
          setError(err.message || 'Recap failed');
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    load();
    return () => {
      controller.abort();
    };
  }, [open, apiQuery, selectedWeek]);

  if (!open) return null;

  async function handleCopy() {
    if (!recap?.share_text) return;
    try {
      await navigator.clipboard.writeText(recap.share_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard fallback ignored
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="tuesday-recap-title"
      onClick={onClose}
    >
      <div className="modal-panel recap-modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <div>
            <h2 id="tuesday-recap-title">
              Tuesday League Recap {recap?.week ? `· Week ${recap.week}` : ''}
            </h2>
            <div className="manager-name">
              One-click weekly newsletter ready to paste into Sleeper chat, Discord, or iMessage
            </div>
          </div>
          <div className="controls" style={{ gap: 6 }}>
            {recap?.available_weeks?.length > 1 && (
              <select
                value={selectedWeek || recap.week || ''}
                onChange={(e) => setSelectedWeek(e.target.value)}
                aria-label="Select Recap Week"
              >
                {[...recap.available_weeks].reverse().map((wk) => (
                  <option key={wk} value={String(wk)}>
                    Week {wk}
                  </option>
                ))}
              </select>
            )}
            <button type="button" className="btn btn-secondary modal-close" onClick={onClose}>
              Close
            </button>
          </div>
        </div>

        {error ? (
          <div className="error-banner">{error}</div>
        ) : loading && !recap ? (
          <SkeletonCard title="Writing Week Tuesday Receipts..." rows={5} />
        ) : !recap?.available ? (
          <div className="empty-state">No completed weeks available yet for a Tuesday Recap.</div>
        ) : (
          <div className="recap-body">
            <div className="recap-actions-bar">
              <button type="button" className="btn" onClick={handleCopy}>
                {copied ? 'Copied to Clipboard!' : 'Copy for League Chat'}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => downloadRecapPng(recap)}
              >
                Download PNG Card
              </button>
              <span className="badge" style={{ marginLeft: 'auto' }}>
                League Avg: {recap.league_avg.toFixed(1)} pts
              </span>
            </div>

            <div className="recap-highlights-grid">
              {recap.high_scorer && (
                <div className="recap-tile tone-good">
                  <div className="recap-tile-label">WEEKLY MVP</div>
                  <div className="recap-tile-main">{recap.high_scorer.team_name}</div>
                  <div className="manager-name">
                    {recap.high_scorer.points.toFixed(1)} pts · {recap.high_scorer.display_name}
                  </div>
                </div>
              )}

              {recap.low_scorer && (
                <div className="recap-tile tone-bad">
                  <div className="recap-tile-label">TOILET BOWL</div>
                  <div className="recap-tile-main">{recap.low_scorer.team_name}</div>
                  <div className="manager-name">
                    {recap.low_scorer.points.toFixed(1)} pts · {recap.low_scorer.display_name}
                  </div>
                </div>
              )}

              {recap.closest_game && (
                <div className="recap-tile tone-info">
                  <div className="recap-tile-label">CLOSEST NAIL-BITER</div>
                  <div className="recap-tile-main">
                    {recap.closest_game.winner.team_name} def. {recap.closest_game.loser.team_name}
                  </div>
                  <div className="manager-name">
                    {recap.closest_game.winner.points.toFixed(1)}–
                    {recap.closest_game.loser.points.toFixed(1)} (by{' '}
                    {recap.closest_game.margin.toFixed(1)} pts)
                  </div>
                </div>
              )}

              {recap.biggest_blowout &&
                recap.biggest_blowout.matchup_id !== recap.closest_game?.matchup_id && (
                  <div className="recap-tile tone-warn">
                    <div className="recap-tile-label">BIGGEST BLOWOUT</div>
                    <div className="recap-tile-main">
                      {recap.biggest_blowout.winner.team_name} crushed{' '}
                      {recap.biggest_blowout.loser.team_name}
                    </div>
                    <div className="manager-name">
                      {recap.biggest_blowout.winner.points.toFixed(1)}–
                      {recap.biggest_blowout.loser.points.toFixed(1)} (+
                      {recap.biggest_blowout.margin.toFixed(1)} pts)
                    </div>
                  </div>
                )}

              {recap.bench_blunder && (
                <div className="recap-tile tone-warn">
                  <div className="recap-tile-label">BENCH BLUNDER OF THE WEEK</div>
                  <div className="recap-tile-main">{recap.bench_blunder.team_name}</div>
                  <div className="manager-name">
                    Left {recap.bench_blunder.points_wasted.toFixed(1)} pts on bench
                    {recap.bench_blunder.worst_swap
                      ? ` (${recap.bench_blunder.worst_swap.benched_name} ${recap.bench_blunder.worst_swap.benched_pts.toFixed(1)} > ${recap.bench_blunder.worst_swap.started_name} ${recap.bench_blunder.worst_swap.started_pts.toFixed(1)})`
                      : ''}
                  </div>
                </div>
              )}

              {(recap.riser || recap.faller) && (
                <div className="recap-tile tone-info">
                  <div className="recap-tile-label">STANDINGS MOVERS</div>
                  {recap.riser && (
                    <div className="recap-mover-line positive">
                      ▲ {recap.riser.team_name}: #{recap.riser.prev_rank} → #{recap.riser.curr_rank}
                    </div>
                  )}
                  {recap.faller && (
                    <div className="recap-mover-line negative">
                      ▼ {recap.faller.team_name}: #{recap.faller.prev_rank} → #{recap.faller.curr_rank}
                    </div>
                  )}
                </div>
              )}
            </div>

            {recap.game_of_next_week && (
              <div className="recap-gotw-banner">
                <span className="badge badge-accent">
                  Week {recap.game_of_next_week.week} Game of the Week
                </span>
                <strong>
                  #{recap.game_of_next_week.team_a.rank} {recap.game_of_next_week.team_a.team_name}{' '}
                  ({recap.game_of_next_week.team_a.wins}-{recap.game_of_next_week.team_a.losses}) vs.{' '}
                  #{recap.game_of_next_week.team_b.rank} {recap.game_of_next_week.team_b.team_name}{' '}
                  ({recap.game_of_next_week.team_b.wins}-{recap.game_of_next_week.team_b.losses})
                </strong>
              </div>
            )}

            <div className="recap-preview-box">
              <div className="kpi-label">Copy-Ready Group Chat Text</div>
              <pre className="recap-share-pre">{recap.share_text}</pre>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
