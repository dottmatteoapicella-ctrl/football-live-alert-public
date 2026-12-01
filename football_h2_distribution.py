def report(records):
    rows = [r for r in records if r.get("half") == 2]
    goals = [r["goals_after_alert"] for r in rows if r.get("outcome") == "verified" and type(r.get("goals_after_alert")) is int and r["goals_after_alert"] >= 0]
    n = len(goals)
    return dict(alerts=len(rows), verified=n, nonverified=len(rows)-n,
                exact={str(k): goals.count(k) for k in range(4)},
                four_plus=sum(g>=4 for g in goals),
                thresholds=[dict(min_goals=k, wins=w, losses=n-w, success_pct=round(100*w/n,2) if n else None, break_even=round(n/w,4) if w else None)
                            for k in range(1,5) for w in [sum(g>=k for g in goals)]])
