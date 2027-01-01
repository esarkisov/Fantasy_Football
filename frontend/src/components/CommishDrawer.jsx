import React, { useEffect, useMemo, useRef, useState } from 'react';

function renderInlineFormatting(text) {
  const parts = [];
  const regex = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let lastIndex = 0;
  let match;
  let keyIdx = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(<strong key={`b-${keyIdx++}`}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith('*') && token.endsWith('*')) {
      parts.push(<em key={`i-${keyIdx++}`}>{token.slice(1, -1)}</em>);
    }
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function FormattedMessage({ text }) {
  const blocks = useMemo(() => {
    const lines = String(text || '').split('\n');
    const out = [];
    let listItems = [];

    const flushList = () => {
      if (listItems.length > 0) {
        out.push({ type: 'list', items: listItems });
        listItems = [];
      }
    };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        flushList();
        continue;
      }
      if (/^[-•*]\s+/.test(line)) {
        listItems.push(line.replace(/^[-•*]\s+/, ''));
      } else {
        flushList();
        out.push({ type: 'p', text: line });
      }
    }
    flushList();
    return out;
  }, [text]);

  return (
    <div className="commish-msg-body">
      {blocks.map((block, idx) =>
        block.type === 'list' ? (
          <ul key={`ul-${idx}`} className="commish-list">
            {block.items.map((item, j) => (
              <li key={`li-${j}`}>{renderInlineFormatting(item)}</li>
            ))}
          </ul>
        ) : (
          <p key={`p-${idx}`}>{renderInlineFormatting(block.text)}</p>
        )
      )}
    </div>
  );
}

