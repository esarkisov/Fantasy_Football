import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

import app as backend_app


SAMPLE_LEAGUE = {
    "league_id": "1389533742569127936",
    "name": "Gridiron Legends",
    "season": "2026",
    "status": "in_season",
    "sport": "nfl",
    "total_rosters": 2,
    "avatar": "league_avatar_1",
    "settings": {"playoff_week_start": 15, "leg": 8},
}

SAMPLE_NFL_STATE = {
    "week": 8,
    "season": "2026",
    "season_type": "regular",
}

SAMPLE_ROSTERS = [
    {
        "roster_id": 1,
        "owner_id": "u1",
        "settings": {
            "wins": 5,
            "losses": 2,
            "ties": 0,
            "fpts": 890,
            "fpts_decimal": 45,
            "fpts_against": 810,
            "fpts_against_decimal": 12,
            "waiver_position": 2,
        },
        "metadata": {"streak": "W2", "record": "WLWWLWW"},
    },
    {
        "roster_id": 2,
        "owner_id": "u2",
        "settings": {
            "wins": 6,
            "losses": 1,
            "ties": 0,
            "fpts": 925,
            "fpts_decimal": 8,
            "fpts_against": 780,
            "fpts_against_decimal": 5,
            "waiver_position": 1,
        },
        "metadata": {"streak": "W4", "record": "WWWWLWW"},
    },
]

SAMPLE_USERS = [
    {
        "user_id": "u1",
        "username": "alice",
        "display_name": "Alice",
        "avatar": "av1",
        "metadata": {"team_name": "Alice's Aces"},
    },
    {
        "user_id": "u2",
        "username": "bob",
        "display_name": "Bob",
        "avatar": None,
        "metadata": {},
    },
]

SAMPLE_MATCHUPS = [
    {"roster_id": 1, "matchup_id": 1, "points": 118.42},
    {"roster_id": 2, "matchup_id": 1, "points": 131.65},
]


def make_mock_response(payload, status_code=200):
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = payload
    mock_resp.raise_for_status.return_value = None
    return mock_resp


class BackendAppTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._prev_db = os.environ.get("SNAPSHOT_DB_PATH")
        os.environ["SNAPSHOT_DB_PATH"] = os.path.join(self._tmpdir.name, "test_sleeper.db")
        backend_app.app.config["TESTING"] = True
        backend_app.response_cache.clear()
        backend_app._players_mem_cache.clear()
        self.client = backend_app.app.test_client()

    def tearDown(self):
        backend_app.response_cache.clear()
        backend_app._players_mem_cache.clear()
        if self._prev_db is None:
            os.environ.pop("SNAPSHOT_DB_PATH", None)
        else:
            os.environ["SNAPSHOT_DB_PATH"] = self._prev_db
        self._tmpdir.cleanup()

    def test_health(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})

    @patch("app.http_session.get")
    def test_get_league(self, mock_get):
        def side_effect(url, **kwargs):
            if url.endswith("/state/nfl"):
                return make_mock_response(SAMPLE_NFL_STATE)
            return make_mock_response(SAMPLE_LEAGUE)

        mock_get.side_effect = side_effect
        res = self.client.get("/api/league")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["name"], "Gridiron Legends")
        self.assertEqual(data["nfl_state"]["week"], 8)
        self.assertEqual(data["avatar_url"], "https://sleepercdn.com/avatars/thumbs/league_avatar_1")

    @patch("app.http_session.get")
    def test_get_standings_joins_users_and_sorts(self, mock_get):
        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            raise AssertionError(f"Unexpected URL: {url}")

        mock_get.side_effect = side_effect
        res = self.client.get("/api/standings")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["rank"], 1)
        self.assertEqual(data[0]["team_name"], "Bob")
        self.assertEqual(data[0]["fpts"], 925.08)
        self.assertEqual(data[1]["rank"], 2)
        self.assertEqual(data[1]["team_name"], "Alice's Aces")
        self.assertEqual(data[1]["fpts_against"], 810.12)
        self.assertEqual(data[1]["avatar_url"], "https://sleepercdn.com/avatars/thumbs/av1")

    @patch("app.http_session.get")
    def test_get_matchups_pairs_teams(self, mock_get):
        def side_effect(url, **kwargs):
            if url.endswith("/matchups/8"):
                return make_mock_response(SAMPLE_MATCHUPS)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            raise AssertionError(f"Unexpected URL: {url}")

        mock_get.side_effect = side_effect
        res = self.client.get("/api/matchups/8")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["week"], 8)
        self.assertEqual(len(data["matchups"]), 1)
        teams = data["matchups"][0]["teams"]
        self.assertEqual(teams[0]["team_name"], "Bob")
        self.assertEqual(teams[0]["points"], 131.65)
        self.assertEqual(teams[0]["projected_points"], 132.15)
        self.assertEqual(teams[0]["projection_source"], "team_avg")
        self.assertEqual(teams[1]["team_name"], "Alice's Aces")
        self.assertEqual(teams[1]["projected_points"], 127.21)
        self.assertEqual(data["matchups"][0]["projected_total"], 259.36)
        self.assertEqual(data["matchups"][0]["projected_margin"], 4.94)

    @patch("app.http_session.get")
    def test_get_matchups_unplayed_week_uses_starter_projections(self, mock_get):
        import storage

        storage.upsert_season_player_stats(
            league_id=SAMPLE_LEAGUE["league_id"],
            season="2026",
            status="in_season",
            rows=[
                (1, "qb1", 1, 24.0, 1),
                (2, "qb1", 1, 26.0, 1),
                (1, "rb1", 1, 18.0, 1),
                (2, "rb1", 1, 20.0, 1),
                (1, "qb2", 2, 16.0, 1),
                (2, "qb2", 2, 18.0, 1),
                (1, "rb2", 2, 12.0, 1),
                (2, "rb2", 2, 14.0, 1),
            ],
        )

        unplayed_week14 = [
            {"roster_id": 1, "matchup_id": 1, "points": 0.0, "starters": ["qb1", "rb1"]},
            {"roster_id": 2, "matchup_id": 1, "points": 0.0, "starters": ["qb2", "rb2"]},
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/matchups/14"):
                return make_mock_response(unplayed_week14)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            raise AssertionError(f"Unexpected URL: {url}")

        mock_get.side_effect = side_effect
        res = self.client.get("/api/matchups/14")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        matchup = data["matchups"][0]
        # Alice's starters project 25.0 + 19.0 = 44.0 vs Bob's 17.0 + 13.0 = 30.0
        self.assertEqual(matchup["teams"][0]["team_name"], "Alice's Aces")
        self.assertEqual(matchup["teams"][0]["projected_points"], 44.0)
        self.assertEqual(matchup["teams"][0]["projection_source"], "starters")
        self.assertEqual(matchup["teams"][1]["projected_points"], 30.0)
        self.assertEqual(matchup["projected_total"], 74.0)
        self.assertEqual(matchup["projected_margin"], 14.0)

    def test_invalid_league_id_returns_400(self):
        res = self.client.get("/api/standings?league_id=not-numeric")
        self.assertEqual(res.status_code, 400)

    def test_invalid_week_returns_400(self):
        res = self.client.get("/api/matchups/25")
        self.assertEqual(res.status_code, 400)

    @patch("app.http_session.get", side_effect=requests.Timeout("timed out"))
    def test_timeout_returns_504(self, _mock_get):
        res = self.client.get("/api/standings")
        self.assertEqual(res.status_code, 504)
        self.assertIn("timed out", res.get_json()["error"].lower())

    @patch("app.http_session.get", side_effect=requests.ConnectionError("dns failed"))
    def test_connection_error_returns_503(self, _mock_get):
        res = self.client.get("/api/standings")
        self.assertEqual(res.status_code, 503)
        self.assertIn("connect", res.get_json()["error"].lower())

    @patch("app.http_session.get")
    def test_http_errors_return_meaningful_messages(self, mock_get):
        # 429 rate limit
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.raise_for_status.side_effect = requests.HTTPError(response=resp_429)
        mock_get.return_value = resp_429
        r429 = self.client.get("/api/standings")
        self.assertEqual(r429.status_code, 429)
        self.assertIn("rate limit", r429.get_json()["error"].lower())

        # 503 upstream failure
        resp_503 = MagicMock()
        resp_503.status_code = 503
        resp_503.raise_for_status.side_effect = requests.HTTPError(response=resp_503)
        mock_get.return_value = resp_503
        r503 = self.client.get("/api/standings")
        self.assertEqual(r503.status_code, 502)
        self.assertIn("503", r503.get_json()["error"])

    @patch("app.http_session.get")
    def test_invalid_json_returns_502(self, mock_get):
        bad_resp = MagicMock()
        bad_resp.status_code = 200
        bad_resp.raise_for_status.return_value = None
        bad_resp.json.side_effect = ValueError("not json")
        mock_get.return_value = bad_resp
        res = self.client.get("/api/standings")
        self.assertEqual(res.status_code, 502)
        self.assertIn("json", res.get_json()["error"].lower())

    @patch("app.http_session.get")
    def test_get_playoff_odds_in_season(self, mock_get):
        league_payload = {
            **SAMPLE_LEAGUE,
            "settings": {"playoff_week_start": 10, "playoff_teams": 1, "leg": 8},
        }

        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week <= 7:
                    return make_mock_response([
                        {"roster_id": 1, "matchup_id": 1, "points": 115.0},
                        {"roster_id": 2, "matchup_id": 1, "points": 135.0},
                    ])
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 0},
                    {"roster_id": 2, "matchup_id": 1, "points": 0},
                ])
            return make_mock_response(league_payload)

        mock_get.side_effect = side_effect
        res = self.client.get("/api/playoffs")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["playoff_teams"], 1)
        self.assertEqual(data["completed_weeks"], 7)
        self.assertEqual(data["remaining_weeks"], 2)
        self.assertEqual(data["simulations"], 2000)
        self.assertEqual(len(data["teams"]), 2)
        bob = next(t for t in data["teams"] if t["roster_id"] == 2)
        alice = next(t for t in data["teams"] if t["roster_id"] == 1)
        self.assertGreater(bob["playoff_pct"], alice["playoff_pct"])
        self.assertAlmostEqual(bob["playoff_pct"] + alice["playoff_pct"], 100.0, places=0)

    @patch("app.http_session.get")
    def test_get_playoff_odds_completed_season(self, mock_get):
        league_payload = {
            **SAMPLE_LEAGUE,
            "status": "complete",
            "settings": {"playoff_week_start": 8, "playoff_teams": 1, "leg": 8},
        }

        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response(SAMPLE_MATCHUPS)
            return make_mock_response(league_payload)

        mock_get.side_effect = side_effect
        res = self.client.get("/api/playoffs")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["remaining_weeks"], 0)
        self.assertEqual(data["simulations"], 0)
        self.assertEqual(data["teams"][0]["playoff_pct"], 100.0)
        self.assertEqual(data["teams"][1]["playoff_pct"], 0.0)
        self.assertIsNotNone(data["snapshot"])
        self.assertTrue(data["snapshot"]["created"])

        # Re-fetching the same week updates the existing snapshot without duplicating rows
        res_again = self.client.get("/api/playoffs")
        self.assertEqual(res_again.status_code, 200)
        self.assertFalse(res_again.get_json()["snapshot"]["created"])

        list_res = self.client.get("/api/snapshots")
        self.assertEqual(list_res.status_code, 200)
        list_data = list_res.get_json()
        self.assertEqual(len(list_data["snapshots"]), 1)
        self.assertEqual(list_data["snapshots"][0]["week"], 8)
        self.assertEqual(len(list_data["trend"]), 2)

        snap_id = list_data["snapshots"][0]["id"]
        detail_res = self.client.get(f"/api/snapshots/{snap_id}")
        self.assertEqual(detail_res.status_code, 200)
        detail = detail_res.get_json()
        self.assertEqual(len(detail["teams"]), 2)
        self.assertEqual(detail["matchups"]["week"], 8)

    @patch("app.http_session.get")
    def test_post_snapshot_and_missing_snapshot_404(self, mock_get):
        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response(SAMPLE_MATCHUPS)
            return make_mock_response(SAMPLE_LEAGUE)

        mock_get.side_effect = side_effect
        # Admin-only: disabled without ADMIN_TOKEN, 401 with a wrong/missing token
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ADMIN_TOKEN", None)
            self.assertEqual(self.client.post("/api/snapshots").status_code, 403)
        with patch.dict(os.environ, {"ADMIN_TOKEN": "s3cret"}):
            self.assertEqual(self.client.post("/api/snapshots").status_code, 401)
            self.assertEqual(
                self.client.post("/api/snapshots", headers={"X-Admin-Token": "wrong"}).status_code, 401
            )
            post_res = self.client.post("/api/snapshots", headers={"X-Admin-Token": "s3cret"})
        self.assertEqual(post_res.status_code, 201)
        self.assertIn("snapshot", post_res.get_json())

        missing_res = self.client.get("/api/snapshots/9999")
        self.assertEqual(missing_res.status_code, 404)

    @patch("app.http_session.get")
    def test_get_top_players_by_position_and_caches_players(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Josh Allen", "position": "QB", "team": "BUF"},
            "p2": {"full_name": "Lamar Jackson", "position": "QB", "team": "BAL"},
            "p3": {"full_name": "Ja'Marr Chase", "position": "WR", "team": "CIN"},
            "DET": {"first_name": "Detroit", "last_name": "Lions", "position": "DEF", "team": "DET"},
        }
        players_fetch_count = 0

        def side_effect(url, **kwargs):
            nonlocal players_fetch_count
            if url.endswith("/players/nfl"):
                players_fetch_count += 1
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week == 1:
                    return make_mock_response([
                        {
                            "roster_id": 1,
                            "starters": ["p1", "p3"],
                            "players_points": {"p1": 28.4, "p3": 24.1},
                        },
                        {
                            "roster_id": 2,
                            "starters": ["p2", "DET"],
                            "players_points": {"p2": 31.2, "DET": 12.0},
                        },
                    ])
                if week == 2:
                    return make_mock_response([
                        {"roster_id": 1, "starters": ["p1"], "players_points": {"p1": 20.0}},
                        {"roster_id": 2, "starters": ["p2"], "players_points": {"p2": 10.0}},
                    ])
                return make_mock_response([])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "settings": {"playoff_week_start": 15, "leg": 2},
            })

        mock_get.side_effect = side_effect
        res = self.client.get("/api/top-players?scope=season&limit=5")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(players_fetch_count, 1)

        positions = {item["position"]: item["players"] for item in data["positions"]}
        self.assertIn("QB", positions)
        self.assertIn("WR", positions)
        self.assertIn("DEF", positions)
        self.assertEqual(positions["QB"][0]["name"], "Josh Allen")
        self.assertEqual(positions["QB"][0]["total_points"], 48.4)
        self.assertEqual(positions["QB"][1]["name"], "Lamar Jackson")
        self.assertEqual(positions["DEF"][0]["name"], "Detroit Lions")

        # Second call for a single week reuses the 24h SQLite players cache
        week_res = self.client.get("/api/top-players?scope=week&week=1")
        self.assertEqual(week_res.status_code, 200)
        self.assertEqual(players_fetch_count, 1)
        week_positions = {item["position"]: item["players"] for item in week_res.get_json()["positions"]}
        self.assertEqual(week_positions["QB"][0]["name"], "Lamar Jackson")
        self.assertEqual(week_positions["QB"][0]["total_points"], 31.2)

        # Page 2 with limit=1 returns the #2 ranked QB while preserving rank
        paged_res = self.client.get("/api/top-players?scope=season&position=QB&limit=1&page=2")
        self.assertEqual(paged_res.status_code, 200)
        paged_data = paged_res.get_json()
        self.assertEqual(len(paged_data["positions"]), 1)
        qb_group = paged_data["positions"][0]
        self.assertEqual(qb_group["total_players"], 2)
        self.assertEqual(qb_group["total_pages"], 2)
        self.assertEqual(qb_group["players"][0]["rank"], 2)
        self.assertEqual(qb_group["players"][0]["name"], "Lamar Jackson")

    def test_top_players_invalid_scope_returns_400(self):
        res = self.client.get("/api/top-players?scope=invalid")
        self.assertEqual(res.status_code, 400)

    @patch("app.http_session.get")
    def test_get_player_history_drafted_and_transactions(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Josh Allen", "position": "QB", "team": "BUF"},
        }

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/drafts"):
                return make_mock_response([
                    {"draft_id": "d1", "season": "2026", "type": "snake"},
                ])
            if url.endswith("/draft/d1/picks"):
                return make_mock_response([
                    {
                        "player_id": "p1",
                        "picked_by": "u1",
                        "roster_id": 1,
                        "round": 3,
                        "draft_slot": 4,
                        "pick_no": 28,
                        "is_keeper": False,
                    }
                ])
            if "/transactions/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week == 5:
                    return make_mock_response([
                        {
                            "transaction_id": "tx1",
                            "type": "trade",
                            "status": "complete",
                            "created": 1700000000000,
                            "adds": {"p1": 2},
                            "drops": {"p1": 1},
                            "settings": {},
                        }
                    ])
                return make_mock_response([])
            if "/matchups/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week == 1:
                    return make_mock_response([
                        {"roster_id": 1, "starters": ["p1"], "players_points": {"p1": 28.4}},
                    ])
                return make_mock_response([])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "settings": {"playoff_week_start": 15, "leg": 5},
            })

        mock_get.side_effect = side_effect
        res = self.client.get("/api/players/p1/history")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["player"]["name"], "Josh Allen")
        self.assertEqual(data["player"]["total_points"], 28.4)
        self.assertEqual(len(data["draft"]), 1)
        self.assertEqual(data["draft"][0]["round"], 3)
        self.assertEqual(data["draft"][0]["pick_no"], 28)
        self.assertEqual(data["draft"][0]["team_name"], "Alice's Aces")
        self.assertEqual(len(data["transactions"]), 1)
        self.assertEqual(data["transactions"][0]["type"], "trade")
        self.assertEqual(data["transactions"][0]["added_to_team"], "Bob")
        self.assertEqual(len(data["weekly_scores"]), 1)
        self.assertTrue(data["weekly_scores"][0]["started"])

    def test_get_player_history_invalid_id(self):
        res = self.client.get("/api/players/bad-id!/history")
        self.assertEqual(res.status_code, 400)

    @patch("app.http_session.get")
    def test_get_analytics_coach_efficiency_and_luck(self, mock_get):
        players_payload = {
            "qb1": {"full_name": "QB One", "position": "QB", "team": "BUF"},
            "rb1": {"full_name": "RB One", "position": "RB", "team": "SF"},
            "rb2": {"full_name": "RB Two", "position": "RB", "team": "DET"},
        }
        rosters = [
            {**SAMPLE_ROSTERS[0], "settings": {**SAMPLE_ROSTERS[0]["settings"], "wins": 1, "losses": 0}},
            {**SAMPLE_ROSTERS[1], "settings": {**SAMPLE_ROSTERS[1]["settings"], "wins": 0, "losses": 1}},
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(rosters)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([
                    {
                        "roster_id": 1,
                        "starters": ["qb1", "rb1"],
                        "players_points": {"qb1": 20.0, "rb1": 5.0, "rb2": 15.0},
                    },
                    {
                        "roster_id": 2,
                        "starters": ["qb1", "rb2"],
                        "players_points": {"qb1": 10.0, "rb2": 12.0},
                    },
                ])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "roster_positions": ["QB", "RB", "BN"],
                "settings": {"playoff_week_start": 15, "leg": 1},
            })

        mock_get.side_effect = side_effect
        res = self.client.get("/api/analytics")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        team1 = next(t for t in data["teams"] if t["roster_id"] == 1)
        self.assertEqual(team1["actual_points"], 25.0)
        self.assertEqual(team1["optimal_points"], 35.0)
        self.assertEqual(team1["bench_points_lost"], 10.0)
        self.assertEqual(team1["all_play_wins"], 1)
        self.assertEqual(team1["all_play_win_pct"], 100.0)

    @patch("app.http_session.get")
    def test_get_team_profile_and_missing_404(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Josh Allen", "position": "QB", "team": "BUF"},
            "p2": {"full_name": "Bench Guy", "position": "WR", "team": "NYJ"},
        }
        rosters = [
            {
                **SAMPLE_ROSTERS[0],
                "starters": ["p1"],
                "players": ["p1", "p2"],
                "reserve": [],
            },
            SAMPLE_ROSTERS[1],
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(rosters)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "players_points": {"p1": 30.0, "p2": 5.0}},
                ])
            return make_mock_response({**SAMPLE_LEAGUE, "settings": {"leg": 1}})

        mock_get.side_effect = side_effect
        res = self.client.get("/api/teams/1")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["starters"][0]["name"], "Josh Allen")
        self.assertEqual(data["bench"][0]["name"], "Bench Guy")
        self.assertEqual(data["positional_breakdown"][0]["position"], "QB")

        missing = self.client.get("/api/teams/99")
        self.assertEqual(missing.status_code, 404)

    @patch("app.http_session.get")
    def test_get_draft_report_brackets_and_seasons(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Josh Allen", "position": "QB", "team": "BUF"},
            "p2": {"full_name": "Late QB", "position": "QB", "team": "NYJ"},
        }

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/drafts"):
                return make_mock_response([{"draft_id": "d1", "season": "2026", "type": "snake"}])
            if url.endswith("/draft/d1/picks"):
                return make_mock_response([
                    {"player_id": "p1", "picked_by": "u1", "roster_id": 1, "round": 1, "pick_no": 1},
                    {"player_id": "p2", "picked_by": "u2", "roster_id": 2, "round": 5, "pick_no": 10},
                ])
            if url.endswith("/winners_bracket"):
                return make_mock_response([{"r": 1, "m": 1, "t1": 2, "t2": 1, "w": 2, "l": 1, "p": 1}])
            if url.endswith("/losers_bracket"):
                return make_mock_response([])
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "players_points": {"p1": 10.0}},
                    {"roster_id": 2, "players_points": {"p2": 50.0}},
                ])
            if url.endswith("/league/prev1"):
                return make_mock_response({
                    **SAMPLE_LEAGUE,
                    "league_id": "prev1",
                    "season": "2025",
                    "status": "complete",
                    "previous_league_id": None,
                })
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "status": "complete",
                "previous_league_id": "prev1",
                "settings": {"leg": 1},
            })

        mock_get.side_effect = side_effect

        draft_res = self.client.get("/api/draft-report")
        self.assertEqual(draft_res.status_code, 200)
        draft_data = draft_res.get_json()
        self.assertEqual(draft_data["steals"][0]["name"], "Late QB")
        self.assertEqual(draft_data["busts"][0]["name"], "Josh Allen")

        bracket_res = self.client.get("/api/brackets")
        self.assertEqual(bracket_res.status_code, 200)
        bracket_data = bracket_res.get_json()
        self.assertEqual(bracket_data["winners_bracket"][0]["matches"][0]["winner_roster_id"], 2)

        seasons_res = self.client.get("/api/seasons")
        self.assertEqual(seasons_res.status_code, 200)
        seasons_data = seasons_res.get_json()
        self.assertEqual(len(seasons_data["seasons"]), 2)
        self.assertEqual(seasons_data["seasons"][0]["season"], "2026")
        self.assertEqual(seasons_data["seasons"][1]["season"], "2025")
        self.assertEqual(seasons_data["all_time"][0]["championships"], 2)

    @patch("app.http_session.get")
    def test_multi_season_player_stats_sync_and_projections(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Josh Allen", "position": "QB", "team": "BUF"},
        }
        prev_matchup_fetches = 0

        def side_effect(url, **kwargs):
            nonlocal prev_matchup_fetches
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/drafts"):
                return make_mock_response([])
            if "/transactions/" in url:
                return make_mock_response([])
            if "/league/prev2025/matchups/" in url:
                prev_matchup_fetches += 1
                return make_mock_response([
                    {"roster_id": 1, "starters": ["p1"], "players_points": {"p1": 20.0}},
                ])
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "starters": ["p1"], "players_points": {"p1": 30.0}},
                ])
            if url.endswith("/league/prev2025"):
                return make_mock_response({
                    **SAMPLE_LEAGUE,
                    "league_id": "prev2025",
                    "season": "2025",
                    "status": "complete",
                    "previous_league_id": None,
                    "settings": {"playoff_week_start": 15, "leg": 2},
                })
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "previous_league_id": "prev2025",
                "settings": {"playoff_week_start": 15, "leg": 2},
            })

        mock_get.side_effect = side_effect

        top_res = self.client.get("/api/top-players?scope=season&limit=10")
        self.assertEqual(top_res.status_code, 200)
        top_data = top_res.get_json()
        self.assertEqual(len(top_data["synced_seasons"]), 2)
        self.assertEqual(prev_matchup_fetches, 2)

        qb = top_data["positions"][0]["players"][0]
        # 2025 PPG=20.0, 2026 PPG=30.0 over 7 games -> cur_w = 7/(7+4) = 7/11 -> 26.36
        self.assertEqual(qb["projected_ppg"], 26.36)
        self.assertEqual(qb["yoy_delta_pct"], 50.0)
        # QB boom threshold is 24.0: 7 of 9 active games (all 7 in 2026 at 30.0) are booms -> 77.8%
        self.assertEqual(qb["boom_pct"], 77.8)

        # Subsequent player history query reuses stored completed 2025 stats without re-fetching
        hist_res = self.client.get("/api/players/p1/history")
        self.assertEqual(hist_res.status_code, 200)
        self.assertEqual(prev_matchup_fetches, 2)
        career = hist_res.get_json()["career"]
        self.assertEqual(career["projected_ppg"], 26.36)
        self.assertEqual(career["boom_threshold"], 24.0)
        self.assertEqual(career["bust_threshold"], 12.0)
        self.assertEqual(len(career["seasons"]), 2)
        self.assertEqual(career["seasons"][0]["season"], "2026")
        self.assertEqual(career["seasons"][1]["season"], "2025")

        # Public sync (UI button) does NOT force re-fetching already-stored completed seasons
        fetches_before = prev_matchup_fetches
        sync_res = self.client.post("/api/player-stats/sync")
        self.assertEqual(sync_res.status_code, 200)
        self.assertFalse(sync_res.get_json()["forced"])
        public_fetches = prev_matchup_fetches - fetches_before

        # Admin sync forces a full refresh of all linked seasons
        with patch.dict(os.environ, {"ADMIN_TOKEN": "s3cret"}):
            admin_res = self.client.post("/api/player-stats/sync", headers={"X-Admin-Token": "s3cret"})
        self.assertEqual(admin_res.status_code, 200)
        self.assertTrue(admin_res.get_json()["forced"])
        admin_fetches = prev_matchup_fetches - fetches_before - public_fetches
        self.assertEqual(admin_fetches, 2)
        self.assertLess(public_fetches, admin_fetches)

    @patch("app.http_session.get")
    def test_trades_waivers_advisor_and_rivalries_awards(self, mock_get):
        players_payload = {
            "qb1": {"full_name": "Starter QB", "position": "QB", "team": "BUF"},
            "wr1": {"full_name": "Starter WR", "position": "WR", "team": "CIN"},
            "wr2": {"full_name": "Bench WR", "position": "WR", "team": "MIN"},
            "rb1": {"full_name": "Traded RB", "position": "RB", "team": "DET"},
            "fa_rb": {"full_name": "Waiver Gem RB", "position": "RB", "team": "GB"},
        }
        rosters = [
            {
                **SAMPLE_ROSTERS[0],
                "settings": {**SAMPLE_ROSTERS[0]["settings"], "wins": 2, "losses": 0},
                "starters": ["qb1", "wr1"],
                "players": ["qb1", "wr1", "wr2", "rb1"],
                "reserve": [],
            },
            {
                **SAMPLE_ROSTERS[1],
                "settings": {**SAMPLE_ROSTERS[1]["settings"], "wins": 0, "losses": 2},
                "starters": ["qb1"],
                "players": ["qb1"],
                "reserve": [],
            },
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(rosters)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/transactions/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week == 1:
                    return make_mock_response([
                        {
                            "transaction_id": "tr1",
                            "type": "trade",
                            "status": "complete",
                            "created": 1700000000000,
                            "roster_ids": [1, 2],
                            "adds": {"rb1": 1, "wr2": 2},
                            "drops": {"rb1": 2, "wr2": 1},
                        },
                        {
                            "transaction_id": "w1",
                            "type": "waiver",
                            "status": "complete",
                            "adds": {"wr2": 1},
                            "settings": {"waiver_bid": 18},
                        },
                        {
                            "transaction_id": "fa1",
                            "type": "free_agent",
                            "status": "complete",
                            "adds": {"fa_rb": 2},
                            "settings": {},
                        },
                    ])
                return make_mock_response([])
            if "/matchups/" in url:
                week = int(url.rsplit("/", 1)[-1])
                if week == 1:
                    return make_mock_response([
                        {
                            "roster_id": 1,
                            "matchup_id": 1,
                            "points": 32.0,
                            "starters": ["qb1", "wr1"],
                            "players_points": {"qb1": 20.0, "wr1": 12.0, "wr2": 22.0, "rb1": 18.0},
                        },
                        {
                            "roster_id": 2,
                            "matchup_id": 1,
                            "points": 25.0,
                            "starters": ["qb1"],
                            "players_points": {"qb1": 25.0, "fa_rb": 19.0},
                        },
                    ])
                return make_mock_response([
                    {
                        "roster_id": 1,
                        "matchup_id": 1,
                        "points": 38.0,
                        "starters": ["qb1", "wr1"],
                        "players_points": {"qb1": 26.0, "wr1": 12.0, "wr2": 24.0, "rb1": 21.0},
                    },
                    {
                        "roster_id": 2,
                        "matchup_id": 1,
                        "points": 20.0,
                        "starters": ["qb1"],
                        "players_points": {"qb1": 20.0, "fa_rb": 17.0},
                    },
                ])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "roster_positions": ["QB", "WR", "BN"],
                "settings": {"playoff_week_start": 15, "leg": 2},
            })

        mock_get.side_effect = side_effect

        trades_res = self.client.get("/api/trades")
        self.assertEqual(trades_res.status_code, 200)
        trades_json = trades_res.get_json()
        trades = trades_json["trades"]
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["winner_roster_id"], 1)
        self.assertEqual(len(trades_json["pickups"]), 2)
        self.assertEqual(trades_json["pickups"][0]["name"], "Bench WR")
        self.assertEqual(trades_json["pickups"][0]["type"], "waiver")
        self.assertEqual(trades_json["pickups"][0]["waiver_bid"], 18)
        self.assertEqual(trades_json["pickups"][0]["post_pickup_points"], 46.0)
        self.assertEqual(trades_json["pickups"][1]["name"], "Waiver Gem RB")
        self.assertEqual(trades_json["pickups"][1]["type"], "free_agent")
        self.assertEqual(trades_json["pickups"][1]["post_pickup_points"], 36.0)

        waivers_res = self.client.get("/api/waivers")
        self.assertEqual(waivers_res.status_code, 200)
        waivers = waivers_res.get_json()["positions"]
        self.assertEqual(waivers[0]["position"], "RB")
        self.assertEqual(waivers[0]["players"][0]["name"], "Waiver Gem RB")

        advisor_res = self.client.get("/api/advisor/1")
        self.assertEqual(advisor_res.status_code, 200)
        advice = advisor_res.get_json()
        self.assertEqual(len(advice["recommendations"]), 1)
        self.assertEqual(advice["recommendations"][0]["start_player"]["name"], "Bench WR")
        self.assertEqual(advice["recommendations"][0]["sit_player"]["name"], "Starter WR")

        ra_res = self.client.get("/api/rivalries-awards")
        self.assertEqual(ra_res.status_code, 200)
        ra = ra_res.get_json()
        self.assertEqual(ra["awards"]["highest_score"]["points"], 38.0)
        self.assertEqual(ra["awards"]["biggest_blowout"]["margin"], 18.0)
        self.assertEqual(ra["awards"]["closest_matchup"]["margin"], 7.0)
        self.assertEqual(ra["awards"]["longest_win_streak"]["streak"], 2)
        self.assertEqual(ra["h2h"]["matrix"]["u1"]["u2"]["wins"], 2)
        self.assertEqual(len(ra["h2h"]["matrix"]["u1"]["u2"]["games"]), 2)
        self.assertEqual(ra["h2h"]["matrix"]["u1"]["u2"]["games"][0]["week"], 2)
        self.assertEqual(ra["h2h"]["matrix"]["u1"]["u2"]["games"][0]["result"], "W")

    @patch("app.http_session.get")
    def test_multi_season_draft_report_history(self, mock_get):
        players_payload = {
            "p1": {"full_name": "QB One", "position": "QB", "team": "BUF"},
            "p2": {"full_name": "Late QB", "position": "QB", "team": "NYJ"},
        }

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/league/1389533742569127936/drafts"):
                return make_mock_response([{"draft_id": "d2026", "season": "2026", "type": "snake"}])
            if url.endswith("/league/2025000/drafts"):
                return make_mock_response([{"draft_id": "d2025", "season": "2025", "type": "snake"}])
            if url.endswith("/league/2024000/drafts"):
                return make_mock_response([{"draft_id": "d2024", "season": "2024", "type": "snake"}])
            if url.endswith("/draft/d2026/picks"):
                return make_mock_response([
                    {"player_id": "p1", "picked_by": "u1", "roster_id": 1, "round": 1, "pick_no": 1},
                    {"player_id": "p2", "picked_by": "u2", "roster_id": 2, "round": 5, "pick_no": 10},
                ])
            if url.endswith("/draft/d2025/picks"):
                return make_mock_response([
                    {"player_id": "p2", "picked_by": "u1", "roster_id": 1, "round": 1, "pick_no": 1},
                    {"player_id": "p1", "picked_by": "u2", "roster_id": 2, "round": 6, "pick_no": 12},
                ])
            if url.endswith("/draft/d2024/picks"):
                return make_mock_response([
                    {"player_id": "p1", "picked_by": "u1", "roster_id": 1, "round": 4, "pick_no": 8},
                    {"player_id": "p2", "picked_by": "u2", "roster_id": 2, "round": 1, "pick_no": 2},
                ])
            if "/league/2024000/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "players_points": {"p1": 45.0, "p2": 5.0}},
                ])
            if "/league/2025000/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 2, "players_points": {"p1": 40.0, "p2": 8.0}},
                ])
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "players_points": {"p1": 10.0, "p2": 50.0}},
                ])
            if url.endswith("/league/2024000"):
                return make_mock_response({
                    **SAMPLE_LEAGUE,
                    "league_id": "2024000",
                    "season": "2024",
                    "status": "complete",
                    "previous_league_id": None,
                    "settings": {"playoff_week_start": 15, "leg": 1},
                })
            if url.endswith("/league/2025000"):
                return make_mock_response({
                    **SAMPLE_LEAGUE,
                    "league_id": "2025000",
                    "season": "2025",
                    "status": "complete",
                    "previous_league_id": "2024000",
                    "settings": {"playoff_week_start": 15, "leg": 1},
                })
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "previous_league_id": "2025000",
                "settings": {"playoff_week_start": 15, "leg": 1},
            })

        mock_get.side_effect = side_effect

        res_2025 = self.client.get("/api/draft-report?target_league_id=2025000")
        self.assertEqual(res_2025.status_code, 200)
        d2025 = res_2025.get_json()
        self.assertEqual(d2025["draft"]["season"], "2025")
        self.assertEqual(len(d2025["seasons"]), 3)
        self.assertEqual(d2025["steals"][0]["name"], "QB One")
        self.assertEqual(d2025["steals"][0]["season"], "2025")

        res_2024 = self.client.get("/api/draft-report?target_league_id=2024000")
        self.assertEqual(res_2024.status_code, 200)
        d2024 = res_2024.get_json()
        self.assertEqual(d2024["draft"]["season"], "2024")
        self.assertEqual(d2024["busts"][0]["name"], "Late QB")

        res_all = self.client.get("/api/draft-report?target_league_id=all")
        self.assertEqual(res_all.status_code, 200)
        dall = res_all.get_json()
        self.assertEqual(dall["target_league_id"], "all")
        self.assertEqual(len(dall["picks"]), 6)
        self.assertEqual(len(dall["manager_grades"]), 2)
        self.assertEqual(dall["manager_grades"][0]["picks_count"], 3)

    @patch("app.http_session.get")
    def test_dynasty_hub_and_user_leagues_lookup(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Young WR", "position": "WR", "team": "CIN", "age": 23, "years_exp": 2},
            "p2": {"full_name": "Rookie RB", "position": "RB", "team": "DET", "age": 21, "years_exp": 0},
            "p3": {"full_name": "Vet QB", "position": "QB", "team": "LAR", "age": 31, "years_exp": 9},
        }
        rosters = [
            {
                **SAMPLE_ROSTERS[0],
                "starters": ["p1"],
                "players": ["p1", "p2"],
                "taxi": ["p2"],
                "reserve": [],
            },
            {
                **SAMPLE_ROSTERS[1],
                "starters": ["p3"],
                "players": ["p3"],
                "taxi": [],
                "reserve": [],
            },
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(rosters)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/traded_picks"):
                return make_mock_response([
                    {"season": "2027", "round": 1, "roster_id": 2, "previous_owner_id": 2, "owner_id": 1},
                ])
            if url.endswith("/drafts"):
                return make_mock_response([{"draft_id": "d1", "status": "complete"}])
            if url.endswith("/user/emil"):
                return make_mock_response({"user_id": "u99", "username": "emil", "display_name": "Emil"})
            if url.endswith("/user/u99/leagues/nfl/2026"):
                return make_mock_response([
                    {"league_id": "1332078771972345856", "name": "Dynasty Empire", "season": "2026", "status": "in_season", "total_rosters": 12, "settings": {"type": 2}},
                    {"league_id": "1389533742569127936", "name": "Redraft League", "season": "2026", "status": "in_season", "total_rosters": 10, "settings": {"type": 0}},
                ])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "league_id": "1332078771972345856",
                "name": "Dynasty Empire",
                "settings": {"type": 2, "playoff_week_start": 15, "taxi_slots": 4, "leg": 8},
            })

        mock_get.side_effect = side_effect

        dyn_res = self.client.get("/api/dynasty?league_id=1332078771972345856")
        self.assertEqual(dyn_res.status_code, 200)
        dyn = dyn_res.get_json()
        self.assertEqual(dyn["league"]["league_type"], "dynasty")
        self.assertEqual(dyn["num_rounds"], 3)
        self.assertEqual(dyn["future_seasons"], ["2027", "2028", "2029"])
        alice = next(t for t in dyn["teams"] if t["roster_id"] == 1)
        bob = next(t for t in dyn["teams"] if t["roster_id"] == 2)
        self.assertEqual(alice["avg_age"], 22.0)
        self.assertEqual(alice["young_core"], 2)
        self.assertEqual(alice["taxi_players"][0]["name"], "Rookie RB")
        self.assertEqual(alice["first_rounders"], 4)
        self.assertEqual(alice["net_pick_delta"], 1)
        self.assertEqual(bob["first_rounders"], 2)
        self.assertEqual(bob["net_pick_delta"], -1)

        user_res = self.client.get("/api/user-leagues?username=emil&season=2026")
        self.assertEqual(user_res.status_code, 200)
        leagues = user_res.get_json()["leagues"]
        self.assertEqual(len(leagues), 2)
        self.assertEqual(leagues[0]["league_type"], "dynasty")

    def test_serve_frontend_spa_and_api_404(self):
        dist_dir = os.path.join(self._tmpdir.name, "dist")
        assets_dir = os.path.join(dist_dir, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        with open(os.path.join(dist_dir, "index.html"), "w", encoding="utf-8") as fh:
            fh.write("<html><body>Dashboard SPA</body></html>")
        with open(os.path.join(assets_dir, "app.js"), "w", encoding="utf-8") as fh:
            fh.write("console.log('ok');")

        prev_dist = backend_app.app.config.get("FRONTEND_DIST_DIR")
        backend_app.app.config["FRONTEND_DIST_DIR"] = dist_dir
        try:
            with self.client.get("/") as root_res:
                self.assertEqual(root_res.status_code, 200)
                self.assertIn(b"Dashboard SPA", root_res.data)

            with self.client.get("/assets/app.js") as asset_res:
                self.assertEqual(asset_res.status_code, 200)
                self.assertIn(b"console.log", asset_res.data)

            with self.client.get("/dynasty") as spa_res:
                self.assertEqual(spa_res.status_code, 200)
                self.assertIn(b"Dashboard SPA", spa_res.data)

            api_missing = self.client.get("/api/does-not-exist")
            self.assertEqual(api_missing.status_code, 404)
            self.assertEqual(api_missing.get_json(), {"error": "Not found"})
        finally:
            if prev_dist is None:
                backend_app.app.config.pop("FRONTEND_DIST_DIR", None)
            else:
                backend_app.app.config["FRONTEND_DIST_DIR"] = prev_dist

    @patch("app.http_session.get")
    def test_response_cache_hit_and_refresh_bypass(self, mock_get):
        call_count = 0

        def side_effect(url, **kwargs):
            nonlocal call_count
            call_count += 1
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            return make_mock_response(SAMPLE_USERS)

        mock_get.side_effect = side_effect
        backend_app.response_cache.clear()
        backend_app.app.config["ENABLE_CACHE_IN_TESTS"] = True
        try:
            r1 = self.client.get("/api/standings")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.headers.get("X-Cache"), "MISS")
            self.assertEqual(call_count, 2)

            # Second request served from TTLCache with 0 upstream Sleeper calls
            r2 = self.client.get("/api/standings")
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.headers.get("X-Cache"), "HIT")
            self.assertEqual(call_count, 2)
            self.assertEqual(r2.get_json(), r1.get_json())

            # ?refresh=1 bypasses cache and updates it
            r3 = self.client.get("/api/standings?refresh=1")
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(r3.headers.get("X-Cache"), "MISS")
            self.assertEqual(call_count, 4)
        finally:
            backend_app.app.config.pop("ENABLE_CACHE_IN_TESTS", None)
            backend_app.response_cache.clear()

    @patch("app.http_session.get")
    def test_get_weekly_history(self, mock_get):
        league_two_weeks = {
            **SAMPLE_LEAGUE,
            "status": "in_season",
            "settings": {"playoff_week_start": 4, "playoff_teams": 1, "leg": 3},
        }
        rosters_two_weeks = [
            {**SAMPLE_ROSTERS[0], "settings": {**SAMPLE_ROSTERS[0]["settings"], "wins": 1, "losses": 1, "fpts": 230, "fpts_decimal": 0}},
            {**SAMPLE_ROSTERS[1], "settings": {**SAMPLE_ROSTERS[1]["settings"], "wins": 1, "losses": 1, "fpts": 225, "fpts_decimal": 0}},
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(rosters_two_weeks)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/matchups/1"):
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 100.0},
                    {"roster_id": 2, "matchup_id": 1, "points": 120.0},
                ])
            if url.endswith("/matchups/2"):
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 130.0},
                    {"roster_id": 2, "matchup_id": 1, "points": 105.0},
                ])
            if url.endswith("/matchups/3"):
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 0.0},
                    {"roster_id": 2, "matchup_id": 1, "points": 0.0},
                ])
            return make_mock_response(league_two_weeks)

        mock_get.side_effect = side_effect
        resp = self.client.get("/api/weekly-history")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["completed_weeks"], 2)
        self.assertEqual([w["week"] for w in data["weeks"]], [1, 2])
        # Week 1: Bob wins (120 vs 100)
        w1 = data["weeks"][0]
        self.assertEqual(w1["leader_name"], "Bob")
        self.assertEqual(w1["top_scorer"]["team_name"], "Bob")
        # Week 2: Alice wins (130 vs 105) -> both 1-1, Alice takes #1 on PF (230 vs 225)
        w2 = data["weeks"][1]
        self.assertEqual(w2["leader_name"], "Alice's Aces")
        self.assertEqual(w2["teams"][0]["rank_change"], 1)
        self.assertEqual(w2["teams"][0]["wins"], 1)
        self.assertEqual(w2["teams"][0]["losses"], 1)
        self.assertIsNotNone(w2["teams"][0]["playoff_pct"])
        self.assertEqual([k["label"] for k in data["trend"]["weekKeys"]], ["W1", "W2"])

    def test_providers_list_and_invalid_source(self):
        res = self.client.get("/api/providers")
        self.assertEqual(res.status_code, 200)
        ids = [p["id"] for p in res.get_json()["providers"]]
        self.assertEqual(ids, ["sleeper", "espn", "yahoo", "fleaflicker", "mfl", "archive"])

        bad = self.client.get("/api/league?source=unknown&league_id=123")
        self.assertEqual(bad.status_code, 400)

    def test_espn_archive_endpoints(self):
        arch = self.client.get("/api/espn-archive")
        self.assertEqual(arch.status_code, 200)
        arch_data = arch.get_json()
        self.assertEqual(len(arch_data["seasons"]), 11)
        self.assertIn("2013", arch_data["available_seasons"])
        self.assertIn("2023", arch_data["available_seasons"])

        st = self.client.get("/api/standings?source=archive&league_id=384444&season=2013")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(len(st.get_json()), 10)

        mk = self.client.get("/api/matchups/1?source=archive&league_id=384444&season=2023")
        self.assertEqual(mk.status_code, 200)
        self.assertEqual(len(mk.get_json()["matchups"]), 6)

        tp = self.client.get("/api/top-players?source=archive&league_id=384444&season=2013")
        self.assertEqual(tp.status_code, 200)
        positions = tp.get_json()["positions"]
        self.assertEqual([p["position"] for p in positions], ["QB", "RB", "WR", "TE", "K", "DEF"])
        self.assertEqual(positions[0]["players"][0]["name"], "Peyton Manning")

        riv = self.client.get("/api/rivalries-awards?source=archive&league_id=384444&season=2023")
        self.assertEqual(riv.status_code, 200)
        riv_data = riv.get_json()
        self.assertEqual(len(riv_data["seasons_included"]), 11)
        self.assertGreaterEqual(len(riv_data["h2h"]["managers"]), 12)
        self.assertIsNotNone(riv_data["awards"]["highest_score"])

    @patch("app.http_session.get")
    def test_espn_provider_league_standings_and_matchups(self, mock_get):
        espn_payload = {
            "id": 987654,
            "seasonId": 2025,
            "status": {"currentMatchupPeriod": 8, "isActive": True},
            "settings": {
                "name": "ESPN Sunday Crew",
                "scheduleSettings": {"matchupPeriodCount": 14, "playoffTeamCount": 4},
            },
            "members": [
                {"id": "{U1}", "displayName": "Alice"},
                {"id": "{U2}", "displayName": "Bob"},
            ],
            "teams": [
                {
                    "id": 1,
                    "name": "Aces",
                    "owners": ["{U1}"],
                    "record": {"overall": {"wins": 6, "losses": 1, "ties": 0, "pointsFor": 910.5, "pointsAgainst": 780.0}},
                },
                {
                    "id": 2,
                    "name": "Bruisers",
                    "owners": ["{U2}"],
                    "record": {"overall": {"wins": 4, "losses": 3, "ties": 0, "pointsFor": 845.2, "pointsAgainst": 820.1}},
                },
            ],
            "schedule": [
                {
                    "matchupPeriodId": 8,
                    "home": {"teamId": 1, "totalPoints": 0.0, "totalProjectedPointsLive": 128.4},
                    "away": {"teamId": 2, "totalPoints": 0.0, "totalProjectedPointsLive": 116.2},
                }
            ],
        }
        mock_get.return_value = make_mock_response(espn_payload)

        lg = self.client.get(
            "/api/league?source=espn&league_id=987654&season=2025",
            headers={"X-ESPN-S2": "secret_s2", "X-ESPN-SWID": "ABC-123"},
        )
        self.assertEqual(lg.status_code, 200)
        self.assertEqual(lg.get_json()["name"], "ESPN Sunday Crew")
        self.assertEqual(lg.get_json()["provider"], "espn")
        # Verify cookies forwarded with braced SWID
        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs["cookies"]["espn_s2"], "secret_s2")
        self.assertEqual(kwargs["cookies"]["SWID"], "{ABC-123}")

        st = self.client.get("/api/standings?source=espn&league_id=987654&season=2025")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.get_json()[0]["team_name"], "Aces")

        mk = self.client.get("/api/matchups/8?source=espn&league_id=987654&season=2025")
        self.assertEqual(mk.status_code, 200)
        m = mk.get_json()["matchups"][0]
        self.assertEqual(m["projected_total"], 244.6)
        self.assertEqual(m["teams"][0]["projection_source"], "espn")

    @patch("app.http_session.get")
    def test_fleaflicker_provider_endpoints(self, mock_get):
        ff_standings = {
            "season": 2025,
            "league": {"id": 312861, "name": "FleaFlicker Classic"},
            "divisions": [
                {
                    "teams": [
                        {
                            "id": 10,
                            "name": "Hawks",
                            "owners": [{"id": 1, "displayName": "Sam"}],
                            "recordOverall": {"wins": 5, "losses": 2, "ties": 0},
                            "pointsFor": {"value": 812.4},
                            "pointsAgainst": {"value": 750.0},
                        },
                        {
                            "id": 20,
                            "name": "Bears",
                            "owners": [{"id": 2, "displayName": "Pat"}],
                            "recordOverall": {"wins": 3, "losses": 4, "ties": 0},
                            "pointsFor": {"value": 760.0},
                            "pointsAgainst": {"value": 790.0},
                        },
                    ]
                }
            ],
        }
        ff_scoreboard = {
            "games": [
                {
                    "home": {"id": 10, "name": "Hawks"},
                    "away": {"id": 20, "name": "Bears"},
                    "homeScore": {"score": {"value": 124.5}},
                    "awayScore": {"score": {"value": 111.0}},
                }
            ]
        }

        def side_effect(url, **kwargs):
            if "FetchLeagueScoreboard" in url:
                return make_mock_response(ff_scoreboard)
            return make_mock_response(ff_standings)

        mock_get.side_effect = side_effect
        st = self.client.get("/api/standings?source=fleaflicker&league_id=312861&season=2025")
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.get_json()[0]["team_name"], "Hawks")

        mk = self.client.get("/api/matchups/1?source=fleaflicker&league_id=312861&season=2025")
        self.assertEqual(mk.status_code, 200)
        self.assertEqual(mk.get_json()["matchups"][0]["teams"][0]["points"], 124.5)

    @patch("app.http_session.get")
    def test_mfl_provider_endpoints(self, mock_get):
        mfl_league = {
            "league": {
                "id": "43210",
                "name": "MFL Dynasty",
                "lastRegularSeasonWeek": "14",
                "franchises": {
                    "franchise": [
                        {"id": "0001", "name": "Titans", "owner_name": "Kim"},
                        {"id": "0002", "name": "Giants", "owner_name": "Lee"},
                    ]
                },
            }
        }
        mfl_standings = {
            "leagueStandings": {
                "franchise": [
                    {"id": "0001", "h2hw": "7", "h2hl": "1", "h2ht": "0", "pf": "1020.5", "pa": "880.0"},
                    {"id": "0002", "h2hw": "4", "h2hl": "4", "h2ht": "0", "pf": "910.0", "pa": "930.0"},
                ]
            }
        }
        mfl_weekly = {
            "weeklyResults": {
                "matchup": [
                    {"franchise": [{"id": "0001", "score": "132.4"}, {"id": "0002", "score": "118.2"}]}
                ]
            }
        }

        def side_effect(url, **kwargs):
            export_type = (kwargs.get("params") or {}).get("TYPE")
            if export_type == "leagueStandings":
                return make_mock_response(mfl_standings)
            if export_type == "weeklyResults":
                return make_mock_response(mfl_weekly)
            return make_mock_response(mfl_league)

        mock_get.side_effect = side_effect
        lg = self.client.get("/api/league?source=mfl&league_id=43210&season=2025")
        self.assertEqual(lg.status_code, 200)
        self.assertEqual(lg.get_json()["name"], "MFL Dynasty")

        mk = self.client.get("/api/matchups/1?source=mfl&league_id=43210&season=2025")
        self.assertEqual(mk.status_code, 200)
        self.assertEqual(mk.get_json()["matchups"][0]["teams"][0]["team_name"], "Titans")

    @patch("app.http_session.get")
    def test_yahoo_provider_requires_token_and_normalizes(self, mock_get):
        # Without OAuth token -> 401 with helpful message
        no_auth = self.client.get("/api/league?source=yahoo&league_id=55555")
        self.assertEqual(no_auth.status_code, 401)
        self.assertIn("oauth", no_auth.get_json()["error"].lower())

        yahoo_settings = {
            "fantasy_content": {
                "league": [
                    {"league_key": "nfl.l.55555", "name": "Yahoo Champions", "season": "2025", "num_teams": 2, "current_week": 5},
                    {"settings": [{"playoff_start_week": "15", "num_playoff_teams": "4"}]},
                ]
            }
        }
        yahoo_standings = {
            "fantasy_content": {
                "league": [
                    {"league_key": "nfl.l.55555"},
                    {
                        "standings": [
                            {
                                "teams": {
                                    "0": {
                                        "team": [
                                            [{"team_id": "1"}, {"name": "Eagles"}, {"managers": [{"manager": {"nickname": "Alex"}}]}],
                                            {"team_standings": {"outcome_totals": {"wins": "4", "losses": "1", "ties": "0"}, "points_for": "620.5", "points_against": "540.0"}},
                                        ]
                                    },
                                    "count": 1,
                                }
                            }
                        ]
                    },
                ]
            }
        }

        def side_effect(url, **kwargs):
            if "/standings" in url:
                return make_mock_response(yahoo_standings)
            return make_mock_response(yahoo_settings)

        mock_get.side_effect = side_effect
        headers = {"X-YAHOO-TOKEN": "test_bearer_token"}
        lg = self.client.get("/api/league?source=yahoo&league_id=55555", headers=headers)
        self.assertEqual(lg.status_code, 200)
        self.assertEqual(lg.get_json()["name"], "Yahoo Champions")

        st = self.client.get("/api/standings?source=yahoo&league_id=55555", headers=headers)
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.get_json()[0]["team_name"], "Eagles")


class SeasonWrappedTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._prev_db = os.environ.get("SNAPSHOT_DB_PATH")
        self._env_patch = patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "",
                "OPENAI_API_KEY": "",
                "ANTHROPIC_API_KEY": "",
                "LLM_PROVIDER": "",
            },
            clear=False,
        )
        self._env_patch.start()
        os.environ["SNAPSHOT_DB_PATH"] = os.path.join(self._tmpdir.name, "test_wrapped.db")
        backend_app.app.config["TESTING"] = True
        backend_app.response_cache.clear()
        backend_app._players_mem_cache.clear()
        self.client = backend_app.app.test_client()

    def tearDown(self):
        self._env_patch.stop()
        if self._prev_db is None:
            os.environ.pop("SNAPSHOT_DB_PATH", None)
        else:
            os.environ["SNAPSHOT_DB_PATH"] = self._prev_db
        self._tmpdir.cleanup()

    def test_one_swap_loss_respects_slot_eligibility(self):
        from analytics import compute_one_swap_loss

        players_map = {
            "qb1": {"name": "Josh Allen", "position": "QB"},
            "wr1": {"name": "Zay Flowers", "position": "WR"},
            "wr2": {"name": "Brian Thomas Jr.", "position": "WR"},
            "qb2": {"name": "Bench QB", "position": "QB"},
        }
        roster_positions = ["QB", "WR"]
        entry = {
            "starters": ["qb1", "wr1"],
            "players_points": {"qb1": 22.0, "wr1": 3.0, "wr2": 27.5, "qb2": 35.0},
        }
        # Lost by 4.0: wr2 (27.5) can replace wr1 (3.0) for +24.5 swing, qb2 (35.0) is QB-only (+13.0)
        swap = compute_one_swap_loss(roster_positions, entry, players_map, margin=-4.0)
        self.assertIsNotNone(swap)
        self.assertEqual(swap["bench_name"], "Brian Thomas Jr.")
        self.assertEqual(swap["starter_name"], "Zay Flowers")
        self.assertEqual(swap["swing"], 24.5)
        self.assertAlmostEqual(swap["flipped_margin"], 20.5)

        # Illegal position swap should NOT trigger when margin exceeds valid swaps
        entry_only_qb_bench = {
            "starters": ["qb1", "wr1"],
            "players_points": {"qb1": 22.0, "wr1": 3.0, "qb2": 35.0},
        }
        # Margin -20.0 cannot be flipped by qb2->qb1 (+13.0) and qb2 cannot go into WR slot
        self.assertIsNone(compute_one_swap_loss(roster_positions, entry_only_qb_bench, players_map, margin=-20.0))

    def test_compute_season_wrapped_and_storage_persistence(self):
        from analytics import compute_season_wrapped
        import storage

        players_map = {
            "qb1": {"name": "QB One", "position": "QB"},
            "qb2": {"name": "QB Two", "position": "QB"},
            "wr1": {"name": "WR Dud", "position": "WR"},
            "wr2": {"name": "WR Stud", "position": "WR"},
            "rb1": {"name": "RB Pickup", "position": "RB"},
            "rb2": {"name": "RB Burn", "position": "RB"},
        }
        summary = {"league_id": "999", "name": "Wrapped League", "season": "2026", "playoff_week_start": 15}
        standings = [
            {"roster_id": 1, "team_name": "Team Alpha", "display_name": "Alice", "avatar_url": None, "rank": 1, "wins": 2, "losses": 0, "ties": 0},
            {"roster_id": 2, "team_name": "Team Beta", "display_name": "Bob", "avatar_url": None, "rank": 2, "wins": 0, "losses": 2, "ties": 0},
        ]
        teams_by_roster = {t["roster_id"]: t for t in standings}
        roster_positions = ["QB", "WR"]
        weekly_data = {
            1: [
                {"roster_id": 1, "matchup_id": 1, "starters": ["qb1", "wr2"], "players_points": {"qb1": 24.0, "wr2": 20.0, "rb1": 18.0}},
                {"roster_id": 2, "matchup_id": 1, "starters": ["qb2", "wr1"], "players_points": {"qb2": 20.0, "wr1": 2.0, "wr2": 25.0}},
            ],
            2: [
                {"roster_id": 1, "matchup_id": 1, "starters": ["qb1", "rb1"], "players_points": {"qb1": 26.0, "rb1": 22.0}},
                {"roster_id": 2, "matchup_id": 1, "starters": ["qb2", "wr1"], "players_points": {"qb2": 21.0, "wr1": 1.0, "wr2": 29.0, "rb2": 2.0}},
            ],
        }
        weekly_tx = {
            2: [
                {"type": "waiver", "status": "complete", "adds": {"rb1": 1}, "settings": {"waiver_bid": 10}},
                {"type": "waiver", "status": "complete", "adds": {"rb2": 2}, "settings": {"waiver_bid": 25}},
            ]
        }

        wrapped = compute_season_wrapped(
            league_summary=summary,
            standings=standings,
            weekly_data=weekly_data,
            roster_positions=roster_positions,
            players_map=players_map,
            teams_by_roster=teams_by_roster,
            completed_weeks=2,
            weekly_transactions=weekly_tx,
            tone="savage",
        )

        self.assertEqual(wrapped["tone"], "savage")
        self.assertGreaterEqual(len(wrapped["league_slides"]), 3)
        self.assertEqual(len(wrapped["manager_cards"]), 2)
        self.assertEqual(wrapped["headline_stats"]["total_one_swap_losses"], 2)

        # Bob had a 2-week One-Swap Loss streak -> should show streak badge in Week 2
        wk2 = next(w for w in wrapped["weekly_feed"] if w["week"] == 2)
        bob_swap_card = next(c for c in wk2["cards"] if c["award_key"] == "one_swap_loss" and c["roster_id"] == 2)
        self.assertIn("2-Wk Streak", bob_swap_card["badges"])
        self.assertIn("2x This Season", bob_swap_card["badges"])
        self.assertIn("WEEK 2 SHAME & ACCOLADES", wk2["group_chat_plain"])

        # Ledger upsert is idempotent across stat-correction re-runs
        count1 = storage.upsert_season_ledger_entries("999", "2026", wrapped["ledger_entries"], max_week=2)
        count2 = storage.upsert_season_ledger_entries("999", "2026", wrapped["ledger_entries"], max_week=2)
        self.assertEqual(count1, count2)
        persisted = storage.get_season_ledger_entries("999", "2026")
        self.assertEqual(len(persisted), count1)

    @patch("app.http_session.get")
    def test_wrapped_endpoint_sleeper_and_persists_ledger(self, mock_get):
        players_payload = {
            "p1": {"full_name": "Star QB", "position": "QB", "team": "BUF", "age": 27, "years_exp": 6},
            "p2": {"full_name": "Bench Hero", "position": "WR", "team": "MIN", "age": 24, "years_exp": 2},
            "p3": {"full_name": "Starter Dud", "position": "WR", "team": "NYJ", "age": 26, "years_exp": 4},
        }
        league_payload = {
            **SAMPLE_LEAGUE,
            "roster_positions": ["QB", "WR"],
            "settings": {"playoff_week_start": 15, "leg": 2},
        }
        rosters_payload = [
            {**SAMPLE_ROSTERS[0], "settings": {**SAMPLE_ROSTERS[0]["settings"], "wins": 1, "losses": 0}},
            {**SAMPLE_ROSTERS[1], "settings": {**SAMPLE_ROSTERS[1]["settings"], "wins": 0, "losses": 1}},
        ]

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response(players_payload)
            if url.endswith("/rosters"):
                return make_mock_response(rosters_payload)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "starters": ["p1", "p2"], "players_points": {"p1": 25.0, "p2": 20.0}},
                    {"roster_id": 2, "matchup_id": 1, "starters": ["p1", "p3"], "players_points": {"p1": 21.0, "p3": 2.0, "p2": 19.0}},
                ])
            if "/transactions/" in url:
                return make_mock_response([])
            return make_mock_response(league_payload)

        mock_get.side_effect = side_effect
        resp = self.client.get(f"/api/wrapped?league_id={SAMPLE_LEAGUE['league_id']}&tone=chill")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["tone"], "chill")
        self.assertEqual(body["completed_weeks"], 1)
        self.assertGreater(body["ledger_persisted_count"], 0)
        self.assertEqual(len(body["manager_cards"]), 2)

    def test_wrapped_endpoint_espn_archive(self):
        resp = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=roast")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["league_name"], "CLOWN FOOTBALL FOR CLOWNS")
        self.assertEqual(body["completed_weeks"], 14)
        self.assertEqual(len(body["manager_cards"]), 12)
        self.assertGreater(body["ledger_persisted_count"], 0)
        self.assertFalse(body["ai_status"]["enabled"])
        self.assertTrue(body["manager_cards"][0]["summary_blurb"])

    @patch("analytics.llm_wrapped.requests.post")
    def test_wrapped_ai_personalization_caches_and_gracefully_falls_back(self, mock_post):
        import json as _json

        fake_gemini_body = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": _json.dumps({
                                    "managers": [
                                        {"roster_id": 1, "blurb": "Custom AI roast for manager 1."}
                                    ]
                                })
                            }
                        ]
                    }
                }
            ]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = fake_gemini_body
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
            # 1st call hits Gemini and persists into SQLite wrapped_narratives
            r1 = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=roast")
            self.assertEqual(r1.status_code, 200)
            b1 = r1.get_json()
            self.assertTrue(b1["ai_status"]["active"])
            self.assertFalse(b1["ai_status"]["cached"])
            self.assertEqual(b1["ai_status"]["provider"], "gemini")
            m1 = next(c for c in b1["manager_cards"] if c["roster_id"] == 1)
            self.assertEqual(m1["ai_blurb"], "Custom AI roast for manager 1.")
            self.assertEqual(mock_post.call_count, 1)
            self.assertIn("generativelanguage.googleapis.com", mock_post.call_args[0][0])

            # 2nd call reads from SQLite cache without calling Gemini again
            r2 = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=roast")
            b2 = r2.get_json()
            self.assertTrue(b2["ai_status"]["cached"])
            self.assertEqual(mock_post.call_count, 1)

            # refresh_ai=1 bypasses cache and handles upstream failure gracefully
            mock_post.side_effect = requests.Timeout("timeout")
            r3 = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=roast&refresh_ai=1")
            self.assertEqual(r3.status_code, 200)
            b3 = r3.get_json()
            self.assertFalse(b3["ai_status"]["active"])
            self.assertIn("failed", b3["ai_status"]["error"].lower())

        # AQ. keys route to AI Studio by default, and to Vertex AI when GEMINI_USE_VERTEX=1
        mock_post.side_effect = None
        with patch.dict(os.environ, {"GEMINI_API_KEY": "AQ.test-key", "GEMINI_USE_VERTEX": "0"}, clear=False):
            r4 = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=chill")
            self.assertEqual(r4.status_code, 200)
            self.assertIn("generativelanguage.googleapis.com/v1beta/models/", mock_post.call_args[0][0])
        with patch.dict(os.environ, {"GEMINI_API_KEY": "AQ.test-express-key", "GEMINI_USE_VERTEX": "1"}, clear=False):
            r5 = self.client.get("/api/wrapped?source=archive&league_id=384444&season=2023&tone=chill&refresh_ai=1")
            self.assertEqual(r5.status_code, 200)
            self.assertIn("aiplatform.googleapis.com/v1/publishers/google/models/", mock_post.call_args[0][0])

    def test_security_headers_input_validation_and_rate_limiting(self):
        # 1. Security headers on standard responses
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("default-src 'self'", res.headers.get("Content-Security-Policy", ""))

        # 2. External league_id allowlist blocks path/query injection
        bad_res = self.client.get("/api/league?source=espn&league_id=../../secret%3Fx=1&season=2025")
        self.assertEqual(bad_res.status_code, 400)
        self.assertIn("Invalid", bad_res.get_json()["error"])

        # 3. Sliding-window rate limiter blocks repeated refresh_ai spam with 429
        backend_app.app.config["ENABLE_RATE_LIMIT_IN_TESTS"] = True
        backend_app.rate_limiter.reset()
        try:
            r1 = self.client.get("/api/health?refresh_ai=1")
            r2 = self.client.get("/api/health?refresh_ai=1")
            r3 = self.client.get("/api/health?refresh_ai=1")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r3.status_code, 429)
            self.assertIn("Retry-After", r3.headers)
        finally:
            backend_app.app.config["ENABLE_RATE_LIMIT_IN_TESTS"] = False
            backend_app.rate_limiter.reset()


