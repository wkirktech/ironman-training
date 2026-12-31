"""Iron Coach dashboard (2026-12-23, user): one self-contained HTML page, dark, phone-fit, nothing leaves the PC.

Reads data/export/{days,sessions,lifts}.csv + data/grip_tests.csv (written by the nightly) and writes
reports/dashboard.html with the data embedded. reports/ is gitignored: the page holds personal data, never commit it.

  python dashboard.py [--open]          build the page
  python dashboard.py --card [--post]   the nightly stats card PNG (reports/dashboard_card.png)
  python dashboard.py --summary         print the JSON the phone widget reads (/ironman/summary.json)

The trading phone_server.py imports this file by path for /ironman and /ironman/summary.json.
"""
import csv, datetime as dt, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXPORT = os.path.join(ROOT, "data", "export")
GRIP = os.path.join(ROOT, "data", "grip_tests.csv")
OUT = os.path.join(ROOT, "reports", "dashboard.html")
CARD = os.path.join(ROOT, "reports", "dashboard_card")
DV = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "NinjaTrader 8", "analysis", "research", "scripts")

RACE = dt.date(2027, 7, 18)
RESTART = dt.date(2026, 12, 10)
# Plan weeks come from nightly_report.WEEKS (start, end, training min target, label, points target).
# Imported (one table). After changing this file or nightly_report.py run: python scripts/smoke_check.py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # phone_server loads this file by path from another folder
if __name__ == "ironman_dashboard":   # phone_server reloads this file per request: reload the nightly too, or new names are missing
    sys.modules.pop("nightly_report", None)
from nightly_report import WEEKS, FOUNDATION_MIN, FOUNDATION_PTS, forge_best, forge_skip   # one plan table (was a copy that went stale 12-26)
PHASES = [("Restart plan", dt.date(2026, 12, 10), dt.date(2027, 1, 3)), ("Foundation", dt.date(2027, 1, 4), RACE)]
STEP_GOAL = 10000
WEEK_GOALS = {"Grip": 3, "Bands": 3, "Knee night": 7}
# Main lifts: every name they had in the old sheet and on the watch.
LIFTS = {"Front squat": ("BB Front Squats", "Front Squat", "BB Front Squats/Power Clean"),
         "Bench": ("BB Bench Press", "Bench Press", "Bench Press pyramid", "BB Bench Press + Snatch Balance"),
         "Deadlift": ("Dead Stop Trap Bar DL", "Trap Bar Deadlift", "BB Deadlift", "Deadlift"),
         "Press": ("BB OH Press", "Overhead Press")}
TODAY = lambda: dt.datetime.now().date()


def week_window(day):
    for w in WEEKS:
        if w[0] <= day <= w[1]:
            return w
    mon = day - dt.timedelta(days=day.weekday())
    return mon, mon + dt.timedelta(days=6), FOUNDATION_MIN, "Foundation week", FOUNDATION_PTS


def _read(name):
    p = os.path.join(EXPORT, name)
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _items(scored):
    """'D1 Squat 4 + Knee night 1' -> {'D1 Squat': 4, 'Knee night': 1}"""
    out = {}
    for part in (scored or "").split(" + "):
        name, _, v = part.rpartition(" ")
        if name and v.isdigit():
            out[name] = int(v)
    return out


RECOVERY = os.path.join(ROOT, "data", "recovery.csv")
CTL_DAYS, ATL_DAYS = 42, 7   # fitness / fatigue time constants (days), the usual ones
EST_DAYS = 42                # the 1RM estimate looks at work sets of the last 6 weeks only (user 12-23)


# ---- Planned workouts (user 12-23): Google Calendar is the plan, read through its secret iCal address ----
# .env (gitignored): GCAL_ICS_URL=https://calendar.google.com/calendar/ical/.../basic.ics
# (Google Calendar > Settings > your calendar > Integrate calendar > Secret address in iCal format).
# Cached to data/planned.ics; refetched when older than PLAN_TTL, the cache is used when offline.
PLAN_ICS = os.path.join(ROOT, "data", "planned.ics")
PLAN_TTL = 30 * 60
PLAN_BACK, PLAN_AHEAD = 70, 120   # days of plan the page carries
# kind -> (calendar summary pattern, dashboard category). First match wins, so lift comes before grip
# ("Forge upper + grip + yoga" is a lift day) and reminders are skipped before anything else.
PLAN_KINDS = [("skip", r"max test week|review|reminder|plan block|birthday|🎂", None),
              ("bands", r"bands", "mobility"), ("knee", r"knee", "mobility"),
              ("lift", r"🏋|\bd[1-4]\b|forge|home [ab]|max test|squat|bench|deadlift|press|lift", "strength"),
              ("grip", r"grip", "strength"), ("swim", r"swim|🏊", "cardio"), ("bike", r"bike|🚴", "cardio"),
              ("run", r"\brun\b|🏃", "cardio"), ("yoga", r"yoga|🧘", "mobility")]
# a planned item counts as done when the day's workouts (watch sessions + nightly scored items) match
# a planned lift names its lift (D1-D4 or the lift's name): only a session of THAT lift counts (12-24: a Forge
# session ticked "D3 Deadlift MAX TEST"). Bench before press: "bench press" is D2.
LIFT_IDS = [r"\bd1\b|squat", r"\bd2\b|bench", r"\bd3\b|deadlift|\bdl\b", r"\bd4\b|press"]
PLAN_DONE = {"knee": r"knee night", "bands": r"bands", "grip": r"grip", "swim": r"swim", "bike": r"bike",
             "run": r"\brun", "yoga": r"yoga"}


def _env(key):
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            k, _, v = line.strip().partition("=")
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    return os.environ.get(key)


def _plan_ics():
    import time
    url = _env("GCAL_ICS_URL")
    fresh = os.path.exists(PLAN_ICS) and time.time() - os.path.getmtime(PLAN_ICS) < PLAN_TTL
    if url and not fresh:
        try:
            import urllib.request
            body = urllib.request.urlopen(url, timeout=10).read()
            if body.lstrip().startswith(b"BEGIN:VCALENDAR"):
                open(PLAN_ICS, "wb").write(body)
        except Exception as e:   # offline or the address was reset: keep the last copy
            print("planned: calendar fetch failed, using the cache:", e, file=sys.stderr)
    return open(PLAN_ICS, "rb").read() if os.path.exists(PLAN_ICS) else None


def planned(sessions, days):
    """{date: [{t: title, k: kind, cat, at: 'HH:MM', done: bool}]} from the calendar; [] when it is not set up."""
    import re
    raw = _plan_ics()
    if not raw:
        return {}
    try:
        import icalendar, recurring_ical_events
    except ImportError:
        print("planned: pip install icalendar recurring-ical-events", file=sys.stderr)
        return {}
    today = TODAY()
    cal = icalendar.Calendar.from_ical(raw)
    evs = recurring_ical_events.of(cal).between(today - dt.timedelta(days=PLAN_BACK), today + dt.timedelta(days=PLAN_AHEAD))
    text, lifted = {}, {}   # date -> lowercase text of what was done; date -> names of strength sessions (not grip)
    for s in sessions:
        w = s["workout"] or ""
        text.setdefault(s["date"], []).append(w)
        if s["cat"] == "strength" and w.strip().lower() != "grip":
            lifted.setdefault(s["date"], []).append(w.lower())
    maxed = {}   # date -> workouts with a max test logged by the watch (not the self-reported working maxes)
    lp = os.path.join(EXPORT, "lifts.csv")
    if os.path.exists(lp):
        for r in csv.DictReader(open(lp, encoding="utf-8")):
            if r.get("kind") == "max test" and r.get("source") != "self-reported":
                maxed.setdefault(r["date"], []).append(f'{r.get("workout", "")} {r.get("exercise", "")}'.lower())

    def lift_done(low, k):
        """A planned lift is done only by a session of the same lift; a max test also needs the watch's max-test set."""
        ids = next((p for p in LIFT_IDS if re.search(p, low)), None)
        names = lifted.get(k, [])
        if ids:   # a light or home lift day can be done as a Home A/B session; a max test never
            ok = any(re.search(ids, n) for n in names) or (("light" in low or "home" in low) and any(re.search(r"home [ab]", n) for n in names))
            return ok and (any(re.search(ids, n) for n in maxed.get(k, [])) if "max test" in low else True)
        if "forge" in low:
            return any("forge" in n for n in names)
        m = re.search(r"home ([ab])", low)
        if m:
            return any(f"home {m.group(1)}" in n for n in names)
        return bool(names)
    for r in days:
        text.setdefault(r["d"], []).extend([r["wk"]] + list(r["it"]))
    out = {}
    for e in evs:
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        title = str(e.get("SUMMARY", "")).strip()
        low = title.lower()
        kind = next(((k, c) for k, pat, c in PLAN_KINDS if re.search(pat, low)), None)
        if not kind or kind[0] == "skip":
            continue
        st = e["DTSTART"].dt
        if isinstance(st, dt.datetime):
            st = st.astimezone() if st.tzinfo else st
            d, at = st.date(), st.strftime("%H:%M")
        else:
            d, at = st, ""
        k = d.isoformat()
        did = " | ".join(text.get(k, [])).lower()
        done = lift_done(low, k) if kind[0] == "lift" else bool(re.search(PLAN_DONE[kind[0]], did))
        t = re.sub(r"^[^\w(]+", "", title).strip() or title   # drop the leading emoji
        out.setdefault(k, []).append(dict(t=t, k=kind[0], cat=kind[1], at=at, done=done))
    for v in out.values():
        v.sort(key=lambda x: x["at"])
    return out


def category(s):
    """Filter group of one session: strength / cardio / walk / mobility (user 12-23: no 'other')."""
    t = s["type"]
    return {"strength": "strength", "other": "strength", "cardio": "cardio", "walk": "walk"}.get(t, "mobility")


def sport(s):
    w = (s["workout"] or "").lower()
    return "swim" if "swim" in w else "bike" if "bike" in w else "run" if "run" in w and s["type"] == "cardio" else None


