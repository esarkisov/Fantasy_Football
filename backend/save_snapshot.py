"""CLI job to capture a weekly Sleeper league snapshot into SQLite."""

import sys

import app as backend_app


def main() -> int:
    raw_league_id = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        league_id = backend_app.validate_league_id(raw_league_id)
        payload = backend_app.compute_and_save_playoffs(league_id, auto_save=True)
    except backend_app.SleeperAPIError as exc:
        print(f"Snapshot failed ({exc.status_code}): {exc.message}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive CLI guard
        print(f"Unexpected snapshot error: {exc}", file=sys.stderr)
        return 1

    snap = payload.get("snapshot") or {}
    action = "Created" if snap.get("created") else "Updated"
    print(
        f"{action} snapshot #{snap.get('snapshot_id')} for league {snap.get('league_id')} "
        f"(Season {snap.get('season')}, Week {snap.get('week')}) at {snap.get('captured_at')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
