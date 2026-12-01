import unittest
from football_h2_distribution import report

class H2DistributionTests(unittest.TestCase):
    def test_distribution(self):
        rows=[dict(half=2,outcome="verified",goals_after_alert=g) for g in [0,1,1,2,3,4,5]]
        rows += [dict(half=1,outcome="verified",goals_after_alert=9),dict(half=2,outcome="pending"),dict(half=2,outcome="verified",goals_after_alert=True)]
        r=report(rows)
        self.assertEqual(r["verified"],7)
        self.assertEqual(r["nonverified"],2)
        self.assertEqual(r["exact"],{"0":1,"1":2,"2":1,"3":1})
        self.assertEqual(r["four_plus"],2)
        self.assertEqual([x["wins"] for x in r["thresholds"]],[6,4,3,2])
        self.assertEqual(r["thresholds"][1]["break_even"],1.75)
    def test_empty(self):
        self.assertIsNone(report([])["thresholds"][1]["success_pct"])
        self.assertIsNone(report([])["thresholds"][1]["break_even"])
