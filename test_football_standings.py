import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

with patch.dict(os.environ, {"BSD_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test", "TELEGRAM_CHAT_ID": "test"}):
    import football_alert as bot


class StandingsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 29, tzinfo=timezone.utc)
        self.match = dict(league_id=1, season_id=2, home_team="Alpha", away_team="Beta")
        self.rows = [dict(team="Alpha", position=2, points=32), dict(team="Beta", position=16, points=12)]
        self.state = {}
        self.addCleanup(patch.stopall)
        self.save = patch.object(bot, "save_state").start()
        self.api = patch.object(bot, "api_get", return_value={"results": self.rows}).start()

    def test_positions_and_difference(self):
        result = bot.standings_text(self.state, self.match, self.now)
        self.assertIn("2ª (32 pt)", result)
        self.assertIn("16ª (12 pt)", result)
        self.assertIn("14 posizioni, 20 punti", result)

    def test_cache(self):
        bot.standings_text(self.state, self.match, self.now)
        bot.standings_text(self.state, self.match, self.now + timedelta(hours=23))
        self.api.assert_called_once()
        bot.standings_text(self.state, self.match, self.now + timedelta(hours=24))
        self.assertEqual(self.api.call_count, 2)

    def test_error_fallback(self):
        self.api.side_effect = bot.requests.RequestException("offline")
        self.assertEqual(bot.standings_text(self.state, self.match, self.now), "")
        self.assertEqual(bot.standings_text(self.state, self.match, self.now), "")
        self.api.assert_called_once()

    def test_missing_league(self):
        self.assertEqual(bot.standings_text(self.state, {}, self.now), "")
        self.api.assert_not_called()

    def test_missing_team(self):
        self.match["away_team"] = "Unknown"
        self.assertEqual(bot.standings_text(self.state, self.match, self.now), "")

    def test_invalid_payload(self):
        self.api.return_value = None
        self.assertEqual(bot.standings_text(self.state, self.match, self.now), "")

    def test_season_cache_separation(self):
        bot.standings_text(self.state, self.match, self.now)
        bot.standings_text(self.state, dict(self.match, season_id=3), self.now)
        self.assertEqual(self.api.call_count, 2)
