# Architecture & Codebase Guide

A plain-English walkthrough of how **Clown Football for Clowns · Fantasy Analytics Dashboard** is organized, how data flows from external APIs to the browser, and what every file in `backend/` and `frontend/` does.

---

## 1. High-Level Data Flow

```text
Browser (React + Vite SPA)
   │  fetch('/api/...')
   ▼
Flask Server (backend/app.py)
   ├── Rate Limiter (before_request: protects AI refresh, POST writes, force-refresh)
   ├── TTL Response Cache (before_request / after_request: 5-min in-memory cache)
   ├── Security Headers (after_request: CSP, X-Frame-Options, nosniff, Referrer-Policy)
   ├── API Blueprint (backend/routes.py)
   │     ├── Sleeper API (backend/sleeper_client.py) ──► api.sleeper.app/v1 & api.sleeper.com/projections
   │     ├── Multi-Platform Providers (backend/providers/) ──► ESPN, Yahoo, FleaFlicker, MFL, Static 2013–2023 ESPN Archive
   │     ├── nflverse Client (backend/nflverse_client.py) ──► stats_player, snap_counts, ffopportunity, db_playerids CSVs
   │     ├── Analytics Engine (backend/analytics/) ──► Playoff odds, Coach Efficiency, Luck, Draft Grades, Season Wrapped
   │     └── SQLite Storage (backend/storage.py) ──► sleeper.db (snapshots, multi-season player stats, Wrapped ledger & AI cache)
   └── SPA Static Catch-All (serves built frontend/dist/index.html + assets in production)
```

---

## 2. Backend File Map (`backend/`)

### Core Server & Infrastructure
| File | What It Does |
| :--- | :--- |
| `backend/app.py` | Flask entrypoint. Registers `api_bp`, sets up the 5-minute in-memory `TTLCache`, enforces per-IP sliding-window rate limits, attaches HTTP security headers (CSP, `X-Frame-Options`, `nosniff`), serves the built React SPA from `frontend/dist/`, and runs the optional background snapshot worker. |
| `backend/routes.py` | Defines every `/api/*` HTTP endpoint. Resolves the active platform (`sleeper`, `archive`, `espn`, `yahoo`, `fleaflicker`, `mfl`), validates inputs (`league_id`, `season`, `week`, `player_id`), calls the appropriate client + analytics functions, and returns JSON. |
| `backend/cache.py` | Thread-safe in-memory `TTLCache` class used by `app.py` to cache `GET /api/*` responses for 5 minutes (bypassed when `?refresh=1` or private auth headers are sent). |
| `backend/storage.py` | SQLite persistence layer (`sleeper.db`). Stores weekly standings/playoff snapshots, synced multi-season player weekly stats, Season Wrapped weekly shame/accolade ledgers, and cached AI manager blurbs. |
| `backend/data_processing.py` | High-level orchestration helpers shared by routes and CLI scripts: 2,000-trial Monte Carlo playoff simulation (`run_playoff_simulation`), single-season draft report builder, and multi-season player stats sync (`sync_league_chain_player_stats`). |
| `backend/save_snapshot.py` | Standalone CLI helper script to save a weekly standings/playoff snapshot directly to SQLite. |
| `backend/start.sh` | Convenience bash script for starting the local Flask backend cleanly on port `5001`. |
| `backend/test_app.py` | Comprehensive `unittest` suite (40 tests) covering all API routes, error handling, caching, multi-platform providers, ESPN Archive, Season Wrapped, security headers, and rate limiting. |

### External Data Clients (`backend/`)
| File | What It Does |
| :--- | :--- |
| `backend/sleeper_client.py` | Talks to Sleeper's public API (`api.sleeper.app/v1`) for leagues, rosters, users, matchups, transactions, drafts, and brackets — plus Sleeper's weekly player projections endpoint (`api.sleeper.com/projections/nfl/{season}/{week}`) scored using your league's exact `scoring_settings`. |
| `backend/nflverse_client.py` | Lightweight, zero-extra-dependency client for open-source `nflverse` / `ffverse` CSV releases (`stats_player`, `snap_counts`, `ffopportunity`, `db_playerids`). Powers Player Modal advanced stats (Snap %, Target Share, Air Yards, WOPR, EPA), Buy-Low / Sell-High Expected FP rankings, and Waiver Wire Usage trends. |

