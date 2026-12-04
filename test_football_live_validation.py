import os
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch, Mock

with patch.dict(os.environ, {"BSD_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test", "TELEGRAM_CHAT_ID": "test"}):
    import football_alert as bot

class LiveValidationTests(unittest.TestCase):
    def test_prematch_refreshes_once_per_ten_minute_slot(self):
        state = {"notified": {}, "odds_cache": {}, "alert_outcomes": {}}
        start = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
        with (
            patch.object(bot, "datetime", wraps=datetime) as clock,
            patch.object(bot, "load_state", return_value=state),
            patch.object(bot, "save_state"),
            patch.object(bot, "upcoming_matches", return_value=[]) as upcoming,
            patch.object(bot.football_datasports, "observe"),
            patch.object(bot, "api_get", return_value={"results": []}) as provider,
            redirect_stdout(StringIO()),
        ):
            for minutes, refreshes in ((0, 1), (5, 1), (10, 2)):
                clock.now.return_value = start + timedelta(minutes=minutes)
                bot.main()
                self.assertEqual(upcoming.call_count, refreshes)
        self.assertEqual(
            sum(call.args == ("events/live/",) for call in provider.call_args_list), 3,
        )

    def test_pagination_keeps_original_filters_and_uses_next_offset(self):
        pages = [
            {"results": [{"id": 1}], "next": "https://sports.bzzoiro.com/api/v2/events/?offset=200"},
            {"results": [{"id": 2}], "next": None},
        ]
        filters = {"status": "live", "date_from": "2026-12-04", "date_to": "2026-12-04"}
        with patch.object(bot, "api_get", side_effect=pages) as get, redirect_stdout(StringIO()):
            self.assertEqual(bot.list_events(**filters), [{"id": 1}, {"id": 2}])
        self.assertEqual([x.args for x in get.call_args_list], [
            ("events/", {**filters, "limit": 200, "offset": 0}),
            ("events/", {**filters, "limit": 200, "offset": 200}),
        ])

    def test_pagination_keeps_retrieved_events_if_next_page_fails(self):
        pages = [{"results": [{"id": 1}], "next": "?offset=200"}, bot.requests.Timeout()]
        with patch.object(bot, "api_get", side_effect=pages), redirect_stdout(StringIO()) as log:
            self.assertEqual(bot.list_events(status="finished"), [{"id": 1}])
        self.assertIn("BSD_PAGINATION_INCOMPLETE finished offset=200", log.getvalue())

    def test_numeric_scores(self):
        self.assertEqual(bot.football_outcomes.score({"home_score": "10", "away_score": "2"}), [10, 2])
        self.assertIsNone(bot.football_outcomes.score({"home_score": "?", "away_score": 2}))

    @patch("football_alert.requests.post")
    def test_telegram_requires_message_id(self, post):
        post.return_value = Mock()
        post.return_value.json.return_value = {"ok": True, "result": {}}
        with self.assertRaises(RuntimeError):
            bot.send_telegram("test")
        post.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
        self.assertEqual(bot.send_telegram("test"), 123)

    def test_f1_and_h2_share_board_and_persist_distinct_lines(self):
        now = datetime.now(timezone.utc)
        kickoff = (now - timedelta(minutes=70)).isoformat()
        match = dict(id=1, status="live", current_minute=60, home_score=0, away_score=1,
                     home_team="Alpha", away_team="Beta", event_date=kickoff)
        state = {"notified": {}, "odds_cache": {"1": ["Home", 1.4]}, "alert_outcomes": {}}
        board = {"server_time": now.isoformat(), "matches": [{
            "home": "Alpha", "away": "Beta", "kickoff_utc": kickoff, "in_play": True,
            "score": "0-1", "clock": {"phase": "second_half"},
            "group_status": {"10": {"polled_at": now.isoformat()}},
            "quotes": [
                dict(group_id="10", group_name="Goal Line", phase="inplay", side="Over",
                     line=line, odds_dec=price)
                for line, price in (("1.5", 1.65), ("2.5", 3.2))
            ],
        }]}
        with (
            patch.dict(os.environ, {"MOVIODDS_API_KEY": "test-key"}),
            patch.object(bot, "CHANNEL_ID", "test-channel"),
            patch.object(bot, "load_state", return_value=state),
            patch.object(bot, "save_state"),
            patch.object(bot, "upcoming_matches") as upcoming,
            patch.object(bot.football_datasports, "observe"),
            patch.object(bot, "api_get", side_effect=[{"events": [match]}, {"results": []}]),
            patch.object(bot.football_live_goal_odds, "fetch_board", return_value=board) as fetch,
            patch.object(bot, "send_telegram", side_effect=[11, 12, 21, 22]) as send,
            redirect_stdout(StringIO()),
        ):
            bot.main(live_only=True)
        upcoming.assert_not_called()
        fetch.assert_called_once_with("test-key")
        f1 = state["f1"]["1"]
        self.assertEqual(f1["telegram_channel_message_id"], 12)
        self.assertEqual(f1["live_goal_odds"]["odds"], 1.65)
        self.assertIn("Almeno 1 altro gol entro fine regolamentari: 1.65", send.call_args_list[1].args[0])
        self.assertNotIn("3.20", f1["telegram_text"])
        h2 = state["alert_outcomes"]["1:H2"]
        self.assertEqual(h2["live_goal_odds"]["2"]["odds"], 3.2)

if __name__ == "__main__":
    unittest.main()


class CoverageTimingTests(__import__("unittest").TestCase):
    def test_association_club_suffix(self):
        from football_datasports import associate
        t = "2026-11-26T18:00:00Z"
        p = [{"id":1,"home_team":"Alpha FC","away_team":"Beta","event_date":t}]
        s = [{"id":2,"home":"Alpha","away":"Beta SC","startTime":t}]
        self.assertEqual(associate(p,s), {"2":"1"})
        p.append(dict(p[0],id=3))
        self.assertEqual(associate(p,s), {})

    def test_timing_score_and_same_minute(self):
        from football_telegram_marker import first_goal_timing
        r = dict(event_id=1,half=1,minute="20",score_at_alert=[0,1])
        p = dict(event_id=1,incidents=[dict(type="goal",minute=27,home_score=1,away_score=1)])
        self.assertEqual(first_goal_timing(r,p,[1,1]),dict(elapsed=7,minute=27,side="Home"))
        p["incidents"][0]["minute"]=20
        self.assertIsNone(first_goal_timing(r,p,[1,1]))
