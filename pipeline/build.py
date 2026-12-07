"""Join every source into one games table, grade results, and write dashboard data."""
import json

import numpy as np
import pandas as pd

from common import DATA, OUT, load, log, save
from teams import NFL, cfb_match_len, same_team

ET = "America/New_York"
SNAP_FILE = DATA / "odds" / "hardrock_snapshots.csv"


# ---------------------------------------------------------------- per sport
def nfl_games():
    g = load("nfl_games")
    if g is None:
        return pd.DataFrame()
    kick = pd.to_datetime(g.gameday + " " + g.gametime.fillna("13:00"), errors="coerce")
    out = pd.DataFrame({
        "sport": "NFL", "game_id": g.game_id, "season": g.season,
        "season_type": np.where(g.game_type == "REG", "Regular", "Playoffs"),
        "week": g.week, "date": g.gameday,
        "kickoff_utc": kick.dt.tz_localize(ET, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC"),
        "home": g.home_team.map(NFL).fillna(g.home_team), "away": g.away_team.map(NFL).fillna(g.away_team),
        "home_key": g.home_team, "away_key": g.away_team,
        "neutral": g.location.eq("Neutral"),
        "home_score": g.home_score, "away_score": g.away_score, "completed": g.result.notna(),
        "home_spread": -g.spread_line, "total_line": g.total_line,
        "home_ml": g.home_moneyline, "away_ml": g.away_moneyline,
        "line_source": np.where(g.spread_line.notna(), "Market close", None),
        "div_game": g.div_game.eq(1), "conf_game": False,
        "home_qb": g.home_qb_name, "away_qb": g.away_qb_name,
        "roof": g.roof, "surface": g.surface, "temp": g.temp, "wind": g.wind,
    })
    return out


def nba_games():
    g = load("nba_games")
    if g is None:
        return pd.DataFrame()
    cache_p = DATA / "cache" / "nba_espn_lines.csv"
    if cache_p.exists():
        lines = pd.read_csv(cache_p)
        lines["game_id"] = lines.game_id.astype(str)
        g = g.assign(game_id=g.game_id.astype(str)).merge(lines, on="game_id", how="left")
    else:
        for c in ("home_spread", "total", "home_ml", "away_ml", "provider"):
            g[c] = np.nan
    kick = pd.to_datetime(g.game_date_time, utc=True, errors="coerce")
    out = pd.DataFrame({
        "sport": "NBA", "game_id": g.game_id.astype(str), "season": g.season,
        "season_type": np.where(g.season_type == 3, "Playoffs",
                                np.where(g.season_type == 2, "Regular", "Other")),
        "week": np.nan, "date": kick.dt.tz_convert(ET).dt.strftime("%Y-%m-%d"),
        "kickoff_utc": kick,
        "home": g.home_display_name, "away": g.away_display_name,
        "home_key": g.home_display_name, "away_key": g.away_display_name,
        "neutral": g.neutral_site.fillna(False).astype(bool),
        "home_score": pd.to_numeric(g.home_score, errors="coerce"),
        "away_score": pd.to_numeric(g.away_score, errors="coerce"),
        "completed": g.status_type_completed.fillna(False).astype(bool),
        "home_spread": pd.to_numeric(g.home_spread, errors="coerce"),
        "total_line": pd.to_numeric(g.total, errors="coerce"),
        "home_ml": pd.to_numeric(g.home_ml, errors="coerce"),
        "away_ml": pd.to_numeric(g.away_ml, errors="coerce"),
        "line_source": np.where(pd.to_numeric(g.home_spread, errors="coerce").notna(), "Market close", None),
        "div_game": False, "conf_game": False,
    })
    out = out[out.season_type != "Other"]
    return out


def cfb_games():
    g = load("cfb_games")
    if g is None:
        return pd.DataFrame()
    kick = pd.to_datetime(g.startDate, utc=True, errors="coerce")
    get = lambda c: g[c] if c in g.columns else pd.Series(np.nan, index=g.index)  # noqa: E731
    out = pd.DataFrame({
        "sport": "CFB", "game_id": g.id.astype(str), "season": g.season,
        "season_type": np.where(get("seasonType").astype(str).str.contains("post|3", case=False),
                                "Bowls/Playoffs", "Regular"),
        "week": get("week"), "date": kick.dt.tz_convert(ET).dt.strftime("%Y-%m-%d"),
        "kickoff_utc": kick,
        "home": g.homeTeam, "away": g.awayTeam, "home_key": g.homeTeam, "away_key": g.awayTeam,
        "neutral": get("neutralSite").fillna(False).astype(bool),
        "home_score": pd.to_numeric(g.homePoints, errors="coerce"),
        "away_score": pd.to_numeric(g.awayPoints, errors="coerce"),
        "completed": get("completed").fillna(False).astype(bool) & pd.to_numeric(g.homePoints, errors="coerce").notna(),
        "home_spread": pd.to_numeric(get("home_spread"), errors="coerce"),
        "total_line": pd.to_numeric(get("total_line"), errors="coerce"),
        "home_ml": pd.to_numeric(get("home_ml"), errors="coerce"),
        "away_ml": pd.to_numeric(get("away_ml"), errors="coerce"),
        "line_source": np.where(pd.to_numeric(get("home_spread"), errors="coerce").notna(),
                                "Market close", None),
        "div_game": False, "conf_game": get("conferenceGame").fillna(False).astype(bool),
        "home_conf": get("homeConference"), "away_conf": get("awayConference"),
        "fbs_home": get("homeClassification").eq("fbs") if "homeClassification" in g else True,
        "fbs_away": get("awayClassification").eq("fbs") if "awayClassification" in g else True,
    })
    return out


# ---------------------------------------------------------------- hard rock
def hardrock_lines():
    """One row per event with Hard Rock open / latest-before-start lines."""
    if not SNAP_FILE.exists():
        return pd.DataFrame()
    s = pd.read_csv(SNAP_FILE)
    if s.empty:
        return pd.DataFrame()
    s["snap"] = pd.to_datetime(s.snapshot_utc, utc=True)
    s["start"] = pd.to_datetime(s.commence_utc, utc=True)
    s = s[s.snap < s.start]
    # Prefer the Florida-specific price when Hard Rock posts one
    s["pref"] = (s.book == "hardrockbet_fl").astype(int)
    s = s.sort_values("pref").drop_duplicates(["snap", "event_id", "market", "side"], keep="last")
    pick = {
        "spread": s[(s.market == "spreads") & (s.side == "home")].set_index(["event_id", "snap"]).point,
        "spread_price": s[(s.market == "spreads") & (s.side == "home")].set_index(["event_id", "snap"]).price,
        "total": s[(s.market == "totals") & (s.side == "over")].set_index(["event_id", "snap"]).point,
        "home_ml": s[(s.market == "h2h") & (s.side == "home")].set_index(["event_id", "snap"]).price,
        "away_ml": s[(s.market == "h2h") & (s.side == "away")].set_index(["event_id", "snap"]).price,
    }
    wide = pd.DataFrame(pick).reset_index().sort_values("snap")
    meta = s.drop_duplicates("event_id").set_index("event_id")[["sport", "start", "home_team", "away_team"]]
    first = wide.groupby("event_id").first()
    last = wide.groupby("event_id").last()
    n = wide.groupby("event_id").size().rename("snapshots")
    ev = meta.join(first.add_prefix("hr_open_")).join(last.add_prefix("hr_")).join(n).reset_index()
    return ev


def attach_hardrock(games, hr):
    for c in ("hr_spread", "hr_open_spread", "hr_total", "hr_open_total", "hr_home_ml", "hr_away_ml",
              "hr_spread_price", "hr_snap", "hr_snapshots", "hr_event_id"):
        games[c] = np.nan
    games["hr_event_id"] = games["hr_event_id"].astype(object)
    games["hr_snap"] = games["hr_snap"].astype(object)
    if hr.empty:
        return games, hr.assign(matched=False)
    matched = []
    gdate = pd.to_datetime(games.date)
    for _, e in hr.iterrows():
        d = e.start.tz_convert(ET).tz_localize(None).normalize()
        cand = games[(games.sport == e.sport) & ((gdate - d).abs() <= pd.Timedelta(days=1))]
        best, best_score = None, 0
        for idx, g in cand.iterrows():
            if e.sport == "CFB":
                sc = min(cfb_match_len(e.home_team, g.home_key), cfb_match_len(e.away_team, g.away_key))
                if not sc:  # neutral-site games sometimes flip home/away
                    sc = min(cfb_match_len(e.home_team, g.away_key), cfb_match_len(e.away_team, g.home_key))
                    sc = -sc if sc else 0
            else:
                sc = 1 if (same_team(e.sport, e.home_team, g.home_key)
                           and same_team(e.sport, e.away_team, g.away_key)) else 0
                if not sc and same_team(e.sport, e.home_team, g.away_key) and same_team(e.sport, e.away_team, g.home_key):
                    sc = -1
            if abs(sc) > abs(best_score):
                best, best_score = idx, sc
        if best is None:
            matched.append(False)
            continue
        flip = best_score < 0
        sgn = -1 if flip else 1
        games.at[best, "hr_spread"] = sgn * e.hr_spread if pd.notna(e.hr_spread) else np.nan
        games.at[best, "hr_open_spread"] = sgn * e.hr_open_spread if pd.notna(e.hr_open_spread) else np.nan
        games.at[best, "hr_total"] = e.hr_total
        games.at[best, "hr_open_total"] = e.hr_open_total
        games.at[best, "hr_home_ml"] = e.hr_away_ml if flip else e.hr_home_ml
        games.at[best, "hr_away_ml"] = e.hr_home_ml if flip else e.hr_away_ml
        games.at[best, "hr_spread_price"] = e.hr_spread_price
        games.at[best, "hr_snap"] = e.hr_snap.isoformat() if pd.notna(e.hr_snap) else None
        games.at[best, "hr_snapshots"] = e.snapshots
        games.at[best, "hr_event_id"] = e.event_id
        matched.append(True)
    hr = hr.assign(matched=matched)
    # Hard Rock's last pre-game number becomes the graded line when we have it
    has = games.hr_spread.notna()
    games.loc[has, "mkt_spread"] = games.loc[has, "home_spread"]
    games.loc[has, "home_spread"] = games.loc[has, "hr_spread"]
    hast = games.hr_total.notna()
    games.loc[hast, "total_line"] = games.loc[hast, "hr_total"]
    hasm = games.hr_home_ml.notna()
    games.loc[hasm, "home_ml"] = games.loc[hasm, "hr_home_ml"]
    games.loc[hasm, "away_ml"] = games.loc[hasm, "hr_away_ml"]
    games.loc[has | hast, "line_source"] = "Hard Rock"
    return games, hr


# ---------------------------------------------------------------- derived
def add_rest(games):
    games = games.sort_values("kickoff_utc")
    long = pd.concat([
        games[["sport", "season", "game_id", "date", "home_key"]].rename(columns={"home_key": "team"}).assign(side="home"),
        games[["sport", "season", "game_id", "date", "away_key"]].rename(columns={"away_key": "team"}).assign(side="away"),
    ])
    long["date"] = pd.to_datetime(long.date)
    long = long.sort_values("date")
    long["rest"] = long.groupby(["sport", "season", "team"]).date.diff().dt.days
    r = long.pivot_table(index="game_id", columns="side", values="rest", aggfunc="first")
    games = games.drop(columns=[c for c in ("home_rest", "away_rest") if c in games], errors="ignore")
    games = games.merge(r.rename(columns={"home": "home_rest", "away": "away_rest"}),
                        left_on="game_id", right_index=True, how="left")
    return games


def grade(games):
    games["margin"] = games.home_score - games.away_score
    games["total_pts"] = games.home_score + games.away_score
    ats = games.margin + games.home_spread
    games["home_ats"] = np.select([ats > 0, ats < 0, ats == 0], ["W", "L", "P"], None)
    games.loc[games.home_spread.isna() | ~games.completed, "home_ats"] = None
    ou = games.total_pts - games.total_line
    games["ou"] = np.select([ou > 0, ou < 0, ou == 0], ["O", "U", "P"], None)
    games.loc[games.total_line.isna() | ~games.completed, "ou"] = None
    games["home_su"] = np.select([games.margin > 0, games.margin < 0], ["W", "L"], "T")
    games.loc[~games.completed, "home_su"] = None
    return games


def team_form(games, n=10):
    """Last-n results per team: SU, ATS, O/U, avg margin."""
    done = games[games.completed].sort_values("kickoff_utc")
    rows = []
    for side, opp in (("home", "away"), ("away", "home")):
        d = done[["sport", "season", "kickoff_utc", f"{side}_key", "margin", "home_ats", "ou", "home_su"]].copy()
        d.columns = ["sport", "season", "kickoff_utc", "team", "margin", "home_ats", "ou", "home_su"]
        if side == "away":
            d["margin"] = -d.margin
            d["ats"] = d.home_ats.map({"W": "L", "L": "W", "P": "P"})
            d["su"] = d.home_su.map({"W": "L", "L": "W", "T": "T"})
        else:
            d["ats"], d["su"] = d.home_ats, d.home_su
        rows.append(d)
    long = pd.concat(rows).sort_values("kickoff_utc")
    out = {}
    for (sport, team), grp in long.groupby(["sport", "team"]):
        last = grp.tail(n)
        rec = lambda s, a, b: f"{(s == a).sum()}-{(s == b).sum()}" + (f"-{(s == 'P').sum()}" if (s == "P").any() else "")  # noqa: E731
        out[(sport, team)] = {
            "su": rec(last.su, "W", "L"), "ats": rec(last.ats.dropna(), "W", "L"),
            "ou": rec(last.ou.dropna(), "O", "U"), "avg_margin": round(float(last.margin.mean()), 1),
            "streak": "".join(last.su.fillna("-").tolist()[-5:]),
        }
    return out


# ---------------------------------------------------------------- outputs
def _num(x, nd=1):
    return None if pd.isna(x) else (round(float(x), nd) if nd else int(x))


def write_outputs(games, hr, status):
    now = pd.Timestamp.now(tz=ET)
    today = now.strftime("%Y-%m-%d")
    done = games[games.completed].sort_values("kickoff_utc")

    cols = ["sport", "season", "season_type", "date", "home", "away", "home_score", "away_score",
            "home_spread", "total_line", "home_ml", "away_ml", "line_source", "home_rest", "away_rest",
            "neutral", "div_game", "conf_game", "hr_open_spread", "hr_open_total", "home_qb", "away_qb"]
    rows = []
    for g in done[[c for c in cols if c in done.columns]].itertuples(index=False):
        d = g._asdict()
        rows.append([d["sport"], int(d["season"]), d["season_type"][0], d["date"], d["home"], d["away"],
                     _num(d["home_score"], 0), _num(d["away_score"], 0), _num(d["home_spread"]),
                     _num(d["total_line"]), _num(d["home_ml"], 0), _num(d["away_ml"], 0),
                     "H" if d["line_source"] == "Hard Rock" else ("M" if d["line_source"] else None),
                     _num(d["home_rest"], 0), _num(d["away_rest"], 0), bool(d["neutral"]),
                     bool(d.get("div_game")) or bool(d.get("conf_game")),
                     _num(d.get("hr_open_spread")), _num(d.get("hr_open_total"))])
    fields = ["sport", "season", "stype", "date", "home", "away", "hs", "as", "spread", "total",
              "hml", "aml", "src", "hrest", "arest", "neutral", "div", "hr_open_spread", "hr_open_total"]
    (OUT / "data" / "games.json").write_text(json.dumps({"fields": fields, "rows": rows}, separators=(",", ":")))

    form = team_form(games)
    inj = load("injuries_current")
    horizon = {"NFL": 8, "NBA": 2, "CFB": 8}
    started = games.kickoff_utc < (pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=10))
    up = games[(~games.completed) & (games.date >= today) & ~started.fillna(False)].copy()
    up = up[pd.to_datetime(up.date) <= pd.Timestamp(today) + up.sport.map(horizon).apply(lambda d: pd.Timedelta(days=d))]
    up = up.sort_values("kickoff_utc")
    if "fbs_home" in up:
        up = up[~((up.sport == "CFB") & ~(up.fbs_home.fillna(True) & up.fbs_away.fillna(True)))]
    upcoming = []
    for _, g in up.iterrows():
        def inj_for(team):
            if inj is None:
                return []
            m = inj[(inj.sport == g.sport) & (inj.team == team)]
            return m[["player", "position", "status", "injury", "comment"]].fillna("").to_dict("records")
        upcoming.append({
            "sport": g.sport, "date": g.date,
            "kickoff": g.kickoff_utc.isoformat() if pd.notna(g.kickoff_utc) else None,
            "home": g.home, "away": g.away, "neutral": bool(g.neutral),
            "hr_spread": _num(g.hr_spread), "hr_open_spread": _num(g.hr_open_spread),
            "hr_total": _num(g.hr_total), "hr_open_total": _num(g.hr_open_total),
            "hr_home_ml": _num(g.hr_home_ml, 0), "hr_away_ml": _num(g.hr_away_ml, 0),
            "hr_snap": g.hr_snap if isinstance(g.hr_snap, str) else None,
            "hr_snapshots": _num(g.hr_snapshots, 0),
            "mkt_spread": _num(g.home_spread) if g.line_source != "Hard Rock" else None,
            "mkt_total": _num(g.total_line) if g.line_source != "Hard Rock" else None,
            "home_rest": _num(g.home_rest, 0), "away_rest": _num(g.away_rest, 0),
            "home_qb": g.get("home_qb") if isinstance(g.get("home_qb"), str) else None,
            "away_qb": g.get("away_qb") if isinstance(g.get("away_qb"), str) else None,
            "home_form": form.get((g.sport, g.home_key)), "away_form": form.get((g.sport, g.away_key)),
            "home_inj": inj_for(g.home), "away_inj": inj_for(g.away),
        })
    (OUT / "data" / "upcoming.json").write_text(json.dumps(upcoming, separators=(",", ":"), default=str))

    injuries = [] if inj is None else inj.fillna("").to_dict("records")
    (OUT / "data" / "injuries.json").write_text(json.dumps(injuries, separators=(",", ":")))

    credits = DATA / "odds" / "credits_remaining.txt"
    snaps = pd.read_csv(SNAP_FILE) if SNAP_FILE.exists() else pd.DataFrame()
    meta = {
        "updated": now.strftime("%Y-%m-%d %I:%M %p ET"),
        "through": {s: done[done.sport == s].date.max() for s in ("NFL", "NBA", "CFB") if (done.sport == s).any()},
        "games": {s: int((done.sport == s).sum()) for s in ("NFL", "NBA", "CFB")},
        "hardrock": {
            "snapshots": int(snaps.snapshot_utc.nunique()) if len(snaps) else 0,
            "games_tracked": int(snaps.event_id.nunique()) if len(snaps) else 0,
            "first": snaps.snapshot_utc.min() if len(snaps) else None,
            "graded_games": int((done.line_source == "Hard Rock").sum()),
            "unmatched_events": int((~hr.matched).sum()) if len(hr) and "matched" in hr else 0,
            "credits_left": credits.read_text().strip() if credits.exists() else None,
        },
        "sources": status,
    }
    (OUT / "data" / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    log(f"Dashboard data: {len(rows)} graded games, {len(upcoming)} upcoming")


def run(status=None):
    parts = [f() for f in (nfl_games, nba_games, cfb_games)]
    games = pd.concat([p for p in parts if len(p)], ignore_index=True)
    games["game_id"] = games.sport + "_" + games.game_id.astype(str)
    games["mkt_spread"] = games.home_spread
    games = add_rest(games)
    hr = hardrock_lines()
    games, hr = attach_hardrock(games, hr)
    games = grade(games)
    save(games.assign(kickoff_utc=games.kickoff_utc.astype(str)), "games_all")
    write_outputs(games, hr, status or {})
    return games


if __name__ == "__main__":
    run()
