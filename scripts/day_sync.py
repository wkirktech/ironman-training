"""Daytime Garmin sync (user 12-24): every 30 min from 6:00 to 23:30, by the task "ZenSniper Garmin Day Sync".

Pulls today's activities and steps (recovery stays nightly) from Garmin Connect, then rebuilds data/export/*.csv, so the dashboard
and the phone widgets show a workout soon after the watch syncs, not only after the 11:59 PM nightly report.
Posts nothing. One line per run goes to data/day_sync.log (kept to the last 500 lines).
"""
import datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LOG = os.path.join(os.path.dirname(HERE), "data", "day_sync.log")


def light_sync(gs):
    """Activities + steps for today only. Recovery (resting HR, HRV, VO2 max: about 6 calls) is left to the nightly
    report: it changes once a day, and fewer calls keep the account far from Garmin's limits (user 12-24)."""
    try:
        g = gs.client()
    except Exception as e:
        return f"garmin connect: not logged in or login failed ({type(e).__name__}); run `python scripts/garmin_sync.py login`"
    try:
        new = gs.sync_activities(g, 1)
        gs.sync_steps(g, 1)
        return "garmin connect: " + (f"{len(new)} new: " + ", ".join(new) if new else "no new activities") + "; steps updated"
    except Exception as e:
        return f"garmin connect: sync failed ({type(e).__name__}: {e})"


def main():
    import garmin_sync, export_csv
    t0 = dt.datetime.now()
    status = light_sync(garmin_sync)   # never raises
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
    login_alert(status, t0.date())


ALERT = os.path.join(os.path.dirname(HERE), "data", "garmin_login_alert.txt")


def login_alert(status, today):
    """Backup for an expired Garmin login (user 12-24): a scheduled task can't log in again (password + 2FA are the
    user's to type), so it posts ONE Discord warning a day to #ironman-progress while the login is broken."""
    if "not logged in" not in status:
        if os.path.exists(ALERT):
            os.remove(ALERT)   # working again: the next break alerts at once
        return
    if os.path.exists(ALERT) and open(ALERT).read().strip() == today.isoformat():
        return   # already warned today
    try:
        import ironman_report as ir
        sys.path.insert(0, ir.DV)
        import discord_voice as dv
        dv.post("⚠️ **Garmin login expired**: steps, workouts and the phone widgets stop updating until you log in again.\n"
                "On the PC run: `python scripts/garmin_sync.py login` (in ironman-training), then type your Garmin email, password and 2FA code.",
                channel="ironman-progress")
        open(ALERT, "w").write(today.isoformat())
    except Exception as e:
        print("login alert not sent:", type(e).__name__, e)


if __name__ == "__main__":
    main()
