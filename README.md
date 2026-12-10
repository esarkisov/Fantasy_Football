# Clown Football for Clowns · Fantasy Analytics Dashboard

Full-stack fantasy football analytics platform built with **Flask**, **SQLite**, **React + Vite**, **Sleeper API**, **open-source `nflverse` data**, and a published **2013–2023 ESPN League Archive**.

> Want to understand how every file and calculation works? See **[ARCHITECTURE.md](./ARCHITECTURE.md)** for a complete file-by-file map, data-flow diagram, and API reference.

---

## Features
- **Standings, Schedule Difficulty & Monte Carlo Playoff Odds** (2,000-trial simulator)
- **Weekly Matchups with Live Sleeper Projections** (scored using your league's exact `scoring_settings`, with automatic rolling-PPG fallback)
- **Weekly History & Standings Progression** (`Week 1`–`Week N` + **`End of Season`** full-season summary & CSV export)
- **Season Wrapped** (League Wrapped Slides, 16 unique 1-of-1 Manager Archetypes, Accolades, Shame Receipts, and `"What Your Fantasy Team Says About You"` with historical context)
- **`nflverse` Advanced Analytics** (Player Modal Snap % / Target Share / Air Yards / WOPR / EPA, Buy-Low & Sell-High Expected Points Trade Targets, and Waiver Wire Usage trends)
- **Past League Champions (2013–2025)** with clickable Standings & Players views across both ESPN and Sleeper eras
- **Head-to-Head Rivalry Matrix** (resizable, sticky columns, 1-click **`Sleeper Era` | `ESPN Era (2013–2023)`** toggle) & **League Awards**
- **Draft Report Card** (multi-season 2024–2026 grades, Top 10 Steals, Top 10 Busts, round-by-round board) & **Playoff Brackets**
- **Trades Scorecard, Best Waiver/FA Pickups, Start/Sit Advisor, & Dynasty Hub**
- **Multi-Platform Support**: Sleeper, Published ESPN Archive (2013–2023), ESPN, Yahoo, FleaFlicker, and MyFantasyLeague
- **Production Hardening**: HTTP Security Headers (CSP, `X-Frame-Options`, `nosniff`), per-IP rate limiting on expensive/write endpoints, 5-minute TTL response cache, and strict input validation

---

## Local Development

```bash
# 1. Start the Flask/Gunicorn backend (port 5001)
backend/myenv/bin/gunicorn --chdir backend app:app --workers 1 --threads 4 --bind 127.0.0.1:5001

# 2. Start the Vite React dev server (port 3000, proxying /api -> 127.0.0.1:5001)
npm --prefix frontend run dev
```

### Run Tests & Production Build
```bash
# Run all 40 backend unit tests
backend/myenv/bin/python -m unittest discover -s backend -v

# Build the production React bundle into frontend/dist/
npm --prefix frontend run build
```

---

## Production Deployment (Render)

Flask serves both the `/api/*` backend and the compiled React SPA (`frontend/dist/`) from a single service (`render.yaml` + `Procfile`):
1. Push changes to `main` on GitHub — Render auto-builds `frontend/dist/`, installs `backend/requirements.txt`, and launches `gunicorn`.
2. Optional: Add a custom domain under **Render → Settings → Custom Domains** (free automatic HTTPS via Let's Encrypt).
