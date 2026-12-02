"""F1 observation only, no network requests."""
from collections import Counter
from football_poe import number, minute
from football_outcomes import score

def observe(state,matches,now,half_of):
    records=state.setdefault("f1",{})
    counts=Counter()
    for m in matches:
        if not isinstance(m,dict) or m.get("id") is None: continue
        eid=str(m["id"])
        if eid in records: continue
        if half_of(m)!=2 or str(m.get("status","")).lower() not in {"live","inprogress","in_progress","inplay","in_play","in-progress"}: continue
        counts["second_half"]+=1
        fav=state.get("odds_cache",{}).get(eid)
        if not isinstance(fav,(list,tuple)) or len(fav)!=2 or fav[0] not in ("Home","Away"): continue
        odd=number(fav[1])
        if odd is None or not 1<odd<=1.4: continue
        sc=score(m)
        i=int(fav[0]=="Away")
        if sc is None or not 0 <= sc[1-i] - sc[i] <= 3: continue
        records[eid]=dict(side=i,score=sc,minute=m.get("current_minute"),time=now.isoformat(),odd=odd,result="pending",teams=[m.get("home_team"),m.get("away_team")])
        counts["new"]+=1
    state["f1_cycle"]=dict(counts)

def alert_text(record):
    home, away = record["teams"]
    a, b = record["score"]
    return (
        f"⚽ F1 — GOL NEL SECONDO TEMPO\n{home} {a}-{b} {away}\n"
        f"Favorita: {record['teams'][record['side']]} | Quota pre-match: {record['odd']:.2f}\n"
        f"Minuto: {record['minute']}\n"
        "Pronostico sperimentale: almeno un gol di una delle due squadre dopo l’alert."
    )

def settle(state,matches):
    for m in matches:
        if not isinstance(m,dict): continue
        r=state.get("f1",{}).get(str(m.get("id")))
        if not r or r["result"]!="pending": continue
        if str(m.get("status","")).strip().lower() not in {"ft","full-time","full time","finished","ended"}: continue
        if not all(r["teams"]) or r["teams"]!=[m.get("home_team"),m.get("away_team")]: continue
        sc=score(m)
        if sc is None: continue
        if any(a < b for a, b in zip(sc, r["score"])):
            r["result"] = "unknown"
        else:
            r["result"] = "success" if any(a > b for a, b in zip(sc, r["score"])) else "failure"
        r["result_rule"] = "any_goal"

def report(state):
    rows=list(state.get("f1",{}).values())
    c=Counter(r["result"] for r in rows if r.get("telegram_message_id"))
    n=c["success"]+c["failure"]
    return dict(observed=len(rows),delivered=sum(bool(r.get("telegram_message_id")) for r in rows),cycle=state.get("f1_cycle",{}),outcomes=dict(c),verified=n,success_pct=round(100*c["success"]/n,2) if n else None)
