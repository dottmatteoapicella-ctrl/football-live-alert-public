import unittest
from datetime import datetime
from unittest.mock import patch

import requests

import football_live_goal_odds as goal_odds


class FootballLiveGoalOddsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-03T19:30:07+00:00")
        self.match = {"home_team": "FC Almería", "away_team": "Granada CF",
                      "event_date": "2026-12-03T19:00:00Z"}
        self.row = {
            "home": "Almeria", "away": "Granada", "kickoff_utc": "2026-12-03T19:00:00Z",
            "in_play": True, "score": "1-0", "stats": {"clock": {"phase": "first_half"}},
            "clock": {"ref": "2026-12-03T19:30:00Z", "ticking": True},
            "group_status": {"10": {"polled_at": "2026-12-03T19:30:00Z"}}, "quotes": [],
        }
        self.board = {"server_time": "2026-12-03T19:30:06Z", "matches": [self.row]}

    def quote(self, line, price, **fields):
        row = {"group_id": "10", "group_name": "1st Half Goal Line", "phase": "inplay",
               "side": "Over", "line": line, "odds_dec": price}
        self.row["quotes"].append({**row, **fields})

    def prices(self, half=1):
        return goal_odds.prices_at_alert(self.board, self.match, (1, 0), half, self.now)

    def test_h1_totals_and_exact_half_goal_lines(self):
        self.quote("0.5", 1.15)
        self.quote("1.5", 1.8, group_name="1st Half Goal Line (1-0)", period="1st Half Goal Line (1-0)")
        self.quote("2.5", 3.4, group_name="1st Half Goals")
        self.quote("2.5,3", 4)
        self.quote("2.5", 4, side="Under")
        values = self.prices()
        self.assertEqual({goals: quote["odds"] for goals, quote in values.items()}, {1: 1.8, 2: 3.4})
        self.assertIn("Almeno 2 altri gol: 3.40", goal_odds.alert_text(values, 1))

    def test_h2_only_live_regulation_totals_and_missing_second_line(self):
        self.row["stats"]["clock"]["phase"] = "second_half"
        self.quote("1.5", 1.4, group_name="Goals Over/Under")
        self.quote("2.5", 2.4, group_name="Goal Line", suspended=True)
        self.quote("2.5", 2.0, group_name="Goal Line", phase="prematch")
        self.quote("2.5", 2.6, group_name="1st Half Goals")
        self.quote("2.5", 2.7, group_name="Goal Line", period="0-0")
        self.quote("2.5", 2.7, group_name="Goal Line (0-0)")
        self.quote("2.5", 2.7, group_name="Goal Line (1-0)", period="Goal Line (0-0)")
        values = self.prices(2)
        self.assertEqual(list(values), [1])
        self.assertIn("Almeno 2 altri gol: Quota non disponibile", goal_odds.alert_text(values, 2))
        self.quote("2.5", 2.6, group_name="Alternative Match Goals")
        self.assertEqual(self.prices(2)[2]["odds"], 2.6)

    def test_inconsistent_live_board_is_not_quoted(self):
        self.quote("1.5", 1.8)
        for field, rejected in (
            ("score", "1-1"), ("kickoff_estimated", True),
            ("kickoff_utc", "2026-12-03T18:00:00Z"),
            ("stats", {"clock": {"phase": "half_time"}}),
            ("clock", {"phase": "second_half"}),
            ("group_status", {"10": {"polled_at": "2026-12-03T19:25:00Z"}}),
            ("group_status", {"10": {"polled_at": "2026-12-03T19:30:00Z", "stale": True}}),
        ):
            with self.subTest(field=field, rejected=rejected), patch.dict(self.row, {field: rejected}):
                self.assertEqual(self.prices(), {})
        self.board["matches"].append(self.row.copy())
        self.assertEqual(self.prices(), {})

    @patch("football_live_goal_odds.requests.get", side_effect=requests.Timeout)
    def test_provider_timeout_leaves_alert_quoteless(self, get):
        self.assertEqual(goal_odds.fetch_board("test-key"), {})
        self.assertIn("Quota non disponibile", goal_odds.alert_text({}, 1))
        get.assert_called_once()
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