### Multi-Platform Providers (`backend/providers/`)
| File | What It Does |
| :--- | :--- |
| `backend/providers/base.py` | Abstract base class (`LeagueProvider`) and shared HTTP retry/error handling so every platform normalizes data into the exact same JSON shape as Sleeper. |
| `backend/providers/archive.py` | Reads the published static JSON archive (`backend/data/clown_espn_archive.json`) containing all 11 ESPN-era seasons (`2013`–`2023`) of **Clown Football for Clowns** (standings, weekly matchups, player totals by position, and the 11-year ESPN Head-to-Head Rivalry Matrix). Zero cookies/auth required. |
| `backend/providers/espn.py` | Live ESPN Fantasy API adapter (supports public leagues and private leagues via per-request `X-ESPN-S2` / `X-ESPN-SWID` headers, never stored on disk). |
| `backend/providers/yahoo.py` | Live Yahoo Fantasy API adapter (OAuth bearer token via `X-YAHOO-TOKEN` header). |
| `backend/providers/fleaflicker.py` | Live FleaFlicker open public API adapter (no login required). |
| `backend/providers/mfl.py` | Live MyFantasyLeague API adapter (optional `X-MFL-API-KEY` header). |

### Analytics Engine (`backend/analytics/`)
| File | What It Does |
| :--- | :--- |
| `backend/analytics/lineups.py` | Computes Optimal Max PF (exact positional greedy solver), Coach Efficiency %, Bench Points Lost, All-Play Record, Luck Index, and Start / Sit Advisor recommendations. |
| `backend/analytics/drafts.py` | Computes Manager Draft Grades (positional draft rank vs. actual season finish), Biggest Draft Steals (Round 3+), Biggest Draft Busts (Rounds 1–6), and multi-season draft history (2024–2026). |
| `backend/analytics/transactions.py` | Computes the Trade Scorecard (post-trade fantasy points by side) and Best Waiver Wire & Free Agency Pickups (tracking both Post-Pickup Pts and Starter Pts during each pickup stint). |
| `backend/analytics/history.py` | Computes Weekly Standings Progression (Week 1–N), Head-to-Head Rivalry Matrix, and League Awards & Superlatives (Best/Worst Week, Closest Matchup, Biggest Blowout, Best/Worst Coach). |
| `backend/analytics/players.py` | Computes multi-season player career projections (weighted blend of recent weeks + season/career PPG), Floor/Ceiling, Boom/Bust %, and YoY PPG trends. |
| `backend/analytics/dynasty.py` | Computes Dynasty Hub metrics: Future Draft Pick Inventory (Rounds 1–3), average roster age, positional youth profile, and taxi squad tracking. |
| `backend/analytics/wrapped.py` | Computes **Season Wrapped**: 6 mirrored League Slides, weekly Shame/Accolade ledger (including exact slot-eligible One-Swap Losses), 16 unique 1-of-1 Manager Archetypes, and personalized `"What Your Fantasy Team Says About You"` blurbs with league history. |
| `backend/analytics/llm_wrapped.py` | Optional AI beat-writer layer (supports Gemini, OpenAI, or Anthropic via env vars) with SQLite caching and automatic fallback to deterministic templates when no API key is configured. |

---

## 3. Frontend File Map (`frontend/src/`)