class NflverseClientTests(unittest.TestCase):
    """Unit tests for nflverse_client ID resolution, Buy-Low/Sell-High, and Waiver enrichment."""

    def setUp(self):
        import nflverse_client
        self.nfl = nflverse_client
        self.nfl._CACHE.clear()
        self.sample_bundle = {
            "season": 2026,
            "available": True,
            "players": {
                "00-0036900": {
                    "gsis_id": "00-0036900",
                    "sleeper_id": "7564",
                    "name": "Ja'Marr Chase",
                    "position": "WR",
                    "team": "CIN",
                    "summary": {
                        "season": 2026,
                        "games": 4,
                        "targets": 40,
                        "receptions": 28,
                        "carries": 0,
                        "air_yards": 420.0,
                        "yac": 150.0,
                        "avg_target_share": 31.2,
                        "recent_target_share": 33.0,
                        "avg_air_yards_share": 41.0,
                        "avg_wopr": 0.755,
                        "total_epa": 24.5,
                        "epa_per_game": 6.13,
                        "avg_snap_pct": 91.5,
                        "recent_snap_pct": 94.0,
                        "snap_trend": 2.5,
                        "actual_fp": 95.0,
                        "expected_fp": 70.0,
                        "expected_fp_per_game": 17.5,
                        "fp_diff": 25.0,
                        "recent_fp_avg": 23.4,
                        "opportunity_games": 4,
                    },
                    "weekly": [],
                },
                "00-0039999": {
                    "gsis_id": "00-0039999",
                    "sleeper_id": "9999",
                    "name": "Breakout Receiver",
                    "position": "WR",
                    "team": "ARI",
                    "summary": {
                        "season": 2026,
                        "games": 4,
                        "targets": 36,
                        "receptions": 20,
                        "carries": 0,
                        "air_yards": 390.0,
                        "yac": 80.0,
                        "avg_target_share": 26.5,
                        "recent_target_share": 29.0,
                        "avg_air_yards_share": 35.0,
                        "avg_wopr": 0.642,
                        "total_epa": 8.2,
                        "epa_per_game": 2.05,
                        "avg_snap_pct": 80.0,
                        "recent_snap_pct": 90.0,
                        "snap_trend": 10.0,
                        "actual_fp": 44.0,
                        "expected_fp": 68.0,
                        "expected_fp_per_game": 17.0,
                        "fp_diff": -24.0,
                        "recent_fp_avg": 13.5,
                        "opportunity_games": 4,
                    },
                    "weekly": [],
                },
            },
            "name_index": {
                ("jamarrchase", "WR"): "00-0036900",
                ("breakoutreceiver", "WR"): "00-0039999",
            },
            "name_only_index": {
                "jamarrchase": "00-0036900",
                "breakoutreceiver": "00-0039999",
            },
        }
        self.sample_id_maps = {
            "sleeper_to_gsis": {"7564": "00-0036900", "9999": "00-0039999"},
            "gsis_to_sleeper": {"00-0036900": "7564", "00-0039999": "9999"},
            "pfr_to_gsis": {},
            "name_pos_to_gsis": {},
            "name_to_gsis": {},
        }

    def test_profile_lookup_by_id_name_and_missing_returns_none(self):
        with patch.object(self.nfl, "_load_season_bundle", return_value=self.sample_bundle), \
             patch.object(self.nfl, "_load_player_id_maps", return_value=self.sample_id_maps):
            by_id = self.nfl.get_player_advanced_profile(2026, sleeper_id="7564")
            self.assertIsNotNone(by_id)
            self.assertEqual(by_id["name"], "Ja'Marr Chase")
            self.assertEqual(by_id["summary"]["recent_fp_avg"], 23.4)

            by_name = self.nfl.get_player_advanced_profile(2026, name="Breakout Receiver", position="WR")
            self.assertIsNotNone(by_name)
            self.assertEqual(by_name["gsis_id"], "00-0039999")

            missing = self.nfl.get_player_advanced_profile(2026, sleeper_id="00000", name="Nobody Real", position="RB")
            self.assertIsNone(missing)

    def test_buy_low_sell_high_and_waiver_enrichment(self):
        with patch.object(self.nfl, "_load_season_bundle", return_value=self.sample_bundle), \
             patch.object(self.nfl, "_load_player_id_maps", return_value=self.sample_id_maps):
            owners = {"7564": {"team_name": "Boyz II Purdy", "display_name": "acthecoolest", "roster_id": 10}}
            blsh = self.nfl.get_buy_low_sell_high(2026, owner_by_sleeper_id=owners, position="WR", limit=5)
            self.assertTrue(blsh["available"])
            self.assertEqual(blsh["buy_low"][0]["name"], "Breakout Receiver")
            self.assertIsNone(blsh["buy_low"][0]["owner_team"])
            self.assertEqual(blsh["sell_high"][0]["name"], "Ja'Marr Chase")
            self.assertEqual(blsh["sell_high"][0]["owner_team"], "Boyz II Purdy")

            enriched = self.nfl.enrich_waiver_gems_with_usage(
                2026,
                [{"position": "WR", "players": [{"player_id": "9999", "name": "Breakout Receiver", "position": "WR"}]}],
            )
            pl = enriched[0]["players"][0]
            self.assertEqual(pl["recent_snap_pct"], 90.0)
            self.assertEqual(pl["snap_trend"], 10.0)
            self.assertEqual(pl["recent_fp_avg"], 13.5)
            self.assertEqual(pl["expected_fp_per_game"], 17.0)

    def test_sleeper_weekly_projections_scoring_and_fallback(self):
        import sleeper_client

        # Score projected stat lines against custom league scoring_settings
        scoring = {"pass_yd": 0.04, "pass_td": 4.0, "rec": 1.0, "rec_yd": 0.1, "rec_td": 6.0}
        projections = {
            "p1": {"pass_yd": 250.0, "pass_td": 2.0},   # 10 + 8 = 18.0
            "p2": {"rec": 6.0, "rec_yd": 80.0, "rec_td": 1.0},  # 6 + 8 + 6 = 20.0
        }
        payload = sleeper_client.format_matchups_payload(
            league_id="123456",
            week=14,
            matchups_raw=[
                {"roster_id": 1, "matchup_id": 1, "points": 0.0, "starters": ["p1", "p2"]},
                {"roster_id": 2, "matchup_id": 1, "points": 0.0, "starters": ["p999"]},
            ],
            teams_by_roster={
                1: {"team_name": "Alpha", "display_name": "A", "wins": 8, "losses": 5, "ties": 0, "fpts": 1560.0},
                2: {"team_name": "Beta", "display_name": "B", "wins": 6, "losses": 7, "ties": 0, "fpts": 1300.0},
            },
            sleeper_projections=projections,
            scoring_settings=scoring,
        )
        teams = {t["roster_id"]: t for t in payload["matchups"][0]["teams"]}
        self.assertEqual(teams[1]["projected_points"], 38.0)
        self.assertEqual(teams[1]["projection_source"], "sleeper_projections")
        # Team 2 has no matching starter projections -> cleanly falls back to team_avg (1300 / 13 = 100.0)
        self.assertEqual(teams[2]["projected_points"], 100.0)
        self.assertEqual(teams[2]["projection_source"], "team_avg")


