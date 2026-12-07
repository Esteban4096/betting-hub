"""Run every collector, build the dashboard, and fail loudly if a source broke.

A failing source does not stop the others: the dashboard is still built with
everything that worked and shows a warning, and the run ends with an error so
GitHub emails you.
"""
import shutil
import sys
import traceback

import build
import cfb
import injuries
import nba
import nfl
import odds
from common import OUT, SITE, log

STEPS = [("Hard Rock odds", odds), ("NFL", nfl), ("NBA", nba), ("College football", cfb),
         ("Injuries", injuries)]


def main():
    status, failed = {}, []
    for name, mod in STEPS:
        try:
            mod.run()
            status[name] = "ok"
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            status[name] = f"failed: {e}"
            failed.append(name)
            log(f"!! {name} failed: {e}")
    build.run(status)
    for f in SITE.iterdir():
        if f.is_file():
            shutil.copy(f, OUT / f.name)
    if failed:
        log(f"Finished with failures: {', '.join(failed)}")
        sys.exit(1)
    log("All sources updated")


if __name__ == "__main__":
    main()
