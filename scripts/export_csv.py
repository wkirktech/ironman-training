"""Tracking CSVs for Discord #ironman-data (posted by the nightly report).

python export_csv.py   writes data/export/{lifts,days,sessions}.csv and prints the paths

lifts.csv     every set: the old Google Sheet history (data/lifts_history.csv) + every Iron Coach set from the
              watch, with data/corrections.json applied. Yoga poses and knee moves are left out (no reps / load).
days.csv      one row per day: steps, step grade (vest boost), vest minutes, training minutes, points, grade.
sessions.csv  one row per activity: workout, minutes, HR, sets, reps, volume (reps x lb), top weight, Z2 minutes, minutes per zone Z1-Z5 (zones).
"""
import csv, datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ironman_report as ir
import nightly_report as nr

OUT = os.path.join(ir.ROOT, "data", "export")
HISTORY = os.path.join(ir.ROOT, "data", "lifts_history.csv")
MANUAL = os.path.join(ir.ROOT, "data", "lifts_manual.csv")   # self-reported lifts (date_est = 1 when approximate)
KINDS = {0: "warm-up", 1: "work", 2: "aux", 5: "power", 6: "work", 7: "burnout", 8: "hold",
         10: "work", 11: "burnout", 12: "hold", 13: "pyramid", 14: "bonus", 20: "bonus app", 21: "grip test",
         22: "max test"}   # 22 = monthly 1RM test (Iron Coach 12-23b): reps 1 = made, 0 = missed
LIFT_FIELDS = ["date", "date_est", "source", "workout", "exercise", "kind", "set", "reps", "weight_lb", "hold_s", "note"]


def watch_sets(x):
    """lifts.csv rows for one watch session (x from nightly_report.session)."""
    c = x["coach"]
    if not c or not c["sets"] or x["kind"] in ("yoga", "walk"):
        return []
    order, groups = nr.set_groups(c)
    out = []
    for name in order:
        for i, s in enumerate(groups[name], 1):
            k = KINDS.get(s.get("set_kind"), None)
            if k is None:   # knee moves, yoga poses, markers
                continue
            out.append(dict(date=x["r"]["t"].date().isoformat(), date_est=0, source="watch:" + x["r"]["file"],
                            workout=x["name"], exercise=name.removesuffix(" max test"), kind=k, set=i, reps=s["set_reps"] or "",
                            weight_lb=s["set_weight"] or "", hold_s=s["hold_s"] or "", note=""))
    return out


def zone_min(x):
    """Minutes per HR zone Z1-Z5 (nightly ZONES: Z2 = 113-132) for one session; None when the file has no heart rate."""
    try:
        recs = x["coach"]["recs"] if x["coach"] else nr.read_fit(os.path.join(ir.FIT, x["r"]["file"]))[1]
        z = nr.zone_split(recs)
        return [round(v / 60, 1) for v in z] if sum(z) else None
    except Exception:
        return None


def export(rows=None, hist=None):
    rows = rows if rows is not None else ir.load()
    hist = hist if hist is not None else nr.steps_history()
    os.makedirs(OUT, exist_ok=True)
    days = sorted({r["t"].date() for r in rows} | set(hist))
    lifts, sess, daily = [], [], []
    for src in (HISTORY, MANUAL):   # old sheet + lifts the user reports that weren't logged
        if os.path.exists(src):
            lifts += list(csv.DictReader(open(src, encoding="utf-8")))
    for d in days:
        ss, _ = nr.day_sessions(rows, d)
        for x in ss:
            ls = watch_sets(x)
            lifts += ls
            # reps + lb volume (user 12-31): lifts, Forge and Grip sets, made max singles; not warm-ups or challenge round markers
            work = [l for l in ls if l["kind"] in ("work", "power", "burnout", "pyramid", "aux", "bonus", "bonus app", "max test")
                    and l["reps"] and not l["exercise"].startswith("Forge: KB Challenge")]
            sess.append(dict(date=d.isoformat(), start=x["r"]["t"].strftime("%H:%M"), workout=x["name"], type=x["kind"],
                             minutes=round(x["mins"], 1), avg_hr=round(x["r"]["hr"]) if x["r"]["hr"] else "",
                             max_hr=round(x["r"]["maxhr"]) if x["r"]["maxhr"] else "", miles=round(x["r"]["mi"], 2) if x["r"]["mi"] >= 0.05 else "",
                             sets=len(ls), reps=sum(int(l["reps"]) for l in work),
                             volume_lb=round(sum(int(l["reps"]) * float(l["weight_lb"]) for l in work if l["weight_lb"])),
                             top_lb=max((float(l["weight_lb"]) for l in ls if l["weight_lb"]), default=""),
                             z2_min=(zm := zone_min(x)) and zm[1] or "", zones="|".join(f"{v:g}" for v in zm) if zm else ""))
        pts = nr.day_points(ss)
        p = sum(v for k, v in pts)
        st = hist.get(d)
        vm = nr.vest_min(ss)
        daily.append(dict(date=d.isoformat(), steps=st if st is not None else "", step_grade=nr.grade(st, vm) if st is not None else "",
                          vest_min=round(vm) or "", training_min=round(sum(x["mins"] for x in ss if x["kind"] != "walk")),
                          walk_min=round(sum(x["mins"] for x in ss if x["kind"] == "walk")),
                          cardio_min=round(sum(x["mins"] for x in ss if x["kind"] == "cardio")),
                          bike_rpm=round(max((x["r"]["cad"] for x in ss if x["r"]["sport"] == "cycling" and x["r"]["cad"]), default=0)) or "",
                          run_spm=round(max((x["r"]["cad"] for x in ss if x["r"]["sport"] == "running" and x["r"]["cad"]), default=0)) or "",
                          points=p, training_grade=nr.pt_grade(p) if p else "", scored=" + ".join(f"{k} {v}" for k, v in pts),
                          workouts=" + ".join(x["name"] for x in ss if x["kind"] not in ("walk",))))
    lifts.sort(key=lambda l: (l["date"], l["source"], l["workout"]))
    paths = []
    for name, data, fields in (("lifts", lifts, LIFT_FIELDS), ("days", daily, list(daily[0]) if daily else []),
                               ("sessions", sess, list(sess[0]) if sess else [])):
        path = os.path.join(OUT, name + ".csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fields)
            w.writeheader()
            w.writerows(data)
        paths.append(path)
    return paths


if __name__ == "__main__":
    for p in export():
        print(p, sum(1 for _ in open(p, encoding="utf-8")) - 1, "rows")
