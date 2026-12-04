"""F1 observation only, no network requests."""
from collections import Counter
from football_poe import number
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

def live_price(record):
    quote = record.get("live_goal_odds")
    price = number(quote.get("odds")) if isinstance(quote, dict) else None
    return price if price is not None and price > 1 else None


def alert_text(record):
    home, away = record["teams"]
    a, b = record["score"]
    message = (
        f"⚽ F1 — GOL NEL SECONDO TEMPO\n{home} {a}-{b} {away}\n"
        f"Favorita: {record['teams'][record['side']]} | Quota pre-match: {record['odd']:.2f}\n"
        f"Minuto: {record['minute']}\n"
        "Pronostico sperimentale: almeno un gol di una delle due squadre dopo l’alert."
    )
    if "live_goal_odds" in record:
        price = live_price(record)
        display = f"{price:.2f}" if price is not None else "Quota non disponibile"
        message += f"\n📈 Quota live bet365 · Almeno 1 altro gol entro fine regolamentari: {display}"
    return message

def outcome_text(record):
    marker = {
        "success": "✅ F1 CONFERMATA",
        "failure": "❌ F1 NON CONFERMATA",
        "unknown": "⚪ ESITO NON VERIFICABILE",
    }[record["result"]]
    message = alert_text(record) if record.get("result_rule") == "any_goal" else record["telegram_text"]
    lines = [message, ""]
    final = record.get("final_score")
    if final is not None:
        lines.append(f"🏁 Risultato finale {final[0]}–{final[1]}")
        if record["result"] != "unknown":
            side = record["side"]
            favorite_goals = final[side] - record["score"][side]
            underdog_goals = final[1 - side] - record["score"][1 - side]
            lines.extend([
                f"Gol dopo l’alert {favorite_goals + underdog_goals}",
                f"Favorita {favorite_goals} · Sfavorita {underdog_goals}",
            ])
    lines.append(marker)
    return "\n".join(lines)

def settle(state,matches):
    for m in matches:
        if not isinstance(m,dict): continue
        r=state.get("f1",{}).get(str(m.get("id")))
        if not r or r["result"]!="pending": continue
        if str(m.get("status","")).strip().lower() not in {"ft","full-time","full time","finished","ended"}: continue
        if not all(r["teams"]) or r["teams"]!=[m.get("home_team"),m.get("away_team")]: continue
        sc=score(m)
        if sc is None: continue
        r["final_score"] = sc
        if any(a < b for a, b in zip(sc, r["score"])):
            r["result"] = "unknown"
        else:
            r["result"] = "success" if any(a > b for a, b in zip(sc, r["score"])) else "failure"
        r["result_rule"] = "any_goal"

def report(state):
    rows = list(state.get("f1", {}).values())
    delivered = [row for row in rows if row.get("telegram_message_id")]
    outcomes = Counter(row["result"] for row in delivered)
    verified = outcomes["success"] + outcomes["failure"]
    quoted = 0
    profit = []
    for row in delivered:
        price = live_price(row)
        if price is None:
            continue
        quoted += 1
        if row["result"] == "success":
            profit.append(price - 1)
        elif row["result"] == "failure":
            profit.append(-1)
    return dict(
        observed=len(rows), delivered=len(delivered), cycle=state.get("f1_cycle", {}),
        outcomes=dict(outcomes), verified=verified,
        success_pct=round(100 * outcomes["success"] / verified, 2) if verified else None,
        quoted=quoted, priced_verified=len(profit),
        roi_pct=round(100 * sum(profit) / len(profit), 2) if profit else None,
    )
