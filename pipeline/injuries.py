"""Current injury lists for NFL and NBA from ESPN's public feed.

History of who missed games is already in the box scores (NBA did_not_play /
reason) and nflverse weekly injury reports, so only the current list is kept.
"""
import pandas as pd

from common import get, log, save

FEEDS = {
    "NFL": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries",
    "NBA": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries",
}


def run():
    rows = []
    for sport, url in FEEDS.items():
        try:
            data = get(url, timeout=30).json()
        except Exception as e:  # noqa: BLE001
            log(f"Injuries {sport}: failed ({e})")
            continue
        for team in data.get("injuries", []):
            tname = team.get("displayName") or (team.get("team") or {}).get("displayName")
            for inj in team.get("injuries", []):
                a = inj.get("athlete") or {}
                det = inj.get("details") or {}
                rows.append({
                    "sport": sport,
                    "team": tname,
                    "player": a.get("displayName"),
                    "position": (a.get("position") or {}).get("abbreviation"),
                    "status": inj.get("status") or (inj.get("type") or {}).get("description"),
                    "injury": det.get("type") or det.get("detail"),
                    "return_date": det.get("returnDate"),
                    "comment": inj.get("shortComment") or inj.get("longComment"),
                    "updated": inj.get("date"),
                })
        log(f"Injuries {sport}: {sum(r['sport'] == sport for r in rows)} players")
    if not rows:
        raise RuntimeError("no injury data from ESPN")
    save(pd.DataFrame(rows), "injuries_current")


if __name__ == "__main__":
    run()
