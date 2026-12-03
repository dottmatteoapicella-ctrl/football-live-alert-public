import json
import unittest
from datetime import date
from io import BytesIO
from unittest.mock import patch

from football_period_report import period, render, report, send_report


class FootballPeriodReportTests(unittest.TestCase):
    def test_calendar_periods_include_previous_year_and_leap_day(self):
        self.assertEqual(period("monthly", date(2027, 1, 1)), (date(2026, 12, 1), date(2027, 1, 1)))
        self.assertEqual(period("daily", date(2028, 3, 1)), (date(2028, 2, 29), date(2028, 3, 1)))

    def test_channels_local_dates_and_strategy_outcomes(self):
        start, end = period("daily", date(2026, 12, 3))
        in_period = "2026-12-01T23:00:00Z"
        channel = "telegram_channel_message_id"
        confirmed = {channel: 100}
        state = {
            "alert_outcomes": {
                "h1": dict(confirmed, half=1, sent_utc=in_period, halftime_outcome="verified",
                           halftime_goals_after_alert=1, outcome="pending"),
                "h2": dict(confirmed, half=2, sent_utc=in_period, outcome="verified", goals_after_alert=0),
                "end": dict(confirmed, half=2, sent_utc="2026-12-02T23:00:00Z", outcome="pending"),
                "private": dict(half=1, sent_utc=in_period, telegram_message_id=101),
                "undated": dict(confirmed, half=2, sent_utc="2026-12-02T12:00:00"),
            },
            "f1": {"f1": dict(confirmed, time=in_period, result="pending")},
            "poe": {"signals": {"p": dict(confirmed, time=in_period, result="unknown")}},
            "poe_v2": {"signals": {"p": dict(confirmed, time=in_period, result="goal_observed")}},
            "poe3_signals": {"p": dict(confirmed, at=in_period, result="no_goal_observed")},
        }
        counts, first_date, undated = report(state, start, end, channel)
        self.assertEqual(first_date, start)
        self.assertEqual(undated, 1)
        for strategy, result in zip(counts, ("positive", "negative", "pending", "unverified", "positive", "negative")):
            self.assertEqual(counts[strategy], {result: 1})
        message = render("daily", start, end, counts, first_date, undated)
        self.assertIn("Alert nel canale: 6", message)
        self.assertIn("H1 · 1 alert · ✅ 1 · ❌ 0 · ⏳ 0 · ⚪ 0 · 100,0%", message)

    @patch("football_period_report.http.client.HTTPSConnection")
    def test_delivery_requires_a_confirmed_telegram_message_id(self, connection):
        class Response(BytesIO):
            status = 200

        conn = connection.return_value
        conn.getresponse.return_value = Response(b'{"ok": true, "result": {"message_id": 42}}')
        send_report("fake", "-1001", "Report calcio")
        connection.assert_called_once_with("api.telegram.org", timeout=20)
        self.assertEqual(json.loads(conn.request.call_args.kwargs["body"]),
                         {"chat_id": "-1001", "text": "Report calcio"})
        conn.getresponse.return_value = Response(b'{"ok": true, "result": null}')
        with self.assertRaises(SystemExit):
            send_report("fake", "-1001", "Report calcio")