export default function CommishDrawer({
  source,
  leagueId,
  leagueName,
  season,
  sourceHeaders,
  standings,
  myRosterId,
  myTeamName,
  onSelectMyRosterId,
  week,
  open: controlledOpen,
  onOpenChange,
  onToast,
  pendingPrompt,
  onConsumedPrompt,
}) {
  const [internalOpen, setInternalOpen] = useState(false);
  const open = controlledOpen !== undefined ? controlledOpen : internalOpen;
  const setOpen = (next) => {
    const resolved = typeof next === 'function' ? next(open) : next;
    if (onOpenChange) {
      onOpenChange(resolved);
    } else {
      setInternalOpen(resolved);
    }
  };
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [copiedId, setCopiedId] = useState('');

  const listRef = useRef(null);
  const inputRef = useRef(null);
  const abortRef = useRef(null);
  const lastPromptIdRef = useRef(null);

  // Abort any in-flight request and clear thread when switching leagues or platforms
  useEffect(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setMessages([]);
    setError('');
    setSending(false);
  }, [source, leagueId, season]);

  // Abort any in-flight request on unmount
  useEffect(
    () => () => {
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
      }
    },
    []
  );

  useEffect(() => {
    if (open && inputRef.current) {
      inputRef.current.focus();
    }
  }, [open]);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, sending, open]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);

  // Auto-fire contextual prompts triggered from Matchups, Advisor, or Trade Calculator
  useEffect(() => {
    if (!open || !pendingPrompt?.text || pendingPrompt.id === lastPromptIdRef.current) {
      return;
    }
    lastPromptIdRef.current = pendingPrompt.id;
    const promptText = pendingPrompt.text;
    const promptWeek = pendingPrompt.week;
    if (onConsumedPrompt) onConsumedPrompt();
    sendQuestion(promptText, { force: true, weekOverride: promptWeek });
  }, [open, pendingPrompt]);

  const starterPrompts = useMemo(() => {
    const isSleeper = source === 'sleeper';
    if (!isSleeper) {
      return [
        'Summarize the standings this season',
        'Who had the best and worst season?',
        'Roast the bottom team in the standings',
      ];
    }
    return [
      myTeamName ? `Fix my lineup for ${myTeamName} this week` : 'Who has BYE or Out starters this week?',
      'Best available waiver wire adds right now',
      myTeamName ? 'Find me a fair trade to upgrade my starters' : 'Who are the biggest playoff contenders?',
      'How do the playoff odds look right now?',
      myTeamName ? 'Roast my matchup opponent this week' : 'Give me a savage roast of the league',
    ];
  }, [source, myTeamName]);

  async function sendQuestion(rawText, { force = false, weekOverride = undefined } = {}) {
    const question = String(rawText || '').trim();
    if (!question || (sending && !force)) return;

    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: question,
    };
    const nextHistory = [...messages, userMsg].slice(-8).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setError('');
    setSending(true);

    try {
      const resp = await fetch('/api/commish', {
        method: 'POST',
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(sourceHeaders || {}),
        },
        body: JSON.stringify({
          message: question,
          source,
          league_id: leagueId,
          season,
          roster_id: myRosterId,
          week: weekOverride || week || undefined,
          history: nextHistory.slice(0, -1),
        }),
      });
      const json = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(json.error || `Request failed (${resp.status})`);
      }
      if (controller.signal.aborted) return;
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: json.reply || 'No response from The Commish.',
          meta: json.context_team || json.league_name || '',
        },
      ]);
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setError(err.message || 'Could not reach The Commish right now.');
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setSending(false);
      }
    }
  }

  async function handleCopy(id, text) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      if (onToast) onToast('Copied reply to clipboard');
      setTimeout(() => setCopiedId((cur) => (cur === id ? '' : cur)), 1800);
    } catch {
      setCopiedId('');
    }
  }

  return (
    <>
      {!open && (
        <button
          type="button"
          className="commish-fab"
          onClick={() => setOpen(true)}
          aria-label="Open The Commish assistant"
        >
          <span className="commish-fab-icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              <path d="M8 9h8" />
              <path d="M8 13h5" />
            </svg>
          </span>
          <span className="commish-fab-label">The Commish</span>
        </button>
      )}

      {open && (
        <div
          className="commish-backdrop"
          role="presentation"
          onClick={(e) => {
            if (e.target === e.currentTarget) setOpen(false);
          }}
        >
          <aside className="commish-drawer" role="dialog" aria-label="The Commish chat">
            <div className="commish-header">
              <div className="commish-title-wrap">
                <div className="commish-title-row">
                  <span className="commish-live-dot" aria-hidden="true" />
                  <h3>The Commish</h3>
                </div>
                <div className="commish-subtitle">
                  {leagueName || 'Active League'}
                  {myTeamName ? ` · ${myTeamName}` : ''}
                </div>
              </div>
              <div className="commish-header-actions">
                {messages.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={() => {
                      if (abortRef.current) {
                        abortRef.current.abort();
                        abortRef.current = null;
                      }
                      setMessages([]);
                      setError('');
                      setSending(false);
                    }}
                  >
                    Clear
                  </button>
                )}
                <button
                  type="button"
                  className="commish-close-btn"
                  onClick={() => setOpen(false)}
                  aria-label="Close The Commish"
                >
                  ×
                </button>
              </div>
            </div>

            {source === 'sleeper' && Array.isArray(standings) && standings.length > 0 && onSelectMyRosterId && (
              <div className="commish-team-bar">
                <label htmlFor="commish-team-select" className="commish-team-label">
                  Your Team
                </label>
                <select
                  id="commish-team-select"
                  className="commish-team-select"
                  value={myRosterId ?? ''}
                  onChange={(e) => onSelectMyRosterId(e.target.value)}
                >
                  <option value="">Select your team...</option>
                  {standings.map((t) => (
                    <option key={t.roster_id} value={t.roster_id}>
                      {t.team_name} ({t.display_name})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="commish-messages" ref={listRef}>
              {messages.length === 0 ? (
                <div className="commish-welcome">
                  <div className="commish-welcome-badge">LIVE LEAGUE DESK</div>
                  <p className="commish-welcome-copy">
                    Ask me anything about your league — BYE-week traps, Start/Sit calls, live
                    waivers, FantasyCalc trade ideas, playoff paths, or group-chat roasts backed by
                    real receipts.
                  </p>
                  <div className="commish-chips">
                    {starterPrompts.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        className="commish-chip"
                        onClick={() => sendQuestion(prompt)}
                        disabled={sending}
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.map((msg) => (
                  <div key={msg.id} className={`commish-bubble commish-bubble-${msg.role}`}>
                    <div className="commish-bubble-head">
                      <span className="commish-sender">
                        {msg.role === 'assistant' ? 'The Commish' : 'You'}
                      </span>
                      {msg.role === 'assistant' && (
                        <button
                          type="button"
                          className="commish-copy-btn"
                          onClick={() => handleCopy(msg.id, msg.content)}
                        >
                          {copiedId === msg.id ? 'Copied' : 'Copy'}
                        </button>
                      )}
                    </div>
                    {msg.role === 'assistant' ? (
                      <FormattedMessage text={msg.content} />
                    ) : (
                      <div className="commish-msg-body">
                        <p>{msg.content}</p>
                      </div>
                    )}
                  </div>
                ))
              )}

              {sending && (
                <div className="commish-bubble commish-bubble-assistant commish-typing">
                  <div className="commish-bubble-head">
                    <span className="commish-sender">The Commish</span>
                  </div>
                  <div className="commish-typing-dots">
                    Checking the receipts<span>.</span>
                    <span>.</span>
                    <span>.</span>
                  </div>
                </div>
              )}

              {error && <div className="commish-error">{error}</div>}
            </div>

            <form
              className="commish-form"
              onSubmit={(e) => {
                e.preventDefault();
                sendQuestion(input);
              }}
            >
              <label className="sr-only" htmlFor="commish-input">
                Ask The Commish
              </label>
              <input
                ref={inputRef}
                id="commish-input"
                type="text"
                className="commish-input"
                placeholder="Ask The Commish about lineups, trades, waivers, roasts..."
                value={input}
                maxLength={600}
                disabled={sending}
                onChange={(e) => setInput(e.target.value)}
              />
              <button
                type="submit"
                className="btn btn-primary commish-send-btn"
                disabled={sending || !input.trim()}
              >
                Send
              </button>
            </form>
          </aside>
        </div>
      )}
    </>
  );
}
