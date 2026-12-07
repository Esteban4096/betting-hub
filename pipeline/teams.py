"""Team-name matching across sources."""
import re
import unicodedata

NFL = {
    "ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
    "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs", "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers",
    "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings",
    "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "SEA": "Seattle Seahawks", "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans", "WAS": "Washington Commanders",
    # older franchise codes that appear in history
    "OAK": "Las Vegas Raiders", "SD": "Los Angeles Chargers", "STL": "Los Angeles Rams",
}
NFL_FROM_NAME = {v: k for k, v in NFL.items() if k not in ("OAK", "SD", "STL")}
NFL_FROM_NAME.update({"Washington Football Team": "WAS", "Washington Redskins": "WAS",
                      "Oakland Raiders": "LV", "San Diego Chargers": "LAC", "St. Louis Rams": "LA"})


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", "and")
    s = re.sub(r"['’.]", "", s)
    s = re.sub(r"\bst\b", "state", s)
    s = re.sub(r"[^a-z0-9() ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def nba_key(name):
    n = norm(name)
    if n.startswith("la "):
        n = "los angeles " + n[3:]
    return n


def same_team(sport, odds_name, sched_name):
    """True if an Odds API team name refers to the schedule's team."""
    if sport == "NFL":
        return NFL_FROM_NAME.get(odds_name) == sched_name or odds_name == NFL.get(sched_name)
    if sport == "NBA":
        return nba_key(odds_name) == nba_key(sched_name)
    # CFB: Odds API = "School Mascot", CFBD = "School"
    o, s = norm(odds_name), norm(sched_name)
    return o == s or o.startswith(s + " ")


def cfb_match_len(odds_name, sched_name):
    return len(norm(sched_name)) if same_team("CFB", odds_name, sched_name) else 0
