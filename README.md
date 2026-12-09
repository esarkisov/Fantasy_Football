# Sleeper Fantasy League Dashboard

Full-stack fantasy football analytics dashboard powered by the [Sleeper API](https://docs.sleeper.com/), Flask, SQLite, and React + Vite.

## Features
- **Standings, Schedule Difficulty & Playoff Probability** (2,000-trial Monte Carlo simulator)
- **Weekly Matchups & Clickable Team Profiles** (Starters, Bench, IR, positional breakdown)
- **Manager Analytics & Luck** (Coach Efficiency / Optimal Max PF & All-Play Luck Index)
- **Draft Report Card & Playoff Brackets** (Multi-season 2024–2026 grades, steals, busts, round-by-round draft board)
- **Trades, Best Waiver/FA Pickups & Available Free Agents**
- **Start / Sit Lineup Advisor**, **Head-to-Head Rivalry Matrix**, and **League Awards**
- **Dynasty Hub & Redraft/Dynasty Switcher** (Future draft pick inventory, roster age, taxi squads, username lookup)
- **Weekly SQLite Snapshot History** & **Multi-Season Player Stats/Projections**

## Local Development

```bash
# 1. Start Flask backend (port 5001)
backend/myenv/bin/python backend/app.py

# 2. Start Vite frontend (port 3000, proxying /api -> 127.0.0.1:5001)
npm --prefix frontend run dev
```

Run backend unit tests:
```bash
backend/myenv/bin/python -m unittest discover -s backend -v
```

## Production Deployment (Single Service)

Flask automatically serves the built React app from `frontend/dist/` alongside `/api/*`.

### Build & Run Locally in Production Mode
```bash
npm --prefix frontend run build
backend/myenv/bin/gunicorn --chdir backend app:app --workers 1 --threads 4 --bind 0.0.0.0:5001
```

### Deploy to Render (Recommended)
1. Push this repository to GitHub (`git init && git add . && git commit -m "Initial commit"`).
2. In Render, choose **New + → Blueprint** and connect your GitHub repo (`render.yaml` is included).
3. Render builds `frontend/dist/`, installs `backend/requirements.txt`, mounts `/var/data` for `sleeper.db`, and starts `gunicorn`.
   *(Note: Render's persistent disk requires a paid Starter instance; on a free tier you can remove the `disk:` block in `render.yaml` and `sleeper.db` will recreate automatically on restart.)*
