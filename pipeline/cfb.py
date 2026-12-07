"""College football from CollegeFootballData.com (free API key: CFBD_API_KEY).

Completed seasons are cached in data/cache/ so the free monthly call limit is
only spent on the current season. Without a key, falls back to ESPN scores
(no lines) from sportsdataverse.
"""
import re
import time

import pandas as pd

from common import DATA, SDV, current_seasons, env, get, log, read_remote, save

API = "https://api.collegefootballdata.com"
FIRST_SEASON = 2014
REFRESH_HOURS = 5  # current season refresh interval
PROVIDER_ORDER = ["consensus", "DraftKings", "ESPN Bet", "Bovada", "William Hill (New Jersey)",
                  "teamrankings", "numberfire"]


def _call(path, key, **params):
    r = get(f"{API}{path}", params=params, headers={"Authorization": f"Bearer {key}",
                                                     "Accept": "application/json"})
    if r.status_code == 404:
        return []
    return r.json()


def _home_spread(line, home, away):
    fs = line.get("formattedSpread")
    if isinstance(fs, str):
        m = re.match(r"^(.*)\s+([-+]?\d+(?:\.\d+)?)$", fs.strip())
        if m:
            team, num = m.group(1).strip(), float(m.group(2))
            if team == home:
                return num
            if team == away:
                return -num
    return line.get("spread")  # CFBD spread is from the home team's side


def fetch_season(year, key):
    games = _call("/games", key, year=year, seasonType="both")
    lines = []
    for st in ("regular", "postseason"):
        lines += _call("/lines", key, year=year, seasonType=st)
        time.sleep(0.5)
    g = pd.DataFrame(games)
    if g.empty:
        return g
    g = g[(g.get("homeClassification") == "fbs") | (g.get("awayClassification") == "fbs")].copy()
    best = {}
    for item in lines:
        ls = item.get("lines") or []
        if not ls:
            continue
        ls = sorted(ls, key=lambda l: PROVIDER_ORDER.index(l["provider"])
                    if l.get("provider") in PROVIDER_ORDER else 99)
        pick = next((l for l in ls if l.get("spread") is not None or l.get("formattedSpread")), ls[0])
        hs = _home_spread(pick, item.get("homeTeam"), item.get("awayTeam"))
        op = pick.get("spreadOpen")
        best[item["id"]] = {
            "line_provider": pick.get("provider"),
            "home_spread": float(hs) if hs is not None else None,
            "home_spread_open": float(op) if op is not None else None,
            "total_line": pick.get("overUnder"),
            "total_open": pick.get("overUnderOpen"),
            "home_ml": pick.get("homeMoneyline"),
            "away_ml": pick.get("awayMoneyline"),
        }
    extra = pd.DataFrame.from_dict(best, orient="index")
    if not extra.empty:
        g = g.merge(extra, left_on="id", right_index=True, how="left")
    keep = ["id", "season", "week", "seasonType", "startDate", "neutralSite", "conferenceGame",
            "completed", "homeTeam", "homeConference", "homeClassification", "homePoints",
            "awayTeam", "awayConference", "awayClassification", "awayPoints",
            "line_provider", "home_spread", "home_spread_open", "total_line", "total_open",
            "home_ml", "away_ml"]
    return g[[c for c in keep if c in g.columns]]


def run():
    season, _ = current_seasons()
    key = env("CFBD_API_KEY")
    if not key:
        log("CFB: no CFBD_API_KEY set, using ESPN scores only (no lines)")
        df = read_remote(f"{SDV}/espn_cfb_schedules/cfb_schedule_{season}.parquet")
        if df is not None:
            df = df.rename(columns={"game_id": "id", "game_date": "startDate", "home_team": "homeTeam",
                                    "away_team": "awayTeam", "home_score": "homePoints",
                                    "away_score": "awayPoints", "neutral_site": "neutralSite",
                                    "season_type": "seasonType"})
            df["completed"] = df["homePoints"].notna()
            save(df, "cfb_games")
        return

    stamp_file = DATA / "cache" / "cfb_last_fetch.txt"
    last = float(stamp_file.read_text()) if stamp_file.exists() else 0.0
    current_stale = (time.time() - last) > REFRESH_HOURS * 3600
    frames = []
    for year in range(FIRST_SEASON, season + 1):
        path = DATA / "cache" / f"cfb_{year}.csv"
        stale = year == season and current_stale
        if path.exists() and not stale:
            frames.append(pd.read_csv(path))
            continue
        try:
            df = fetch_season(year, key)
            df.to_csv(path, index=False)
            frames.append(df)
            if year == season:
                stamp_file.write_text(str(time.time()))
            log(f"CFB {year}: fetched {len(df)} games")
        except Exception as e:  # noqa: BLE001
            log(f"CFB {year}: fetch failed ({e})")
            if path.exists():
                frames.append(pd.read_csv(path))
    if frames:
        games = pd.concat(frames, ignore_index=True)
        save(games, "cfb_games")
        log(f"CFB games: {len(games)} rows")


if __name__ == "__main__":
    run()
