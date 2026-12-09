import React, { useCallback, useEffect, useRef, useState } from 'react';

function useResizableBox(initialSize = { width: null, height: null }) {
  const boxRef = useRef(null);
  const [size, setSize] = useState(initialSize);
  const dragCleanupRef = useRef(null);

  useEffect(() => {
    return () => {
      if (dragCleanupRef.current) dragCleanupRef.current();
    };
  }, []);

  const startResize = useCallback((axis, event) => {
    if (!boxRef.current) return;
    event.preventDefault();
    event.stopPropagation();

    if (dragCleanupRef.current) dragCleanupRef.current();

    const rect = boxRef.current.getBoundingClientRect();
    const startX = event.clientX;
    const startY = event.clientY;
    const startWidth = rect.width;
    const startHeight = rect.height;

    const prevUserSelect = document.body.style.userSelect;
    document.body.style.userSelect = 'none';

    function onPointerMove(moveEvent) {
      const dx = moveEvent.clientX - startX;
      const dy = moveEvent.clientY - startY;
      setSize((prev) => ({
        width:
          axis === 'right' || axis === 'corner'
            ? Math.max(360, Math.min(window.innerWidth - 32, Math.round(startWidth + dx)))
            : prev.width,
        height:
          axis === 'bottom' || axis === 'corner'
            ? Math.max(240, Math.min(1800, Math.round(startHeight + dy)))
            : prev.height,
      }));
    }

    function onPointerUp() {
      document.body.style.userSelect = prevUserSelect;
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      dragCleanupRef.current = null;
    }

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    dragCleanupRef.current = onPointerUp;
  }, []);

  const resetSize = useCallback(() => {
    setSize({ width: null, height: null });
  }, []);

  return { boxRef, size, startResize, resetSize };
}

function ResizeHandles({ startResize }) {
  return (
    <>
      <div
        className="resize-edge resize-edge-right"
        title="Drag right border to resize width"
        onPointerDown={(e) => startResize('right', e)}
      />
      <div
        className="resize-edge resize-edge-bottom"
        title="Drag bottom border to resize height"
        onPointerDown={(e) => startResize('bottom', e)}
      />
      <div
        className="resize-corner"
        title="Drag corner to resize width & height"
        onPointerDown={(e) => startResize('corner', e)}
      />
    </>
  );
}

