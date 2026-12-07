# Betting Hub

A hands-off NFL, NBA and college football database and dashboard, built around Hard Rock Bet (Florida) lines.

It runs by itself on GitHub five times a day. Each run:

- pulls scores, closing lines, rest days, QBs, rosters, player stats and injury reports
- takes a snapshot of Hard Rock's spreads, totals and moneylines (Florida price when it differs)
- grades every game against the spread and the total, using Hard Rock's own last pre-game number whenever it was captured
- rebuilds the dashboard

## Dashboard

- **Upcoming:** every game in the next few days with Hard Rock's current line, how far it has moved since the first snapshot, last-10 form, rest and injuries.
- **Trend Finder:** pick a sport, bet type, side and filters (spread size, total, rest, division games, Hard Rock lines only) and see the record, profit, ROI, running profit chart, a team breakdown and every matching game.
- **Teams:** season records straight up, against the spread, home/road, as favorite/underdog and over/under.
- **Injuries:** current NFL and NBA injury lists.
- **Data Status:** when each source last updated, how much Hard Rock history has been collected and odds credits left this month.

## Data sources (all free)

| What | Source |
|---|---|
| NFL scores, closing lines, rest, QBs, injuries, rosters, player stats (2006 on) | nflverse |
| NBA schedules, team and player box scores (last 4 seasons) | sportsdataverse (ESPN data) |
| NBA historical closing lines | ESPN game pages (fetched once per game, cached) |
| College football games and opening/closing lines (2014 on) | CollegeFootballData.com (free key) |
| Hard Rock Bet lines | The Odds API (free key) |
| Current injury lists | ESPN |

## One-time setup

1. Add two secrets under **Settings → Secrets and variables → Actions → New repository secret**:
   - `ODDS_API_KEY`: your key from the-odds-api.com
   - `CFBD_API_KEY`: your key from collegefootballdata.com
2. Under **Settings → Pages**, set **Source** to **GitHub Actions**.
3. Under **Actions**, open **Update data and dashboard** and click **Run workflow** once. After that it runs on its own.

If a source ever breaks, the dashboard still updates with everything else, shows a warning banner and GitHub emails you.

## Odds credit budget

The free Odds API plan has a monthly credit limit. Each Hard Rock pull costs 3 credits per sport. The morning run captures the whole upcoming board; the other runs only pull a sport that has a game starting within about 3¾ hours (the near-closing line). The run stops pulling odds if credits get low. To capture more snapshots, upgrade the Odds API plan; nothing else needs to change.

## Where the history lives

- `data/odds/hardrock_snapshots.csv`: every Hard Rock line ever captured (grows each run)
- `data/cache/`: completed college football seasons and NBA closing lines, so they are only downloaded once

Everything else is rebuilt from the sources on each run.
