import React, { useEffect, useMemo, useState } from 'react';
import { SkeletonCard } from './SharedUI.jsx';

function formatManagerCopyText(card, leagueName, season) {
  const flex = (card.accolades || []).map((line) => `• ${line}`).join('\n');
  const shame = (card.shames || []).map((line) => `• ${line}`).join('\n');
  const narrative = card.ai_blurb || card.summary_blurb || '';
  return [
    `${season || ''} SEASON WRAPPED — ${leagueName}`,
    `${card.display_name} (${card.team_name}) · Rank #${card.rank} (${card.record})`,
    `Archetype: ${card.archetype?.title} — "${card.archetype?.tagline}"`,
    ...(narrative ? ['', narrative] : []),
    '',
    'ACCOLADES:',
    flex,
    '',
    'SHAME RECEIPTS:',
    shame,
    '',
    `All-Play: ${card.all_play_record} (${card.all_play_win_pct.toFixed(1)}%) | Efficiency: ${card.efficiency_pct.toFixed(1)}% | Luck: ${card.luck_wins >= 0 ? '+' : ''}${card.luck_wins.toFixed(2)}`,
  ].join('\n');
}

export default function WrappedView({
  data,
  loading,
  error,
  tone,
  scope,
  onChangeTone,
  onChangeScope,
  onRegenerateAi,
  onOpenRecap,
  Avatar,
}) {
  const [subView, setSubView] = useState('wrapped');
  const [selectedWeek, setSelectedWeek] = useState(null);
  const [selectedRosterId, setSelectedRosterId] = useState('all');
  const [copiedKey, setCopiedKey] = useState('');

  const weeklyFeed = data?.weekly_feed || [];
  const managerCards = data?.manager_cards || [];
  const leagueSlides = data?.league_slides || [];
  const ledgerRows = data?.ledger_leaderboard || [];
  const stats = data?.headline_stats || {};

  useEffect(() => {
    if (weeklyFeed.length > 0) {
      setSelectedWeek((prev) =>
        weeklyFeed.some((w) => w.week === prev) ? prev : weeklyFeed[0].week
      );
    } else {
      setSelectedWeek(null);
    }
  }, [data?.league_id, data?.season, weeklyFeed.length]);

  const activeWeekObj = useMemo(
    () => weeklyFeed.find((w) => w.week === selectedWeek) || weeklyFeed[0] || null,
    [weeklyFeed, selectedWeek]
  );

  const visibleManagerCards = useMemo(() => {
    if (selectedRosterId === 'all') return managerCards;
    return managerCards.filter((c) => String(c.roster_id) === String(selectedRosterId));
  }, [managerCards, selectedRosterId]);

  async function copyText(key, text) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((cur) => (cur === key ? '' : cur)), 2000);
    } catch {
      setCopiedKey('');
    }
  }

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (loading && !data) {
    return <SkeletonCard title="Compiling Season Wrapped..." rows={6} />;
  }
  if (!data || !data.completed_weeks) {
    return (
      <div className="card empty-state">
        No completed weeks found yet to generate Season Wrapped.
      </div>
    );
  }

  return (
    <div className="history-stack">
      <section className="card wrapped-hero-card">
        <div className="card-header">
          <div>
            <h2>
              {data.season ? `${data.season} ` : ''}Season Wrapped · Shame &amp; Accolades
            </h2>
            <div className="manager-name">
              {data.league_name} · {data.completed_weeks} completed week(s) ·{' '}
              {data.ledger_persisted_count || 0} ledger receipts saved to SQLite
            </div>
          </div>

          <div className="controls wrapped-controls">
            <div className="scope-toggle" role="group" aria-label="Wrapped View">
              {[
                { id: 'wrapped', label: 'Season Wrapped' },
                { id: 'weekly', label: 'Weekly Shame Feed' },
                { id: 'ledger', label: 'Shame Ledger' },
              ].map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`tab ${subView === item.id ? 'active' : ''}`}
                  onClick={() => setSubView(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div className="scope-toggle" role="group" aria-label="Season Scope">
              <button
                type="button"
                className={`tab ${scope === 'regular' ? 'active' : ''}`}
                onClick={() => onChangeScope('regular')}
              >
                Reg Season
              </button>
              <button
                type="button"
                className={`tab ${scope === 'full' ? 'active' : ''}`}
                onClick={() => onChangeScope('full')}
              >
                Full (17 Wks)
              </button>
            </div>
            {onOpenRecap && (
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                onClick={onOpenRecap}
              >
                Tuesday Recap
              </button>
            )}
          </div>
        </div>

        <div className="kpi-grid wrapped-kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Bench Pts Wasted</div>
            <div className="kpi-value negative">
              {Number(stats.total_bench_points_wasted || 0).toFixed(1)}
            </div>
            <div className="kpi-sub">League avg efficiency {stats.league_avg_efficiency_pct}%</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">One-Swap Losses</div>
            <div className="kpi-value negative">{stats.total_one_swap_losses || 0}</div>
            <div className="kpi-sub">Matchups flipped by 1 bench swap</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Cursed Bad Beats</div>
            <div className="kpi-value">{stats.total_bad_beats || 0}</div>
            <div className="kpi-sub">Schedule victims &amp; ≤5 pt losses</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Accolades Earned</div>
            <div className="kpi-value positive">{stats.total_accolades_awarded || 0}</div>
            <div className="kpi-sub">
              {Number(stats.total_points_scored || 0).toFixed(0)} total league pts
            </div>
          </div>
        </div>
      </section>

      {subView === 'wrapped' && (
        <>
          <section className="card">
            <div className="card-header">
              <div>
                <h2>League Wrapped Slides</h2>
                <div className="manager-name">
                  Every superlative paired with its season opposite
                </div>
              </div>
            </div>

            <div className="wrapped-slides-grid">
              {leagueSlides.map((slide) => (
                <article className="wrapped-slide-card" key={slide.slide_id}>
                  <div className="wrapped-slide-top">
                    <span className="badge wrapped-cat-badge">{slide.category}</span>
                  </div>

                  <div className="wrapped-mirror-pair">
                    <div className="wrapped-side wrapped-side-accolade">
                      <div className="wrapped-side-eyebrow">ACCOLADE · {slide.accolade.title}</div>
                      <div className="team-cell">
                        <Avatar
                          src={slide.accolade.avatar_url}
                          name={slide.accolade.team_name}
                        />
                        <div>
                          <div className="team-name">{slide.accolade.display_name}</div>
                          <div className="manager-name">{slide.accolade.team_name}</div>
                        </div>
                      </div>
                      <div className="wrapped-side-stat positive">{slide.accolade.stat}</div>
                      <div className="wrapped-side-receipt">{slide.accolade.receipt}</div>
                    </div>

                    <div
                      className={`wrapped-side ${
                        slide.shame.polarity === 'cursed'
                          ? 'wrapped-side-cursed'
                          : 'wrapped-side-shame'
                      }`}
                    >
                      <div className="wrapped-side-eyebrow">
                        {slide.shame.polarity === 'cursed' ? 'CURSED' : 'SHAME'} ·{' '}
                        {slide.shame.title}
                      </div>
                      <div className="team-cell">
                        <Avatar src={slide.shame.avatar_url} name={slide.shame.team_name} />
                        <div>
                          <div className="team-name">{slide.shame.display_name}</div>
                          <div className="manager-name">{slide.shame.team_name}</div>
                        </div>
                      </div>
                      <div
                        className={`wrapped-side-stat ${
                          slide.shame.polarity === 'cursed' ? 'cursed-text' : 'negative'
                        }`}
                      >
                        {slide.shame.stat}
                      </div>
                      <div className="wrapped-side-receipt">{slide.shame.receipt}</div>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Personal Manager Wrapped Cards</h2>
                <div className="manager-name">
                  Split Accolades + Shame cards tailored for every manager in the league
                  {data.ai_status?.active && (
                    <>
                      {' '}
                      · <span className="wrapped-ai-pill">AI Personalized ({data.ai_status.model})</span>
                    </>
                  )}
                </div>
              </div>
              <div className="controls">
                {data.ai_status?.enabled && onRegenerateAi && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    disabled={loading}
                    onClick={onRegenerateAi}
                  >
                    {loading ? 'Refreshing...' : 'Regenerate AI Copy'}
                  </button>
                )}
                <label className="sr-only" htmlFor="wrapped-manager-filter">
                  Filter manager
                </label>
                <select
                  id="wrapped-manager-filter"
                  value={selectedRosterId}
                  onChange={(e) => setSelectedRosterId(e.target.value)}
                >
                  <option value="all">All Managers ({managerCards.length})</option>
                  {managerCards.map((c) => (
                    <option key={c.roster_id} value={String(c.roster_id)}>
                      #{c.rank} {c.display_name} ({c.archetype.title})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="wrapped-managers-grid">
              {visibleManagerCards.map((card) => (
                  <article
                    key={card.roster_id}
                    className={`wrapped-manager-card wrapped-tone-${card.archetype?.badge_tone || 'accolade'}`}
                  >
                    <div className="wrapped-manager-head">
                      <div className="team-cell">
                        <Avatar src={card.avatar_url} name={card.team_name} />
                        <div>
                          <div className="team-name">{card.display_name}</div>
                          <div className="manager-name">
                            {card.team_name} · #{card.rank} ({card.record})
                          </div>
                        </div>
                      </div>
                      <span className={`wrapped-archetype-pill tone-${card.archetype?.badge_tone}`}>
                        {card.archetype?.title}
                      </span>
                    </div>

                    <div className="wrapped-archetype-tagline">
                      &ldquo;{card.archetype?.tagline}&rdquo;
                    </div>

                    {(card.ai_blurb || card.summary_blurb) && (
                      <div className="wrapped-manager-narrative">
                        <div className="wrapped-narrative-label">
                          {card.ai_blurb ? 'AI BEAT WRITER RECAP' : 'SEASON SUMMARY'}
                        </div>
                        <p className="wrapped-blurb">{card.ai_blurb || card.summary_blurb}</p>
                      </div>
                    )}

                    <div className="wrapped-split-box wrapped-split-accolade">
                      <div className="wrapped-split-title">YOUR ACCOLADES</div>
                      <ul>
                        {(card.accolades || []).map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
                    </div>

                    <div className="wrapped-split-box wrapped-split-shame">
                      <div className="wrapped-split-title">YOUR SHAME RECEIPTS</div>
                      <ul>
                        {(card.shames || []).map((line, i) => (
                          <li key={i}>{line}</li>
                        ))}
                      </ul>
                    </div>

                    {card.team_says_about_you && (
                      <div className="wrapped-split-box wrapped-split-personality">
                        <div className="wrapped-split-title">
                          WHAT YOUR FANTASY TEAM SAYS ABOUT YOU
                        </div>
                        <p className="wrapped-personality-copy">{card.team_says_about_you}</p>
                      </div>
                    )}

                    <div className="wrapped-manager-foot">
                      <span className="manager-name">
                        All-Play {card.all_play_record} ({card.all_play_win_pct.toFixed(1)}%) ·
                        Eff {card.efficiency_pct.toFixed(1)}% · Luck{' '}
                        {card.luck_wins >= 0 ? `+${card.luck_wins.toFixed(2)}` : card.luck_wins.toFixed(2)}
                      </span>
                    </div>
                  </article>
              ))}
            </div>
          </section>
        </>
      )}

      {subView === 'weekly' && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Weekly Shame &amp; Accolades Feed</h2>
              <div className="manager-name">
                {activeWeekObj ? (
                  <>
                    Week {activeWeekObj.week} · All{' '}
                    <strong>{activeWeekObj.cards.length}</strong> managers profiled ·{' '}
                  </>
                ) : null}
                Tone: <strong>{tone.toUpperCase()}</strong> · Copy the 1-click digest straight into
                Discord, Sleeper chat, or iMessage
              </div>
            </div>
            {activeWeekObj && (
              <div className="wrapped-btn-row">
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  onClick={() =>
                    copyText(`wk-md-${activeWeekObj.week}`, activeWeekObj.group_chat_markdown)
                  }
                >
                  {copiedKey === `wk-md-${activeWeekObj.week}`
                    ? 'Copied Discord!'
                    : 'Copy Discord (MD)'}
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-xs"
                  onClick={() =>
                    copyText(`wk-plain-${activeWeekObj.week}`, activeWeekObj.group_chat_plain)
                  }
                >
                  {copiedKey === `wk-plain-${activeWeekObj.week}`
                    ? 'Copied Plain!'
                    : 'Copy iMessage / Sleeper'}
                </button>
              </div>
            )}
          </div>

          <div className="week-pill-bar">
            {weeklyFeed.map((w) => (
              <button
                key={w.week}
                type="button"
                className={`tab ${activeWeekObj?.week === w.week ? 'active' : ''}`}
                onClick={() => setSelectedWeek(w.week)}
              >
                Week {w.week}
              </button>
            ))}
          </div>

          {!activeWeekObj ? (
            <div className="empty-state">No weekly awards triggered yet.</div>
          ) : (
            <div className="wrapped-weekly-grid">
              {activeWeekObj.cards.map((card, idx) => (
                <article
                  key={`${card.award_key}-${card.roster_id}-${idx}`}
                  className={`wrapped-award-card wrapped-polarity-${card.polarity}`}
                >
                  <div className="wrapped-award-top">
                    <span className={`wrapped-award-eyebrow polarity-${card.polarity}`}>
                      {card.emoji} {card.badge_title}
                    </span>
                    <div className="wrapped-badges">
                      {(card.badges || []).map((b) => (
                        <span key={b} className="wrapped-repeat-pill">
                          {b}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="team-cell">
                    <Avatar src={card.avatar_url} name={card.team_name} />
                    <div>
                      <div className="team-name">{card.display_name}</div>
                      <div className="manager-name">{card.team_name}</div>
                    </div>
                  </div>

                  <div className="wrapped-stat-pills">
                    {(card.stat_pills || []).map((pill) => (
                      <span key={pill} className="wrapped-stat-pill">
                        {pill}
                      </span>
                    ))}
                  </div>

                  <div className="wrapped-receipt-box">
                    <div className="wrapped-receipt-label">THE RECEIPT</div>
                    <div className="wrapped-receipt-text">{card.receipt}</div>
                  </div>

                  <p className="wrapped-blurb">&ldquo;{card.blurb}&rdquo;</p>

                  {card.also_earned?.length > 0 && (
                    <div className="wrapped-also-earned">
                      <div className="wrapped-receipt-label">ALSO THIS WEEK</div>
                      <div className="wrapped-also-list">
                        {card.also_earned.map((extra, eIdx) => (
                          <div
                            key={`${extra.award_key}-${eIdx}`}
                            className={`wrapped-also-item polarity-${extra.polarity}`}
                          >
                            <span className="wrapped-also-tag">
                              {extra.emoji} {extra.short_label}
                            </span>
                            {extra.receipt && (
                              <span className="wrapped-also-receipt">{extra.receipt}</span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {subView === 'ledger' && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Season Shame &amp; Accolades Ledger</h2>
              <div className="manager-name">
                Persisted week-over-week in SQLite · separates self-inflicted coaching blunders
                from schedule bad beats
              </div>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Manager</th>
                  <th className="num">Shame</th>
                  <th className="num">Cursed</th>
                  <th className="num">Accolades</th>
                  <th className="num">Bench Wasted</th>
                  <th className="num">1-Swap Losses</th>
                  <th className="num">Eff %</th>
                  <th className="num">Luck</th>
                  <th>Active Streaks</th>
                </tr>
              </thead>
              <tbody>
                {ledgerRows.map((row) => (
                  <tr key={row.roster_id}>
                    <td>
                      <div className="team-cell">
                        <Avatar src={row.avatar_url} name={row.team_name} />
                        <div>
                          <div className="team-name">{row.display_name}</div>
                          <div className="manager-name">
                            {row.team_name} (#{row.rank})
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="num negative">{row.shame_count}</td>
                    <td className="num">{row.cursed_count}</td>
                    <td className="num positive">{row.accolade_count}</td>
                    <td className="num negative">{row.bench_points_lost.toFixed(1)}</td>
                    <td className="num">{row.one_swap_losses}</td>
                    <td className="num">{row.efficiency_pct.toFixed(1)}%</td>
                    <td className={`num ${row.luck_wins >= 0 ? 'positive' : 'negative'}`}>
                      {row.luck_wins >= 0
                        ? `+${row.luck_wins.toFixed(2)}`
                        : row.luck_wins.toFixed(2)}
                    </td>
                    <td>
                      {row.active_streaks?.length ? (
                        <div className="wrapped-badges">
                          {row.active_streaks.map((st) => (
                            <span key={st.award_key} className="wrapped-repeat-pill">
                              {st.weeks}w {st.label}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="manager-name">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
