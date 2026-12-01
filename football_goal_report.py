import json
from pathlib import Path
state = json.loads(Path("football_alert_state.json").read_text())
records = list(state.get("alert_outcomes", {}).values())
for half in (1, 2):
    rows = [r for r in records if r.get("half") == half]
    status = "halftime_outcome" if half == 1 else "outcome"
    goals = "halftime_goals_after_alert" if half == 1 else "goals_after_alert"
    valid = [r for r in rows if r.get(status) == "verified" and isinstance(r.get(goals), int) and r[goals] >= 0]
    wins = sum(r[goals] > 0 for r in valid)
    print("FOOTBALL_GOAL_REPORT:", json.dumps({"half": half, "alerts": len(rows), "verified": len(valid), "with_goal": wins, "without_goal": len(valid)-wins, "goals": sum(r[goals] for r in valid), "pending": sum(r.get(status, "pending") == "pending" for r in rows), "other": len(rows)-len(valid)-sum(r.get(status, "pending") == "pending" for r in rows)}))

import football_poe
print("FOOTBALL_POE_REPORT:", json.dumps(football_poe.report(state)))

print("FOOTBALL_POE_V2_REPORT:", json.dumps(football_poe.report_v2(state)))

# Timing is deliberately restricted to ordinary minutes and verified score progression.
from football_telegram_marker import timing_report
for half in (1, 2):
    print("FOOTBALL_GOAL_TIMING:", json.dumps(timing_report(records, half)))

import football_coverage
football_coverage.report(state)

import football_poe4
print("FOOTBALL_POE4_REPORT:", json.dumps(football_poe4.report(state)))

import football_f1
print("FOOTBALL_F1_REPORT:", json.dumps(football_f1.report(state)))

from datetime import datetime
from zoneinfo import ZoneInfo
for half in (1, 2):
    dates = []
    for record in records:
        if record.get("half") != half:
            continue
        try:
            stamp = datetime.fromisoformat(record["sent_utc"].replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                dates.append(stamp.astimezone(ZoneInfo("Europe/Rome")).date())
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    print("FOOTBALL_HISTORY_RANGE:", json.dumps({"half": half, "first_date": min(dates).isoformat() if dates else None, "last_date": max(dates).isoformat() if dates else None, "dated_alerts": len(dates)}))

 
# Aggregate pre-match favourite odds; no external calls.
from decimal import Decimal, InvalidOperation
bands = [(Decimal("1.20"), "≤1.20"), (Decimal("1.40"), "1.21–1.40"), (Decimal("1.60"), "1.41–1.60"), (Decimal("1.80"), "1.61–1.80"), (Decimal("2.00"), "1.81–2.00")]
for half in (1, 2):
    buckets = {label: [] for _, label in bands}
    buckets["2.01+"] = []
    buckets["unknown"] = []
    for record in records:
        if record.get("half") != half:
            continue
        try:
            odd = Decimal(str(record.get("favorite_odds")))
            if not odd.is_finite() or odd <= 1:
                raise ValueError()
            label = next((label for upper, label in bands if odd <= upper), "2.01+")
        except (InvalidOperation, ValueError, TypeError):
            label = "unknown"
        buckets[label].append(record)
    status = "halftime_outcome" if half == 1 else "outcome"
    goals = "halftime_goals_after_alert" if half == 1 else "goals_after_alert"
    for label, rows in buckets.items():
        valid = [r for r in rows if r.get(status) == "verified" and isinstance(r.get(goals), int) and r[goals] >= 0]
        wins = sum(r[goals] > 0 for r in valid)
        print("FOOTBALL_ODDS_REPORT:", json.dumps(dict(half=half, band=label, alerts=len(rows), verified=len(valid), with_goal=wins, without_goal=len(valid)-wins, success_pct=round(100*wins/len(valid), 2) if valid else None)))

from football_h2_distribution import report as h2_distribution
print("FOOTBALL_H2_GOAL_DISTRIBUTION:", json.dumps(h2_distribution(records)))
