"""Hard Rock Bet line snapshots from The Odds API (free key: ODDS_API_KEY).

Every snapshot is appended to data/odds/hardrock_snapshots.csv, which becomes
your own history of Hard Rock lines (openers, movement, near-close).

Credit budget (free plan): each odds call costs markets x 1 = 3 credits.
  - "board" run (morning): full upcoming board for each sport -> early/opening lines
  - "pregame" runs: only sports with a game starting in the next few hours -> near-close
The free /events endpoint is used to decide whether a paid call is needed.
"""
import pandas as pd

from common import DATA, env, get, log

API = "https://api.the-odds-api.com/v4"
SPORTS = {"americanfootball_nfl": "NFL", "basketball_nba": "NBA", "americanfootball_ncaaf": "CFB"}
BOOKS = "hardrockbet,hardrockbet_fl"
MARKETS = "h2h,spreads,totals"
PREGAME_WINDOW_H = 3.75
BOARD_DAYS = {"NFL": 7, "NBA": 2, "CFB": 7}
MIN_CREDITS_LEFT = 12
SNAP_FILE = DATA / "odds" / "hardrock_snapshots.csv"


def _mode():
    m = env("ODDS_MODE")
    if m:
        return m
    hour = pd.Timestamp.now(tz="America/New_York").hour
    return "board" if 7 <= hour <= 11 else "pregame"


def _events(key, sport, hours):
    now = pd.Timestamp.now(tz="UTC")
    r = get(f"{API}/sports/{sport}/events", params={
        "apiKey": key,
        "commenceTimeFrom": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commenceTimeTo": (now + pd.Timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    return r.json() if r.status_code == 200 else []


def _odds(key, sport, hours):
    now = pd.Timestamp.now(tz="UTC")
    r = get(f"{API}/sports/{sport}/odds", params={
        "apiKey": key, "bookmakers": BOOKS, "markets": MARKETS, "oddsFormat": "american",
        "commenceTimeFrom": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commenceTimeTo": (now + pd.Timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    remaining = r.headers.get("x-requests-remaining")
    return (r.json() if r.status_code == 200 else []), remaining


def _flatten(events, sport_label, snap_time, kind):
    rows = []
    for ev in events:
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                for oc in mk.get("outcomes", []):
                    name = oc.get("name")
                    if mk["key"] == "totals":
                        side = name.lower()  # over / under
                    else:
                        side = "home" if name == ev["home_team"] else "away"
                    rows.append({
                        "snapshot_utc": snap_time, "snapshot_kind": kind, "sport": sport_label,
                        "event_id": ev["id"], "commence_utc": ev["commence_time"],
                        "home_team": ev["home_team"], "away_team": ev["away_team"],
                        "book": bk["key"], "book_update_utc": bk.get("last_update"),
                        "market": mk["key"], "side": side, "price": oc.get("price"),
                        "point": oc.get("point"),
                    })
    return rows


def run():
    key = env("ODDS_API_KEY")
    if not key:
        log("Odds: no ODDS_API_KEY set, skipping Hard Rock snapshot")
        return
    mode = _mode()
    snap_time = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    rows, remaining = [], None
    for sport, label in SPORTS.items():
        hours = BOARD_DAYS[label] * 24 if mode == "board" else PREGAME_WINDOW_H
        try:
            upcoming = _events(key, sport, hours)
        except Exception as e:  # noqa: BLE001
            log(f"Odds {label}: events check failed ({e})")
            continue
        if not upcoming:
            continue
        if remaining is not None and int(float(remaining)) < MIN_CREDITS_LEFT:
            log(f"Odds: only {remaining} credits left this month, stopping")
            break
        data, remaining = _odds(key, sport, hours)
        got = _flatten(data, label, snap_time, mode)
        rows += got
        log(f"Odds {label} ({mode}): {len(upcoming)} games, {len(got)} prices, credits left {remaining}")
    if rows:
        new = pd.DataFrame(rows)
        header = not SNAP_FILE.exists()
        new.to_csv(SNAP_FILE, mode="a", header=header, index=False)
    (DATA / "odds" / "credits_remaining.txt").write_text(str(remaining or ""))


if __name__ == "__main__":
    run()