function RivalryMatrixTable({
  managers,
  matrix,
  Avatar,
  selectedPair,
  onSelectPair,
}) {
  return (
    <div className="table-wrap h2h-table-wrap">
      <table className="h2h-table">
        <thead>
          <tr>
            <th>Manager</th>
            {managers.map((opp) => (
              <th
                className="num"
                key={opp.manager_key}
                title={`${opp.team_name} (${opp.display_name})`}
              >
                {opp.display_name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {managers.map((rowMgr) => (
            <tr key={rowMgr.manager_key}>
              <td>
                <div className="team-cell">
                  <Avatar src={rowMgr.avatar_url} name={rowMgr.team_name} />
                  <div>
                    <div className="team-name">{rowMgr.team_name}</div>
                    <div className="manager-name">{rowMgr.display_name}</div>
                  </div>
                </div>
              </td>
              {managers.map((colMgr) => {
                if (rowMgr.manager_key === colMgr.manager_key) {
                  return (
                    <td className="num h2h-self" key={colMgr.manager_key}>
                      —
                    </td>
                  );
                }
                const cell = matrix[rowMgr.manager_key]?.[colMgr.manager_key];
                if (!cell) {
                  return (
                    <td className="num manager-name" key={colMgr.manager_key}>
                      0-0
                    </td>
                  );
                }
                const cls =
                  cell.wins > cell.losses
                    ? 'positive'
                    : cell.wins < cell.losses
                    ? 'negative'
                    : '';
                const isSelected =
                  selectedPair?.rowKey === rowMgr.manager_key &&
                  selectedPair?.colKey === colMgr.manager_key;
                return (
                  <td
                    className={`num ${cls}`}
                    key={colMgr.manager_key}
                    title={`PF: ${cell.pts_for.toFixed(1)} · PA: ${cell.pts_against.toFixed(1)} (click to expand)`}
                  >
                    <button
                      type="button"
                      className={`h2h-cell-btn ${cls} ${isSelected ? 'active' : ''}`}
                      onClick={() =>
                        onSelectPair(
                          isSelected
                            ? null
                            : { rowKey: rowMgr.manager_key, colKey: colMgr.manager_key }
                        )
                      }
                    >
                      {cell.wins}-{cell.losses}
                      {cell.ties > 0 ? `-${cell.ties}` : ''}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RivalryMatchupDrilldown({ managers, matrix, selectedPair, onClose }) {
  if (!selectedPair) return null;
  const rowMgr = managers.find((m) => m.manager_key === selectedPair.rowKey);
  const colMgr = managers.find((m) => m.manager_key === selectedPair.colKey);
  const cell = matrix[selectedPair.rowKey]?.[selectedPair.colKey];
  if (!rowMgr || !colMgr || !cell) return null;

  return (
    <div className="rivalry-drilldown">
      <div className="card-header">
        <div>
          <h3>
            {rowMgr.team_name} vs. {colMgr.team_name} ({cell.wins}-{cell.losses}
            {cell.ties > 0 ? `-${cell.ties}` : ''})
          </h3>
          <div className="manager-name">
            Total PF: {cell.pts_for.toFixed(2)} · Total PA: {cell.pts_against.toFixed(2)}
          </div>
        </div>
        <button type="button" className="btn btn-secondary modal-close" onClick={onClose}>
          Hide Games
        </button>
      </div>
      {cell.games?.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Season</th>
                <th>Week</th>
                <th>Result</th>
                <th className="num">{rowMgr.display_name}</th>
                <th className="num">{colMgr.display_name}</th>
                <th className="num">Margin</th>
              </tr>
            </thead>
            <tbody>
              {cell.games.map((g, idx) => {
                const margin = g.pts_for - g.pts_against;
                return (
                  <tr key={`${g.season}-${g.week}-${idx}`}>
                    <td>{g.season || '—'}</td>
                    <td>Week {g.week}</td>
                    <td>
                      <span
                        className={`odds-pill ${
                          g.result === 'W' ? 'odds-high' : g.result === 'L' ? 'odds-low' : 'odds-mid'
                        }`}
                      >
                        {g.result}
                      </span>
                    </td>
                    <td className="num">{g.pts_for.toFixed(2)}</td>
                    <td className="num">{g.pts_against.toFixed(2)}</td>
                    <td className={`num ${margin >= 0 ? 'positive' : 'negative'}`}>
                      {margin >= 0 ? `+${margin.toFixed(2)}` : margin.toFixed(2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function RivalriesAwardsView({
  data,
  loading,
  error,
  Avatar,
  source,
  onSelectSleeperEra,
  onSelectEspnArchiveEra,
}) {
  const [expanded, setExpanded] = useState(false);
  const [selectedPair, setSelectedPair] = useState(null);
  const inlineBox = useResizableBox();
  const modalBox = useResizableBox();

  useEffect(() => {
    setSelectedPair(null);
  }, [source, data?.league_id, data?.season]);

  useEffect(() => {
    if (!expanded) return;
    function onKeyDown(e) {
      if (e.key === 'Escape') setExpanded(false);
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [expanded]);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !data) {
    return <div className="card empty-state">Calculating league awards and head-to-head rivalries...</div>;
  }
  if (!data) {
    return <div className="card empty-state">No awards or rivalry data available.</div>;
  }

  const awards = data.awards || {};
  const managers = data.h2h?.managers || [];
  const matrix = data.h2h?.matrix || {};

  return (
    <div className="history-stack">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>League Awards &amp; Superlatives</h2>
            <div className="manager-name">
              Highlights across {data.completed_weeks} completed week(s) this season
            </div>
          </div>
        </div>

        <div className="awards-grid">
          {awards.highest_score && (
            <div className="kpi-card">
              <div className="kpi-label">Highest Single-Week Score</div>
              <div className="kpi-value positive">{awards.highest_score.points.toFixed(2)} pts</div>
              <div className="kpi-sub">
                {awards.highest_score.team_name} · Week {awards.highest_score.week}
              </div>
            </div>
          )}
          {awards.lowest_score && (
            <div className="kpi-card">
              <div className="kpi-label">Lowest Single-Week Score</div>
              <div className="kpi-value negative">{awards.lowest_score.points.toFixed(2)} pts</div>
              <div className="kpi-sub">
                {awards.lowest_score.team_name} · Week {awards.lowest_score.week}
              </div>
            </div>
          )}
          {awards.biggest_blowout && (
            <div className="kpi-card">
              <div className="kpi-label">Biggest Blowout</div>
              <div className="kpi-value">+{awards.biggest_blowout.margin.toFixed(2)} pts</div>
              <div className="kpi-sub">
                {awards.biggest_blowout.winner_name} def. {awards.biggest_blowout.loser_name} (Wk{' '}
                {awards.biggest_blowout.week})
              </div>
            </div>
          )}
          {awards.closest_matchup && (
            <div className="kpi-card">
              <div className="kpi-label">Closest Nail-Biter</div>
              <div className="kpi-value">{awards.closest_matchup.margin.toFixed(2)} pts</div>
              <div className="kpi-sub">
                {awards.closest_matchup.winner_name} edged {awards.closest_matchup.loser_name} (Wk{' '}
                {awards.closest_matchup.week})
              </div>
            </div>
          )}
          {awards.worst_bench_blunder && (
            <div className="kpi-card">
              <div className="kpi-label">Worst Bench Blunder</div>
              <div className="kpi-value negative">
                -{awards.worst_bench_blunder.bench_points_lost.toFixed(2)} pts
              </div>
              <div className="kpi-sub">
                {awards.worst_bench_blunder.team_name} · Week {awards.worst_bench_blunder.week}
              </div>
            </div>
          )}
          {awards.longest_win_streak && (
            <div className="kpi-card">
              <div className="kpi-label">Longest Win Streak</div>
              <div className="kpi-value positive">{awards.longest_win_streak.streak} W</div>
              <div className="kpi-sub">
                {awards.longest_win_streak.team_name} (Wks {awards.longest_win_streak.start_week}–
                {awards.longest_win_streak.end_week})
              </div>
            </div>
          )}
        </div>
      </section>

      <section
        ref={inlineBox.boxRef}
        className="card resizable-box"
        style={{
          ...(inlineBox.size.width != null
            ? { width: `${inlineBox.size.width}px`, maxWidth: 'none' }
            : {}),
          ...(inlineBox.size.height != null
            ? { height: `${inlineBox.size.height}px` }
            : {}),
        }}
      >
        <div className="card-header">
          <div>
            <h2>
              Head-to-Head Rivalry Matrix
              {source === 'archive' ? ' · ESPN Era (2013–2023)' : ''}
            </h2>
            <div className="manager-name">
              Row manager&apos;s career record vs. column opponent across{' '}
              {data.seasons_counted ?? data.seasons_included?.length ?? 1} season(s) · drag borders
              to resize or click a cell
            </div>
          </div>
          <div className="controls">
            {onSelectSleeperEra && onSelectEspnArchiveEra && (
              <div className="scope-toggle" role="group" aria-label="Rivalry Era">
                <button
                  type="button"
                  className={`tab ${source === 'sleeper' ? 'active' : ''}`}
                  onClick={onSelectSleeperEra}
                >
                  Sleeper Era
                </button>
                <button
                  type="button"
                  className={`tab ${source === 'archive' ? 'active' : ''}`}
                  onClick={onSelectEspnArchiveEra}
                >
                  ESPN Era (2013–2023)
                </button>
              </div>
            )}
            {managers.length > 0 && (
              <>
                {(inlineBox.size.width != null || inlineBox.size.height != null) && (
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    onClick={inlineBox.resetSize}
                  >
                    Reset Size ({inlineBox.size.width || 'auto'}×{inlineBox.size.height || 'auto'})
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary modal-close"
                  onClick={() => setExpanded(true)}
                >
                  Expand Matrix
                </button>
              </>
            )}
          </div>
        </div>

        {managers.length === 0 ? (
          <div className="empty-state">No head-to-head matchup history found.</div>
        ) : (
          <>
            <RivalryMatrixTable
              managers={managers}
              matrix={matrix}
              Avatar={Avatar}
              selectedPair={selectedPair}
              onSelectPair={setSelectedPair}
            />
            <RivalryMatchupDrilldown
              managers={managers}
              matrix={matrix}
              selectedPair={selectedPair}
              onClose={() => setSelectedPair(null)}
            />
          </>
        )}
        <ResizeHandles startResize={inlineBox.startResize} />
      </section>

      {expanded && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="h2h-modal-title"
          onClick={() => setExpanded(false)}
        >
          <div
            ref={modalBox.boxRef}
            className="modal-panel modal-panel-wide resizable-box"
            style={{
              ...(modalBox.size.width != null
                ? { width: `${modalBox.size.width}px`, maxWidth: '98vw' }
                : {}),
              ...(modalBox.size.height != null
                ? { height: `${modalBox.size.height}px`, maxHeight: '95vh' }
                : {}),
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <div>
                <h2 id="h2h-modal-title">Head-to-Head Rivalry Matrix</h2>
                <div className="manager-name">
                  Career records across {data.seasons_counted} season(s) · drag borders to resize or click any cell
                </div>
              </div>
              <div className="controls">
                {(modalBox.size.width != null || modalBox.size.height != null) && (
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    onClick={modalBox.resetSize}
                  >
                    Reset Size ({modalBox.size.width || 'auto'}×{modalBox.size.height || 'auto'})
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary modal-close"
                  onClick={() => setExpanded(false)}
                >
                  Close
                </button>
              </div>
            </div>
            <RivalryMatrixTable
              managers={managers}
              matrix={matrix}
              Avatar={Avatar}
              selectedPair={selectedPair}
              onSelectPair={setSelectedPair}
            />
            <RivalryMatchupDrilldown
              managers={managers}
              matrix={matrix}
              selectedPair={selectedPair}
              onClose={() => setSelectedPair(null)}
            />
            <ResizeHandles startResize={modalBox.startResize} />
          </div>
        </div>
      )}
    </div>
  );
}
