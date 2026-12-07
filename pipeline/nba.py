"""NBA data from sportsdataverse (ESPN-based, free, updated daily on GitHub).

Also back-fills historical NBA closing lines from ESPN game pages, cached in
data/cache/nba_espn_lines.csv so each game is only fetched once.
"""
import re
import time

import pandas as pd

from common import DATA, SDV, current_seasons, get, log, read_remote, save

SEASONS_BACK = 3          # current season + 3 previous
LINES_PER_RUN = 1500      # cap on ESPN game pages fetched per run
LINES_CACHE = DATA / "cache" / "nba_espn_lines.csv"
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"


def _seasons():
    _, cur = current_seasons()
    return list(range(cur - SEASONS_BACK, cur + 1))


def _concat(kind, fname):
    frames = []
    for s in _seasons():
        df = read_remote(f"{SDV}/{kind}/{fname}_{s}.parquet")
        if df is not None and len(df):
            frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else None


def parse_details(details, home_abbr, away_abbr):
    """Turn ESPN 'BOS -5.5' into the home team's spread (negative = home favored)."""
    if not isinstance(details, str):
        return None
    d = details.strip().upper()
    if d in ("EVEN", "PK", "PICK", "PICK'EM"):
        return 0.0
    m = re.match(r"^([A-Z]{2,5})\s+([-+]?\d+(?:\.\d+)?)$", d)
    if not m:
        return None
    abbr, num = m.group(1), float(m.group(2))
    if abbr == str(home_abbr).upper():
        return num
    if abbr == str(away_abbr).upper():
        return -num
    return None


def backfill_lines(sched):
    cache = pd.read_csv(LINES_CACHE) if LINES_CACHE.exists() else pd.DataFrame(
        columns=["game_id", "provider", "home_spread", "total", "home_ml", "away_ml", "fetched"])
    done = set(cache.game_id.astype(str))
    todo = sched[(sched.status_type_completed == True)  # noqa: E712
                 & (~sched.game_id.astype(str).isin(done))]
    todo = todo.sort_values("game_date", ascending=False).head(LINES_PER_RUN)
    rows, fails = [], 0
    for _, g in todo.iterrows():
        try:
            r = get(SUMMARY, params={"event": g.game_id}, tries=1, timeout=20)
            pc = (r.json() or {}).get("pickcenter") or []
        except Exception:  # noqa: BLE001
            fails += 1
            if fails > 10:
                log("NBA lines: too many ESPN failures, stopping for this run")
                break
            continue
        row = {"game_id": g.game_id, "provider": None, "home_spread": None, "total": None,
               "home_ml": None, "away_ml": None, "fetched": pd.Timestamp.utcnow().isoformat()}
        if pc:
            p = pc[0]
            row["provider"] = (p.get("provider") or {}).get("name")
            row["home_spread"] = parse_details(p.get("details"), g.home_abbreviation, g.away_abbreviation)
            row["total"] = p.get("overUnder")
            row["home_ml"] = (p.get("homeTeamOdds") or {}).get("moneyLine")
            row["away_ml"] = (p.get("awayTeamOdds") or {}).get("moneyLine")
        rows.append(row)
        time.sleep(0.15)
    if rows:
        cache = pd.concat([cache, pd.DataFrame(rows)], ignore_index=True)
        cache.drop_duplicates("game_id", keep="last").to_csv(LINES_CACHE, index=False)
    log(f"NBA lines cache: +{len(rows)} games ({len(cache)} total)")


def run():
    sched = _concat("espn_nba_schedules", "nba_schedule")
    keep = ["game_id", "season", "season_type", "game_date", "game_date_time", "neutral_site",
            "status_type_completed", "home_id", "home_display_name", "home_abbreviation", "home_score",
            "away_id", "away_display_name", "away_abbreviation", "away_score"]
    sched = sched[[c for c in keep if c in sched.columns]].copy()
    save(sched, "nba_games")
    done = sched[sched.status_type_completed == True]  # noqa: E712
    log(f"NBA games: {len(sched)} rows, completed through {done.game_date.max()}")

    tb = _concat("espn_nba_team_boxscores", "team_box")
    if tb is not None:
        save(tb, "nba_team_box")
    pb = _concat("espn_nba_player_boxscores", "player_box")
    if pb is not None:
        save(pb, "nba_player_box")
        log(f"NBA player box scores: {len(pb)} rows")

    try:
        backfill_lines(sched)
    except Exception as e:  # noqa: BLE001
        log(f"NBA lines backfill skipped: {e}")


if __name__ == "__main__":
    run()
