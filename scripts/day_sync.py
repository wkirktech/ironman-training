"""Daytime Garmin sync (user 12-24): every 30 min from 6:00 to 23:30, by the task "ZenSniper Garmin Day Sync".

Pulls today's activities, steps and recovery from Garmin Connect, then rebuilds data/export/*.csv, so the dashboard
and the phone widgets show a workout soon after the watch syncs, not only after the 11:59 PM nightly report.
Posts nothing. One line per run goes to data/day_sync.log (kept to the last 500 lines).
"""
import datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LOG = os.path.join(os.path.dirname(HERE), "data", "day_sync.log")


def main():
    import garmin_sync, export_csv
    t0 = dt.datetime.now()
    status = garmin_sync.sync(1)   # never raises
    try:
        export_csv.export()
        built = "csv rebuilt"
    except Exception as e:
        built = f"csv failed ({type(e).__name__}: {e})"
    line = f"{t0:%Y-%m-%d %H:%M} {status}; {built}; {(dt.datetime.now() - t0).seconds}s"
    old = open(LOG, encoding="utf-8").read().splitlines()[-499:] if os.path.exists(LOG) else []
    with open(LOG, "w", encoding="utf-8") as f:
        f.write("\n".join(old + [line]) + "\n")
    print(line)


if __name__ == "__main__":
    main()
