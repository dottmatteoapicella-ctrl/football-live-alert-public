import unittest
from datetime import datetime,timezone
from football_f1 import alert_text, observe, outcome_text, settle, report
class TestF1(unittest.TestCase):
    def test_signal(self):
        state={"odds_cache":{"1":["Home",1.4]}}
        m=dict(id=1,status="live",current_minute=60,home_score=0,away_score=1,home_team="A",away_team="B",statistics={k:{"home":v} for k,v in [("possession",60),("shots_on_target",4),("xg",.3),("red_cards",0)]})
        now=datetime.now(timezone.utc)
        observe(state,[m],now,lambda m:2)
        observe(state,[m],now,lambda m:2)
        self.assertEqual(len(state["f1"]),1)
        state["f1"]["1"]["telegram_message_id"]=123
        settle(state,[dict(m,status="finished",away_score=2)])
        self.assertEqual(report(state)["outcomes"], {"success": 1})
        self.assertEqual(state["f1"]["1"]["result_rule"], "any_goal")
        self.assertIn("gol di una delle due squadre dopo l’alert", alert_text(state["f1"]["1"]))

    def test_settlement_without_a_verified_goal(self):
        now = datetime.now(timezone.utc)
        match = dict(id=1, status="live", current_minute=60, home_score=1, away_score=2,
                     home_team="A", away_team="B")
        for final_scores, expected in [((1, 2), "failure"), ((0, 3), "unknown")]:
            with self.subTest(final_scores=final_scores):
                state = {"odds_cache": {"1": ["Home", 1.4]}}
                observe(state, [match], now, lambda match: 2)
                final = dict(match, status="finished", home_score=final_scores[0], away_score=final_scores[1])
                settle(state, [final])
                record = state["f1"]["1"]
                self.assertEqual(record["result"], expected)
                self.assertEqual(record["final_score"], list(final_scores))
                if expected == "unknown":
                    self.assertNotIn("Gol dopo l’alert", outcome_text(record))
                else:
                    self.assertIn("Gol dopo l’alert 0", outcome_text(record))

    def test_outcome_text_shows_final_and_goals_for_away_favorite(self):
        state = {"odds_cache": {"1": ["Away", 1.4]}}
        now = datetime.now(timezone.utc)
        match = dict(id=1, status="live", current_minute=58, home_score=2, away_score=0,
                     home_team="A", away_team="B")
        observe(state, [match], now, lambda match: 2)
        settle(state, [dict(match, status="finished", home_score=3, away_score=2)])
        text = outcome_text(state["f1"]["1"])
        self.assertIn("Risultato finale 3–2", text)
        self.assertIn("Gol dopo l’alert 3", text)
        self.assertIn("Favorita 2 · Sfavorita 1", text)
        self.assertIn("F1 CONFERMATA", text)

    def test_legacy_outcome_without_final_score(self):
        record = {"result": "success", "telegram_text": "Messaggio originale"}
        self.assertEqual(outcome_text(record), "Messaggio originale\n\n✅ F1 CONFERMATA")

    def test_quote_is_preserved_in_final_message(self):
        state = {"odds_cache": {"1": ["Home", 1.4]}}
        match = dict(id=1, status="live", current_minute=60, home_score=0, away_score=1,
                     home_team="A", away_team="B")
        observe(state, [match], datetime.now(timezone.utc), lambda match: 2)
        record = state["f1"]["1"]
        record["live_goal_odds"] = None
        self.assertIn("Quota non disponibile", alert_text(record))
        record["live_goal_odds"] = {"odds": 1.65, "line": "1.5"}
        message = alert_text(record)
        self.assertIn("Almeno 1 altro gol entro fine regolamentari: 1.65", message)
        settle(state, [dict(match, status="ft", away_score=2)])
        self.assertTrue(outcome_text(record).startswith(message + "\n"))

    def test_roi_uses_delivered_f1_with_a_quote_and_verified_result(self):
        state = {"f1": {
            "win": dict(result="success", telegram_message_id=1, live_goal_odds={"odds": 1.6}),
            "loss": dict(result="failure", telegram_message_id=2, live_goal_odds={"odds": 1.8}),
            "pending": dict(result="pending", telegram_message_id=3, live_goal_odds={"odds": 1.7}),
            "unknown": dict(result="unknown", telegram_message_id=4, live_goal_odds={"odds": 1.7}),
            "legacy": dict(result="success", telegram_message_id=5),
            "missing": dict(result="failure", telegram_message_id=6, live_goal_odds=None),
            "invalid": dict(result="success", telegram_message_id=7, live_goal_odds={"odds": 1}),
            "unsent": dict(result="success", live_goal_odds={"odds": 1.9}),
        }}
        summary = report(state)
        self.assertEqual(summary["quoted"], 4)
        self.assertEqual(summary["priced_verified"], 2)
        self.assertEqual(summary["roi_pct"], -20.0)
        self.assertIsNone(report({})["roi_pct"])

    def test_missing(self):
        state={"odds_cache":{"1":["Home",1.4]}}
        observe(state,[dict(id=1,status="live",home_score=0,away_score=0)],datetime.now(timezone.utc),lambda m:2)
        self.assertTrue(state["f1"])

    def test_red_cards_not_required(self):
        now=datetime.now(timezone.utc)
        for stats,expected in [
            ({"red_cards":{"home":0}},True),
            ({"red_cards":{"home":0},"possession":{"home":20},"shots_on_target":{"home":0},"xg":{"home":0}},True),
            ({"red_cards":{"home":1}},True),
            ({},True),
            ({"redCards":{"home":0}},True),
        ]:
            with self.subTest(stats=stats):
                state={"odds_cache":{"1":["Home",1.4]}}
                m=dict(id=1,status="live",current_minute=60,home_score=0,away_score=0,home_team="A",away_team="B",statistics=stats)
                observe(state,[m],now,lambda m:2)
                self.assertEqual(bool(state["f1"]),expected)
    def test_accepts_two_and_three_goal_deficits_for_either_side(self):
        now = datetime.now(timezone.utc)
        for favorite in ("Home", "Away"):
            for deficit in (2, 3):
                with self.subTest(favorite=favorite, deficit=deficit):
                    state = {"odds_cache": {"1": [favorite, 1.4]}}
                    home, away = (0, deficit) if favorite == "Home" else (deficit, 0)
                    match = dict(id=1, status="live", current_minute=60, home_score=home,
                                 away_score=away, home_team="A", away_team="B")
                    observe(state, [match], now, lambda match: 2)
                    record = state["f1"]["1"]
                    self.assertEqual(record["side"], int(favorite == "Away"))
                    self.assertEqual(record["result"], "pending")
                    final_score = {"home_score": home + 1} if favorite == "Home" else {"away_score": away + 1}
                    settle(state, [dict(match, status="finished", **final_score)])
                    self.assertEqual(record["result"], "success")

    def test_other_filters_unchanged(self):
        for odd,half,home,away in [(1.41,2,0,0),(1.4,1,0,0),(1.4,2,0,4),(1.4,2,1,0)]:
            state={"odds_cache":{"1":["Home",odd]}}
            m=dict(id=1,status="live",home_score=home,away_score=away,statistics={"red_cards":{"home":0}})
            observe(state,[m],datetime.now(timezone.utc),lambda m:half)
            self.assertFalse(state["f1"])