def load():
    days = {r["date"]: r for r in _read("days.csv")}
    sessions = _read("sessions.csv")
    today = TODAY()
    est, tested, old, top, allsets = {}, {}, {}, {}, []   # (lift, date) -> (value, set text); top: (lift, date) -> heaviest work set (w, reps)
    for r in _read("lifts.csv"):
        lift = next((k for k, names in LIFTS.items() if r["exercise"] in names), None)
        w, n = _num(r["weight_lb"]), _num(r["reps"])
        if not lift or not w or not n:
            continue
        key = (lift, r["date"])
        if r["kind"] == "max test":   # the monthly 1RM test on the watch: the real number
            if n >= 1 and w > tested.get(key, (0,))[0]:   # a self-reported max (lifts_manual.csv) counts until the watch tests it
                tested[key] = (round(w), f"{w:g} x {n:g}", "you" if r["source"] == "self-reported" else "watch")
            continue
        if r["kind"] not in ("work", "pyramid", "power") or n > 10 or r["source"].startswith("sheet"):
            continue   # the old Google Sheet may hold someone else's numbers (user 12-23): left out
        if r["kind"] == "work":
            allsets.append((lift, r["date"], w, n))
            # the day's top work set (set 3 on the watch): sets of 3+ reps beat a single, so a max attempt is not a "top set"
            if (n >= 3, w, n) > ((top[key][1] >= 3,) + top[key] if key in top else (False, 0, 0)):
                top[key] = (w, n)
        v = w * 36 / (37 - n) if n > 1 else w   # Brzycki: the more cautious of the common formulas
        if v > est.get(key, (0,))[0]:
            est[key] = (round(v), f"{w:g} x {n:g}")
    grip = [dict(date=r["date"], right=int(r["right"]), left=int(r["left"])) for r in
            csv.DictReader(open(GRIP, encoding="utf-8"))] if os.path.exists(GRIP) else []
    rec = {r["date"]: r for r in csv.DictReader(open(RECOVERY, encoding="utf-8"))} if os.path.exists(RECOVERY) else {}
    for s in sessions:
        for k in ("minutes", "avg_hr", "max_hr", "miles", "sets", "reps", "volume_lb", "top_lb", "z2_min"):
            s[k] = _num(s.get(k))
        z = [_num(v) or 0 for v in (s.get("zones") or "").split("|")] if s.get("zones") else None
        s["zones"] = z
        s["load"] = round(sum((i + 1) * v for i, v in enumerate(z))) if z else 0   # Edwards: minutes x zone number
        s["cat"], s["sport"] = category(s), sport(s)
        if s["cat"] == "strength":   # user 12-23: the zone formula is built for cardio, so strength counts half;
            s["load"] = 0 if not s["sets"] else round(s["load"] / 2)   # no logged sets = the watch was left running
    load_by = {}
    for s in sessions:   # walks are recovery in this plan: they add no training load
        if s["cat"] != "walk":
            load_by[s["date"]] = load_by.get(s["date"], 0) + s["load"]
    # every calendar day from the first record to today, so gaps show as gaps
    first = min([dt.date.fromisoformat(d) for d in days] or [today])
    rows, d, ctl, atl = [], first, 0.0, 0.0
    while d <= max(today, first):
        k = d.isoformat()
        r, rc = days.get(k, {}), rec.get(k, {})
        form = ctl - atl   # form = yesterday's fitness - fatigue
        ld = load_by.get(k, 0)
        ctl += (ld - ctl) / CTL_DAYS
        atl += (ld - atl) / ATL_DAYS
        rows.append(dict(d=k, steps=_num(r.get("steps")), sg=r.get("step_grade", ""), pts=int(_num(r.get("points")) or 0),
                         g=r.get("training_grade", ""), tm=_num(r.get("training_min")) or 0, wm=_num(r.get("walk_min")) or 0,
                         rpm=_num(r.get("bike_rpm")), spm=_num(r.get("run_spm")), it=_items(r.get("scored")), wk=r.get("workouts", ""),
                         load=ld, ctl=round(ctl, 1), atl=round(atl, 1), form=round(form, 1),
                         rhr=_num(rc.get("rhr")) if d < today else None, rhr_today=_num(rc.get("rhr")) if d == today else None, vo2=_num(rc.get("vo2max")), sleep=_num(rc.get("sleep_h"))))
        d += dt.timedelta(days=1)
    lo = (today - dt.timedelta(days=EST_DAYS)).isoformat()
    lifts = {}
    for name in LIFTS:
        e = [dict(d=k[1], v=v[0], set=v[1]) for k, v in sorted(est.items(), key=lambda kv: kv[0][1]) if k[0] == name]
        t = [dict(d=k[1], v=v[0], set=v[1], by=v[2]) for k, v in sorted(tested.items(), key=lambda kv: kv[0][1]) if k[0] == name]
        recent = [x for x in e if x["d"] >= lo]
        tops = [dict(d=k[1], w=v[0], n=v[1]) for k, v in sorted(top.items(), key=lambda kv: kv[0][1]) if k[0] == name]
        last = tops[-1] if tops else None
        # PR = the heaviest top set done for at least as many reps as the last one (so 185 x 5 is held against 5-rep sets)
        prs = [dict(d=d_, w=w_, n=n_) for l_, d_, w_, n_ in allsets if l_ == name and last and n_ >= last["n"]]
        pr = max(prs, key=lambda x: (x["w"], x["n"], x["d"])) if prs else None
        before = [x for x in prs if x["d"] < last["d"]] if last else []
        prev = max((x["w"] for x in before), default=None)
        status = None if not last else "new" if prev is None or last["w"] > prev else "tie" if last["w"] == prev else "below"
        lifts[name] = dict(est=e, tested=t, recent=max(recent, key=lambda x: x["v"]) if recent else None,
                           test=t[-1] if t else None, old=old.get(name), tops=tops, last=last, pr=pr, status=status)
    return rows, sessions, lifts, grip


def _avg(xs):
    xs = [x for x in xs if x]
    return round(sum(xs) / len(xs)) if xs else None


def summary(data=None):
    """Right-now numbers: plan week vs targets, today, streak, steps, grip, race countdown (the widget + the hero)."""
    rows, sessions, lifts_d, grip = data or load()
    today = TODAY()
    by = {r["d"]: r for r in rows}
    a, b, tmin, label, tpts = week_window(today)
    wk = [by[x] for x in by if a.isoformat() <= x <= today.isoformat()]
    pts = sum(r["pts"] for r in wk)
    mins = sum(r["tm"] for r in wk)
    frac = ((today - a).days + 1) / ((b - a).days + 1)
    def pace(v, t):
        if not t: return "rest"
        if v >= t: return "done"
        e = t * frac
        return "ahead" if v >= e * 1.15 else "on track" if v >= e else "behind"
    count = lambda key: sum(1 for r in wk if any(k == key or k.startswith(key + " ") for k in r["it"]))
    streak, d = 0, today
    if not by.get(d.isoformat(), {}).get("pts"):
        d -= dt.timedelta(days=1)   # today isn't over yet: count from yesterday
    while by.get(d.isoformat(), {}).get("pts"):
        streak += 1; d -= dt.timedelta(days=1)
    last7 = [by.get((today - dt.timedelta(days=i)).isoformat(), {}) for i in range(6, -1, -1)]
    st7 = [r["steps"] for r in last7 if r.get("steps") is not None]
    t = by.get(today.isoformat(), {})
    z2wk = sum(s["z2_min"] or 0 for s in sessions if a.isoformat() <= s["date"] <= today.isoformat() and s["type"] == "cardio")
    g = grip[-1] if grip else None
    best = lambda col: max((x[col] for x in grip[:-1]), default=0)
    # day score (user 12-24): training points + step points against a daily target; today uses the live Garmin steps
    import importlib, day_score as ds
    importlib.reload(ds)   # the phone server keeps modules loaded: pick up rule changes without a restart
    live = live_steps(today)
    def sc(r, day):
        st = r.get("steps")
        if day == today and ok_live(live):
            st = max(st or 0, live["steps"])
        x = dict(d=day.isoformat(), pts=r.get("pts", 0), g=r.get("g", ""), steps=st, target=ds.day_target(day, label), **ds.score(r.get("pts", 0), st))
        x["dg"] = ds.day_grade(x["score"], x["target"])   # day grade (rebalance 12-24): score vs target
        return x
    wdays = [sc(by.get((a + dt.timedelta(days=i)).isoformat(), {}), a + dt.timedelta(days=i)) for i in range((today - a).days + 1)]
    s_tgt, s_str = ds.week_target(a, b, label)
    s_now = sum(x["score"] for x in wdays)
    s_exp = sum(x["target"] for x in wdays[:-1]) + (wdays[-1]["target"] if wdays else 0) * min(1, max(0, (dt.datetime.now().hour - 6) / 16))
    built = os.path.getmtime(os.path.join(EXPORT, "days.csv")) if os.path.exists(os.path.join(EXPORT, "days.csv")) else 0
    return dict(
        built=dt.datetime.fromtimestamp(built).strftime("%a %H:%M") if built else "",
        today=today.isoformat(), race_days=(RACE - today).days, race=RACE.isoformat(),
        week=dict(label=label, start=a.isoformat(), end=b.isoformat(), day=(today - a).days + 1, days=(b - a).days + 1,
                  pts=pts, pts_target=tpts, pts_pace=pace(pts, tpts), min=round(mins), min_target=tmin, min_pace=pace(mins, tmin),
                  expect_pts=round(tpts * frac, 1), expect_min=round(tmin * frac),
                  grip=count("Grip"), bands=count("Bands"), knee=count("Knee night"), forge=count("Forge"), z2=round(z2wk),
                  daily=[dict(d=r["d"], pts=r["pts"], g=r["g"]) for r in wk],
                  score=s_now, score_target=s_tgt, score_stretch=s_str, score_expect=round(s_exp, 1),
                  score_pace=("rest" if not s_tgt else "stretch" if s_now >= s_str else "done" if s_now >= s_tgt else "ahead" if s_now >= s_exp * 1.15 and s_exp else "on track" if s_now >= s_exp else "behind"),
                  days_hit=sum(1 for x in wdays if x["target"] and x["score"] >= x["target"]), days_so_far=len(wdays), scores=wdays),
        day=dict(pts=t.get("pts", 0), grade=t.get("g", ""), steps=wdays[-1]["steps"] if wdays else t.get("steps"), mins=t.get("tm", 0), workouts=t.get("wk", ""),
                 **{k: wdays[-1][k] for k in ("tp", "sp", "score", "target", "dg")} if wdays else {}),
        streak=streak, steps7=round(sum(st7) / len(st7)) if st7 else None, steps7_hit=sum(1 for v in st7 if v >= STEP_GOAL),
        pts7=[dict(d=r.get("d", ""), pts=r.get("pts", 0)) for r in last7],
        grip=dict(date=g["date"], right=g["right"], left=g["left"], right_pr=bool(best("right") and g["right"] > best("right")),
                  left_pr=bool(best("left") and g["left"] > best("left")),
                  right_chg=g["right"] - grip[-2]["right"] if len(grip) > 1 else None,
                  left_chg=g["left"] - grip[-2]["left"] if len(grip) > 1 else None) if g else None,
        lifts={k: dict(tested=v["test"]["v"] if v["test"] else None, est=v["recent"]["v"] if v["recent"] else None) for k, v in lifts_d.items()},
        engine=dict(z2_target=round(tmin / 2), rhr7=_avg([r["rhr"] for r in rows[-7:]]), rhr28=_avg([r["rhr"] for r in rows[-35:-7]]),
                    vo2=next((r["vo2"] for r in reversed(rows) if r["vo2"]), None), form=rows[-1]["form"] if rows else 0,
                    ctl=rows[-1]["ctl"] if rows else 0),
        month=month_days(today, by, sessions, rows),
        steps_now=live,
    )


