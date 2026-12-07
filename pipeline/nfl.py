"""NFL data from nflverse (free, updated daily on GitHub)."""
import pandas as pd

from common import NFLVERSE, current_seasons, log, read_remote, save

FIRST_SEASON = 2006  # history kept for trend testing


def run():
    season, _ = current_seasons()

    games = read_remote(f"{NFLVERSE}/schedules/games.csv")
    games = games[games.season >= FIRST_SEASON].copy()
    save(games, "nfl_games")
    log(f"NFL games: {len(games)} rows, through {games.loc[games.result.notna(), 'gameday'].max()}")

    # Official weekly injury reports (current + previous season)
    frames = []
    for s in (season - 1, season):
        df = read_remote(f"{NFLVERSE}/injuries/injuries_{s}.csv")
        if df is not None:
            frames.append(df)
    if frames:
        inj = pd.concat(frames, ignore_index=True)
        save(inj, "nfl_injury_reports")
        log(f"NFL injury reports: {len(inj)} rows")

    # Weekly player stats (current + previous season)
    frames = []
    for s in (season - 1, season):
        df = read_remote(f"{NFLVERSE}/stats_player/stats_player_week_{s}.csv")
        if df is not None:
            frames.append(df)
    if frames:
        ps = pd.concat(frames, ignore_index=True)
        save(ps, "nfl_player_stats")
        log(f"NFL player stats: {len(ps)} rows")

    # Weekly rosters (current season)
    ros = read_remote(f"{NFLVERSE}/weekly_rosters/roster_weekly_{season}.csv")
    if ros is None:
        ros = read_remote(f"{NFLVERSE}/rosters/roster_{season}.csv")
    if ros is not None:
        save(ros, "nfl_rosters")
        log(f"NFL rosters: {len(ros)} rows")


if __name__ == "__main__":
    run()
