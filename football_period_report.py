"""Summarize confirmed football channel alerts by Italian calendar period."""

import argparse
import http.client
import json
import os
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


ROME = ZoneInfo("Europe/Rome")
STRATEGIES = ("H1", "H2", "F1", "POE", "POE 2.0", "POE 3.0")
RESULTS = {
    "success": "positive",
    "failure": "negative",
    "goal_observed": "positive",
    "no_goal_observed": "negative",
    "pending": "pending",
}


def period(kind, today):
    if kind == "daily":
        return today - timedelta(days=1), today
    end = today.replace(day=1)
    return (end - timedelta(days=1)).replace(day=1), end


def alert_records(state):
    for row in state.get("alert_outcomes", {}).values():
        half = row.get("half")
        if type(half) is not int or half not in (1, 2):
            continue
        prefix = "halftime_" if half == 1 else ""
        status = row.get(prefix + "outcome", "pending")
        goals = row.get(prefix + "goals_after_alert")
        if status == "verified" and type(goals) is int and goals >= 0:
            status = "success" if goals else "failure"
        yield f"H{half}", row, row.get("sent_utc"), status

    groups = (
        ("F1", state.get("f1", {}), "time"),
        ("POE", state.get("poe", {}).get("signals", {}), "time"),
        ("POE 2.0", state.get("poe_v2", {}).get("signals", {}), "time"),
        ("POE 3.0", state.get("poe3_signals", {}), "at"),
    )
    for strategy, records, timestamp in groups:
        for row in records.values():
            yield strategy, row, row.get(timestamp), row.get("result")


def report(state, start, end, delivery_field):
    counts = {strategy: Counter() for strategy in STRATEGIES}
    first_date = None
    undated = 0
    for strategy, row, timestamp, status in alert_records(state):
        message_id = row.get(delivery_field)
        if type(message_id) is not int or message_id <= 0:
            continue
        try:
            when = datetime.fromisoformat(timestamp)
        except (ValueError, TypeError):
            when = None
        if when is None or when.tzinfo is None:
            undated += 1
            continue
        day = when.astimezone(ROME).date()
        if first_date is None or day < first_date:
            first_date = day
        if start <= day < end:
            counts[strategy][RESULTS.get(status, "unverified")] += 1
    return counts, first_date, undated


def render(kind, start, end, counts, first_date, undated):
    title = "giornaliero" if kind == "daily" else "mensile"
    date_range = start.strftime("%d/%m/%Y")
    if kind == "monthly":
        date_range += " – " + (end - timedelta(days=1)).strftime("%d/%m/%Y")
    total = sum(sum(outcomes.values()) for outcomes in counts.values())
    lines = [f"⚽ Report calcio {title}", date_range, "", f"Alert nel canale: {total}"]
    for strategy, outcomes in counts.items():
        positive, negative = outcomes["positive"], outcomes["negative"]
        verified = positive + negative
        rate = f"{100 * positive / verified:.1f}%".replace(".", ",") if verified else "—"
        lines.append(
            f"{strategy} · {sum(outcomes.values())} alert · "
            f"✅ {positive} · ❌ {negative} · ⏳ {outcomes['pending']} · "
            f"⚪ {outcomes['unverified']} · {rate}"
        )
    lines.extend(["", "Percentuale calcolata sui soli esiti positivi e negativi."])
    if first_date is None:
        lines.append("Lo storico disponibile non contiene invii datati per questo canale.")
    elif first_date > start:
        lines.append(f"Primo invio datato nello storico: {first_date:%d/%m/%Y}.")
    if undated:
        lines.append(f"Invii senza data valida nello storico: {undated}.")
    return "\n".join(lines)


def send_report(token, channel, message):
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=20)
    try:
        payload = json.dumps({"chat_id": channel, "text": message}).encode("utf-8")
        conn.request("POST", f"/bot{token}/sendMessage", body=payload,
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"Invio report Telegram fallito (HTTP {response.status}).")
        result = json.load(response)
    except (OSError, ValueError, http.client.HTTPException):
        raise SystemExit("Conferma di invio da Telegram non disponibile.") from None
    finally:
        conn.close()
    data = result.get("result") if isinstance(result, dict) and result.get("ok") is True else None
    message_id = data.get("message_id") if isinstance(data, dict) else None
    if type(message_id) is not int or message_id <= 0:
        raise SystemExit("Telegram non ha confermato l'invio del report.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("kind", choices=("daily", "monthly", "preview"))
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    if args.send and args.kind == "preview":
        parser.error("L'anteprima non prevede l'invio.")

    channel = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
    if not channel:
        raise SystemExit("Canale Telegram del calcio non configurato.")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    delivery_field = "telegram_message_id" if channel == chat else "telegram_channel_message_id"
    state = json.loads(args.state.read_text(encoding="utf-8"))
    today = datetime.now(ROME).date()
    kinds = ("daily", "monthly") if args.kind == "preview" else (args.kind,)
    for kind in kinds:
        start, end = period(kind, today)
        message = render(kind, start, end, *report(state, start, end, delivery_field))
        print(message)
        if args.send:
            send_report(os.environ["TELEGRAM_BOT_TOKEN"], channel, message)
            print("Telegram: invio del report confermato.")


if __name__ == "__main__":
    main()
