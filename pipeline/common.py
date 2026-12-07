"""Shared paths and helpers for the betting data pipeline."""
import io
import os
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"            # persistent files (committed to the repo)
WORK = ROOT / "build" / "work"  # rebuilt every run (not committed)
SITE = ROOT / "site"            # dashboard source
OUT = ROOT / "build" / "site"   # dashboard + data that gets published

for p in (DATA / "odds", DATA / "cache", WORK, OUT / "data"):
    p.mkdir(parents=True, exist_ok=True)

NFLVERSE = "https://github.com/nflverse/nflverse-data/releases/download"
SDV = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "betting-hub/1.0 (personal research)"


def get(url, params=None, headers=None, tries=3, timeout=60):
    """GET with retries. Returns the Response or raises after the last try."""
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, headers=headers, timeout=timeout)
            if r.status_code == 404:
                return r
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last}")


def read_remote(url, kind=None):
    """Download a CSV or parquet file into a DataFrame. Returns None on 404."""
    r = get(url)
    if r.status_code == 404:
        return None
    kind = kind or ("parquet" if url.endswith(".parquet") else "csv")
    buf = io.BytesIO(r.content)
    return pd.read_parquet(buf) if kind == "parquet" else pd.read_csv(buf, low_memory=False)


def save(df, name):
    """Save a working table as parquet for later analysis."""
    try:
        df.to_parquet(WORK / f"{name}.parquet", index=False)
    except Exception:  # noqa: BLE001  (mixed-type text columns)
        fixed = df.copy()
        for c in fixed.columns[fixed.dtypes == object]:
            fixed[c] = fixed[c].map(lambda v: None if pd.isna(v) else str(v))
        fixed.to_parquet(WORK / f"{name}.parquet", index=False)
    return df


def load(name):
    p = WORK / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def current_seasons():
    """Season labels that are in progress today.

    NFL / CFB: season = year the season starts (Sep-Feb).
    NBA (sportsdataverse/ESPN): season = year the season ends (Oct-Jun).
    """
    t = pd.Timestamp.now(tz="America/New_York")
    football = t.year if t.month >= 3 else t.year - 1
    nba = t.year + 1 if t.month >= 8 else t.year
    return football, nba


class SourceError(Exception):
    pass


def log(msg):
    print(f"[{pd.Timestamp.now(tz='America/New_York'):%Y-%m-%d %H:%M}] {msg}", flush=True)


def env(name):
    v = os.environ.get(name, "").strip()
    return v or None
