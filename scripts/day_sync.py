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
    alert(status, built, t0.date())


ALERT = os.path.join(os.path.dirname(HERE), "data", "garmin_sync_alert.txt")
FIX_LOGIN = "On the PC run `python scripts/garmin_sync.py login` (in ironman-training) and type your Garmin email, password and 2FA code."


def _post(msg):
    try:
        import ironman_report as ir
        sys.path.insert(0, ir.DV)
        import discord_voice as dv
        dv.post(msg, channel="ironman-progress")
        return True
    except Exception as e:
        print("alert not sent:", type(e).__name__, e)
        return False


def _fails_in_a_row():
    lines = open(LOG, encoding="utf-8").read().splitlines() if os.path.exists(LOG) else []
    n = 0
    for l in reversed(lines):
        if "failed" not in l:
            break
        n += 1
    return n


def alert(status, built, today):
    """No silent failures (user 12-24). A broken login warns at once (a task can't log in again: password + 2FA are
    the user's); any other failure warns after 3 runs in a row (~90 min), so one network blip stays quiet.
    At most one warning a day per problem, and one "working again" when it recovers. Posts to #ironman-progress."""
    login = "not logged in" in status
    bad = login or ("failed" in status or "failed" in built) and _fails_in_a_row() >= 3
    was = open(ALERT, encoding="utf-8").read().split("|") if os.path.exists(ALERT) else None
    if not bad:
        if was and "failed" not in status and "failed" not in built:
            _post("✅ **Garmin sync working again**: steps, workouts and the phone widgets are updating.")
            os.remove(ALERT)
        return
    kind = "login" if login else "sync"
    if was and was[0] == today.isoformat() and was[1] == kind:
        return   # already warned today
    msg = ("⚠️ **Garmin login expired**: steps, workouts and the phone widgets stop updating until you log in again.\n" + FIX_LOGIN
           if login else f"⚠️ **Garmin sync failing** ({_fails_in_a_row()} runs in a row): `{status}; {built}`. The widgets show old numbers until it works again.")
    if _post(msg):
        open(ALERT, "w", encoding="utf-8").write(today.isoformat() + "|" + kind)


def health_note(nightly_status, now=None):
    """For the nightly report: a warning line if tonight's sync failed or the day sync stopped running (task off,
    PC asleep all day), else an empty string."""
    now = now or dt.datetime.now()
    notes = []
    if "failed" in nightly_status or "not logged in" in nightly_status:
        notes.append("Garmin sync failed tonight: " + nightly_status)
    last = open(LOG, encoding="utf-8").read().splitlines()[-1:] if os.path.exists(LOG) else []
    try:
        age = (now - dt.datetime.strptime(last[0][:16], "%Y-%m-%d %H:%M")).total_seconds() / 3600 if last else None
    except ValueError:
        age = None
    if age is None or age > 3:
        notes.append("the 30-min day sync hasn't run " + (f"for {age:.0f} h" if age else "at all") + " (task ZenSniper Garmin Day Sync, or the PC was asleep)")
    return "\n⚠️ " + "; ".join(notes) if notes else ""


if __name__ == "__main__":
    main()