LIVE = os.path.join(ROOT, "data", "live_steps.json")
ok_live = lambda v: isinstance(v, dict) and v.get("steps") is not None


def live_steps(today, max_age=90):
    """Today's steps from Garmin Connect, as the watch last synced them (user 12-24: the widget shows minutes to 10k/15k
    like the watch). Cached 90 s in data/live_steps.json, so phone refreshes don't hammer Garmin. None if offline.
    12-26 fix: a 10-min cache froze a read taken mid-sync (2,842 while Garmin had 7,526); 'at' = Garmin's last sync time,
    and a lower same-day read never replaces a higher one (steps only go up within a day)."""
    import time
    try:
        c = json.load(open(LIVE, encoding="utf-8"))
        if c.get("d") == today.isoformat() and time.time() - c.get("t", 0) < max_age:
            return c.get("v")
    except Exception:
        c = {}
    v = None
    try:
        import sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:   # phone_server loads this file by path, so scripts/ is not on sys.path
            sys.path.insert(0, here)
        import garmin_sync
        summ = garmin_sync.client().get_user_summary(today.isoformat()) or {}
        st = int(summ.get("totalSteps") or 0)
        synced = str(summ.get("wellnessEndTimeLocal") or "")[11:16] or dt.datetime.now().strftime("%H:%M")
        prev = c.get("v") if c.get("d") == today.isoformat() and ok_live(c.get("v")) else None
        v = prev if prev and prev["steps"] > st else dict(steps=st, at=synced)
    except Exception:
        v = c.get("v") if c.get("d") == today.isoformat() else None   # Garmin unreachable: keep today's last value
    try:
        json.dump(dict(d=today.isoformat(), t=time.time(), v=v), open(LIVE, "w", encoding="utf-8"))
    except Exception:
        pass
    return v


def _short(t, n=32):
    """Cut a calendar title at a word, before an open bracket that would be left unclosed."""
    if len(t) <= n:
        return t
    t = t[:n].rsplit(" ", 1)[0]
    return t.split(" (")[0] if "(" in t and ")" not in t.split("(")[-1] else t


def _events(a, b):
    """Every calendar event from a to b (dates, end excluded): [(iso date, 'HH:MM' or '', title, kind or None)]."""
    import re
    raw = _plan_ics()
    if not raw:
        return []
    import icalendar, recurring_ical_events
    out = []
    for e in recurring_ical_events.of(icalendar.Calendar.from_ical(raw)).between(a, b):
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        title = str(e.get("SUMMARY", "")).strip()
        kind = next((k for k, pat, c in PLAN_KINDS if re.search(pat, title.lower())), None)
        st = e["DTSTART"].dt
        if isinstance(st, dt.datetime):
            st = st.astimezone() if st.tzinfo else st
            d, at = st.date(), st.strftime("%H:%M")
        else:
            d, at = st, ""
        if a <= d < b:
            out.append((d.isoformat(), at, re.sub(r"^[^\w(]+", "", title).strip() or title, kind))
    return sorted(out, key=lambda x: (x[0], x[1]))


