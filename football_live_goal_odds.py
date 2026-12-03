"""Verify MoviOdds prices for goals scored after an H1 or H2 alert."""
from datetime import timedelta, timezone
import math
import re

import requests

from football_datasports import kickoff, team_key


MARKETS = {
    1: ("1st half goals", "1st half goal line"),
    2: ("goals over/under", "alternative total goals", "alternative match goals", "match goals", "goal line"),
}
PHASES = {1: "first_half", 2: "second_half"}
MAX_QUOTE_AGE = timedelta(seconds=90)


def fetch_board(api_key):
    try:
        response = requests.get(
            "https://moviodds.com/odds",
            params={"sport": "soccer", "in_play": "1", "stats": "1"},
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            timeout=6,
            allow_redirects=False,
        )
        if response.status_code != 200:
            print(f"FOOTBALL_LIVE_GOAL_ODDS fetch_http_{response.status_code}")
            return {}
        payload = response.json()
    except (requests.RequestException, ValueError):
        print("FOOTBALL_LIVE_GOAL_ODDS fetch_failed")
        return {}
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        print("FOOTBALL_LIVE_GOAL_ODDS invalid_payload")
        return {}
    print("FOOTBALL_LIVE_GOAL_ODDS fetch_ok")
    return payload


def prices_at_alert(board, match, scores, half, now):
    start = kickoff(match.get("event_date"))
    teams = (team_key(match.get("home_team")), team_key(match.get("away_team")))
    read_at = kickoff(board.get("server_time"))
    if (not start or not all(teams) or teams[0] == teams[1] or not read_at
            or not timedelta(seconds=-5) <= now - read_at <= MAX_QUOTE_AGE):
        return {}

    candidates = []
    for row in board.get("matches", []):
        if not isinstance(row, dict) or row.get("in_play") is not True:
            continue
        scheduled = kickoff(row.get("kickoff_utc"))
        row_teams = (team_key(row.get("home")), team_key(row.get("away")))
        if (row_teams == teams and scheduled and row.get("kickoff_estimated") is not True
                and row.get("kickoff_known") is not False
                and abs(scheduled - start) <= timedelta(minutes=15)):
            candidates.append(row)
    if len(candidates) != 1:
        return {}
    row = candidates[0]
    score = re.fullmatch(r"(\d+)-(\d+)", str(row.get("score", "")))
    stats = row.get("stats")
    stats_clock = stats.get("clock") if isinstance(stats, dict) else None
    # The fixture clock can omit phase even when the stats clock supplies it.
    phases = [
        clock["phase"] for clock in (stats_clock, row.get("clock"))
        if isinstance(clock, dict) and clock.get("phase")
    ]
    if (row.get("stale") is True or not score or tuple(map(int, score.groups())) != tuple(scores)
            or not phases or any(phase != PHASES[half] for phase in phases)):
        return {}

    groups, quotes = row.get("group_status"), row.get("quotes")
    if not isinstance(groups, dict) or not isinstance(quotes, list):
        return {}
    lines = {sum(scores) + 0.5: 1, sum(scores) + 1.5: 2}
    selections = {1: [], 2: []}
    for quote in quotes:
        if not isinstance(quote, dict):
            continue
        market = str(quote.get("group_name", "")).strip().lower()
        # A score-qualified Goal Line still settles on total goals in the period.
        score_market = re.fullmatch(r"((?:1st half )?goal line)\s*\((\d+-\d+)\)", market)
        if score_market:
            market, listed_score = score_market.groups()
            if listed_score != score.group():
                continue
        period = quote.get("period")
        if period:
            period_score = re.search(r"(?:^|\()(\d+-\d+)(?:\))?$", str(period).strip())
            if period_score and period_score.group(1) != score.group():
                continue
        same_score_line = score_market or (market.endswith("goal line") and period == score.group())
        if (market not in MARKETS[half] or quote.get("phase") != "inplay"
                or quote.get("suspended", False) is not False or (period and not same_score_line)
                or quote.get("n2") or str(quote.get("side", "")).lower() not in ("over", "o")):
            continue
        line = str(quote.get("line") or quote.get("handicap") or "").strip()
        if quote.get("handicap") and str(quote["handicap"]).strip() != line:
            continue
        if not re.fullmatch(r"\d+\.5", line) or float(line) not in lines:
            continue
        group_id = str(quote.get("group_id", ""))
        group = groups.get(group_id)
        polled = kickoff(group.get("polled_at")) if isinstance(group, dict) else None
        price = quote.get("odds_dec")
        if (not polled or group.get("stale") is True
                or not timedelta(0) <= read_at - polled <= MAX_QUOTE_AGE
                or now - polled > MAX_QUOTE_AGE
                or type(price) not in (int, float) or not 1 < price < math.inf):
            continue
        selections[lines[float(line)]].append({
            "odds": price, "line": line, "group_id": group_id,
            "market": market, "polled_at": polled.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        })

    prices = {}
    for goals, entries in selections.items():
        if entries:
            # Prefer the freshest read, using the documented total market order for ties.
            entries.sort(key=lambda item: (item["polled_at"], -MARKETS[half].index(item["market"])), reverse=True)
            best = entries[0]
            if all(item["odds"] == best["odds"] for item in entries
                   if (item["polled_at"], item["market"]) == (best["polled_at"], best["market"])):
                prices[goals] = best
    return prices


def alert_text(prices, half):
    period = "entro l’intervallo" if half == 1 else "entro fine regolamentari"
    lines = [f"\n📈 Quote live bet365 (H{half}, {period})"]
    for goals, label in ((1, "Almeno 1 altro gol"), (2, "Almeno 2 altri gol")):
        price = prices.get(goals)
        display = f"{price['odds']:.2f}" if price else "Quota non disponibile"
        lines.append(f"{label}: {display}")
    return "\n".join(lines)
