"""Garmin Connect sync: activity FITs (originals, Iron Coach set fields included) + daily steps, no cable needed.

python garmin_sync.py login     once, in your own terminal: email, password, 2FA code if asked
python garmin_sync.py [days]    download the last N days (default 3) and print what changed

Tokens are saved in ~/.garminconnect (outside the repo, never committed). Files land in data/fit/Activity
named by local start time, the same names the watch uses, so a cable pull and a Connect download never duplicate.
"""
import csv, datetime as dt, io, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIT = os.path.join(ROOT, "data", "fit", "Activity")
STEPS_CSV = os.path.join(ROOT, "data", "steps.csv")
TOKENS = os.path.join(os.path.expanduser("~"), ".garminconnect")
RECOVERY_CSV = os.path.join(ROOT, "data", "recovery.csv")
RECOVERY = ["date", "rhr", "stress", "body_battery_high", "body_battery_low", "sleep_h", "hrv", "vo2max"]
SKIP = os.path.join(ROOT, "data", "connect_skip.txt")   # activity names never to download (tests the user discarded)


def client():
    from garminconnect import Garmin
    g = Garmin()
    g.login(TOKENS)   # raises if there are no saved tokens yet: run `python garmin_sync.py login`
    return g


def login():
    import getpass
    from garminconnect import Garmin
    email = input("Garmin email: ").strip()
    pw = getpass.getpass("Garmin password (hidden): ")
    g = Garmin(email, pw, prompt_mfa=lambda: input("2FA code: ").strip())
    g.login()
    g.client.dump(TOKENS)
    print("Logged in. Tokens saved to", TOKENS)


def have(name):
    """True if a file for this start time exists (allow a couple of seconds of drift)."""
    t = dt.datetime.strptime(name, "%Y-%m-%d-%H-%M-%S")
    for d in range(-3, 4):
        if os.path.exists(os.path.join(FIT, (t + dt.timedelta(seconds=d)).strftime("%Y-%m-%d-%H-%M-%S") + ".fit")):
            return True
    return False


def sync_activities(g, days):
    from garminconnect import Garmin
    os.makedirs(FIT, exist_ok=True)
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    new = []
    skip = set(open(SKIP).read().split()) if os.path.exists(SKIP) else set()
    for a in g.get_activities_by_date(start, dt.date.today().isoformat()):
        name = dt.datetime.fromisoformat(a["startTimeLocal"]).strftime("%Y-%m-%d-%H-%M-%S")
        if have(name) or name in skip:
            continue
        z = zipfile.ZipFile(io.BytesIO(g.download_activity(a["activityId"], dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL)))
        fits = [n for n in z.namelist() if n.lower().endswith(".fit")]
        if not fits:
            continue
        open(os.path.join(FIT, name + ".fit"), "wb").write(z.read(fits[0]))
        new.append(f"{name} {a.get('activityName', '')}")
    return new


def sync_steps(g, days):
    """Merge Connect daily step totals into data/steps.csv (keeps the higher number per day)."""
    hist = {}
    if os.path.exists(STEPS_CSV):
        for r in csv.DictReader(open(STEPS_CSV)):
            hist[r["date"]] = int(r["steps"])
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    for d in g.get_daily_steps(start, dt.date.today().isoformat()):
        s = d.get("totalSteps")
        if s is not None:
            hist[d["calendarDate"]] = max(hist.get(d["calendarDate"], 0), int(s))
    with open(STEPS_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "steps"])
        for k in sorted(hist):
            w.writerow([k, hist[k]])
    return hist


def sync_recovery(g, days):
    """Resting HR, stress, Body Battery (+ sleep, HRV, VO2 max when the watch provides them) -> data/recovery.csv."""
    have = {}
    if os.path.exists(RECOVERY_CSV):
        have = {r["date"]: r for r in csv.DictReader(open(RECOVERY_CSV, encoding="utf-8"))}
    for i in range(days, -1, -1):
        d = (dt.date.today() - dt.timedelta(days=i)).isoformat()
        s = g.get_user_summary(d) or {}
        row = dict(date=d, rhr=s.get("restingHeartRate") or "", stress=s.get("averageStressLevel") or "",
                   body_battery_high=s.get("bodyBatteryHighestValue") or "", body_battery_low=s.get("bodyBatteryLowestValue") or "",
                   sleep_h=round(s["sleepingSeconds"] / 3600, 1) if s.get("sleepingSeconds") else "", hrv="", vo2max="")
        try:
            hrv = (g.get_hrv_data(d) or {}).get("hrvSummary") or {}
            row["hrv"] = hrv.get("lastNightAvg") or ""
            mm = g.get_max_metrics(d) or []
            vo2 = (mm[0].get("generic") or {}).get("vo2MaxPreciseValue") if mm else None
            row["vo2max"] = vo2 or ""
        except Exception:
            pass
        if any(row[k] != "" for k in RECOVERY[1:]):
            have[d] = row
    with open(RECOVERY_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, RECOVERY)
        w.writeheader()
        for d in sorted(have):
            w.writerow({k: have[d].get(k, "") for k in RECOVERY})


def sync(days=3):
    """Download recent activities + steps. Returns a short status line; never raises (the cable is the fallback)."""
    try:
        g = client()
    except Exception as e:
        return f"garmin connect: not logged in or login failed ({type(e).__name__}); run `python scripts/garmin_sync.py login`"
    try:
        new = sync_activities(g, days)
        sync_steps(g, days)
        sync_recovery(g, days if os.path.exists(RECOVERY_CSV) else 60)   # first run backfills 2 months
        return "garmin connect: " + (f"{len(new)} new: " + ", ".join(new) if new else "no new activities") + "; steps updated"
    except Exception as e:
        return f"garmin connect: sync failed ({type(e).__name__}: {e})"


if __name__ == "__main__":
    if sys.argv[1:2] == ["login"]:
        login()
    else:
        print(sync(int(sys.argv[1]) if sys.argv[1:] else 3))