| File | What It Does |
| :--- | :--- |
| `frontend/src/App.jsx` | Root React shell. Manages active source/league/season/tab state, clean short URL sync (`/?tab=wrapped`, `/?era=espn&season=2017`, `/?league=dynasty`), theme toggle (Light/Dark), global Home button, and API data fetching. |
| `frontend/src/components/SharedUI.jsx` | Reusable UI primitives: `Avatar` (auto-upgrades `http://` to `https://` with initials fallback), `InfoTip` (`?` portal tooltips), `formatRecord`, and `winPct`. |
| `frontend/src/components/SourceBar.jsx` | Platform registry (`Sleeper`, `ESPN Archive`, `ESPN`, `Yahoo`, `FleaFlicker`, `MFL`), supported tab rules per platform, and optional league/season/auth input bar. |
| `frontend/src/components/PlayoffsView.jsx` | Monte Carlo Playoff Probability table with record, clinched/eliminated status, and projected wins. |
| `frontend/src/components/WeeklyHistoryView.jsx` | Week-by-week standings progression (`Week 1`…`Week N`) + **`End of Season`** full-season summary table, CSV export, and Playoff % Trend table. |
| `frontend/src/components/PlayoffTrendChart.jsx` | Interactive weekly playoff-probability trend matrix across teams. |
| `frontend/src/components/AnalyticsView.jsx` | Coach Efficiency (Max PF) and All-Play Record & Luck Index tables with `?` calculation tooltips. |
| `frontend/src/components/DraftBracketsView.jsx` | Multi-season Draft Report Card (Grades, Top 10 Steals, Top 10 Busts), paginated round-by-round Full Draft Board, and Winners/Losers Playoff Brackets. |
| `frontend/src/components/TradesWaiversView.jsx` | Trade Scorecard, **nflverse Buy-Low / Sell-High Trade Targets**, Best Waiver/FA Pickups (with Starter Pts tooltips), and Waiver Wire Gems (with nflverse Snap % & Target Share trends). |
| `frontend/src/components/AdvisorView.jsx` | Start / Sit Lineup Advisor recommending optimal lineup swaps by roster. |
| `frontend/src/components/RivalriesAwardsView.jsx` | Drag-to-resize Head-to-Head Rivalry Matrix (with sticky team column, clickable pair breakdowns, and 1-click **`Sleeper Era` | `ESPN Era (2013–2023)`** toggle) + League Awards & Superlatives. |
| `frontend/src/components/WrappedView.jsx` | **Season Wrapped** experience: League Wrapped Slides, Personal Manager Wrapped Cards (16 unique archetypes + Accolades + Shame Receipts + `"What Your Fantasy Team Says About You"`), Weekly Feed, and Season Ledger. |
| `frontend/src/components/ChampionsView.jsx` | Past League Champions (2013–2025) with clickable **Standings** & **Players** shortcuts, Championship Trophy Leaderboard, and ESPN-Era & Sleeper-Era All-Time Standings. |
| `frontend/src/components/DynastyView.jsx` | Dynasty Hub: Future Draft Pick Inventory (3 rounds), Roster Age & Contender Profile, Taxi Squads, and Sleeper Username League Lookup. |
| `frontend/src/components/DashboardModals.jsx` | Modals for Schedule Difficulty, Team Profile (starters/bench/IR), and Player Profile (career consistency, **nflverse Advanced Metrics**, draft history, and transactions). |
| `frontend/src/components/FaqView.jsx` | Plain-English FAQ explaining every analytics formula with worked examples. |
| `frontend/src/utils/csv.js` | Browser-side CSV generator and download helper for exporting tables. |
| `frontend/src/index.css` | Complete design system (CSS custom properties for Dark/Light themes, responsive grids, tables, badges, and Wrapped card styles). |

---

## 4. Key API Endpoints Reference

| Endpoint | Description |
| :--- | :--- |
| `GET /api/health` | Health check (`{"status": "ok"}`). |
| `GET /api/league` | League summary, settings, and NFL week state. |
| `GET /api/standings` | Sorted league standings with team/manager metadata and avatars. |
| `GET /api/matchups/<week>` | Paired weekly matchups with live Sleeper weekly projections (fallback to rolling PPG). |
| `GET /api/playoffs` | 2,000-trial Monte Carlo playoff probabilities. |
| `GET /api/weekly-history` | Week-by-week standings progression + weekly playoff % trend. |
| `GET /api/top-players` | Top players by position (season or single week) with career projections. |
| `GET /api/players/<id>/history` | Player career stats, draft/transaction history, and **nflverse** advanced metrics. |
| `GET /api/analytics` | Coach Efficiency (Max PF) and All-Play Luck Index. |
| `GET /api/draft-report` | Multi-season draft grades, steals, busts, and full draft board. |
| `GET /api/brackets` | Winners and consolation playoff brackets. |
| `GET /api/trades` | Completed trades scorecard + best waiver/FA pickups. |
| `GET /api/waivers` | Available free agents enriched with nflverse Snap % & Target Share. |
| `GET /api/nflverse/buy-low-sell-high` | Expected Fantasy Points (xFP) vs. Actual Points trade targets mapped to league owners. |
| `GET /api/advisor/<roster_id>` | Start / Sit lineup recommendations for a specific roster. |
| `GET /api/rivalries-awards` | Head-to-Head Rivalry Matrix and League Superlatives (supports both Sleeper and 11-year ESPN Archive). |
| `GET /api/wrapped` | Full Season Wrapped payload (slides, 16 unique manager cards, weekly feed, SQLite ledger). |
| `GET /api/seasons` | Linked multi-season Sleeper history and career standings. |
| `GET /api/espn-archive` | Published 2013–2023 ESPN Archive summary for Clown Football for Clowns. |
| `GET /api/dynasty` | Dynasty future picks, roster age, and taxi squad report. |