def month_json(m=None):
    """The Month widget (user 12-23): one month of training + the personal calendar, for /ironman/month.json?m=YYYY-MM.
    Per day: points, what was done (watch sessions, walks out), planned workouts (time, done) and other events."""
    data = load()
    rows, sessions, _, _ = data
    s = summary(data)
    today = TODAY()
    try:
        first = dt.date.fromisoformat((m or "") + "-01")
    except ValueError:
        first = today.replace(day=1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    by = {r["d"]: r for r in rows}
    try:
        plan, ev = planned(sessions, rows), _events(first, nxt)
    except Exception as e:   # the calendar is extra: the training marks still go out
        print("month: calendar failed:", e, file=sys.stderr)
        plan, ev = {}, []
    done = {}
    for x in sessions:
        if first.isoformat() <= x["date"] < nxt.isoformat() and x["cat"] != "walk":
            done.setdefault(x["date"], []).append((x["workout"] or x["type"]).strip()[:40])
    other = {}
    for d, at, t, kind in ev:
        if kind is None or kind == "skip":   # workouts come from the plan, with their done mark
            other.setdefault(d, []).append(dict(t=t[:60], at=at))
    days, d = [], first
    while d < nxt:
        k = d.isoformat()
        pts, ss, pl, oo = by.get(k, {}).get("pts", 0), done.get(k, [])[:6], plan.get(k, [])[:6], other.get(k, [])[:6]
        if pts or ss or pl or oo:
            days.append(dict(d=k, pts=pts, s=ss, p=[dict(t=x["t"][:60], at=x["at"], ok=x["done"]) for x in pl], e=oo))
        d += dt.timedelta(days=1)
    trained = sum(1 for x in days if x["pts"] or x["s"])
    return dict(month=first.isoformat()[:7], start=first.isoformat(), days=(nxt - first).days, today=today.isoformat(),
                trained=trained, streak=s["streak"], pts=s["week"]["pts"], pts_target=s["week"]["pts_target"], items=days)


def month_days(today, by, sessions, rows):
    """This month for the phone widget's calendar (user 12-23): per day with anything on it, the points, what was
    done (watch sessions, walks left out) and what Google Calendar planned (title, time, done)."""
    first = today.replace(day=1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    try:
        plan = planned(sessions, rows)
    except Exception as e:   # the calendar is extra: never let it break the widget feed
        print("month: plan failed:", e, file=sys.stderr)
        plan = {}
    done = {}
    for s in sessions:
        if first.isoformat() <= s["date"] < nxt.isoformat() and s["cat"] != "walk":
            done.setdefault(s["date"], []).append((s["workout"] or s["type"]).strip()[:24])
    out = []
    d = first
    while d < nxt:
        k = d.isoformat()
        pts, ss, pl = by.get(k, {}).get("pts", 0), done.get(k, [])[:4], plan.get(k, [])[:4]
        if pts or ss or pl:
            out.append(dict(d=k, pts=pts, s=ss, p=[dict(t=_short(x["t"]), at=x["at"], ok=x["done"]) for x in pl]))
        d += dt.timedelta(days=1)
    return dict(start=first.isoformat(), days=(nxt - first).days, today=today.isoformat(), items=out)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Iron Coach</title><meta name="theme-color" content="#0b0b0b"><style>
:root{color-scheme:dark;--bg:#0b0b0b;--panel:#191919;--panel2:#222;--line:rgba(255,255,255,.10);--fg:#efefef;--mute:#9c9c9c;--grid:#303030;--axis:#474747;
--acc:#39ff6a;--good:#0aac23;--goodt:#53c556;--warn:#fbb315;--serious:#f18a59;--bad:#dc3c3d;
--c1:#338ced;--c2:#e76624;--c3:#00a888;--c4:#d28e05;--c5:#e24d8b;--c6:#0aac23;--c7:#9887ef;--c8:#eb6263}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.4 "Segoe UI",system-ui,sans-serif}
.wrap{max-width:1200px;margin:0 auto;padding:18px}
header{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:12px}
h1{font-size:20px;margin:0;font-weight:700;letter-spacing:.06em;color:var(--acc)}h1 small{color:var(--mute);font-weight:400;font-size:12px;letter-spacing:0;margin-left:8px}
.ctrl{display:flex;gap:8px;flex-wrap:wrap}select{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font:inherit}
select:focus-visible,button:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.hero{display:grid;grid-template-columns:auto 1fr;gap:16px;background:linear-gradient(135deg,#0f1f12,#191919 60%);border:1px solid #1f3a24;border-radius:16px;padding:16px;margin-bottom:12px;align-items:center}
.ring{position:relative;width:150px;height:150px}.ring svg{width:150px;height:150px}.ring .c{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.ring .big{font-size:38px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1}.ring .of{color:var(--mute);font-size:13px}
.hk{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.05em}.hv{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}.hs{color:var(--mute);font-size:12px;margin-top:3px}
.hgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.pbar{height:8px;background:var(--grid);border-radius:4px;position:relative;margin-top:6px}.pbar i{position:absolute;left:0;top:0;bottom:0;border-radius:4px}
.pbar b{position:absolute;top:-3px;width:2px;height:14px;background:var(--fg);opacity:.7}
.badge{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;border:1px solid currentColor}
.ok{color:var(--goodt)}.warnc{color:var(--warn)}.badc{color:var(--serious)}.mute{color:var(--mute)}
.quads{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr));gap:12px;margin-bottom:12px}
.qcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.qcard h2{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.08em;margin:0 0 8px;font-weight:600;display:flex;justify-content:space-between}
.quad{display:grid;grid-template-columns:repeat(4,1fr);gap:0}.cell{padding:4px 10px 4px 10px;border-left:1px solid var(--grid);min-width:0}.cell:first-child{border-left:0;padding-left:0}
.cell .k{color:var(--mute);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cell .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap;margin-top:2px}
.cell .v small{font-size:13px;color:var(--mute);font-weight:400}.cell .d{color:var(--mute);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dots{display:flex;gap:3px;margin-top:5px;flex-wrap:wrap}.dots i{width:11px;height:11px;border-radius:50%;border:2px solid var(--axis)}.dots i.on{background:var(--acc);border-color:var(--acc)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));gap:12px;margin-bottom:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px;position:relative;min-width:0}
.card h2{font-size:15px;margin:0 0 2px;font-weight:600}.card .sub{color:var(--mute);font-size:12px;margin:0 0 8px}
.chart{position:relative;min-height:200px}svg{display:block;width:100%;overflow:visible}
.ax text{fill:var(--mute);font-size:11px}.ax line{stroke:var(--grid)}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--mute);margin:0 0 6px}.legend span{display:inline-flex;align-items:center;gap:5px}.legend i{width:10px;height:10px;border-radius:3px;display:inline-block}
.tip{position:absolute;pointer-events:none;background:#262626;border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:12px;white-space:nowrap;box-shadow:0 6px 18px #000a;display:none;z-index:5}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:10px}.panel{background:var(--panel2);border-radius:10px;padding:10px;position:relative}
.panel .pk{display:flex;justify-content:space-between;align-items:baseline}.panel .pk b{font-size:20px;font-variant-numeric:tabular-nums}.panel .pk span{color:var(--mute);font-size:12px}
.cal{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:14px}.calhead{display:flex;align-items:center;gap:8px;margin-bottom:8px}.calhead b{flex:1;font-size:16px}
.calhead button{background:var(--panel2);color:var(--fg);border:1px solid var(--line);border-radius:8px;width:34px;height:34px;cursor:pointer;font-size:16px}
.cgrid{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}.cgrid .wd{color:var(--mute);font-size:11px;text-align:center;padding-bottom:2px}
.day{background:var(--panel2);border:1px solid transparent;border-radius:8px;min-height:58px;padding:5px 6px;cursor:pointer;display:flex;flex-direction:column;gap:3px;color:var(--fg);font:inherit;text-align:left}
.day.out{opacity:.25;cursor:default}.day.today{border-color:var(--acc)}.day.sel{background:#16301d;border-color:#2c6b3a}.day .n{font-size:12px;color:var(--mute);display:flex;justify-content:space-between}
.day .n b{color:var(--fg);font-weight:600}.day .pd{display:flex;gap:3px;flex-wrap:wrap}.day .pd i{width:8px;height:8px;border-radius:50%}
.detail{background:var(--panel2);border-radius:10px;padding:12px;min-height:200px}.detail h3{margin:0 0 4px;font-size:15px}.detail .row{display:grid;grid-template-columns:10px 1fr auto;gap:8px;align-items:baseline;padding:7px 0;border-bottom:1px solid var(--grid)}
.detail .row i{width:10px;height:10px;border-radius:3px;display:inline-block}.detail .row .m{color:var(--mute);font-size:12px}
.day .pd i.pl{background:transparent!important;border:1.5px solid;opacity:.45}.day.fut{background:transparent;border:1px dashed var(--line)}
.day .ok{color:var(--acc);font-weight:700}.day .miss{color:#e5534b;font-weight:600;font-size:11px}
.detail .row.pl{opacity:.55}.detail .row.pl i{background:transparent!important;border:1.5px solid}.detail .st{font-size:12px}.detail .st.ok{color:var(--acc)}.detail .st.miss{color:#e5534b}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);white-space:nowrap}
th{color:var(--mute);font-weight:500;font-size:12px}td.n,th.n{text-align:right}.tbox{max-height:60vh;overflow:auto;border-radius:8px}.tbox th{position:sticky;top:0;background:var(--panel);z-index:1}
.tag{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px}.empty{color:var(--mute);padding:30px 0;text-align:center}
.foot{color:var(--mute);font-size:12px;margin-top:10px}details summary{cursor:pointer;color:var(--mute)}
@media (max-width:760px){.cal{grid-template-columns:1fr}}
@media (max-width:600px){.wrap{padding:10px}.hero{grid-template-columns:1fr;justify-items:center;text-align:center}.hero .hgrid{width:100%;text-align:left}
.quad{grid-template-columns:1fr 1fr;row-gap:10px}.cell:nth-child(3){border-left:0;padding-left:0}.cell .v{font-size:20px}.chart{min-height:170px}h1{font-size:18px}.day{min-height:48px;padding:4px}}
</style></head><body><div class="wrap" id="drop">
<header><h1>IRON COACH<small id="hsub"></small></h1>
<div class="ctrl"><select id="range" aria-label="Date range"><option value="week">This plan week</option><option value="phase">Plan phase</option><option value="restart" selected>Since restart 12-10</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="all">All</option></select>
<select id="type" aria-label="Session type"><option value="all">All training</option><option value="strength">Strength</option><option value="cardio">Cardio (bike, run, swim)</option><option value="walk">Walks</option><option value="mobility">Mobility (yoga, bands, knee)</option></select></div></header>
<section class="hero" id="hero"></section>
<div class="quads">
<div class="qcard"><h2><span id="rlab">Range</span></h2><div class="quad" id="qrange"></div></div>
<div class="qcard"><h2><span>Strength · 1-rep max</span><span id="qsnote" style="text-transform:none;letter-spacing:0;font-weight:400"></span></h2><div class="quad" id="qstr"></div></div>
<div class="qcard"><h2><span>Engine</span></h2><div class="quad" id="qeng"></div></div>
<div class="qcard"><h2><span>Habits · this week</span></h2><div class="quad" id="qhab"></div></div>
</div>
<div class="card" style="margin-bottom:12px"><h2>Workout calendar</h2><p class="sub">Solid = done · hollow = planned (Google Calendar) · ✓ all planned done · ✕ missed · the number is the day's points · tap a day</p>
<div class="legend" id="lcal"></div><div class="cal"><div><div class="calhead"><button id="prev" aria-label="Previous month">‹</button><b id="mlab"></b><button id="next" aria-label="Next month">›</button></div><div class="cgrid" id="cgrid"></div></div><div class="detail" id="detail"></div></div></div>
<div class="grid2">
<div class="card"><h2>Points per day</h2><p class="sub">Bars by grade · dashed = daily share of the week target</p><div class="chart" id="cpts"></div></div>
<div class="card"><h2>Minutes by type</h2><p class="sub">Every session's minutes, stacked per day</p><div class="legend" id="lmin"></div><div class="chart" id="cmin"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Fitness, fatigue and form</h2><p class="sub">Training load from heart-rate zones (walks left out, strength at half) · fitness = 6-week average, fatigue = 1-week · form = fitness − fatigue</p><div class="legend"><span><i style="background:var(--c1)"></i>Fitness</span><span><i style="background:var(--c2)"></i>Fatigue</span><span><i style="background:var(--c3)"></i>Form</span></div><div class="chart" id="cload"></div></div>
<div class="card"><h2>Easy vs hard, by week</h2><p class="sub">Cardio minutes by heart-rate zone · base training aims for about 80% easy</p><div class="legend"><span><i style="background:var(--c3)"></i>Easy (Z1–2)</span><span><i style="background:var(--c4)"></i>Moderate (Z3)</span><span><i style="background:var(--c2)"></i>Hard (Z4–5)</span></div><div class="chart" id="czmix"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Hours by sport, by week</h2><p class="sub">Swim · bike · run · strength · mobility (walks left out)</p><div class="legend" id="lsport"></div><div class="chart" id="csport"></div></div>
<div class="card"><h2>Resting heart rate</h2><p class="sub">Beats per minute, the watch's daily low (mostly while asleep) · today is left out until tonight's sleep · watch the 7-day average, not one day</p><div class="chart" id="crhr"></div></div>
</div>
<div class="card" style="margin-bottom:12px"><h2>Strength trend</h2><p class="sub">Colored = estimated 1-rep max · gray = top work set (set 3) · dashed = top-set PR · ◆ = tested max · last 12 months · hover a point</p><div class="panels" id="pstr"></div></div>
<div class="grid2">
<div class="card"><h2>Steps</h2><p class="sub">Daily steps · dashed = 10k goal</p><div class="chart" id="csteps"></div></div>
<div class="card"><h2>Grip strength</h2><p class="sub">Weekly high score per hand · lb</p><div class="legend"><span><i style="background:var(--c1)"></i>Right</span><span><i style="background:var(--c2)"></i>Left</span></div><div class="chart" id="cgrip"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Hang + wall sit</h2><p class="sub" id="hsubh">Longest hold per day · seconds</p><div class="legend"><span><i style="background:var(--c3)"></i>Rope hang</span><span><i style="background:var(--c4)"></i>Wall sit</span></div><div class="chart" id="chold"></div></div>
<div class="card"><h2>Forge moves <small id="nmov" style="color:var(--mute);font-weight:400"></small></h2><p class="sub">Last session's best set vs your best ever · 🏆 = PR that day · reps = last 4 weeks</p><div class="tbox"><table id="mov"></table></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Bike cadence</h2><p class="sub">Average rpm per ride · dashed = 80 target</p><div class="chart" id="crpm"></div></div>
<div class="card"><h2>Run cadence</h2><p class="sub">Steps per minute on runs the watch saved as a run (outdoor or treadmill) · 170+ = shorter, softer strides</p><div class="chart" id="cspm"></div></div>
</div>
<div class="card"><h2>Sessions <small id="nses" style="color:var(--mute);font-weight:400"></small></h2><p class="sub">Newest first</p><div class="tbox"><table id="ses"></table></div></div>
<details class="foot"><summary>How the numbers are worked out</summary><p>Points and grades are the nightly report's. Pace compares the week so far with a straight line to the target. Zone 2 = HR 113-132; the weekly Zone 2 target is half the week's training-minute target. Load per session = minutes in each zone × the zone number (Edwards); strength counts half, and a strength session with no logged sets counts nothing (the watch was left running); fitness and fatigue are 42- and 7-day weighted averages of daily load, form is yesterday's fitness minus fatigue (below −10 = building, above +5 = fresh). 1-rep max: a tested max from the watch wins; otherwise the best Brzycki estimate (weight × 36 ÷ (37 − reps), sets of 10 or fewer) from the last 6 weeks. The old Google Sheet is left out: it may hold someone else's numbers.</p></details>
<p class="foot" id="gen"></p></div>
<script>
const D = __DATA__, S = __SUMMARY__, GEN = "__GEN__";
const $ = s => document.querySelector(s), esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const CATS = {strength: ["Strength", "var(--c1)"], cardio: ["Cardio", "var(--c2)"], mobility: ["Mobility", "var(--c3)"], walk: ["Walks", "var(--c5)"]};
const SPORTS = {swim: ["Swim", "var(--c7)"], bike: ["Bike", "var(--c4)"], run: ["Run", "var(--c2)"], strength: ["Strength", "var(--c1)"], mobility: ["Mobility", "var(--c3)"]};
const LIFTC = {"Front squat": "var(--c1)", "Bench": "var(--c2)", "Deadlift": "var(--c3)", "Press": "var(--c4)"};
const GRADEC = g => ({"A+++": "#5fd16f", "A++": "#4fc861", "A+": "#3fbf52", "A": "#22a63a", "B": "#1a8a2e", "C": "#1d6b2a"}[g] || "#3a4a3d");
const PACE = {stretch: ["★ stretch hit", "ok"], done: ["✓ target hit", "ok"], ahead: ["▲ ahead", "ok"], "on track": ["● on track", "ok"], behind: ["▼ behind", "badc"], rest: ["rest week", "mute"]};
const hm = m => m >= 60 ? `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, "0")}m` : `${Math.round(m)}m`;
const md = d => new Date(d + "T12:00").toLocaleDateString("en-US", {month: "short", day: "numeric"});
const wd = d => new Date(d + "T12:00").toLocaleDateString("en-US", {weekday: "short"});
const addDays = (d, n) => { const x = new Date(d + "T12:00"); x.setDate(x.getDate() + n); return x.toISOString().slice(0, 10); };
const monday = d => addDays(d, -((new Date(d + "T12:00").getDay() + 6) % 7));
function el(tag, a, txt) { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in a) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; }
function tipper(box) { let t = box.querySelector(":scope > .tip"); if (!t) { t = document.createElement("div"); t.className = "tip"; box.appendChild(t); } return t; }
function showTip(box, tip, x, y, html) { tip.innerHTML = html; tip.style.display = "block"; const w = tip.offsetWidth, bw = box.clientWidth;
  tip.style.left = Math.max(0, Math.min(bw - w, x - w / 2)) + "px"; tip.style.top = Math.max(0, y - tip.offsetHeight - 10) + "px"; }
function niceTicks(lo, hi, n = 4) { const span = hi - lo || 1, s0 = span / n, mag = 10 ** Math.floor(Math.log10(s0)), st = [1, 2, 5, 10].map(m => m * mag).find(s => s >= s0);
  const o = []; for (let v = Math.ceil(lo / st) * st; v <= hi + 1e-9; v += st) o.push(+v.toFixed(6)); return o; }
function frame(box, lo, hi, fmt, aria, H = 200) {
  const W = box.clientWidth, m = {l: 40, r: 14, t: 10, b: 22}, tk = niceTicks(lo, hi), y0 = Math.min(lo, tk[0]), y1 = Math.max(hi, tk[tk.length - 1]);
  const y = v => m.t + (H - m.t - m.b) * (1 - (v - y0) / (y1 - y0 || 1)), svg = el("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": aria});
  box.appendChild(svg); const g = el("g", {class: "ax"}); svg.appendChild(g);
  tk.forEach(v => { g.appendChild(el("line", {x1: m.l, x2: W - m.r, y1: y(v), y2: y(v)})); g.appendChild(el("text", {x: m.l - 6, y: y(v) + 4, "text-anchor": "end"}, fmt(v))); });
  return {svg, W, H, m, y, y0};
}
function xlabels(f, keys, xc, fmt) {   // labels at least 64 px apart, never overlapping
  let last = -1e9; keys.forEach((k, i) => { const x = xc(i); if (x - last >= 64 && x <= f.W - 20) { f.svg.appendChild(el("text", {x, y: f.H - 5, "text-anchor": "middle", fill: "var(--mute)", "font-size": 11}, fmt(k))); last = x; } });
}
// bars: one bar per item (a day or a week), stacked segments with a 2px surface gap
function bars(box, items, stacks, opt) {
  box.innerHTML = ""; if (!items.length || !items.some(it => stacks.some(s => s.get(it)))) { box.innerHTML = `<div class="empty">${opt.empty || "Nothing in this range."}</div>`; return; }
  const tot = it => stacks.reduce((a, s) => a + (s.get(it) || 0), 0), mx = Math.max(opt.ref || 0, ...items.map(tot), opt.max || 1);
  const f = frame(box, 0, mx, opt.fmt || (v => v), opt.aria), step = (f.W - f.m.l - f.m.r) / items.length, bw = Math.max(2, Math.min(opt.bw || 22, step - 3)), tip = tipper(box);
  const xc = i => f.m.l + step * i + step / 2;
  f.svg.appendChild(el("line", {x1: f.m.l, x2: f.W - f.m.r, y1: f.y(0), y2: f.y(0), stroke: "var(--axis)"}));
  if (opt.ref) f.svg.appendChild(el("line", {x1: f.m.l, x2: f.W - f.m.r, y1: f.y(opt.ref), y2: f.y(opt.ref), stroke: "var(--fg)", "stroke-dasharray": "4 4", opacity: .45}));
  items.forEach((it, i) => { let base = 0; const g = el("g", {}); f.svg.appendChild(g);
    stacks.forEach(s => { const v = s.get(it) || 0; if (!v) return; const top = f.y(base + v), bot = f.y(base);
      g.appendChild(el("rect", {x: xc(i) - bw / 2, y: top, width: bw, height: Math.max(1, bot - top - (base ? 2 : 0)), rx: Math.min(3, bw / 3), fill: s.color(it)})); base += v; });
    const hit = el("rect", {x: f.m.l + step * i, y: f.m.t, width: step, height: f.H - f.m.t - f.m.b, fill: "transparent"}); f.svg.appendChild(hit);
    hit.addEventListener("pointerenter", () => { g.setAttribute("opacity", .75); const b = f.svg.getBoundingClientRect(); showTip(box, tip, xc(i) * b.width / f.W, f.y(tot(it)) * b.height / f.H, opt.tip(it)); });
    hit.addEventListener("pointerleave", () => { g.setAttribute("opacity", 1); tip.style.display = "none"; }); });
  xlabels(f, items.map(it => it.d), xc, opt.xfmt || md);
}
// lines on a time axis; hover snaps to the nearest date with data
function lines(box, series, opt) {
  box.innerHTML = ""; const all = series.flatMap(s => s.pts); if (!all.length) { box.innerHTML = `<div class="empty">${opt.empty || "No data in this range."}</div>`; return; }
  const ds = [...new Set(all.map(p => p.d))].sort(), lo0 = opt.from && opt.from > "2000" ? opt.from : ds[0], t0 = +new Date(lo0), t1 = Math.max(+new Date(ds[ds.length - 1]), t0 + 864e5);
  const vs = all.map(p => p.v).concat(opt.ref != null ? [opt.ref] : []), lo = Math.min(...vs), hi = Math.max(...vs), pad = (hi - lo) * .15 || 5;
  const f = frame(box, opt.zero ? Math.min(0, lo - pad) : lo - pad, hi + pad, v => v, opt.aria, opt.H || 200), x = d => f.m.l + (f.W - f.m.l - f.m.r - (opt.endLabel ? 46 : 0)) * (new Date(d) - t0) / (t1 - t0);
  if (opt.ref != null) f.svg.appendChild(el("line", {x1: f.m.l, x2: f.W - f.m.r, y1: f.y(opt.ref), y2: f.y(opt.ref), stroke: "var(--fg)", "stroke-dasharray": "4 4", opacity: .45}));
  series.forEach(s => { if (!s.pts.length) return; const d = s.pts.map((p, k) => (k ? "L" : "M") + x(p.d).toFixed(1) + "," + f.y(p.v).toFixed(1)).join("");
    if (!s.dotsOnly) f.svg.appendChild(el("path", {d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round"}));
    if (s.pts.length < 60 || s.dotsOnly) s.pts.forEach(p => f.svg.appendChild(s.diamond ? el("rect", {x: x(p.d) - 6, y: f.y(p.v) - 6, width: 12, height: 12, transform: `rotate(45 ${x(p.d)} ${f.y(p.v)})`, fill: s.color, stroke: "var(--panel2)", "stroke-width": 2})
      : el("circle", {cx: x(p.d), cy: f.y(p.v), r: 4, fill: s.color, stroke: "var(--panel)", "stroke-width": 2})));
    const l = s.pts[s.pts.length - 1]; if (opt.endLabel) f.svg.appendChild(el("text", {x: x(l.d) + 8, y: f.y(l.v) + 4, fill: "var(--fg)", "font-size": 11}, `${opt.short ? "" : s.name + " "}${l.v}`)); });
  const span = t1 - t0, fmt = span > 3e10 ? (d => new Date(d + "T12:00").toLocaleDateString("en-US", {month: "short", year: "2-digit"})) : md;
  const ticks = []; for (let i = 0; i <= 5; i++) ticks.push(new Date(t0 + span * i / 5).toISOString().slice(0, 10));
  xlabels(f, ticks, i => x(ticks[i]), fmt);
  const cross = el("line", {y1: f.m.t, y2: f.H - f.m.b, stroke: "var(--mute)", "stroke-dasharray": "3 3", opacity: 0}); f.svg.appendChild(cross);
  const tip = tipper(box);
  f.svg.addEventListener("pointermove", e => { const r = f.svg.getBoundingClientRect(), mx = (e.clientX - r.left) * f.W / r.width;
    const d = ds.reduce((a, b) => Math.abs(x(b) - mx) < Math.abs(x(a) - mx) ? b : a); cross.setAttribute("x1", x(d)); cross.setAttribute("x2", x(d)); cross.setAttribute("opacity", .6);
    const rows = series.map(s => { const p = s.pts.find(p => p.d === d); return p ? `<span class="tag" style="background:${s.color}"></span>${esc(s.name)} <b>${p.v}</b>${p.info ? " · " + esc(p.info) : ""}` : ""; }).filter(Boolean);
    showTip(box, tip, x(d) * r.width / f.W, 16, `<b>${wd(d)} ${md(d)} ${d.slice(0, 4)}</b><br>` + rows.join("<br>")); });
  f.svg.addEventListener("pointerleave", () => { tip.style.display = "none"; cross.setAttribute("opacity", 0); });
}

function hero() {
  // the ring = the week's day score (training + steps, user 12-24) vs the sum of the daily targets; the tick = where to be by now
  const w = S.week, p = w.score_target ? Math.min(1, w.score / w.score_target) : 0, ex = w.score_target ? Math.min(1, w.score_expect / w.score_target) : 0;
  const R = 62, C = 2 * Math.PI * R, pc = PACE[w.score_pace] || PACE[w.pts_pace] || ["", "mute"], mc = PACE[w.min_pace] || ["", "mute"], t = S.day;
  const tp = t.target ? Math.min(1, (t.tp || 0) / Math.max(t.target, t.score)) * 100 : 0, ta = t.target ? Math.min(1, t.score / Math.max(t.target, t.score)) * 100 : 0;
  const tick = a => { const ang = a * 2 * Math.PI - Math.PI / 2; return `<line x1="${75 + 54 * Math.cos(ang)}" y1="${75 + 54 * Math.sin(ang)}" x2="${75 + 71 * Math.cos(ang)}" y2="${75 + 71 * Math.sin(ang)}" stroke="#efefef" stroke-width="2" opacity=".7"/>`; };
  const mp = w.min_target ? Math.min(1, w.min / w.min_target) * 100 : 0, me = w.min_target ? Math.min(1, w.expect_min / w.min_target) * 100 : 0, st = S.day.steps;
  $("#hero").innerHTML = `<div class="ring" title="Week day score vs target; the tick is where you should be by now">
    <svg viewBox="0 0 150 150"><circle cx="75" cy="75" r="${R}" fill="none" stroke="#303030" stroke-width="12"/>
    <circle cx="75" cy="75" r="${R}" fill="none" stroke="var(--acc)" stroke-width="12" stroke-linecap="round" stroke-dasharray="${C * p} ${C}" transform="rotate(-90 75 75)"/>${w.score_target ? tick(ex) : ""}</svg>
    <div class="c"><div class="big">${w.score}</div><div class="of">of ${w.score_target} · week</div></div></div>
    <div class="hgrid">
     <div><div class="hk">${esc(w.label)} · day ${w.day}/${w.days}</div><div class="hv"><span class="badge ${pc[1]}">${pc[0]}</span></div><div class="hs">${w.days_hit} of ${w.days_so_far} days hit · stretch ${w.score_stretch} · ${w.pts}/${w.pts_target} training pts</div></div>
     <div><div class="hk">Training</div><div class="hv">${hm(w.min)} <small class="mute" style="font-size:13px">/ ${hm(w.min_target)}</small></div><div class="pbar"><i style="width:${mp}%;background:var(--c1)"></i>${w.min_target ? `<b style="left:${me}%"></b>` : ""}</div><div class="hs ${mc[1]}">${mc[0]}</div></div>
     <div><div class="hk">Today</div><div class="hv">${t.score ?? t.pts} <small class="mute" style="font-size:13px">/ ${t.target ?? ""} · ${t.score >= t.target ? "day hit" : (t.target - t.score) + " to go"}</small></div><div class="pbar"><i style="width:${ta}%;background:#8fdda6"></i><i style="width:${tp}%;background:var(--acc);position:absolute;left:0;top:0"></i></div><div class="hs">${t.tp ?? t.pts} training + ${t.sp ?? 0} steps · ${st == null ? "steps sync tonight" : Math.round(st).toLocaleString() + " steps"}</div></div>
     <div><div class="hk">Streak</div><div class="hv">${S.streak} day${S.streak === 1 ? "" : "s"}</div><div class="hs">in a row with points</div></div>
     <div><div class="hk">Race day</div><div class="hv">${S.race_days} days</div><div class="hs">70.3 · ${md(S.race)} ${S.race.slice(0, 4)} · ${Math.floor(S.race_days / 7)} weeks</div></div>
    </div>`;
}
const cell = (k, v, d, extra) => `<div class="cell"><div class="k">${k}</div><div class="v">${v}</div>${extra || ""}<div class="d">${d || ""}</div></div>`;
const dots = (n, goal) => `<div class="dots">${Array.from({length: goal}, (_, i) => `<i class="${i < n ? "on" : ""}"></i>`).join("")}</div>`;
function gauge(v, target) {   // a half dial: this week's Zone 2 minutes against the target
  const p = target ? Math.min(1, v / target) : 0, a = Math.PI * (1 - p), x = 40 + 32 * Math.cos(a), y = 38 - 32 * Math.sin(a);
  return `<svg viewBox="0 0 80 44" style="width:84px;height:46px;margin-top:2px" role="img" aria-label="Zone 2 ${v} of ${target} minutes"><path d="M8 38 A32 32 0 0 1 72 38" fill="none" stroke="#303030" stroke-width="8" stroke-linecap="round"/>
    ${p > 0 ? `<path d="M8 38 A32 32 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}" fill="none" stroke="var(--c3)" stroke-width="8" stroke-linecap="round"/>` : ""}<text x="40" y="37" text-anchor="middle" fill="#efefef" font-size="15" font-weight="600">${v}</text></svg>`;
}
function quads(days, sx) {
  const w = S.week, E = S.engine || {}, pts = days.reduce((a, d) => a + d.pts, 0), act = days.filter(d => d.pts > 0).length, mins = sx.filter(s => s.cat !== "walk" || $("#type").value === "walk").reduce((a, s) => a + (s.minutes || 0), 0);
  const avgP = days.length ? pts / days.length : 0, grade = [[14, "A+++"], [10, "A+"], [7, "A"], [5, "B"], [3, "C"]].find(g => avgP >= g[0])?.[1] || "<C";
  $("#qrange").innerHTML = cell("Points", pts, `${act} of ${days.length} days`) + cell("Avg grade", grade, `${avgP.toFixed(1)} pts / day`) + cell("Time", hm(mins), "in the selected type") + cell("Sessions", sx.length, sx.length ? `${(sx.length / Math.max(1, days.length / 7)).toFixed(1)} a week` : "");
  const L = D.lifts, anyTest = Object.values(L).some(x => x.test);
  $("#qsnote").textContent = Object.values(L).every(x => x.test && x.test.by === "watch") ? "" : "~ = estimate until the watch max test";
  $("#qstr").innerHTML = Object.keys(LIFTC).map(k => { const x = L[k], t = x.test, r = x.recent;
    const ls = x.last, pr = x.pr, newPr = x.status === "new", share = ls && pr ? Math.min(1, ls.w / pr.w) : 0;
    const bar = ls && pr ? `<div class="pbar" title="last top set vs PR"><i style="width:${share * 100}%;background:${newPr ? "var(--acc)" : "var(--c1)"}"></i></div>
      <div class="d" style="margin-top:4px">last ${ls.w}×${ls.n}</div><div class="d">${newPr ? '<span class="ok">new PR 🏆</span>' : x.status === "tie" ? '<span class="ok">ties PR</span>' : `PR ${pr.w}×${pr.n}`}</div>` : "";
    return cell(k, t ? `${t.v}<small> lb</small>` : r ? `~${r.v}<small> lb</small>` : "–", t ? (t.by === "you" ? `your max · ${md(t.d)}` : `tested ${md(t.d)}`) : r ? `est. from ${r.set}` : "no sets in 6 weeks", bar); }).join("");
  const form = E.form ?? 0, fl = form > 5 ? ["Fresh", "ok"] : form >= -10 ? ["Neutral", ""] : form >= -30 ? ["Building", "warnc"] : ["Heavy load", "badc"];
  const rd = E.rhr7 != null && E.rhr28 != null ? E.rhr7 - E.rhr28 : null;
  $("#qeng").innerHTML = cell("Zone 2 this week", "", `of ${E.z2_target} min target`, gauge(w.z2, E.z2_target)) +
    cell("Resting HR", E.rhr7 == null ? "–" : `${E.rhr7}<small> bpm</small>`, rd == null ? "7-day average" : `${rd > 0 ? "▲ " + rd : rd < 0 ? "▼ " + -rd : "flat"} vs 4 weeks before`) +
    cell("VO2 max", E.vo2 == null ? "–" : E.vo2, "watch estimate") + cell("Form", `<span class="${fl[1]}">${fl[0]}</span>`, `${form > 0 ? "+" : ""}${Math.round(form)} · fitness ${Math.round(E.ctl || 0)}`);
  const g = S.grip;
  $("#qhab").innerHTML = cell("Steps · 7 d avg", S.steps7 == null ? "–" : S.steps7.toLocaleString(), `${S.steps7_hit}/7 days at 10k`) + cell("Knee nights", `${w.knee}<small> / ${w.days}</small>`, "", dots(w.knee, w.days)) +
    cell("Grip", `${w.grip}<small> / 3</small>`, g ? `best ${g.right} R · ${g.left} L${g.right_pr || g.left_pr ? " 🏆" : ""}` : "", dots(w.grip, 3)) + cell("Bands A / B", `${w.bands}<small> / 3</small>`, "Tue / Thu / Sat", dots(w.bands, 3));
}

// ---- calendar of done workouts ----
let calMonth = S.today.slice(0, 7), calSel = S.today;
const P = D.plan || {}, tm12 = t => { const [h, m] = t.split(":").map(Number); return `${(h + 11) % 12 + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };
function calendar() {
  const [Y, M] = calMonth.split("-").map(Number), first = `${calMonth}-01`, start = monday(first), byS = {}, byD = Object.fromEntries(D.days.map(d => [d.d, d]));
  D.sessions.forEach(s => (byS[s.date] ??= []).push(s));
  $("#mlab").textContent = new Date(Y, M - 1, 15).toLocaleDateString("en-US", {month: "long", year: "numeric"});
  $("#lcal").innerHTML = Object.values(CATS).map(c => `<span><i style="background:${c[1]}"></i>${c[0]}</span>`).join("");
  let h = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(x => `<div class="wd">${x}</div>`).join("");
  for (let i = 0; i < 42; i++) { const d = addDays(start, i); if (i >= 35 && d.slice(0, 7) !== calMonth) break;
    const ss = byS[d] || [], out = d.slice(0, 7) !== calMonth, day = byD[d], cats = [...new Set(ss.map(s => s.cat))];
    const pl = P[d] || [], todo = [...new Set(pl.filter(p => !p.done && !cats.includes(p.cat)).map(p => p.cat))], left = pl.filter(p => !p.done).length;
    const mark = !pl.length || d > S.today ? "" : !left ? '<span class="ok">✓</span>' : d < S.today ? `<span class="miss">✕${pl.length > 1 ? " " + (pl.length - left) + "/" + pl.length : ""}</span>` : "";
    h += `<button class="day${out ? " out" : ""}${d > S.today && !ss.length ? " fut" : ""}${d === S.today ? " today" : ""}${d === calSel ? " sel" : ""}" data-d="${d}" ${out ? "disabled" : ""} aria-label="${md(d)}, ${ss.length} sessions${pl.length ? `, ${pl.length - left} of ${pl.length} planned done` : ""}${day && day.pts ? ", " + day.pts + " points" : ""}">
      <span class="n">${+d.slice(8)}${mark}${day && day.pts ? `<b>${day.pts}</b>` : ""}</span><span class="pd">${cats.map(c => `<i style="background:${CATS[c][1]}"></i>`).join("")}${todo.map(c => `<i class="pl" style="border-color:${CATS[c][1]}"></i>`).join("")}</span></button>`; }
  $("#cgrid").innerHTML = h;
  $("#cgrid").querySelectorAll(".day:not(.out)").forEach(b => b.addEventListener("click", () => { calSel = b.dataset.d; calendar(); }));
  const ss = byS[calSel] || [], day = byD[calSel];
  $("#detail").innerHTML = `<h3>${wd(calSel)} ${md(calSel)}</h3><div class="mute" style="font-size:12px;margin-bottom:6px">${day && day.pts ? `${day.pts} pts · ${esc(day.g)}` : "no points"}${day && day.steps != null ? ` · ${Math.round(day.steps).toLocaleString()} steps` : ""}${day && day.rhr ? ` · resting HR ${day.rhr}` : ""}</div>` +
    (ss.map(s => `<div class="row"><i style="background:${CATS[s.cat][1]}"></i><div><b>${esc(s.workout)}</b><div class="m">${esc(s.start)} · ${hm(s.minutes || 0)}${s.avg_hr ? ` · avg HR ${s.avg_hr}` : ""}${s.z2_min ? ` · Z2 ${Math.round(s.z2_min)}m` : ""}${s.miles ? ` · ${s.miles.toFixed(2)} mi` : ""}${s.sets ? ` · ${s.sets} sets` : ""}${s.top_lb ? ` · top ${s.top_lb} lb` : ""}</div></div><div class="m">${s.load ? "load " + s.load : ""}</div></div>`).join("")
      || (P[calSel] ? "" : '<div class="empty" style="padding:20px 0">Rest day</div>')) +
    ((P[calSel] || []).length ? `<div class="m" style="margin:10px 0 2px;color:var(--mute);font-size:12px">Planned</div>` + P[calSel].map(p => `<div class="row${p.done ? "" : " pl"}"><i style="${p.done ? "background" : "border-color"}:${CATS[p.cat][1]}"></i><div><b>${esc(p.t)}</b><div class="m">${p.at ? tm12(p.at) : "all day"}</div></div><div class="st ${p.done ? "ok" : calSel < S.today ? "miss" : ""}">${p.done ? "✓ done" : calSel < S.today ? "✕ missed" : calSel === S.today ? "today" : "planned"}</div></div>`).join("") : "") +
    (day && Object.keys(day.it).length ? `<div class="m" style="margin-top:8px;color:var(--mute);font-size:12px">Points: ${Object.entries(day.it).map(([k, v]) => esc(k) + " " + v).join(" · ")}</div>` : "");
}
$("#prev").addEventListener("click", () => { const [y, m] = calMonth.split("-").map(Number), d = new Date(y, m - 2, 15); calMonth = d.toISOString().slice(0, 7); calendar(); });
$("#next").addEventListener("click", () => { const [y, m] = calMonth.split("-").map(Number), d = new Date(y, m, 15); calMonth = d.toISOString().slice(0, 7); calendar(); });

function pick() {
  const r = $("#range").value, today = S.today; let lo;
  if (r === "week") lo = S.week.start; else if (r === "phase") lo = D.phases.filter(p => p[1] <= today).pop()?.[1] || "2026-12-10";
  else if (r === "restart") lo = "2026-12-10"; else if (r === "30" || r === "90") lo = addDays(today, -(+r) + 1); else lo = "0000";
  return {lo, days: D.days.filter(d => d.d >= lo), ses: D.sessions.filter(s => s.date >= lo)};
}
function weekTarget(d) { const w = D.weeks.find(w => w[0] <= d && d <= w[1]); return w ? [w[4], (new Date(w[1]) - new Date(w[0])) / 864e5 + 1] : [D.fpts, 7]; }
function weeks(lo, ses) {   // one row per Monday week in the range
  const first = lo > "2000" ? monday(lo) : monday(D.days[0]?.d || S.today), out = [];
  for (let d = first; d <= S.today; d = addDays(d, 7)) out.push({d, end: addDays(d, 6)});
  out.forEach(w => { const xs = ses.filter(s => s.date >= w.d && s.date <= w.end); w.ses = xs;
    w.h = {}; xs.forEach(s => { const k = s.sport || (s.cat === "strength" ? "strength" : s.cat === "mobility" ? "mobility" : null); if (k) w.h[k] = (w.h[k] || 0) + (s.minutes || 0) / 60; });
    w.z = [0, 0, 0]; xs.filter(s => s.cat === "cardio" && s.zones).forEach(s => { w.z[0] += s.zones[0] + s.zones[1]; w.z[1] += s.zones[2]; w.z[2] += s.zones[3] + s.zones[4]; }); });
  return out;
}
const wkfmt = d => "wk " + md(d);

function render() {
  const {lo, days, ses} = pick(), t = $("#type").value, sx = ses.filter(s => t === "all" || s.cat === t), r = $("#range");
  $("#rlab").textContent = r.options[r.selectedIndex].text + (t !== "all" ? " · " + $("#type").options[$("#type").selectedIndex].text : "");
  quads(days, sx);
  bars($("#cpts"), days, [{color: d => GRADEC(d.g), get: d => d.pts}], {aria: "Points per day", ref: (() => { const [p, n] = weekTarget(S.today); return p / n; })(),
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>${d.pts} pts${d.g ? " · " + esc(d.g) : ""}${Object.keys(d.it).length ? "<br>" + Object.entries(d.it).map(([k, v]) => esc(k) + " " + v).join(" · ") : ""}`});
  const keys = Object.keys(CATS).filter(k => sx.some(s => s.cat === k)), mins = {}; sx.forEach(s => { (mins[s.date] ??= {})[s.cat] = (mins[s.date][s.cat] || 0) + (s.minutes || 0); });
  $("#lmin").innerHTML = keys.map(k => `<span><i style="background:${CATS[k][1]}"></i>${CATS[k][0]}</span>`).join("");
  bars($("#cmin"), days, keys.map(k => ({color: () => CATS[k][1], get: d => (mins[d.d] || {})[k]})), {aria: "Minutes by type per day", fmt: v => v + "m",
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>` + (keys.filter(k => (mins[d.d] || {})[k]).map(k => `<span class="tag" style="background:${CATS[k][1]}"></span>${CATS[k][0]} ${hm(mins[d.d][k])}`).join("<br>") || "rest")});
  const lw = days.length > 120 ? days.filter((_, i) => i % 3 === 0 || i === days.length - 1) : days;
  lines($("#cload"), [{name: "Fitness", color: "var(--c1)", pts: lw.map(d => ({d: d.d, v: d.ctl}))}, {name: "Fatigue", color: "var(--c2)", pts: lw.map(d => ({d: d.d, v: d.atl}))},
    {name: "Form", color: "var(--c3)", pts: lw.map(d => ({d: d.d, v: d.form}))}], {aria: "Fitness, fatigue and form", ref: 0, zero: true});
  const W = weeks(lo, ses);
  bars($("#czmix"), W, [{color: () => "var(--c3)", get: w => Math.round(w.z[0])}, {color: () => "var(--c4)", get: w => Math.round(w.z[1])}, {color: () => "var(--c2)", get: w => Math.round(w.z[2])}],
    {aria: "Cardio minutes by zone per week", fmt: v => v + "m", bw: 40, xfmt: wkfmt, empty: "No cardio with heart rate in this range.",
     tip: w => { const tot = w.z[0] + w.z[1] + w.z[2]; return `<b>Week of ${md(w.d)}</b><br>${tot ? Math.round(w.z[0] / tot * 100) + "% easy" : "no cardio"}<br>Easy ${Math.round(w.z[0])}m · Moderate ${Math.round(w.z[1])}m · Hard ${Math.round(w.z[2])}m`; }});
  const sk = Object.keys(SPORTS).filter(k => W.some(w => w.h[k]));
  $("#lsport").innerHTML = sk.map(k => `<span><i style="background:${SPORTS[k][1]}"></i>${SPORTS[k][0]}</span>`).join("") + (sk.includes("swim") ? "" : '<span class="mute">no swims yet</span>');
  bars($("#csport"), W, sk.map(k => ({color: () => SPORTS[k][1], get: w => +(w.h[k] || 0).toFixed(2)})), {aria: "Hours by sport per week", fmt: v => v + "h", bw: 40, xfmt: wkfmt,
    tip: w => `<b>Week of ${md(w.d)}</b><br>` + (sk.filter(k => w.h[k]).map(k => `<span class="tag" style="background:${SPORTS[k][1]}"></span>${SPORTS[k][0]} ${hm(w.h[k] * 60)}`).join("<br>") || "nothing")});
  lines($("#crhr"), [{name: "Resting HR", color: "var(--c8)", pts: days.filter(d => d.rhr).map(d => ({d: d.d, v: d.rhr}))}], {aria: "Resting heart rate", empty: "No resting heart rate in this range.", endLabel: true, short: true});
  // strength moves slowly: the panels show at least the last 12 months, whatever the range
  const slo = lo > "2000" && lo > addDays(S.today, -365) ? addDays(S.today, -365) : lo, todo = [];
  $("#pstr").innerHTML = ""; Object.keys(LIFTC).forEach(k => { const x = D.lifts[k], est = x.est.filter(p => p.d >= slo), tst = x.tested.filter(p => p.d >= slo);
    const p = document.createElement("div"); p.className = "panel"; const top = x.test || x.recent;
    p.innerHTML = `<div class="pk"><span style="color:var(--fg);font-size:14px"><span class="tag" style="background:${LIFTC[k]}"></span>${k}</span><b>${top ? (x.test ? "" : "~") + top.v : "–"}<span> lb</span></b></div><div class="mute" style="font-size:12px">${x.test ? (x.test.by === "you" ? "your max, set " : "tested ") + md(x.test.d) : x.recent ? "estimate, last 6 weeks" : "no recent sets"}</div><div class="chart" style="min-height:150px"></div>`;
    $("#pstr").appendChild(p);
    const tops = x.tops.filter(t => t.d >= slo);
    todo.push(() => lines(p.querySelector(".chart"), [{name: "Estimate", color: LIFTC[k], pts: est.map(e => ({d: e.d, v: e.v, info: e.set}))},
      {name: "Top set", color: "#9c9c9c", pts: tops.map(t => ({d: t.d, v: t.w, info: t.w + "×" + t.n}))}, {name: "Tested", color: "#efefef", diamond: true, dotsOnly: true, pts: tst.map(e => ({d: e.d, v: e.v, info: e.set}))}],
      {aria: k + " 1-rep max", H: 150, ref: x.pr ? x.pr.w : null, empty: "No sets in the last 12 months."})); });
  todo.forEach(f => f());   // draw once all 4 panels have their width
  bars($("#csteps"), days.filter(d => d.steps != null), [{color: d => d.steps >= 1e4 ? "var(--good)" : "#4a4a4a", get: d => d.steps}], {aria: "Steps per day", ref: 1e4, fmt: v => v >= 1000 ? v / 1000 + "k" : v,
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>${Math.round(d.steps).toLocaleString()} steps${d.sg ? " · " + esc(d.sg) : ""}`});
  lines($("#cgrip"), [{name: "Right", color: "var(--c1)", pts: D.grip.filter(g => g.date >= lo).map(g => ({d: g.date, v: g.right}))}, {name: "Left", color: "var(--c2)", pts: D.grip.filter(g => g.date >= lo).map(g => ({d: g.date, v: g.left}))}], {aria: "Grip strength", empty: "No grip tests in this range.", endLabel: true});
  lines($("#crpm"), [{name: "rpm", color: "var(--c4)", pts: days.filter(d => d.rpm).map(d => ({d: d.d, v: d.rpm}))}], {aria: "Bike cadence", ref: 80, short: true, endLabel: true, empty: "No rides in this range."});
  lines($("#cspm"), [{name: "spm", color: "var(--c2)", pts: days.filter(d => d.spm).map(d => ({d: d.d, v: d.spm}))}], {aria: "Run cadence", ref: 170, short: true, endLabel: true, empty: "No runs in this range."});
  const H = D.holds || {}, rec = k => Math.max(0, ...(H[k] || []).map(p => p.v));
  $("#hsubh").textContent = `Longest hold per day · seconds · records: rope hang ${rec("Rope hang") || "–"} s, wall sit ${rec("Wall sit") || "–"} s`;
  lines($("#chold"), [{name: "Rope hang", color: "var(--c3)", pts: (H["Rope hang"] || []).filter(p => p.d >= lo)}, {name: "Wall sit", color: "var(--c4)", pts: (H["Wall sit"] || []).filter(p => p.d >= lo)}], {aria: "Hang and wall sit holds", empty: "No holds in this range.", endLabel: true});
  const M = (D.moves || []).filter(m => m.last_d >= lo); $("#nmov").textContent = M.length ? `${M.length}` : "";
  $("#mov").innerHTML = "<thead><tr><th>Move</th><th>Last</th><th class=n>Set</th><th class=n>Best</th><th class=n>Reps</th></tr></thead><tbody>" +
    (M.map(m => `<tr><td>${esc(m.move)}</td><td>${md(m.last_d)}</td><td class=n>${esc(m.last)}${m.status === "new" ? " 🏆" : ""}</td><td class=n>${esc(m.best)}</td><td class=n>${m.reps28 || "–"}</td></tr>`).join("")
    || '<tr><td colspan="5" class="empty">No Forge moves in this range.</td></tr>') + "</tbody>";
  const R = sx.slice().reverse(); $("#nses").textContent = R.length ? `${R.length}` : "";
  $("#ses").innerHTML = "<thead><tr><th>Date</th><th>Start</th><th>Workout</th><th class=n>Min</th><th class=n>Avg HR</th><th class=n>Z2</th><th class=n>Load</th><th class=n>Mi</th><th class=n>Sets</th><th class=n>Reps</th><th class=n>Volume lb</th><th class=n>Top lb</th></tr></thead><tbody>" +
    (R.map(s => `<tr><td>${wd(s.date)} ${md(s.date)}</td><td>${esc(s.start)}</td><td><span class="tag" style="background:${CATS[s.cat][1]}"></span>${esc(s.workout)}</td><td class=n>${Math.round(s.minutes || 0)}</td>
    <td class=n>${s.avg_hr || "–"}</td><td class=n>${s.z2_min ? Math.round(s.z2_min) : "–"}</td><td class=n>${s.load || "–"}</td><td class=n>${s.miles ? s.miles.toFixed(2) : "–"}</td><td class=n>${s.sets || "–"}</td><td class=n>${s.reps || "–"}</td><td class=n>${s.volume_lb ? Math.round(s.volume_lb).toLocaleString() : "–"}</td><td class=n>${s.top_lb || "–"}</td></tr>`).join("")
    || '<tr><td colspan="12" class="empty">No sessions.</td></tr>') + "</tbody>";
}
$("#hsub").textContent = `${S.race_days} days to race · data ${S.built}`;
$("#range").addEventListener("change", render); $("#type").addEventListener("change", render);
let rt; window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(render, 150); });
$("#gen").textContent = `Built ${GEN} from data/export (the nightly refreshes it at 11:59 PM).`;
hero(); calendar(); render();
</script></body></html>"""


HOLDS = {"Rope hang": ("Grip: Rope Hang",), "Wall sit": ("Forge: Wall Sit", "Wall Sit", "Wall Sit Burnout")}


def forge_moves():
    """Per Forge / Grip move (user 12-31): last day's best set vs the best ever, and reps over the last 28 days.
    Weighted = heaviest lb (then reps), bodyweight = most reps in a set, holds = longest seconds. Challenge rounds left out."""
    today = TODAY()
    lo = (today - dt.timedelta(days=28)).isoformat()
    days = {}   # move -> date -> dict(best key, text, reps)
    for r in _read("lifts.csv"):
        part, _, move = r["exercise"].partition(": ")
        if part not in ("Forge", "Grip") or forge_skip(move):
            continue
        n = _num(r["reps"]) or 0
        fb = forge_best(_num(r["weight_lb"]), n, _num(r["hold_s"]))   # same rules as the nightly PR line
        if not fb:
            continue
        key, txt = fb
        d = days.setdefault(move, {}).setdefault(r["date"], dict(k=(-1,), t="", reps=0))
        d["reps"] += n
        if key > d["k"]:
            d.update(k=key, t=txt)
    out = []
    for move, by in days.items():
        ds = sorted(by)
        last = by[ds[-1]]
        best_d = max(ds, key=lambda x: (by[x]["k"], x))
        prev = max((by[x]["k"] for x in ds[:-1]), default=None)
        status = "new" if prev is None or last["k"] > prev else "tie" if last["k"] == prev else "below"
        out.append(dict(move=move, grip=move in GRIP_MOVES, last_d=ds[-1], last=last["t"], best=by[best_d]["t"],
                        best_d=best_d, status="first" if prev is None else status, days=len(ds),
                        reps28=round(sum(by[x]["reps"] for x in ds if x >= lo))))
    return sorted(out, key=lambda x: (x["last_d"], x["move"]), reverse=True)


GRIP_MOVES = {"CoC Gripper 1.5", "Wrist Roller", "Rope Pull-ups", "Rope Hang"}


def holds():
    """{"Rope hang": [{d, v}], "Wall sit": [...]}: the day's longest hold in seconds (Forge, Iron Coach home days)."""
    out = {k: {} for k in HOLDS}
    for r in _read("lifts.csv"):
        h = _num(r["hold_s"])
        for k, names in HOLDS.items():
            if h and r["exercise"] in names and h > out[k].get(r["date"], 0):
                out[k][r["date"]] = h
    return {k: [dict(d=d, v=v) for d, v in sorted(by.items())] for k, by in out.items()}


def page():
    data = load()
    rows, sessions, lifts, grip = data
    payload = dict(days=rows, sessions=sessions, lifts=lifts, grip=grip, plan=planned(sessions, rows), moves=forge_moves(), holds=holds(),
                   weeks=[[a.isoformat(), b.isoformat(), m, l, p] for a, b, m, l, p in WEEKS], fpts=FOUNDATION_PTS,
                   phases=[[n, a.isoformat(), b.isoformat()] for n, a, b in PHASES])
    j = lambda o: json.dumps(o, separators=(",", ":")).replace("</", "<\\/")
    return (PAGE.replace("__DATA__", j(payload)).replace("__SUMMARY__", j(summary(data)))
            .replace("__GEN__", dt.datetime.now().strftime("%Y-%m-%d %H:%M")))


def build(open_it=False):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(page())
    print("->", OUT)
    if open_it:
        os.startfile(OUT)
    return OUT


# ---- Nightly stats card: a phone-sized PNG for the #ironman-progress NIGHTLY post ----------
def card(post=False):
    s = summary()
    w = s["week"]
    pace = {"done": ("target hit", "#53c556"), "ahead": ("ahead", "#53c556"), "on track": ("on track", "#53c556"),
            "behind": ("behind", "#f18a59"), "rest": ("rest week", "#9c9c9c")}
    p, pc = pace.get(w["pts_pace"], ("", "#9c9c9c"))
    m, mc = pace.get(w["min_pace"], ("", "#9c9c9c"))
    gc = {"A+++": "#5fd16f", "A++": "#4fc861", "A+": "#3fbf52", "A": "#22a63a", "B": "#1a8a2e", "C": "#1d6b2a"}
    mx = max([d["pts"] for d in w["daily"]] + [1])
    a = dt.date.fromisoformat(w["start"])
    done = {d["d"]: d for d in w["daily"]}
    w = dict(w, daily=[done.get((a + dt.timedelta(days=i)).isoformat(), dict(d=(a + dt.timedelta(days=i)).isoformat(), pts=0, g=""))
                       for i in range(w["days"])])
    barw = 300 / max(1, w["days"])
    bars = "".join(f'<rect x="{i * barw + 4:.1f}" y="{70 - d["pts"] / mx * 60:.1f}" width="{barw - 8:.1f}" height="{max(1, d["pts"] / mx * 60):.1f}" rx="3" fill="{gc.get(d["g"], "#3a4a3d")}"/>'
                   f'<text x="{i * barw + barw / 2:.1f}" y="86" fill="#9c9c9c" font-size="11" text-anchor="middle">{dt.date.fromisoformat(d["d"]):%a}</text>'
                   for i, d in enumerate(w["daily"]))
    frac = min(1, w["pts"] / w["pts_target"]) if w["pts_target"] else 0
    g = s["grip"]
    grip = (f'{g["right"]} R · {g["left"]} L' + (" 🏆" if g["right_pr"] or g["left_pr"] else "")) if g else "–"
    tile = lambda k, v, d="": f'<div class="t"><div class="k">{k}</div><div class="v">{v}</div><div class="d">{d}</div></div>'
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#0b0b0b;color:#efefef;font:15px/1.35 "Segoe UI",sans-serif;width:400px}}.w{{padding:16px}}
h1{{font-size:18px;margin:0;color:#39ff6a;letter-spacing:.06em}}.sub{{color:#9c9c9c;font-size:12px;margin-bottom:12px}}
.hero{{background:linear-gradient(135deg,#0f1f12,#191919 60%);border:1px solid #1f3a24;border-radius:14px;padding:14px;margin-bottom:10px}}
.big{{font-size:34px;font-weight:700}}.big small{{font-size:15px;color:#9c9c9c;font-weight:400}}.bar{{height:8px;background:#303030;border-radius:4px;margin:8px 0}}
.bar i{{display:block;height:8px;border-radius:4px;background:#39ff6a}}.g{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}
.t{{background:#191919;border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:10px 12px}}.k{{color:#9c9c9c;font-size:11px;text-transform:uppercase;letter-spacing:.05em}}
.v{{font-size:20px;font-weight:600}}.d{{color:#9c9c9c;font-size:12px}}</style></head><body><div class="w" id="card">
<h1>IRON COACH</h1><div class="sub">{dt.datetime.now():%a %b %d} · {w["label"]} · day {w["day"]}/{w["days"]} · {s["race_days"]} days to race</div>
<div class="hero"><div class="big">{w["pts"]} <small>/ {w["pts_target"]} pts · <span style="color:{pc}">{p}</span></small></div>
<div class="bar"><i style="width:{frac * 100:.0f}%"></i></div><svg width="300" height="90">{bars}</svg></div>
<div class="g">{tile("Training", f'{w["min"]} / {w["min_target"]} min', f'<span style="color:{mc}">{m}</span>')}
{tile("Streak", f'{s["streak"]} days', "in a row with points")}
{tile("Avg steps / day (7 d)", f'{s["steps7"]:,}' if s["steps7"] else "–", f'{s["steps7_hit"]}/7 at 10k')}
{tile("Zone 2", f'{w["z2"]} min', "this week")}
{tile("Grip / Bands", f'{w["grip"]}/3 · {w["bands"]}/3', "sessions this week")}
{tile("Grip high", grip, g["date"][5:] if g else "")}</div></div></body></html>"""
    src, png = CARD + ".html", CARD + ".png"
    open(src, "w", encoding="utf-8").write(html)
    sys.path.insert(0, DV)
    import discord_voice as dv
    prof = os.path.join(os.environ.get("TEMP", ROOT), "ic_headless")
    subprocess.run([dv.CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                    "--force-device-scale-factor=2", "--window-size=400,640", f"--screenshot={png}", "file:///" + src.replace("\\", "/")],
                   check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:   # trim the empty bottom
        from PIL import Image
        im = Image.open(png).convert("RGB")
        bb = im.convert("L").point(lambda v: 255 if v > 22 else 0).getbbox()
        if bb:
            im.crop((0, 0, im.width, min(im.height, bb[3] + 24))).save(png, optimize=True)
    except Exception:
        pass
    if post:
        dv.post("**Iron Coach dashboard** · week so far", [png], channel="ironman-progress")
    return png


if __name__ == "__main__":
    if "--emit" in sys.argv:   # phone_server runs this in a fresh process per request: page | summary | month [YYYY-MM]
        kind = sys.argv[sys.argv.index("--emit") + 1]
        rest = sys.argv[sys.argv.index("--emit") + 2:]
        out = page() if kind == "page" else json.dumps(summary() if kind == "summary" else month_json(rest[0] if rest else None))
        sys.stdout.buffer.write(out.encode("utf-8"))
    elif "--card" in sys.argv:
        print(card(post="--post" in sys.argv))
    elif "--summary" in sys.argv:
        print(json.dumps(summary(), indent=1))
    else:
        build("--open" in sys.argv)