class AdvancedAnalyticsTests(unittest.TestCase):
    """Unit tests for Power Rankings, Positional Matrix/Trade Matches, Consistency, and SOS Leverage."""

    def setUp(self):
        import analytics
        import sleeper_client
        import storage

        self._tmpdir = tempfile.TemporaryDirectory()
        self._prev_db = os.environ.get("SNAPSHOT_DB_PATH")
        os.environ["SNAPSHOT_DB_PATH"] = os.path.join(self._tmpdir.name, "test_adv.db")
        storage.init_db()
        sleeper_client._players_mem_cache.clear()
        self.analytics = analytics
        self.standings = [
            {"roster_id": 1, "team_name": "Alpha", "display_name": "A", "avatar_url": None, "rank": 1, "wins": 2, "losses": 1, "ties": 0, "fpts": 390.0},
            {"roster_id": 2, "team_name": "Beta", "display_name": "B", "avatar_url": None, "rank": 2, "wins": 2, "losses": 1, "ties": 0, "fpts": 360.0},
            {"roster_id": 3, "team_name": "Gamma", "display_name": "C", "avatar_url": None, "rank": 3, "wins": 2, "losses": 1, "ties": 0, "fpts": 355.0},
            {"roster_id": 4, "team_name": "Delta", "display_name": "D", "avatar_url": None, "rank": 4, "wins": 0, "losses": 3, "ties": 0, "fpts": 300.0},
        ]
        self.players_map = {
            "qb1": {"position": "QB"}, "rb1": {"position": "RB"}, "wr1": {"position": "WR"},
            "qb2": {"position": "QB"}, "rb2": {"position": "RB"}, "wr2": {"position": "WR"},
            "qb3": {"position": "QB"}, "rb3": {"position": "RB"}, "wr3": {"position": "WR"},
            "qb4": {"position": "QB"}, "rb4": {"position": "RB"}, "wr4": {"position": "WR"},
        }
        # Alpha has huge RB (+), weak WR (-); Beta has huge WR (+), weak RB (-) -> clear trade match!
        self.weekly_data = {
            1: [
                {"roster_id": 1, "matchup_id": 1, "points": 130.0, "starters": ["qb1", "rb1", "wr1"], "players_points": {"qb1": 20.0, "rb1": 90.0, "wr1": 20.0}},
                {"roster_id": 2, "matchup_id": 1, "points": 120.0, "starters": ["qb2", "rb2", "wr2"], "players_points": {"qb2": 20.0, "rb2": 20.0, "wr2": 80.0}},
                {"roster_id": 3, "matchup_id": 2, "points": 110.0, "starters": ["qb3", "rb3", "wr3"], "players_points": {"qb3": 20.0, "rb3": 45.0, "wr3": 45.0}},
                {"roster_id": 4, "matchup_id": 2, "points": 100.0, "starters": ["qb4", "rb4", "wr4"], "players_points": {"qb4": 20.0, "rb4": 40.0, "wr4": 40.0}},
            ],
            2: [
                {"roster_id": 1, "matchup_id": 1, "points": 130.0, "starters": ["qb1", "rb1", "wr1"], "players_points": {"qb1": 20.0, "rb1": 90.0, "wr1": 20.0}},
                {"roster_id": 3, "matchup_id": 1, "points": 110.0, "starters": ["qb3", "rb3", "wr3"], "players_points": {"qb3": 20.0, "rb3": 45.0, "wr3": 45.0}},
                {"roster_id": 2, "matchup_id": 2, "points": 120.0, "starters": ["qb2", "rb2", "wr2"], "players_points": {"qb2": 20.0, "rb2": 20.0, "wr2": 80.0}},
                {"roster_id": 4, "matchup_id": 2, "points": 100.0, "starters": ["qb4", "rb4", "wr4"], "players_points": {"qb4": 20.0, "rb4": 40.0, "wr4": 40.0}},
            ],
            3: [
                {"roster_id": 1, "matchup_id": 1, "points": 130.0, "starters": ["qb1", "rb1", "wr1"], "players_points": {"qb1": 20.0, "rb1": 90.0, "wr1": 20.0}},
                {"roster_id": 4, "matchup_id": 1, "points": 100.0, "starters": ["qb4", "rb4", "wr4"], "players_points": {"qb4": 20.0, "rb4": 40.0, "wr4": 40.0}},
                {"roster_id": 2, "matchup_id": 2, "points": 120.0, "starters": ["qb2", "rb2", "wr2"], "players_points": {"qb2": 20.0, "rb2": 20.0, "wr2": 80.0}},
                {"roster_id": 3, "matchup_id": 2, "points": 110.0, "starters": ["qb3", "rb3", "wr3"], "players_points": {"qb3": 20.0, "rb3": 45.0, "wr3": 45.0}},
            ],
            4: [
                {"roster_id": 1, "matchup_id": 1, "points": 0.0},
                {"roster_id": 2, "matchup_id": 1, "points": 0.0},
                {"roster_id": 3, "matchup_id": 2, "points": 0.0},
                {"roster_id": 4, "matchup_id": 2, "points": 0.0},
            ],
        }

    def tearDown(self):
        import sleeper_client

        sleeper_client._players_mem_cache.clear()
        if self._prev_db is None:
            os.environ.pop("SNAPSHOT_DB_PATH", None)
        else:
            os.environ["SNAPSHOT_DB_PATH"] = self._prev_db
        self._tmpdir.cleanup()

    def test_get_nfl_players_map_refreshes_corrupted_tiny_cache_outside_testing(self):
        import sleeper_client
        import storage

        # Seed a corrupted 2-player cache (e.g. from accidental test pollution)
        storage.save_cached_players({
            "p1": {"name": "Star QB", "position": "QB", "team": "BUF", "age": 26},
            "p2": {"name": "Bench RB", "position": "RB", "team": "KC", "age": 24},
        })
        sleeper_client._players_mem_cache.clear()

        full_mock = {
            str(i): {"full_name": f"Player {i}", "position": "WR", "team": "SF", "age": 25}
            for i in range(600)
        }
        with patch.object(sleeper_client, "sleeper_get", return_value=full_mock) as mock_fetch:
            players = sleeper_client.get_nfl_players_map()
        mock_fetch.assert_called_once_with("/players/nfl")
        self.assertEqual(len(players), 600)
        self.assertEqual(players["10"]["name"], "Player 10")

    def test_power_rankings_positional_consistency_and_sos_leverage(self):
        pr = self.analytics.compute_power_rankings(self.standings, self.weekly_data, completed_weeks=3)
        self.assertEqual(len(pr), 4)
        self.assertEqual(pr[0]["team_name"], "Alpha")
        self.assertEqual(pr[0]["power_rank"], 1)
        self.assertGreaterEqual(pr[0]["power_score"], pr[1]["power_score"])

        pos = self.analytics.compute_positional_advantage(
            self.standings, self.weekly_data, self.players_map, completed_weeks=3
        )
        self.assertTrue(pos["available"])
        self.assertGreaterEqual(len(pos["trade_matches"]), 1)
        top_match = pos["trade_matches"][0]
        self.assertEqual({top_match["team_a"]["team_name"], top_match["team_b"]["team_name"]}, {"Alpha", "Beta"})
        self.assertEqual({top_match["team_a"]["sends_pos"], top_match["team_b"]["sends_pos"]}, {"RB", "WR"})

        cons = self.analytics.compute_consistency_profile(self.standings, self.weekly_data, completed_weeks=3)
        self.assertTrue(cons["available"])
        self.assertEqual(cons["teams"][0]["team_name"], "Alpha")
        self.assertEqual(cons["teams"][0]["median_score"], 130.0)
        self.assertEqual(cons["teams"][0]["beat_median_pct"], 100.0)

        sos = self.analytics.compute_remaining_sos_and_leverage(
            standings=self.standings,
            weekly_data=self.weekly_data,
            playoff_teams=2,
            regular_season_weeks=4,
            completed_weeks=3,
        )
        self.assertTrue(sos["available"])
        self.assertEqual(sos["next_week"], 4)
        self.assertEqual(sos["remaining_weeks"], 1)
        beta = next(t for t in sos["teams"] if t["team_name"] == "Beta")
        self.assertEqual(beta["next_opponent"], "Alpha")
        self.assertGreater(beta["win_playoff_pct"], beta["loss_playoff_pct"])
        self.assertGreater(beta["leverage_swing"], 0.0)

    def test_borischen_tiers_parsing_ownership_and_advisor_tier_swaps(self):
        import borischen_client

        raw = "Tier 1: Josh Allen, Jared Goff\nTier 2: Brock Purdy\n"
        parsed = borischen_client.parse_tier_text(raw)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["tier"], 1)
        self.assertEqual([p["name"] for p in parsed[0]["players"]], ["Josh Allen", "Jared Goff"])
        self.assertEqual(parsed[1]["players"][0]["rank"], 3)

        self.assertEqual(borischen_client.detect_scoring_format({"rec": 1.0}), "ppr")
        self.assertEqual(borischen_client.detect_scoring_format({"rec": 0.5}), "half")
        self.assertEqual(borischen_client.detect_scoring_format({"rec": 0.0}), "std")

        fake_raw = {
            "scoring": "ppr",
            "available": True,
            "last_updated": "Thu, 10 Dec 2026 14:01:06 GMT",
            "boards": {
                "QB": [{"tier": 1, "players": [{"name": "Josh Allen", "tier": 1, "rank": 1}]}],
                "DEF": [{"tier": 1, "players": [{"name": "Minnesota Vikings", "tier": 1, "rank": 1}]}],
            },
        }
        pmap = {
            "4984": {"name": "Josh Allen", "position": "QB", "team": "BUF"},
            "MIN": {"name": "Minnesota Vikings", "position": "DEF", "team": "MIN"},
        }
        owners = {"4984": {"team_name": "Boyz II Purdy", "display_name": "acthecoolest", "roster_id": 10}}
        with patch.object(borischen_client, "_load_raw_tiers", return_value=fake_raw):
            data = borischen_client.get_weekly_tiers("ppr", players_map=pmap, owner_by_player_id=owners)
            self.assertTrue(data["available"])
            qb_board = next(p for p in data["positions"] if p["position"] == "QB")
            self.assertEqual(qb_board["tiers"][0]["players"][0]["owner_team"], "Boyz II Purdy")
            def_board = next(p for p in data["positions"] if p["position"] == "DEF")
            self.assertEqual(def_board["tiers"][0]["players"][0]["player_id"], "MIN")
            self.assertIsNone(def_board["tiers"][0]["players"][0]["owner_team"])

        # Advisor should recommend a bench player in a strictly better Boris Chen tier
        advice = self.analytics.compute_start_sit_advice(
            roster_positions=["WR"],
            starter_ids=["w1"],
            bench_ids=["w2"],
            player_records={
                "w1": {"player_id": "w1", "name": "Cold WR", "position": "WR", "projected_ppg": 12.0, "boris_tier": 5},
                "w2": {"player_id": "w2", "name": "Hot WR", "position": "WR", "projected_ppg": 14.5, "boris_tier": 2},
            },
        )
        self.assertEqual(len(advice["recommendations"]), 1)
        rec = advice["recommendations"][0]
        self.assertEqual(rec["start_player"]["player_id"], "w2")
        self.assertEqual(rec["tier_gain"], 3)
        self.assertEqual(rec["reason"], "tier_and_proj")

    def test_what_if_playoff_machine_locked_picks_and_time_machine(self):
        from data_processing import build_what_if_playoff_machine

        # Live remaining week (week 4)
        base = build_what_if_playoff_machine(
            teams=self.standings,
            weekly_data=self.weekly_data,
            playoff_teams=2,
            regular_season_weeks=4,
            completed_weeks=3,
            from_week=3,
            picks={},
            simulations=500,
        )
        self.assertEqual(base["from_week"], 3)
        self.assertFalse(base["is_time_machine"])
        self.assertEqual(len(base["schedule"]), 1)
        wk4_matchups = base["schedule"][0]["matchups"]
        self.assertGreaterEqual(len(wk4_matchups), 2)

        # Lock Beta (roster_id=2) to win week 4 vs Alpha (matchup 1) and check odds jump
        beta_m = next(
            m for m in wk4_matchups
            if 2 in (m["team_a"]["roster_id"], m["team_b"]["roster_id"])
        )
        picked = build_what_if_playoff_machine(
            teams=self.standings,
            weekly_data=self.weekly_data,
            playoff_teams=2,
            regular_season_weeks=4,
            completed_weeks=3,
            from_week=3,
            picks={beta_m["key"]: 2},
            simulations=500,
        )
        self.assertEqual(picked["locked_count"], 1)
        beta_after = next(t for t in picked["teams"] if t["roster_id"] == 2)
        self.assertGreaterEqual(beta_after["playoff_pct"], beta_after["baseline_playoff_pct"])
        self.assertGreater(beta_after["wins_delta"], 0.0)

        # Time-Machine mode on a completed season (replaying from week 2)
        replay = build_what_if_playoff_machine(
            teams=self.standings,
            weekly_data=self.weekly_data,
            playoff_teams=2,
            regular_season_weeks=3,
            completed_weeks=3,
            from_week=1,
            picks={},
            simulations=300,
        )
        self.assertTrue(replay["is_time_machine"])
        self.assertEqual(len(replay["schedule"]), 2)

    def test_fantasycalc_trade_calculator_payload_and_settings(self):
        import fantasycalc_client

        detected = fantasycalc_client.detect_league_calc_settings({
            "settings": {"type": 2},
            "scoring_settings": {"rec": 0.5},
            "roster_positions": ["QB", "RB", "WR", "TE", "SUPER_FLEX", "BN"],
            "total_rosters": 12,
        })
        self.assertTrue(detected["is_dynasty"])
        self.assertEqual(detected["num_qbs"], 2)
        self.assertEqual(detected["ppr"], 0.5)
        self.assertEqual(detected["num_teams"], 12)

        fake_fc = {
            "available": True,
            "by_sleeper_id": {
                "p1": {"name": "Star RB", "position": "RB", "value": 8500, "overall_rank": 3, "position_rank": 1, "trend_30d": 120, "age": 24.0},
                "p2": {"name": "Solid WR", "position": "WR", "value": 5200, "overall_rank": 18, "position_rank": 8, "trend_30d": -40, "age": 26.2},
            },
            "by_name_pos": {},
            "picks": [{"pick_id": "FP_2027_1", "name": "2027 1st", "position": "PICK", "fc_value": 3100, "fc_overall_rank": 40, "fc_trend": 50}],
            "fetched_at": 1700000000.0,
            "settings": {"is_dynasty": True, "num_qbs": 1, "num_teams": 12, "ppr": 1.0},
        }
        raw_rosters = [
            {"roster_id": 1, "players": ["p1"], "starters": ["p1"]},
            {"roster_id": 2, "players": ["p2"], "starters": ["p2"]},
        ]
        pmap = {
            "p1": {"name": "Star RB", "position": "RB", "team": "DET"},
            "p2": {"name": "Solid WR", "position": "WR", "team": "MIN"},
        }
        with patch.object(fantasycalc_client, "get_fantasycalc_values", return_value=fake_fc):
            payload = fantasycalc_client.build_trade_calculator_payload(
                league_summary={"league_id": "123", "name": "Test Dynasty"},
                league_raw={"settings": {"type": 2}, "roster_positions": ["RB", "WR", "FLEX", "BN"]},
                standings=self.standings[:2],
                raw_rosters=raw_rosters,
                players_map=pmap,
                weekly_data=self.weekly_data,
            )
        self.assertTrue(payload["available"])
        self.assertEqual(len(payload["teams"]), 2)
        self.assertEqual(payload["teams"][0]["roster_id"], 1)
        self.assertEqual(payload["teams"][0]["value_rank"], 1)
        self.assertEqual(payload["teams"][0]["total_value"], 8500)
        self.assertEqual(payload["teams"][0]["players"][0]["name"], "Star RB")
        self.assertEqual(len(payload["picks"]), 1)

    def test_tuesday_recap_builder(self):
        recap = self.analytics.build_tuesday_recap(
            league_summary={"name": "Clown League", "season": "2025"},
            standings=self.standings,
            weekly_data=self.weekly_data,
            target_week=3,
            players_map={
                "p1": {"name": "Bench Boom", "position": "WR"},
                "p2": {"name": "Cold Start", "position": "WR"},
            },
        )
        self.assertTrue(recap["available"])
        self.assertEqual(recap["week"], 3)
        self.assertIsNotNone(recap["high_scorer"])
        self.assertIsNotNone(recap["low_scorer"])
        self.assertIsNotNone(recap["closest_game"])
        self.assertIn("WEEK 3 TUESDAY RECEIPTS", recap["share_text"])
        self.assertIn("SCOREBOARD:", recap["share_text"])

    def test_auto_trade_finder_generates_win_win_offers(self):
        import fantasycalc_client

        # Team 1 has 2 stud WRs + weak RB; Team 2 has 2 stud RBs + weak WR -> clear 1-for-1 win-win!
        calc_payload = {
            "available": True,
            "settings": {"is_dynasty": False, "num_qbs": 1, "num_teams": 12, "ppr": 1.0},
            "roster_positions": ["QB", "RB", "WR"],
            "teams": [
                {
                    "roster_id": 1,
                    "team_name": "WR Heavy",
                    "display_name": "Alice",
                    "avatar_url": None,
                    "rank": 2,
                    "value_rank": 1,
                    "players": [
                        {"player_id": "q1", "name": "QB A", "position": "QB", "nfl_team": "BUF", "fc_value": 4000, "projected_ppg": 21.0},
                        {"player_id": "w1", "name": "WR Stud 1", "position": "WR", "nfl_team": "CIN", "fc_value": 6500, "projected_ppg": 19.0},
                        {"player_id": "w2", "name": "WR Stud 2", "position": "WR", "nfl_team": "MIN", "fc_value": 5400, "projected_ppg": 17.5},
                        {"player_id": "r1", "name": "Weak RB", "position": "RB", "nfl_team": "NYG", "fc_value": 1000, "projected_ppg": 7.0},
                    ],
                },
                {
                    "roster_id": 2,
                    "team_name": "RB Heavy",
                    "display_name": "Bob",
                    "avatar_url": None,
                    "rank": 1,
                    "value_rank": 2,
                    "players": [
                        {"player_id": "q2", "name": "QB B", "position": "QB", "nfl_team": "KC", "fc_value": 4000, "projected_ppg": 20.5},
                        {"player_id": "r2", "name": "RB Stud 1", "position": "RB", "nfl_team": "DET", "fc_value": 6600, "projected_ppg": 19.5},
                        {"player_id": "r3", "name": "RB Stud 2", "position": "RB", "nfl_team": "TB", "fc_value": 5300, "projected_ppg": 17.0},
                        {"player_id": "w3", "name": "Weak WR", "position": "WR", "nfl_team": "TEN", "fc_value": 1000, "projected_ppg": 6.5},
                    ],
                },
            ],
        }

        res = fantasycalc_client.find_fair_trades(calc_payload, target_roster_id=1)
        self.assertTrue(res["available"])
        self.assertGreaterEqual(len(res["proposals"]), 1)
        top = res["proposals"][0]
        self.assertEqual(top["partner"]["roster_id"], 2)
        self.assertGreater(top["your_ppg_delta"], 5.0)
        self.assertGreater(top["partner_ppg_delta"], 5.0)
        self.assertEqual(top["you_send"][0]["position"], "WR")
        self.assertEqual(top["you_receive"][0]["position"], "RB")

    def test_root_and_boo_hub_aggregates_conflicts_and_alerts(self):
        user = {"user_id": "u1", "username": "alice", "display_name": "Alice"}
        leagues_raw = [
            {"league_id": "L1", "name": "Redraft League", "settings": {"type": 0, "leg": 10}},
            {"league_id": "L2", "name": "Dynasty League", "settings": {"type": 2, "leg": 10}},
        ]
        bundles = {
            "L1": {
                "week": 10,
                "avatar_url": None,
                "rosters": [
                    {"roster_id": 1, "owner_id": "u1", "settings": {"wins": 7, "losses": 2}, "starters": ["p_both", "p_conflict", "p_out"]},
                    {"roster_id": 2, "owner_id": "u2", "settings": {"wins": 5, "losses": 4}, "starters": ["p_opp"]},
                ],
                "users": [
                    {"user_id": "u1", "display_name": "Alice", "metadata": {"team_name": "Alice Redraft"}},
                    {"user_id": "u2", "display_name": "Bob", "metadata": {"team_name": "Bob Squad"}},
                ],
                "matchups": [
                    {"roster_id": 1, "matchup_id": 1, "points": 120.5, "starters": ["p_both", "p_conflict", "p_out"], "players_points": {"p_both": 22.0, "p_conflict": 14.0, "p_out": 0.0}},
                    {"roster_id": 2, "matchup_id": 1, "points": 108.0, "starters": ["p_opp"], "players_points": {"p_opp": 18.0}},
                ],
            },
            "L2": {
                "week": 10,
                "avatar_url": None,
                "rosters": [
                    {"roster_id": 3, "owner_id": "u1", "settings": {"wins": 6, "losses": 3}, "starters": ["p_both", "0"]},
                    {"roster_id": 4, "owner_id": "u3", "settings": {"wins": 6, "losses": 3}, "starters": ["p_conflict"]},
                ],
                "users": [
                    {"user_id": "u1", "display_name": "Alice", "metadata": {"team_name": "Alice Dynasty"}},
                    {"user_id": "u3", "display_name": "Cara", "metadata": {"team_name": "Cara FC"}},
                ],
                "matchups": [
                    {"roster_id": 3, "matchup_id": 2, "points": 95.0, "starters": ["p_both", "0"], "players_points": {"p_both": 22.0}},
                    {"roster_id": 4, "matchup_id": 2, "points": 110.0, "starters": ["p_conflict"], "players_points": {"p_conflict": 14.0}},
                ],
            },
        }
        pmap = {
            "p_both": {"name": "Anchor Star", "position": "WR", "team": "CIN"},
            "p_conflict": {"name": "Split Allegiance", "position": "RB", "team": "DET"},
            "p_out": {"name": "Hurt Guy", "position": "TE", "team": "KC", "injury_status": "Out"},
            "p_opp": {"name": "Villain QB", "position": "QB", "team": "BUF"},
        }
        hub = self.analytics.build_root_and_boo_hub(
            user=user,
            season="2026",
            leagues_raw=leagues_raw,
            league_bundles=bundles,
            players_map=pmap,
        )
        self.assertEqual(hub["league_count"], 2)
        self.assertEqual(hub["critical_alerts"], 2)  # p_out (Out) + empty slot "0"
        self.assertEqual(hub["root_for"][0]["player_id"], "p_both")
        self.assertEqual(hub["root_for"][0]["league_count"], 2)
        self.assertEqual(len(hub["conflicts"]), 1)
        self.assertEqual(hub["conflicts"][0]["player_id"], "p_conflict")
        self.assertEqual(hub["conflicts"][0]["verdict"], "Even Split")

    def test_trending_waivers_endpoint_filters_free_agents(self):
        import app as app_module
        import borischen_client
        import routes

        app_module.app.config["TESTING"] = True
        client = app_module.app.test_client()

        fake_summary = {"league_id": "123", "name": "Test League"}
        fake_league = {"league_id": "123", "scoring_settings": {"rec": 1.0}}
        fake_standings = [{"roster_id": 1, "team_name": "Alpha", "display_name": "A"}]
        fake_teams = {1: fake_standings[0]}
        fake_rosters = [{"roster_id": 1, "players": ["1001"]}]
        fake_players = {
            "1001": {"name": "Owned Breakout", "position": "RB", "team": "MIA"},
            "1002": {"name": "Free Agent Gem", "position": "WR", "team": "LAR"},
        }

        with (
            patch.object(routes, "fetch_league_summary", return_value=(fake_summary, fake_league)),
            patch.object(routes, "build_team_profiles", return_value=(fake_standings, fake_teams)),
            patch.object(routes, "sleeper_get", return_value=fake_rosters),
            patch.object(routes, "get_nfl_players_map", return_value=fake_players),
            patch.object(routes, "fetch_sleeper_trending_players", side_effect=[
                [{"player_id": "1001", "count": 50000}, {"player_id": "1002", "count": 32000}],
                [{"player_id": "1001", "count": 12000}],
            ]),
            patch.object(
                borischen_client,
                "lookup_player_tiers",
                return_value=({("freeagentgem", "WR"): {"tier": 3, "rank": 15}}, {}, None),
            ),
        ):
            resp = client.get("/api/trending-waivers?league_id=123&hours=24")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["available_adds_count"], 1)
        self.assertEqual(data["available_adds"][0]["name"], "Free Agent Gem")
        self.assertEqual(data["available_adds"][0]["boris_tier"], 3)
        self.assertEqual(data["all_drops"][0]["owner_team"], "Alpha")

    def test_ttl_cache_max_bytes_and_sleeper_raw_cache(self):
        import cache as cache_mod
        import sleeper_client

        # Verify TTLCache enforces max_bytes cap
        bounded = cache_mod.TTLCache(default_ttl=60.0, max_entries=10, max_bytes=100)
        bounded.set("k1", "a" * 60)
        bounded.set("k2", "b" * 60)  # forces eviction of k1 so total stays <= 100 bytes
        self.assertIsNone(bounded.get("k1"))
        self.assertEqual(bounded.get("k2"), "b" * 60)

        # Verify sleeper_get low-level cache caches hits and bypasses on force_refresh
        sleeper_client.clear_sleeper_cache()
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"league_id": "999", "name": "Cached League"}
        with patch.object(sleeper_client.http_session, "get", return_value=fake_resp) as mock_get:
            first = sleeper_client.sleeper_get("/league/999", allow_cache=True)
            second = sleeper_client.sleeper_get("/league/999", allow_cache=True)
            third = sleeper_client.sleeper_get("/league/999", force_refresh=True, allow_cache=True)
        self.assertEqual(first["name"], "Cached League")
        self.assertEqual(second["name"], "Cached League")
        self.assertEqual(third["name"], "Cached League")
        # Only 2 upstream HTTP calls (first + forced refresh); second was served from RAM cache!
        self.assertEqual(mock_get.call_count, 2)
        sleeper_client.clear_sleeper_cache()

    def test_gzip_compression_and_immutable_asset_headers(self):
        import gzip
        import json
        import tempfile
        import app as app_module

        app_module.app.config["TESTING"] = True
        client = app_module.app.test_client()

        # Verify large JSON responses are gzip-compressed when client accepts gzip
        with tempfile.TemporaryDirectory() as tmpdir:
            assets_dir = os.path.join(tmpdir, "assets")
            os.makedirs(assets_dir, exist_ok=True)
            with open(os.path.join(tmpdir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write("<html><body>" + ("x" * 2048) + "</body></html>")
            with open(os.path.join(assets_dir, "app-abc123.js"), "w", encoding="utf-8") as fh:
                fh.write("console.log('" + ("hello world " * 200) + "');")

            prev_dist = app_module.app.config.get("FRONTEND_DIST_DIR")
            app_module.app.config["FRONTEND_DIST_DIR"] = tmpdir
            try:
                idx_resp = client.get("/", headers={"Accept-Encoding": "gzip"})
                self.assertEqual(idx_resp.status_code, 200)
                self.assertEqual(idx_resp.headers.get("Cache-Control"), "no-cache")
                idx_resp.close()

                asset_resp = client.get("/assets/app-abc123.js", headers={"Accept-Encoding": "gzip"})
                self.assertEqual(asset_resp.status_code, 200)
                self.assertIn("immutable", asset_resp.headers.get("Cache-Control", ""))
                asset_resp.close()
            finally:
                if prev_dist is None:
                    app_module.app.config.pop("FRONTEND_DIST_DIR", None)
                else:
                    app_module.app.config["FRONTEND_DIST_DIR"] = prev_dist

        # Verify JSON API response > 1KB gets gzipped cleanly
        big_payload = {"items": [{"idx": i, "label": "fantasy-football-test"} for i in range(60)]}
        with patch.object(app_module.api_bp, "name", app_module.api_bp.name):
            resp = client.get("/api/providers", headers={"Accept-Encoding": "gzip"})
            self.assertEqual(resp.status_code, 200)
            if len(resp.data) >= 1024 or resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(resp.data) if resp.headers.get("Content-Encoding") == "gzip" else resp.data
                parsed = json.loads(raw.decode("utf-8"))
                self.assertIsInstance(parsed, dict)

        # Direct test with a >= 1KB response via a test route check on gzip helper
        with app_module.app.test_request_context("/api/test-gzip", headers={"Accept-Encoding": "gzip"}):
            mock_resp = app_module.jsonify(big_payload)
            out_resp = app_module.store_response_cache(mock_resp)
            self.assertEqual(out_resp.headers.get("Content-Encoding"), "gzip")
            self.assertIn("Accept-Encoding", out_resp.headers.get("Vary", ""))
            decompressed = json.loads(gzip.decompress(out_resp.get_data()).decode("utf-8"))
            self.assertEqual(len(decompressed["items"]), 60)

    def test_upgraded_analytics_formulas_draft_vorp_flex_neutral_zscore_cv_and_shrinkage(self):
        # 1. Draft Grading VORP: Round 1 #1 overall superstar gets positive score,
        #    0-pt ACL bust grades strictly worse than mediocre starter, and late WR30 < Rd 1 bust.
        pmap = {f"wr{i}": {"name": f"WR {i}", "position": "WR"} for i in range(1, 25)}
        pmap["acl"] = {"name": "ACL Bust", "position": "WR"}
        pmap["star"] = {"name": "Rd1 Superstar", "position": "WR"}
        pmap["mid"] = {"name": "Rd1 Mid", "position": "WR"}
        pmap["late"] = {"name": "Rd15 Mediocre", "position": "WR"}

        player_totals = {f"wr{i}": float(260 - i * 8) for i in range(1, 25)}
        player_totals["star"] = 330.0
        player_totals["mid"] = 140.0
        player_totals["acl"] = 0.0
        player_totals["late"] = 155.0

        picks = [
            {"pick_no": 1, "round": 1, "player_id": "star", "roster_id": 1, "picked_by": "u1"},
            {"pick_no": 2, "round": 1, "player_id": "mid", "roster_id": 2, "picked_by": "u2"},
            {"pick_no": 3, "round": 1, "player_id": "acl", "roster_id": 3, "picked_by": "u3"},
        ] + [
            {"pick_no": 3 + i, "round": 1 + (i // 4), "player_id": f"wr{i}", "roster_id": (i % 4) + 1, "picked_by": f"u{(i % 4) + 1}"}
            for i in range(1, 21)
        ] + [
            {"pick_no": 40, "round": 10, "player_id": "late", "roster_id": 3, "picked_by": "u3"},
        ]
        teams_by_roster = {
            i: {"roster_id": i, "owner_id": f"u{i}", "team_name": f"T{i}", "display_name": f"U{i}", "avatar_url": None}
            for i in range(1, 5)
        }
        report = self.analytics.compute_draft_report(picks, player_totals, pmap, {}, teams_by_roster)
        by_pid = {p["player_id"]: p for p in report["picks"]}
        self.assertGreater(by_pid["star"]["value_score"], 0.0)
        self.assertLess(by_pid["acl"]["value_score"], by_pid["mid"]["value_score"])
        self.assertLess(abs(by_pid["late"]["value_score"]), abs(by_pid["acl"]["value_score"]))

        # 2. Positional Advantage is FLEX-neutral (2 WRs @ 18 PPG > 3 WRs @ 14 PPG)
        flex_standings = [
            {"roster_id": 1, "team_name": "Two Stud WRs", "display_name": "A", "avatar_url": None, "rank": 1, "wins": 1, "losses": 0, "ties": 0},
            {"roster_id": 2, "team_name": "Three Mid WRs", "display_name": "B", "avatar_url": None, "rank": 2, "wins": 0, "losses": 1, "ties": 0},
        ]
        flex_pmap = {
            "w1": {"position": "WR"}, "w2": {"position": "WR"},
            "w3": {"position": "WR"}, "w4": {"position": "WR"}, "w5": {"position": "WR"},
        }
        flex_weekly = {
            1: [
                {"roster_id": 1, "starters": ["w1", "w2"], "players_points": {"w1": 18.0, "w2": 18.0}},
                {"roster_id": 2, "starters": ["w3", "w4", "w5"], "players_points": {"w3": 14.0, "w4": 14.0, "w5": 14.0}},
            ]
        }
        pos_adv = self.analytics.compute_positional_advantage(flex_standings, flex_weekly, flex_pmap, 1)
        t1 = next(t for t in pos_adv["teams"] if t["roster_id"] == 1)
        t2 = next(t for t in pos_adv["teams"] if t["roster_id"] == 2)
        self.assertEqual(t1["positions"]["WR"]["avg"], 18.0)
        self.assertEqual(t2["positions"]["WR"]["avg"], 14.0)
        self.assertEqual(t1["positions"]["WR"]["rank"], 1)

        # 3. Power Rankings Z-score resists one extreme tanking outlier
        z_standings = [
            {"roster_id": i, "team_name": f"T{i}", "display_name": f"U{i}", "avatar_url": None, "rank": i, "wins": 5, "losses": 5, "ties": 0}
            for i in range(1, 7)
        ]
        z_weekly = {
            wk: [
                {"roster_id": 1, "matchup_id": 1, "points": 130.0},
                {"roster_id": 2, "matchup_id": 1, "points": 124.0},
                {"roster_id": 3, "matchup_id": 2, "points": 118.0},
                {"roster_id": 4, "matchup_id": 2, "points": 112.0},
                {"roster_id": 5, "matchup_id": 3, "points": 106.0},
                {"roster_id": 6, "matchup_id": 3, "points": 30.0},  # extreme tanking outlier
            ]
            for wk in range(1, 5)
        }
        pr = self.analytics.compute_power_rankings(z_standings, z_weekly, 4)
        # With Z-score clamping, #5 shouldn't be squished above 70 just because #6 averages 30 PPG
        t5 = next(r for r in pr if r["roster_id"] == 5)
        self.assertLess(t5["power_score"], 60.0)

        # 4. Consistency Tiers use CV % (160 avg with stdev 22 -> 13.8% CV -> Rock Solid!)
        cv_standings = [
            {"roster_id": 1, "team_name": "High-Score Steady", "display_name": "A", "avatar_url": None, "rank": 1, "wins": 4, "losses": 0, "ties": 0},
            {"roster_id": 2, "team_name": "Low Avg", "display_name": "B", "avatar_url": None, "rank": 2, "wins": 0, "losses": 4, "ties": 0},
        ]
        cv_weekly = {
            1: [{"roster_id": 1, "points": 180.0}, {"roster_id": 2, "points": 120.0}],
            2: [{"roster_id": 1, "points": 140.0}, {"roster_id": 2, "points": 115.0}],
            3: [{"roster_id": 1, "points": 175.0}, {"roster_id": 2, "points": 110.0}],
            4: [{"roster_id": 1, "points": 145.0}, {"roster_id": 2, "points": 105.0}],
        }
        cons = self.analytics.compute_consistency_profile(cv_standings, cv_weekly, 4)
        t1_c = next(t for t in cons["teams"] if t["roster_id"] == 1)
        self.assertGreater(t1_c["stdev"], 20.0)
        self.assertLess(t1_c["cv_pct"], 15.0)
        self.assertEqual(t1_c["tier"], "Rock Solid")

        # 5. Playoff Shrinkage pulls 1-week 180-pt fluke toward league mean
        shrink_teams = [
            {"roster_id": 1, "wins": 1, "losses": 0, "ties": 0, "fpts": 180.0},
            {"roster_id": 2, "wins": 0, "losses": 1, "ties": 0, "fpts": 100.0},
        ]
        shrink_weekly = {1: [{"roster_id": 1, "points": 180.0}, {"roster_id": 2, "points": 100.0}]}
        stats_map, lg_mean, _ = self.analytics.estimate_team_scoring_distributions(
            shrink_teams, shrink_weekly, completed_weeks=1
        )
        self.assertEqual(lg_mean, 140.0)
        # After 1 week, 180.0 shrinks 75% toward 140.0 -> 150.0 (not raw 180.0!)
        self.assertAlmostEqual(stats_map[1][0], 150.0, places=1)

        # 6. Position-aware Player Boom/Bust + Empirical Percentile Floor/Ceiling + FLEX Recap Blunder
        te_proj = self.analytics.compute_player_career_projection(
            {"2025": [{"week": w, "points": p} for w, p in enumerate([15.0, 16.0, 6.0, 8.0, 14.5, 22.0], start=1)]},
            current_season="2025",
            position="TE",
        )
        self.assertEqual(te_proj["boom_threshold"], 14.0)
        self.assertEqual(te_proj["bust_threshold"], 5.0)
        self.assertGreater(te_proj["boom_pct"], 60.0)  # 4 of 6 weeks >= 14.0 for TE!
        self.assertEqual(te_proj["bust_pct"], 0.0)

        flex_recap = self.analytics.build_tuesday_recap(
            league_summary={"name": "Flex League", "season": "2025"},
            standings=flex_standings,
            weekly_data={
                1: [
                    {
                        "roster_id": 1,
                        "matchup_id": 1,
                        "points": 24.0,
                        "starters": ["rb1", "wr1", "wr2"],  # wr2 (4 pts) started in FLEX
                        "players_points": {"rb1": 10.0, "wr1": 10.0, "wr2": 4.0, "rb_bench": 24.0},
                    },
                    {
                        "roster_id": 2,
                        "matchup_id": 1,
                        "points": 30.0,
                        "starters": ["rb2", "wr3", "wr4"],
                        "players_points": {"rb2": 10.0, "wr3": 10.0, "wr4": 10.0},
                    },
                ]
            },
            target_week=1,
            players_map={
                "rb1": {"name": "Start RB", "position": "RB"},
                "rb_bench": {"name": "Bench Boom RB", "position": "RB"},
                "wr1": {"name": "Start WR1", "position": "WR"},
                "wr2": {"name": "Dud Flex WR", "position": "WR"},
                "rb2": {"name": "Opp RB", "position": "RB"},
                "wr3": {"name": "Opp WR1", "position": "WR"},
                "wr4": {"name": "Opp WR2", "position": "WR"},
            },
            roster_positions=["RB", "WR", "FLEX", "BN"],
        )
        # Optimal = rb1(10) + wr1(10) + rb_bench(24) = 44.0 -> 20.0 pts wasted via FLEX swap!
        self.assertEqual(flex_recap["bench_blunder"]["points_wasted"], 20.0)
        self.assertEqual(flex_recap["bench_blunder"]["worst_swap"]["benched_name"], "Bench Boom RB")

    def test_advisor_bye_and_out_zero_projections_and_schedule_detection(self):
        import sleeper_client

        # 1. Verify schedule + BYE team parsing from Sleeper projections response
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = [
            {"player_id": "5001", "team": "HOU", "opponent": "WAS", "game_id": "g1", "stats": {"pts_ppr": 7.73}},
            {"player_id": "8130", "team": "ARI", "opponent": None, "game_id": None, "stats": {}},
        ]
        sleeper_client._SCHEDULE_MEM_CACHE.clear()
        with patch.object(sleeper_client.http_session, "get", return_value=fake_resp):
            bundle = sleeper_client.fetch_sleeper_weekly_schedule_and_projections(2026, 14)
        self.assertIn("ARI", bundle["bye_teams"])
        self.assertNotIn("HOU", bundle["bye_teams"])
        self.assertEqual(bundle["opponents"].get("HOU"), "WAS")
        self.assertIn("5001", bundle["projections"])
        self.assertNotIn("8130", bundle["projections"])
        sleeper_client._SCHEDULE_MEM_CACHE.clear()

        # 2. Verify Start/Sit Advisor flags BYE starter (0.0 proj) and NEVER recommends BYE bench
        advice = self.analytics.compute_start_sit_advice(
            roster_positions=["TE"],
            starter_ids=["mcbride"],
            bench_ids=["schultz", "bye_te"],
            player_records={
                "mcbride": {
                    "player_id": "mcbride", "name": "Trey McBride", "position": "TE",
                    "on_bye": True, "is_out": False, "projected_ppg": 0.0, "boris_tier": None,
                },
                "schultz": {
                    "player_id": "schultz", "name": "Dalton Schultz", "position": "TE",
                    "on_bye": False, "is_out": False, "projected_ppg": 7.73, "boris_tier": 5,
                },
                "bye_te": {
                    "player_id": "bye_te", "name": "Jake Ferguson", "position": "TE",
                    "on_bye": True, "is_out": False, "projected_ppg": 0.0, "boris_tier": None,
                },
            },
        )
        self.assertEqual(len(advice["recommendations"]), 1)
        rec = advice["recommendations"][0]
        self.assertEqual(rec["reason"], "bye_or_out")
        self.assertEqual(rec["start_player"]["name"], "Dalton Schultz")
        self.assertEqual(rec["sit_player"]["name"], "Trey McBride")
        self.assertEqual(rec["projected_gain"], 7.73)

    def test_weekly_feed_profiles_all_twelve_managers_every_week(self):
        from analytics import compute_season_wrapped

        summary = {"league_id": "12team", "name": "Twelve Team League", "season": "2026", "playoff_week_start": 15}
        standings = [
            {
                "roster_id": rid,
                "team_name": f"Squad {rid}",
                "display_name": f"Manager {rid}",
                "avatar_url": None,
                "rank": rid,
                "wins": 1 if rid % 2 == 1 else 0,
                "losses": 0 if rid % 2 == 1 else 1,
                "ties": 0,
            }
            for rid in range(1, 13)
        ]
        teams_by_roster = {t["roster_id"]: t for t in standings}
        players_map = {
            "qb": {"name": "Starter QB", "position": "QB"},
            "wr": {"name": "Starter WR", "position": "WR"},
            "bn_wr": {"name": "Bench WR", "position": "WR"},
        }
        # 6 head-to-head matchups across 12 teams:
        # Roster 1 wins big + 100% optimal (triggers top_scorer + optimal_coach -> consolidated into 1 card)
        # Roster 2 scores lowest + 0-pt WR (triggers lowest_scorer + asleep_at_the_wheel -> consolidated into 1 card)
        # Rosters 3..12 play normal mid-pack games where many trigger 0 headline awards
        scores_by_rid = {
            1: (30.0, 28.0, 4.0),   # 58.0 (top + optimal) vs Roster 2
            2: (10.0, 0.0, 2.0),    # 10.0 (lowest + zero-pt starter)
            3: (24.0, 20.0, 12.0),  # 44.0 W vs Roster 4 (30.0)
            4: (18.0, 12.0, 14.0),  # 30.0 L
            5: (22.0, 18.0, 10.0),  # 40.0 W vs Roster 6 (32.0)
            6: (19.0, 13.0, 15.0),  # 32.0 L
            7: (21.0, 17.0, 9.0),   # 38.0 W vs Roster 8 (28.0)
            8: (16.0, 12.0, 11.0),  # 28.0 L
            9: (23.0, 19.0, 11.0),  # 42.0 W vs Roster 10 (31.0)
            10: (17.0, 14.0, 12.0), # 31.0 L
            11: (25.0, 21.0, 10.0), # 46.0 W vs Roster 12 (29.0)
            12: (15.0, 14.0, 13.0), # 29.0 L
        }
        week_entries = []
        for rid, (qb_pts, wr_pts, bn_pts) in scores_by_rid.items():
            week_entries.append({
                "roster_id": rid,
                "matchup_id": (rid + 1) // 2,
                "starters": ["qb", "wr"],
                "players_points": {"qb": qb_pts, "wr": wr_pts, "bn_wr": bn_pts},
            })

        wrapped = compute_season_wrapped(
            league_summary=summary,
            standings=standings,
            weekly_data={1: week_entries, 2: week_entries},
            roster_positions=["QB", "WR"],
            players_map=players_map,
            teams_by_roster=teams_by_roster,
            completed_weeks=2,
            tone="roast",
        )

        self.assertEqual(len(wrapped["weekly_feed"]), 2)
        for wk_obj in wrapped["weekly_feed"]:
            cards = wk_obj["cards"]
            self.assertEqual(len(cards), 12)
            rids = [c["roster_id"] for c in cards]
            self.assertEqual(set(rids), set(range(1, 13)))
            # Multi-award managers get consolidated into 1 card with also_earned populated
            r1_card = next(c for c in cards if c["roster_id"] == 1)
            self.assertEqual(r1_card["award_key"], "top_scorer")
            self.assertTrue(any(a["award_key"] == "optimal_coach" for a in r1_card["also_earned"]))
            r2_card = next(c for c in cards if c["roster_id"] == 2)
            self.assertEqual(r2_card["award_key"], "lowest_scorer")
            self.assertTrue(any(a["award_key"] == "asleep_at_the_wheel" for a in r2_card["also_earned"]))
            # Non-headline managers receive grounded contextual weekly verdicts (not in ledger)
            r5_card = next(c for c in cards if c["roster_id"] == 5)
            self.assertFalse(r5_card["is_headline_award"])
            self.assertIn("Manager 6", r5_card["receipt"])

    def test_expanded_wrapped_label_catalogs_and_new_triggers(self):
        from analytics.wrapped import (
            ARCHETYPE_CATALOG,
            AWARD_CATALOG,
            HEADLINE_AWARD_PRIORITY,
            WEEKLY_VERDICT_CATALOG,
            assign_unique_manager_archetypes,
            compute_season_wrapped,
        )

        # Verify expanded catalog sizes and priority coverage
        self.assertEqual(len(AWARD_CATALOG), 18)
        self.assertEqual(len(WEEKLY_VERDICT_CATALOG), 16)
        self.assertEqual(len(ARCHETYPE_CATALOG), 24)
        self.assertEqual(set(AWARD_CATALOG.keys()), set(HEADLINE_AWARD_PRIORITY.keys()))

        # Verify 24 unique archetypes can be assigned cleanly across 24 distinct teams
        mock_24 = {
            rid: {
                "actual_win_pct": (rid * 4) % 100,
                "all_play_win_pct": ((rid * 7) % 95) + 5,
                "efficiency_pct": 75.0 + (rid % 25),
                "shame_count": rid % 6,
                "waiver_starter_points": float((rid * 13) % 150),
                "bench_points_lost": float((rid * 19) % 240),
                "one_swap_losses": rid % 4,
                "schedule_victims": rid % 3,
                "best_week_points": 110.0 + (rid * 3),
                "score_swing": 20.0 + (rid * 2),
                "has_clutch_win": rid % 2 == 0,
                "has_heartbreaker": rid % 3 == 0,
                "clutch_losses": rid % 4,
                "faab_burned_total": float((rid * 7) % 60),
                "zero_starts": rid % 4,
                "fpts": 1100.0 + rid * 25,
                "fpts_against": 1050.0 + ((25 - rid) * 22),
            }
            for rid in range(1, 25)
        }
        assigned_24 = assign_unique_manager_archetypes(mock_24)
        self.assertEqual(len({a["id"] for a in assigned_24.values()}), 24)

        # Verify new weekly headline triggers: one_man_army, blowout_artist, bench_explosion,
        # bust_of_the_week, wasted_masterpiece, shootout_casualty
        players_map = {
            "qb_nuke": {"name": "Nuclear QB", "position": "QB"},
            "rb_solid": {"name": "Solid RB", "position": "RB"},
            "wr_solid": {"name": "Solid WR", "position": "WR"},
            "wr_dud1": {"name": "Dud WR1", "position": "WR"},
            "wr_dud2": {"name": "Dud WR2", "position": "WR"},
            "rb_dud": {"name": "Dud RB", "position": "RB"},
            "wr_volcano": {"name": "Bench Volcano WR", "position": "WR"},
        }
        standings = [
            {"roster_id": rid, "team_name": f"T{rid}", "display_name": f"M{rid}", "avatar_url": None, "rank": rid, "wins": 1 if rid % 2 else 0, "losses": 0 if rid % 2 else 1, "ties": 0}
            for rid in range(1, 7)
        ]
        weekly_data = {
            1: [
                # M1 wins shootout 140 vs M2 132 (M2 has 34-pt Nuclear QB -> wasted_masterpiece + shootout_casualty)
                {"roster_id": 1, "matchup_id": 1, "starters": ["qb_nuke", "rb_solid", "wr_solid", "wr_dud1"], "players_points": {"qb_nuke": 50.0, "rb_solid": 35.0, "wr_solid": 30.0, "wr_dud1": 25.0}},
                {"roster_id": 2, "matchup_id": 1, "starters": ["qb_nuke", "rb_solid", "wr_solid", "wr_dud1"], "players_points": {"qb_nuke": 34.0, "rb_solid": 34.0, "wr_solid": 34.0, "wr_dud1": 30.0}},
                # M3 crushes M4 115 vs 35 (+80 blowout_artist); M4 has 3 dud skill starters <6pt (bust_of_the_week) + 28pt bench WR (bench_explosion)
                {"roster_id": 3, "matchup_id": 2, "starters": ["qb_nuke", "rb_solid", "wr_solid", "wr_dud1"], "players_points": {"qb_nuke": 45.0, "rb_solid": 25.0, "wr_solid": 25.0, "wr_dud1": 20.0}},
                {"roster_id": 4, "matchup_id": 2, "starters": ["qb_nuke", "rb_dud", "wr_dud1", "wr_dud2"], "players_points": {"qb_nuke": 25.0, "rb_dud": 3.0, "wr_dud1": 4.0, "wr_dud2": 3.0, "wr_volcano": 28.0}},
                # M5 wins mud fight 75 vs M6 69 (both below median, neither headline)
                {"roster_id": 5, "matchup_id": 3, "starters": ["qb_nuke", "rb_solid", "wr_solid", "wr_dud1"], "players_points": {"qb_nuke": 22.0, "rb_solid": 18.0, "wr_solid": 18.0, "wr_dud1": 17.0}},
                {"roster_id": 6, "matchup_id": 3, "starters": ["qb_nuke", "rb_solid", "wr_solid", "wr_dud1"], "players_points": {"qb_nuke": 20.0, "rb_solid": 17.0, "wr_solid": 16.0, "wr_dud1": 16.0}},
            ]
        }
        wrapped = compute_season_wrapped(
            league_summary={"league_id": "exp", "name": "Expanded", "season": "2026", "playoff_week_start": 15},
            standings=standings,
            weekly_data=weekly_data,
            roster_positions=["QB", "RB", "WR", "WR"],
            players_map=players_map,
            teams_by_roster={t["roster_id"]: t for t in standings},
            completed_weeks=1,
            tone="roast",
        )
        ledger_keys = {e["award_key"] for e in wrapped["ledger_entries"]}
        for expected_key in (
            "one_man_army",
            "blowout_artist",
            "bench_explosion",
            "bust_of_the_week",
            "wasted_masterpiece",
            "shootout_casualty",
        ):
            self.assertIn(expected_key, ledger_keys)
        # All 6 managers profiled in Week 1, including mud_fight_win & close_call_loss verdicts
        wk1_cards = {c["roster_id"]: c for c in wrapped["weekly_feed"][0]["cards"]}
        self.assertEqual(len(wk1_cards), 6)
        self.assertEqual(wk1_cards[5]["award_key"], "mud_fight_win")
        self.assertEqual(wk1_cards[6]["award_key"], "close_call_loss")

    def test_clown_weekly_quips_weave_details_and_lies_for_all_managers(self):
        from analytics.wrapped import CLOWN_WEEKLY_QUIPS, _get_clown_weekly_quip, compute_season_wrapped

        # Verify all 12 managers exist and every single manager (including themightyduckman) has wild lies
        self.assertEqual(len(CLOWN_WEEKLY_QUIPS), 12)
        lie_markers = ("rumor", "allegedly", "sources", "word is", "word in the chat")
        for mgr, pools in CLOWN_WEEKLY_QUIPS.items():
            combined = " ".join(pools["accolade"] + pools["shame"]).lower()
            self.assertTrue(any(m in combined for m in lie_markers), f"{mgr} missing lie quip")

        # Non-Clown league gets NO Clown quips
        self.assertEqual(
            _get_clown_weekly_quip("999999", "Regular League", "kAnDyBoiZ", "kAnDyBoiZ", "shame", 1, 1, "roast"),
            "",
        )

        # Clown league weaves quips into weekly_feed blurbs for both accolade & shame cards
        standings = [
            {"roster_id": 1, "team_name": "We are Christian Kirk", "display_name": "themightyduckman", "avatar_url": None, "rank": 1, "wins": 1, "losses": 0, "ties": 0},
            {"roster_id": 2, "team_name": "kAnDyBoiZ", "display_name": "kAnDyBoiZ", "avatar_url": None, "rank": 2, "wins": 0, "losses": 1, "ties": 0},
        ]
        wrapped = compute_season_wrapped(
            league_summary={"league_id": "1389533742569127936", "name": "Clown football for clowns", "season": "2026", "playoff_week_start": 15},
            standings=standings,
            weekly_data={
                1: [
                    {"roster_id": 1, "matchup_id": 1, "starters": ["p1"], "players_points": {"p1": 120.0}},
                    {"roster_id": 2, "matchup_id": 1, "starters": ["p2"], "players_points": {"p2": 80.0}},
                ]
            },
            roster_positions=["QB"],
            players_map={"p1": {"name": "QB1", "position": "QB"}, "p2": {"name": "QB2", "position": "QB"}},
            teams_by_roster={1: standings[0], 2: standings[1]},
            completed_weeks=1,
            tone="roast",
        )
        wk1_by_rid = {c["roster_id"]: c for c in wrapped["weekly_feed"][0]["cards"]}
        self.assertTrue(
            any(q in wk1_by_rid[1]["blurb"] for q in CLOWN_WEEKLY_QUIPS["themightyduckman"]["accolade"])
        )
        self.assertTrue(
            any(q in wk1_by_rid[2]["blurb"] for q in CLOWN_WEEKLY_QUIPS["kandyboiz"]["shame"])
        )

    @patch("analytics.commish.resolve_llm_config", return_value=None)
    @patch("app.http_session.get")
    def test_commish_endpoint_validation_and_deterministic_fallback(self, mock_get, _mock_cfg):
        import app as app_mod

        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()

        def side_effect(url, **kwargs):
            if url.endswith("/players/nfl"):
                return make_mock_response({
                    "p1": {"full_name": "Star QB", "position": "QB", "team": "BUF"},
                    "p2": {"full_name": "Bench RB", "position": "RB", "team": "KC"},
                })
            if url.endswith("/rosters"):
                return make_mock_response(SAMPLE_ROSTERS)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 118.4, "starters": ["p1"], "players": ["p1", "p2"]},
                    {"roster_id": 2, "matchup_id": 1, "points": 96.2, "starters": ["p2"], "players": ["p2"]},
                ])
            return make_mock_response(SAMPLE_LEAGUE)

        mock_get.side_effect = side_effect

        # Empty message rejected cleanly
        bad_resp = client.post("/api/commish", json={"message": "   "})
        self.assertEqual(bad_resp.status_code, 400)

        # Non-Sleeper sources enforce the same 2000-2035 season range as other endpoints
        bad_season = client.post(
            "/api/commish",
            json={"message": "Who won?", "source": "archive", "league_id": "384444", "season": "1999"},
        )
        self.assertEqual(bad_season.status_code, 400)
        self.assertIn("between 2000 and 2035", bad_season.get_json()["error"])

        # Standings query falls back cleanly when no LLM API key is set
        ok_resp = client.post(
            "/api/commish",
            json={"message": "Who is leading the standings?", "league_id": "123456", "roster_id": 1},
        )
        self.assertEqual(ok_resp.status_code, 200)
        body = ok_resp.get_json()
        self.assertEqual(body["source"], "deterministic")
        self.assertIn("Gridiron Legends", body["reply"])
        self.assertIn("Alice", body["reply"])

        # Playoff questions must enrich the context with simulated playoff odds
        with patch("analytics.ask_the_commish", return_value={"reply": "ok", "source": "test"}) as mock_ask:
            odds_resp = client.post(
                "/api/commish",
                json={"message": "What are my playoff odds?", "league_id": "123456", "roster_id": 1},
            )
        self.assertEqual(odds_resp.status_code, 200)
        ctx = mock_ask.call_args.kwargs["league_context"]
        self.assertIn("playoff_odds", ctx)
        self.assertTrue(ctx["playoff_odds"])
        self.assertIn("first_seed_pct", ctx["playoff_odds"][0])
        self.assertIsNotNone(ctx["playoff_odds"][0]["first_seed_pct"])

    @patch("analytics.commish.requests.post")
    @patch("analytics.commish.resolve_llm_config", return_value={"provider": "gemini", "api_key": "fake-key", "model": "gemini-2.5-flash"})
    def test_ask_the_commish_uses_configured_llm(self, _mock_cfg, mock_post):
        from analytics import ask_the_commish

        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Start **Dalton Schultz** over Trey McBride (BYE)."}]}}]
        }
        mock_post.return_value = fake_resp

        res = ask_the_commish(
            question="Should I start Schultz or McBride?",
            league_context={"league_name": "Clown League", "week": 14, "bye_teams": ["ARI"]},
            history=[{"role": "user", "content": "Hey Commish"}],
        )
        self.assertEqual(res["source"], "gemini")
        self.assertEqual(res["model"], "gemini-2.5-flash")
        self.assertIn("Dalton Schultz", res["reply"])

    @patch("analytics.commish.requests.post", side_effect=RuntimeError("429 quota exceeded"))
    @patch("analytics.commish.resolve_llm_config", return_value={"provider": "gemini", "api_key": "fake-key", "model": "gemini-3.5-flash-lite"})
    def test_commish_cache_preservation_xff_hardening_and_error_logging(self, _mock_cfg, _mock_post):
        import app as app_mod
        from analytics import ask_the_commish

        # 1. /api/commish is read-only and must NOT clear response_cache
        self.assertIn("/api/commish", app_mod.READ_ONLY_POST_PATHS)

        # 2. _client_ip uses the rightmost proxy-appended IP so spoofed leading XFF cannot bypass rate limits
        with app_mod.app.test_request_context(
            "/api/commish",
            headers={"X-Forwarded-For": "1.2.3.4, 198.51.100.42"},
            environ_base={"REMOTE_ADDR": "10.0.0.1"},
        ):
            self.assertEqual(app_mod._client_ip(), "198.51.100.42")

        # 2b. TRUSTED_PROXY_HOPS=0 ignores XFF entirely; too-short XFF chains fall back to REMOTE_ADDR
        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "0"}):
            with app_mod.app.test_request_context(
                "/api/commish",
                headers={"X-Forwarded-For": "1.2.3.4"},
                environ_base={"REMOTE_ADDR": "10.0.0.1"},
            ):
                self.assertEqual(app_mod._client_ip(), "10.0.0.1")
        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "2"}):
            with app_mod.app.test_request_context(
                "/api/commish",
                headers={"X-Forwarded-For": "1.2.3.4"},
                environ_base={"REMOTE_ADDR": "10.0.0.1"},
            ):
                self.assertEqual(app_mod._client_ip(), "10.0.0.1")

        # 2c. Rate limiter prunes idle buckets so memory doesn't grow per unique IP
        with patch("app.time.monotonic", return_value=1000.0):
            limiter = app_mod._SlidingWindowRateLimiter()
            for i in range(50):
                limiter.check(f"ip-{i}", limit=5, window_seconds=60)
        self.assertEqual(len(limiter._buckets), 50)
        with patch("app.time.monotonic", return_value=1000.0 + 120):
            limiter.check("fresh", limit=5, window_seconds=60)
        self.assertEqual(list(limiter._buckets.keys()), ["fresh"])

        # 3. Upstream LLM failures log a warning and still fall back cleanly
        with self.assertLogs("analytics.commish", level="WARNING") as cm:
            res = ask_the_commish(
                question="Who is leading?",
                league_context={"league_name": "Clown League", "week": 14, "standings": []},
            )
        self.assertEqual(res["source"], "deterministic_fallback")
        self.assertTrue(any("429 quota exceeded" in msg for msg in cm.output))

    @patch("analytics.commish.resolve_llm_config", return_value=None)
    def test_commish_external_archive_source_and_auth_forwarding(self, _mock_cfg):
        import app as app_mod

        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()

        resp = client.post(
            "/api/commish",
            json={
                "message": "Summarize the 2023 standings",
                "source": "archive",
                "league_id": "384444",
                "season": 2023,
            },
            headers={"X-ESPN-S2": "test-s2", "X-ESPN-SWID": "{TEST}"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["source"], "deterministic")
        self.assertIn("reply", body)
        self.assertTrue(len(body["reply"]) > 10)

    def test_cache_key_default_league_commish_ppg_fallback_and_history_alternation(self):
        import app as app_mod
        import commish_context
        from analytics.commish import _sanitize_history

        # 1. Default-league GET without ?league_id= normalizes DEFAULT_LEAGUE_ID into cache key
        with app_mod.app.test_request_context("/api/standings"):
            key_default = app_mod._build_cache_key()
        with app_mod.app.test_request_context(f"/api/standings?league_id={app_mod.DEFAULT_LEAGUE_ID}"):
            key_explicit = app_mod._build_cache_key()
        self.assertEqual(key_default, key_explicit)
        self.assertIn(str(app_mod.DEFAULT_LEAGUE_ID), key_default)

        # 2. _sanitize_history drops leading assistant, merges consecutive same-role turns, ends on assistant
        messy_history = [
            {"role": "assistant", "content": "stale greeting"},
            {"role": "user", "content": "First question"},
            {"role": "user", "content": "Retried question"},
            {"role": "assistant", "content": "Answer 1"},
            {"role": "assistant", "content": "Extra note"},
            {"role": "user", "content": "Unanswered retry"},
        ]
        cleaned = _sanitize_history(messy_history)
        self.assertEqual(len(cleaned), 2)
        self.assertEqual(cleaned[0]["role"], "user")
        self.assertIn("Retried question", cleaned[0]["content"])
        self.assertEqual(cleaned[1]["role"], "assistant")
        self.assertIn("Extra note", cleaned[1]["content"])

        # 3. _build_commish_roster_snapshot falls back to rolling PPG when Sleeper weekly projection missing
        fake_stats = {
            "p_active": {"2026": [{"week": 1, "points": 16.0, "started": True}, {"week": 2, "points": 14.0, "started": True}]},
            "p_bye": {"2026": [{"week": 1, "points": 18.0, "started": True}]},
        }
        with app_mod.app.app_context():
            prev_testing = app_mod.app.config.get("TESTING")
            app_mod.app.config["TESTING"] = False
            try:
                with patch("commish_context.storage.get_multi_season_player_stats", return_value=fake_stats):
                    snap = commish_context._build_commish_roster_snapshot(
                        league={"roster_positions": ["WR", "TE"], "scoring_settings": {}},
                        league_id="123456",
                        season_str="2026",
                        target_week=14,
                        roster_id=1,
                        teams_by_roster={1: {"display_name": "Alice", "team_name": "Alpha", "wins": 8, "losses": 5}},
                        matchups_raw=[{"roster_id": 1, "starters": ["p_active", "p_bye"], "players": ["p_active", "p_bye"]}],
                        raw_rosters=[{"roster_id": 1, "starters": ["p_active", "p_bye"], "players": ["p_active", "p_bye"]}],
                        players_map={
                            "p_active": {"name": "Active WR", "position": "WR", "team": "HOU"},
                            "p_bye": {"name": "Bye TE", "position": "TE", "team": "ARI"},
                        },
                        sched_bundle={"projections": {}, "opponents": {"HOU": "WAS"}, "bye_teams": {"ARI"}, "bye_player_ids": set()},
                        pos_tiers={},
                        flex_tiers={},
                    )
            finally:
                app_mod.app.config["TESTING"] = prev_testing

        starters_by_name = {p["name"]: p for p in snap["starters"]}
        self.assertGreater(starters_by_name["Active WR"]["proj"], 10.0)
        self.assertEqual(starters_by_name["Bye TE"]["proj"], 0.0)
        self.assertTrue(starters_by_name["Bye TE"]["on_bye"])

    def test_matchup_starters_player_search_and_advisor_reserve(self):
        import app as app_mod
        import sleeper_client

        # 1. format_matchups_payload enriches starters with names, positions, and points
        payload = sleeper_client.format_matchups_payload(
            "123456",
            15,
            [
                {
                    "roster_id": 1,
                    "matchup_id": 1,
                    "points": 42.5,
                    "starters": ["p1", "p2"],
                    "starters_points": [24.0, 18.5],
                }
            ],
            {1: {"team_name": "Alpha", "display_name": "Alice", "wins": 9, "losses": 5}},
            players_map={
                "p1": {"name": "Patrick Mahomes", "position": "QB", "team": "KC"},
                "p2": {"name": "CeeDee Lamb", "position": "WR", "team": "DAL"},
            },
        )
        starters = payload["matchups"][0]["teams"][0]["starters"]
        self.assertEqual(len(starters), 2)
        self.assertEqual(starters[0]["name"], "Patrick Mahomes")
        self.assertEqual(starters[0]["points"], 24.0)
        self.assertEqual(starters[1]["position"], "WR")

        # 2. /api/players/search resolves league ownership and ranks rostered matches first
        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()
        fake_players = {
            "p1": {"name": "Patrick Mahomes", "position": "QB", "team": "KC", "age": 30},
            "p2": {"name": "Patrick Queen", "position": "LB", "team": "PIT", "age": 26},
        }
        with (
            patch("routes.get_nfl_players_map", return_value=fake_players),
            patch("routes.sleeper_get", return_value=[{"roster_id": 1, "players": ["p1"]}]),
            patch("routes.build_team_profiles", return_value=([], {1: {"team_name": "Alpha"}})),
        ):
            res = client.get("/api/players/search?q=patrick&league_id=123456")
        self.assertEqual(res.status_code, 200)
        results = res.get_json()["results"]
        self.assertEqual(results[0]["name"], "Patrick Mahomes")
        self.assertEqual(results[0]["owner_team"], "Alpha")
        self.assertEqual(results[1]["owner_team"], "Free Agent")

        # 3. /api/advisor/<roster_id> returns reserve players with ready_to_activate flag
        def adv_side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response([
                    {
                        **SAMPLE_ROSTERS[0],
                        "starters": ["p1"],
                        "players": ["p1", "p_ir_healthy", "p_ir_out"],
                        "reserve": ["p_ir_healthy", "p_ir_out"],
                    },
                    SAMPLE_ROSTERS[1],
                ])
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([])
            return make_mock_response(SAMPLE_LEAGUE)

        adv_players = {
            "p1": {"name": "Patrick Mahomes", "position": "QB", "team": "KC", "age": 30, "injury_status": None},
            "p_ir_healthy": {"name": "Healthy Stash", "position": "WR", "team": "MIN", "age": 24, "injury_status": None},
            "p_ir_out": {"name": "Injured Stash", "position": "RB", "team": "SF", "age": 25, "injury_status": "IR"},
        }
        with (
            patch("routes.get_nfl_players_map", return_value=adv_players),
            patch("app.http_session.get", side_effect=adv_side_effect),
        ):
            adv_res = client.get("/api/advisor/1?league_id=1389533742569127936")
        self.assertEqual(adv_res.status_code, 200)
        reserve = {r["player_id"]: r for r in adv_res.get_json().get("reserve", [])}
        self.assertTrue(reserve["p_ir_healthy"]["ready_to_activate"])
        self.assertFalse(reserve["p_ir_out"]["ready_to_activate"])

    def test_player_search_bypasses_response_cache_and_truncated_fetch_preserves_cache(self):
        import app as app_mod
        import sleeper_client
        import storage

        # 1. /api/players/search must NOT populate the global response_cache
        prev_cache_flag = app_mod.app.config.get("ENABLE_CACHE_IN_TESTS")
        app_mod.app.config["TESTING"] = True
        app_mod.app.config["ENABLE_CACHE_IN_TESTS"] = True
        app_mod.response_cache.clear()
        try:
            client = app_mod.app.test_client()
            fake_players = {
                "p1": {"name": "Patrick Mahomes", "position": "QB", "team": "KC", "age": 30},
            }
            with patch("routes.get_nfl_players_map", return_value=fake_players):
                res = client.get("/api/players/search?q=mahomes")
            self.assertEqual(res.status_code, 200)
            self.assertNotIn("X-Cache", res.headers)
            self.assertEqual(len(app_mod.response_cache._store), 0)
        finally:
            app_mod.app.config["ENABLE_CACHE_IN_TESTS"] = prev_cache_flag
            app_mod.response_cache.clear()

        # 2. A truncated upstream /players/nfl response outside TESTING must NOT overwrite healthy SQLite cache
        healthy = {
            str(i): {"name": f"Player {i}", "position": "WR", "team": "SF", "age": 25}
            for i in range(600)
        }
        storage.save_cached_players(healthy)
        # Age the cached row past 24h (48h old) so get_nfl_players_map attempts an upstream refresh
        from datetime import datetime, timedelta, timezone
        stale_ts = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
        with storage._connect() as conn:
            conn.execute(
                "UPDATE players_cache SET updated_at = ? WHERE id = 1",
                (stale_ts,),
            )
        sleeper_client._players_mem_cache.clear()

        with patch.object(sleeper_client, "sleeper_get", return_value={"1": {"full_name": "Only One", "position": "QB"}}):
            result = sleeper_client.get_nfl_players_map()
        self.assertEqual(len(result), 600)
        persisted = storage.get_cached_players(max_age_hours=24.0 * 365 * 20)
        self.assertEqual(len(persisted), 600)

    def test_advisor_and_commish_exclude_taxi_and_ir_from_bench(self):
        import app as app_mod
        import commish_context

        # 1. Commish snapshot excludes both reserve (IR) and taxi from bench, while preserving reserve separately
        with app_mod.app.app_context():
            app_mod.app.config["TESTING"] = True
            snap = commish_context._build_commish_roster_snapshot(
                league={"roster_positions": ["WR"], "scoring_settings": {}},
                league_id="123456",
                season_str="2026",
                target_week=15,
                roster_id=1,
                teams_by_roster={1: {"display_name": "Alice", "team_name": "Alpha", "wins": 8, "losses": 6}},
                matchups_raw=[{"roster_id": 1, "starters": ["p_start"], "players": ["p_start", "p_bench", "p_ir", "p_taxi"]}],
                raw_rosters=[{
                    "roster_id": 1,
                    "starters": ["p_start"],
                    "players": ["p_start", "p_bench", "p_ir", "p_taxi"],
                    "reserve": ["p_ir"],
                    "taxi": ["p_taxi"],
                }],
                players_map={
                    "p_start": {"name": "Starter WR", "position": "WR", "team": "KC"},
                    "p_bench": {"name": "Bench WR", "position": "WR", "team": "BUF"},
                    "p_ir": {"name": "IR WR", "position": "WR", "team": "SF", "injury_status": "IR"},
                    "p_taxi": {"name": "Taxi Rookie", "position": "WR", "team": "GB"},
                },
                sched_bundle={"projections": {}, "opponents": {}, "bye_teams": set(), "bye_player_ids": set()},
                pos_tiers={},
                flex_tiers={},
            )
        bench_names = [p["name"] for p in snap["bench"]]
        reserve_names = [p["name"] for p in snap["reserve"]]
        self.assertEqual(bench_names, ["Bench WR"])
        self.assertEqual(reserve_names, ["IR WR"])

        # 2. /api/advisor/<roster_id> also excludes Dynasty taxi squad players from bench
        client = app_mod.app.test_client()
        def adv_side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response([
                    {
                        **SAMPLE_ROSTERS[0],
                        "starters": ["p_start"],
                        "players": ["p_start", "p_bench", "p_ir", "p_taxi"],
                        "reserve": ["p_ir"],
                        "taxi": ["p_taxi"],
                    },
                    SAMPLE_ROSTERS[1],
                ])
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([])
            return make_mock_response(SAMPLE_LEAGUE)

        adv_players = {
            "p_start": {"name": "Starter WR", "position": "WR", "team": "KC", "age": 26},
            "p_bench": {"name": "Bench WR", "position": "WR", "team": "BUF", "age": 25},
            "p_ir": {"name": "IR WR", "position": "WR", "team": "SF", "age": 27, "injury_status": "IR"},
            "p_taxi": {"name": "Taxi Rookie", "position": "WR", "team": "GB", "age": 21},
        }
        with (
            patch("routes.get_nfl_players_map", return_value=adv_players),
            patch("app.http_session.get", side_effect=adv_side_effect),
        ):
            res = client.get("/api/advisor/1?league_id=1389533742569127936")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual([p["player_id"] for p in body["bench"]], ["p_bench"])
        self.assertEqual([p["player_id"] for p in body["reserve"]], ["p_ir"])

    def test_compare_two_teams_endpoint(self):
        import app as app_mod

        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()

        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response([
                    {
                        **SAMPLE_ROSTERS[0],
                        "starters": ["p1", "p3"],
                        "players": ["p1", "p3"],
                    },
                    {
                        **SAMPLE_ROSTERS[1],
                        "starters": ["p2", "p4"],
                        "players": ["p2", "p4"],
                    },
                ])
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/matchups/1"):
                return make_mock_response([
                    {"roster_id": 1, "matchup_id": 1, "points": 124.5, "starters": ["p1", "p3"], "players_points": {"p1": 24.5, "p3": 100.0}},
                    {"roster_id": 2, "matchup_id": 1, "points": 101.2, "starters": ["p2", "p4"], "players_points": {"p2": 18.2, "p4": 83.0}},
                ])
            if "/matchups/" in url:
                return make_mock_response([])
            return make_mock_response({**SAMPLE_LEAGUE, "roster_positions": ["QB", "WR", "BN"], "settings": {"playoff_week_start": 15, "leg": 2}})

        fake_players = {
            "p1": {"name": "Patrick Mahomes", "position": "QB", "team": "KC", "age": 30},
            "p2": {"name": "Josh Allen", "position": "QB", "team": "BUF", "age": 29},
            "p3": {"name": "Justin Jefferson", "position": "WR", "team": "MIN", "age": 26},
            "p4": {"name": "Ja'Marr Chase", "position": "WR", "team": "CIN", "age": 25},
        }
        with (
            patch("routes.get_nfl_players_map", return_value=fake_players),
            patch("app.http_session.get", side_effect=side_effect),
        ):
            # Same team rejected with 400
            bad_res = client.get("/api/compare?league_id=1389533742569127936&roster_a=1&roster_b=1")
            self.assertEqual(bad_res.status_code, 400)

            res = client.get("/api/compare?league_id=1389533742569127936&roster_a=1&roster_b=2")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["team_a"]["roster_id"], 1)
        self.assertEqual(body["team_b"]["roster_id"], 2)
        self.assertEqual(body["h2h"]["a_wins"], 1)
        self.assertEqual(body["h2h"]["b_wins"], 0)
        self.assertEqual(len(body["starter_matchups"]), 2)
        self.assertEqual(body["starter_matchups"][0]["slot"], "QB")
        self.assertEqual(body["starter_matchups"][0]["player_a"]["name"], "Patrick Mahomes")
        self.assertEqual(body["starter_matchups"][0]["player_b"]["name"], "Josh Allen")
        self.assertGreater(body["team_a"]["efficiency_pct"], 0.0)
        self.assertEqual(body["win_probability"]["a_pct"] + body["win_probability"]["b_pct"], 100)

    def test_sleeper_stale_fallback_completed_week_ttl_and_players_fallback(self):
        import tempfile
        import requests as req_mod
        import cache as cache_mod
        import sleeper_client
        import storage

        # 1. TTLCache serves stale entries after fresh TTL expiry until max_stale_age elapses
        with patch("cache.time.monotonic", return_value=1000.0):
            c = cache_mod.TTLCache(default_ttl=10.0, max_entries=10, max_stale_age=100.0)
            c.set("k", {"ok": True})
        with patch("cache.time.monotonic", return_value=1005.0):
            self.assertEqual(c.get("k"), {"ok": True})
        with patch("cache.time.monotonic", return_value=1020.0):
            self.assertIsNone(c.get("k"))
            self.assertEqual(c.get_stale("k"), {"ok": True})
        with patch("cache.time.monotonic", return_value=1120.0):
            self.assertIsNone(c.get_stale("k"))

        # 2. sleeper_get falls back to stale cache on HTTP 403 and long-caches completed weeks/seasons
        sleeper_client.clear_sleeper_cache()
        try:
            ok_league = make_mock_response({"league_id": "777", "status": "post_season", "settings": {"leg": 16}})
            ok_w14 = make_mock_response([{"roster_id": 1, "points": 120.0}])
            ok_w16 = make_mock_response([{"roster_id": 1, "points": 55.0}])
            err_403 = MagicMock()
            err_403.status_code = 403
            err_403.raise_for_status.side_effect = req_mod.HTTPError("403 Forbidden", response=err_403)

            with patch.object(sleeper_client.http_session, "get", side_effect=[ok_league, ok_w14, ok_w16]):
                sleeper_client.sleeper_get("/league/777", allow_cache=True)
                sleeper_client.sleeper_get("/league/777/matchups/14", allow_cache=True)
                sleeper_client.sleeper_get("/league/777/matchups/16", allow_cache=True)

            self.assertGreaterEqual(
                sleeper_client._resolve_sleeper_path_ttl("/league/777/matchups/14"),
                12 * 3600,
            )
            self.assertEqual(
                sleeper_client._resolve_sleeper_path_ttl("/league/777/matchups/16"),
                sleeper_client.SLEEPER_RAW_CACHE_TTL_SECONDS,
            )

            # Force fresh-TTL expiry on week 16 while staying within 24h stale window; HTTP 403 serves stale!
            exp, stale_until, val, sz = sleeper_client.sleeper_raw_cache._store["/league/777/matchups/16"]
            sleeper_client.sleeper_raw_cache._store["/league/777/matchups/16"] = (0.0, stale_until, val, sz)
            with patch.object(sleeper_client.http_session, "get", return_value=err_403):
                recovered = sleeper_client.sleeper_get("/league/777/matchups/16", allow_cache=True)
            self.assertEqual(recovered[0]["points"], 55.0)

            # Uncached path still raises SleeperAPIError on HTTP 403
            with patch.object(sleeper_client.http_session, "get", return_value=err_403):
                with self.assertRaises(sleeper_client.SleeperAPIError) as ctx_err:
                    sleeper_client.sleeper_get("/league/888", allow_cache=True)
            self.assertIn("HTTP 403", ctx_err.exception.message)
        finally:
            sleeper_client.clear_sleeper_cache()

        # 3. get_nfl_players_map falls back to stale SQLite cache when /players/nfl fails with 403
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = os.path.join(tmpdir, "players_fallback.db")
            prev_db = os.environ.get("SNAPSHOT_DB_PATH")
            os.environ["SNAPSHOT_DB_PATH"] = tmp_db
            try:
                storage.init_db(tmp_db)
                healthy_players = {
                    f"p{i}": {"name": f"Player {i}", "position": "WR", "team": "KC", "age": 25}
                    for i in range(600)
                }
                storage.save_cached_players(healthy_players, db_path=tmp_db)
                with sleeper_client._players_mem_lock:
                    sleeper_client._players_mem_cache.pop(tmp_db, None)

                with (
                    patch("sleeper_client.storage.get_cached_players", side_effect=[None, healthy_players]),
                    patch(
                        "sleeper_client.sleeper_get",
                        side_effect=sleeper_client.SleeperAPIError("Sleeper API rejected request (HTTP 403)", 502),
                    ),
                ):
                    result = sleeper_client.get_nfl_players_map()
                self.assertEqual(len(result), 600)
            finally:
                with sleeper_client._players_mem_lock:
                    sleeper_client._players_mem_cache.pop(tmp_db, None)
                if prev_db is None:
                    os.environ.pop("SNAPSHOT_DB_PATH", None)
                else:
                    os.environ["SNAPSHOT_DB_PATH"] = prev_db

    @patch("analytics.commish.resolve_llm_config", return_value=None)
    def test_commish_two_team_matchup_roast_includes_both_rosters_and_live_points(self, _mock_cfg):
        import app as app_mod

        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()

        def side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response([
                    {
                        **SAMPLE_ROSTERS[0],
                        "starters": ["p_boom", "p_dud"],
                        "players": ["p_boom", "p_dud", "p_bench_a"],
                    },
                    {
                        **SAMPLE_ROSTERS[1],
                        "starters": ["p_ok", "p_bust"],
                        "players": ["p_ok", "p_bust", "p_bench_b"],
                    },
                ])
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if url.endswith("/matchups/16"):
                return make_mock_response([
                    {
                        "roster_id": 1,
                        "matchup_id": 1,
                        "points": 110.2,
                        "starters": ["p_boom", "p_dud"],
                        "starters_points": [32.1, 0.4],
                        "players_points": {"p_boom": 32.1, "p_dud": 0.4, "p_bench_a": 16.0},
                    },
                    {
                        "roster_id": 2,
                        "matchup_id": 1,
                        "points": 50.1,
                        "starters": ["p_ok", "p_bust"],
                        "starters_points": [23.8, 0.2],
                        "players_points": {"p_ok": 23.8, "p_bust": 0.2, "p_bench_b": 11.7},
                    },
                ])
            if "/matchups/" in url:
                return make_mock_response([])
            return make_mock_response({
                **SAMPLE_LEAGUE,
                "roster_positions": ["QB", "RB", "BN"],
                "settings": {"playoff_week_start": 15, "playoff_teams": 4, "leg": 16},
            })

        fake_players = {
            "p_boom": {"name": "Samaje Perine", "position": "RB", "team": "CIN", "age": 31},
            "p_dud": {"name": "Derrick Henry", "position": "RB", "team": "BAL", "age": 32},
            "p_bench_a": {"name": "C.J. Stroud", "position": "QB", "team": "HOU", "age": 25},
            "p_ok": {"name": "Khalil Shakir", "position": "WR", "team": "BUF", "age": 26},
            "p_bust": {"name": "Cam Ward", "position": "QB", "team": "TEN", "age": 24},
            "p_bench_b": {"name": "Juwan Johnson", "position": "TE", "team": "NO", "age": 30},
        }
        prompt = (
            "Break down and roast the Week 16 matchup between Alice's Aces (110.2 pts) "
            "and Bob (50.1 pts). Who wins and why?"
        )
        with (
            patch("commish_context.get_nfl_players_map", return_value=fake_players),
            patch("app.http_session.get", side_effect=side_effect),
            patch("analytics.ask_the_commish", return_value={"reply": "ok", "source": "test"}) as mock_ask,
        ):
            resp = client.post(
                "/api/commish",
                json={"message": prompt, "league_id": "123456", "week": 16},
            )
        self.assertEqual(resp.status_code, 200)
        ctx = mock_ask.call_args.kwargs["league_context"]
        self.assertEqual(ctx["advisor"]["team_name"], "Alice's Aces")
        self.assertEqual(ctx["advisor"]["week_points"], 110.2)
        self.assertEqual(ctx["advisor"]["starters"][0]["pts"], 32.1)
        self.assertEqual(ctx["comparison_roster"]["team_name"], "Bob")
        self.assertEqual(ctx["comparison_roster"]["week_points"], 50.1)
        self.assertEqual(ctx["comparison_roster"]["bench"][0]["pts"], 11.7)

        # Verify deterministic fallback builds a full two-team matchup breakdown
        with (
            patch("commish_context.get_nfl_players_map", return_value=fake_players),
            patch("app.http_session.get", side_effect=side_effect),
        ):
            det_resp = client.post(
                "/api/commish",
                json={"message": prompt, "league_id": "123456", "week": 16},
            )
        self.assertEqual(det_resp.status_code, 200)
        reply = det_resp.get_json()["reply"]
        self.assertIn("Alice's Aces", reply)
        self.assertIn("Bob", reply)
        self.assertIn("Samaje Perine", reply)
        self.assertIn("Cam Ward", reply)
        self.assertIn("Juwan Johnson", reply)

    def test_taxi_and_ir_ownership_across_search_team_profile_and_commish(self):
        import app as app_mod
        import sleeper_client

        app_mod.app.config["TESTING"] = True
        client = app_mod.app.test_client()

        # 1. Helper collects deduplicated active + reserve + taxi IDs while stripping "0"
        self.assertEqual(
            sleeper_client.collect_roster_player_ids({
                "players": ["p_start", "p_bench", "0"],
                "reserve": ["p_ir", "0"],
                "taxi": ["p_taxi", "p_bench"],
            }),
            ["p_start", "p_bench", "p_ir", "p_taxi"],
        )

        rosters_with_ir_taxi = [
            {
                **SAMPLE_ROSTERS[0],
                "starters": ["p_start"],
                "players": ["p_start", "p_bench", "p_taxi", "0"],
                "reserve": ["p_ir", "0"],
                "taxi": ["p_taxi"],
            },
            {
                **SAMPLE_ROSTERS[1],
                "starters": [],
                "players": [],
            },
        ]
        players_fixture = {
            "p_start": {"name": "Starter One", "position": "WR", "team": "KC", "age": 25},
            "p_bench": {"name": "Bench Two", "position": "WR", "team": "BUF", "age": 24},
            "p_ir": {"name": "Injured Gem", "position": "RB", "team": "SF", "age": 26, "injury_status": "IR"},
            "p_taxi": {"name": "Taxi Rookie", "position": "WR", "team": "GB", "age": 21},
            "p_fa": {"name": "True FreeAgent", "position": "RB", "team": "DET", "age": 23},
        }

        # 2. /api/players/search recognizes IR and Taxi players as owned (not Free Agent)
        with (
            patch("routes.get_nfl_players_map", return_value=players_fixture),
            patch("routes.sleeper_get", return_value=rosters_with_ir_taxi),
            patch("routes.build_team_profiles", return_value=([], {1: {"team_name": "Alice's Aces"}})),
        ):
            ir_res = client.get("/api/players/search?q=Injured&league_id=1389533742569127936")
            taxi_res = client.get("/api/players/search?q=Taxi&league_id=1389533742569127936")
            fa_res = client.get("/api/players/search?q=FreeAgent&league_id=1389533742569127936")
        self.assertEqual(ir_res.get_json()["results"][0]["owner_team"], "Alice's Aces")
        self.assertEqual(taxi_res.get_json()["results"][0]["owner_team"], "Alice's Aces")
        self.assertEqual(fa_res.get_json()["results"][0]["owner_team"], "Free Agent")

        # 3. /api/teams/1 separates taxi from bench and strips "0" placeholders
        def team_side_effect(url, **kwargs):
            if url.endswith("/rosters"):
                return make_mock_response(rosters_with_ir_taxi)
            if url.endswith("/users"):
                return make_mock_response(SAMPLE_USERS)
            if "/matchups/" in url:
                return make_mock_response([])
            return make_mock_response(SAMPLE_LEAGUE)

        with (
            patch("routes.get_nfl_players_map", return_value=players_fixture),
            patch("app.http_session.get", side_effect=team_side_effect),
        ):
            team_res = client.get("/api/teams/1?league_id=1389533742569127936")
        self.assertEqual(team_res.status_code, 200)
        team_body = team_res.get_json()
        self.assertEqual([p["player_id"] for p in team_body["bench"]], ["p_bench"])
        self.assertEqual([p["player_id"] for p in team_body["reserve"]], ["p_ir"])
        self.assertEqual([p["player_id"] for p in team_body["taxi"]], ["p_taxi"])

        # 4. Commish trending waivers excludes IR and Taxi players from available free agents
        trending_raw = [
            {"player_id": "p_ir", "count": 9000},
            {"player_id": "p_taxi", "count": 8000},
            {"player_id": "p_fa", "count": 5000},
        ]
        with (
            patch("commish_context.get_nfl_players_map", return_value=players_fixture),
            patch("commish_context.fetch_sleeper_trending_players", return_value=trending_raw),
            patch("app.http_session.get", side_effect=team_side_effect),
            patch("analytics.ask_the_commish", return_value={"reply": "ok", "source": "test"}) as mock_ask,
        ):
            comm_res = client.post(
                "/api/commish",
                json={"message": "Best waiver wire adds right now?", "league_id": "1389533742569127936"},
            )
        self.assertEqual(comm_res.status_code, 200)
        waiver_names = [w["name"] for w in mock_ask.call_args.kwargs["league_context"]["trending_waivers"]]
        self.assertEqual(waiver_names, ["True FreeAgent"])

        # 5. Boris Chen _load_raw_tiers serves stale cache if S3 refresh fails after TTL expiry
        import borischen_client
        prev_cache = dict(borischen_client._CACHE)
        try:
            cached_tiers = {
                "scoring": "ppr",
                "available": True,
                "last_updated": "Tue, 29 Dec 2026 12:00:00 GMT",
                "boards": {"QB": [{"tier": 1, "players": [{"name": "Josh Allen", "tier": 1, "rank": 1}]}]},
            }
            borischen_client._CACHE["ppr"] = (0.0, cached_tiers)
            with patch("borischen_client._fetch_single_position", side_effect=lambda pos, _f: (pos, [], None)):
                res = borischen_client._load_raw_tiers("ppr")
            self.assertTrue(res["available"])
            self.assertEqual(res["boards"]["QB"][0]["players"][0]["name"], "Josh Allen")
        finally:
            borischen_client._CACHE.clear()
            borischen_client._CACHE.update(prev_cache)


if __name__ == "__main__":
    unittest.main()
