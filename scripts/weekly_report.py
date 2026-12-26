"""Weekly Ironman report: posted Sunday night (the last day of each plan week) by the nightly task.

python weekly_report.py [--date YYYY-MM-DD] [--post] [--no-open]
  The week holding --date (default today). Page 1: grade vs targets, points and steps per day, the habit grid,
  training mix vs last week. Page 2: cardio (rpm / spm, Z2), strength (volume, moves up, PRs), recovery, next week.
The nightly answers "did I do today"; this answers "am I consistent, and what do I fix next week".
"""
import csv, datetime as dt, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ironman_report as ir
import nightly_report as nr

OUT = os.path.join(ir.ROOT, "reports", "weekly")
GREEN, ORANGE, GREY, BLUE = "#1baf7a", "#eb6834", "#c9ced8", "#257de0"
# Habit rows: (label, test(day sessions, points dict, steps), target per full week)
HABITS = [("Strength", lambda ss, p, st: any(x["kind"] == "strength" for x in ss), 3),
          ("Cardio", lambda ss, p, st: any(x["kind"] == "cardio" for x in ss), 3),
          ("Yoga", lambda ss, p, st: "Yoga" in p, 3),
          ("Knee night", lambda ss, p, st: "Knee night" in p, 5),
          ("Bands", lambda ss, p, st: "Bands A" in p or "Bands B" in p, 2),
          ("Run Drills", lambda ss, p, st: "Run Drills" in p, 1),
          ("10k steps", lambda ss, p, st: (st or 0) >= 10000, 7)]


def week_grade(ratio):
    """Same scale as the day grade (day_score.GRADE_RATIOS): C 70% ... A 100%, A+ 130%, A++ 160%, A+++ 200% (points v2 12-26)."""
    import day_score as ds
    return ds.ratio_grade(ratio)


def days_of(a, b):
    return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]


def bars(vals, labels, hi, line=None, colors=None, fmt=str):
    """Small inline SVG bar chart (one series), optional dashed target line."""
    W, H, L, T, B = 340, 140, 8, 14, 22
    n = len(vals)
    bw = (W - 2 * L) / n
    y = lambda v: T + (H - T - B) * (1 - min(v, hi) / hi) if hi else H - B
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%'>"]
    for i, v in enumerate(vals):
        x0 = L + i * bw + bw * 0.18
        if v:
            g.append(f"<rect x='{x0:.1f}' y='{y(v):.1f}' width='{bw * 0.64:.1f}' height='{H - B - y(v):.1f}' rx='4' fill='{(colors or [BLUE] * n)[i]}'/>"
                     f"<text x='{x0 + bw * 0.32:.1f}' y='{y(v) - 3:.1f}' font-size='10' text-anchor='middle' fill='#1d2433'>{fmt(v)}</text>")
        g.append(f"<text x='{x0 + bw * 0.32:.1f}' y='{H - 6}' font-size='10' text-anchor='middle' fill='#8a92a3'>{labels[i]}</text>")
    if line:
        g.append(f"<line x1='{L}' x2='{W - L}' y1='{y(line):.1f}' y2='{y(line):.1f}' stroke='#1d2433' stroke-dasharray='4 3' opacity='0.5'/>")
    return "".join(g) + "</svg>"


def cardio_stats(x):
    r = x["r"]
    recs = nr.read_fit(os.path.join(ir.FIT, r["file"]))[1]
    z = nr.zone_split(recs)
    cads = [c for t, h, c in recs[180:] if c and c >= 30]
    return dict(z2=z[1] / sum(z) if sum(z) else 0,
                at80=sum(c >= 80 for c in cads) / len(cads) if cads and r["sport"] == "cycling" else None)


def week_data(rows, hist, a, b):
    out = []
    for d in days_of(a, b):
        ss, _ = nr.day_sessions(rows, d)
        p = dict(nr.day_points(ss))
        out.append(dict(d=d, ss=ss, pts=p, total=sum(p.values()), steps=hist.get(d)))
    return out


def lifts_csv():
    path = os.path.join(ir.ROOT, "data", "export", "lifts.csv")
    return list(csv.DictReader(open(path, encoding="utf-8"))) if os.path.exists(path) else []


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def build(day, rows=None, hist=None):
    rows = rows if rows is not None else ir.load()
    hist = hist if hist is not None else nr.steps_history()
    a, b, tmin, label, tpts = nr.week_window(day)
    pb = a - dt.timedelta(days=1)          # "last week" = the same number of days right before this week
    pa = pb - dt.timedelta(days=(b - a).days)
    wk, prev = week_data(rows, hist, a, b), week_data(rows, hist, pa, pb)
    ndays = len(wk)
    pts = sum(x["total"] for x in wk)
    train = lambda w: sum(s.get("walk_run", 0) if s["kind"] == "walk" else s["mins"] for x in w for s in x["ss"])   # jogs inside walks count
    tm = train(wk)
    steps = [x["steps"] for x in wk if x["steps"] is not None]
    avg_steps = sum(steps) / len(steps) if steps else 0
    best = max(wk, key=lambda x: x["total"])
    # day score (user 12-24, day_score.py): training points + step points vs a daily target, 10 weekdays / 6 weekends
    import day_score as ds
    for x in wk:
        x["sc"], x["tgt"] = ds.score(x["total"], x["steps"]), ds.day_target(x["d"], label)
    s_tot, (s_tgt, s_str) = sum(x["sc"]["score"] for x in wk), ds.week_target(a, b, label)
    s_hit = sum(1 for x in wk if x["tgt"] and x["sc"]["score"] >= x["tgt"])
    g = week_grade(s_tot / s_tgt if s_tgt else 0)   # rebalance 12-24: the week grade comes from the day score

    css = nr.CSS + """.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}.ok{background:#e3f6ee;color:#0a7a52;text-align:center;font-weight:600}
.no{background:#fafbfc;text-align:center;color:#c9ced8}.hit{color:#008a17;font-weight:600}.miss{color:#d03b3b;font-weight:600}"""
    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Weekly {a}</title><style>{css}</style></head><body><div class='wrap'>",
         f"<h1>Week: {a:%b %d} - {b:%b %d}</h1><div class='sub'>{label} &middot; {(ir.RACE - b).days} days to IRONMAN 70.3 Oregon</div>"]
    tiles = [(f"{s_tot} / {s_tgt}", f"day score &middot; {s_hit}/{ndays} days hit &middot; stretch {s_str}"),
             (f"{g.replace('<', '&lt;')}", f"week grade (day score; training {pts} / {tpts} pts)"),
             (f"{nr.fmt_min(tm)}", f"training (target {nr.fmt_min(tmin)})"),
             (f"{avg_steps:,.0f}", f"avg steps &middot; {sum(s >= 10000 for s in steps)}/{ndays} days 10k+"),
             (f"{best['d']:%a}", f"best day ({best['total']} pts)")]
    h.append("<div class='tiles'>" + "".join(f"<div class='tile'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for v, l in tiles) + "</div>")
    st_pts, st_min = ("hit" if pts >= tpts else "miss"), ("hit" if tm >= tmin else "miss")
    h.append(f"<div class='sub' style='margin-top:6px'>Targets: points <span class='{st_pts}'>{pts}/{tpts}</span> &middot; "
             f"training <span class='{st_min}'>{nr.fmt_min(tm)}/{nr.fmt_min(tmin)}</span></div>")

    labels = [x["d"].strftime("%a") for x in wk]
    pcol = [GREEN if x["total"] >= 3 else (ORANGE if x["total"] else GREY) for x in wk]
    h.append("<div class='card' style='margin-top:12px'><h3>Day score per day</h3><div class='sub'>training + steps &middot; green = day target hit (10 weekdays, 6 weekends), dashed = 10</div>"
             + bars([x["sc"]["score"] for x in wk], labels, max(14, max(x["sc"]["score"] for x in wk)), 10,
                    [GREEN if x["tgt"] and x["sc"]["score"] >= x["tgt"] else ORANGE for x in wk]) + "</div>")
    h.append("<div class='grid2' style='margin-top:12px'>"
             f"<div class='card'><h3>Training points per day</h3><div class='sub'>green = C or better (3+), dashed = 3</div>"
             + bars([x["total"] for x in wk], labels, max(11, max(x["total"] for x in wk)), 3, pcol) + "</div>"
             f"<div class='card'><h3>Steps per day</h3><div class='sub'>dashed = 10k (grade B)</div>"
             + bars([x["steps"] or 0 for x in wk], labels, max(15000, max(steps or [0])), 10000,
                    [GREEN if (x["steps"] or 0) >= 10000 else ORANGE for x in wk], lambda v: f"{v / 1000:.1f}k") + "</div></div>")

    # habit grid
    grid = ["<h2>Habits</h2><table><tr><th>Habit</th>" + "".join(f"<th style='text-align:center'>{l}</th>" for l in labels) + "<th>Done / target</th></tr>"]
    notes = []
    for name, test, per_week in HABITS:
        done = [test(x["ss"], x["pts"], x["steps"]) for x in wk]
        tgt = max(1, round(per_week * ndays / 7))
        n = sum(done)
        cls = "hit" if n >= tgt else "miss"
        grid.append(f"<tr><td>{name}</td>" + "".join(f"<td class='{'ok' if v else 'no'}'>{'&#10003;' if v else '&middot;'}</td>" for v in done)
                    + f"<td class='{cls}'>{n} / {tgt}</td></tr>")
        if n < tgt:
            notes.append(f"{name}: {n}/{tgt} this week, aim for {round(per_week)} next week.")
    h.append("".join(grid) + "</table>")

    # training mix vs last week
    def mix(w):
        m = defaultdict(float)
        for x in w:
            for s in x["ss"]:
                m[{"strength": "Strength", "addon": "Strength", "cardio": "Cardio", "other": "Cardio", "yoga": "Yoga", "walk": "Walks"}[s["kind"]]] += s["mins"]
        return m
    m, mp = mix(wk), mix(prev)
    top = max(list(m.values()) + list(mp.values()) + [1])
    rows_mix = []
    for k in ("Strength", "Cardio", "Yoga", "Walks"):
        v, pv = m.get(k, 0), mp.get(k, 0)
        arrow = "<span class=hit>&uarr;</span>" if v > pv + 1 else "<span class=miss>&darr;</span>" if v < pv - 1 else "="
        rows_mix.append(f"<tr><td style='width:90px'>{k}</td><td><div class='bar'><div style='width:{v / top * 100:.0f}%;background:{BLUE}'></div></div></td>"
                        f"<td style='width:70px'>{nr.fmt_min(v) if v else '-'}</td><td style='width:110px'>{arrow} last wk {nr.fmt_min(pv) if pv else '-'}</td></tr>")
    h.append("<h2>Training mix</h2><table>" + "".join(rows_mix) + "</table>")

    # ---- page 2: cardio ----
    cardio = [(x["d"], s) for x in wk for s in x["ss"] if s["kind"] == "cardio"]
    crow = []
    for d, s in cardio:
        cs = cardio_stats(s)
        r = s["r"]
        unit = "rpm" if r["sport"] == "cycling" else "spm"
        crow.append(f"<tr><td>{d:%a}</td><td>{s['name']}</td><td>{nr.fmt_min(s['mins'])}</td><td>{f'{r['cad']:.0f} {unit}' if r['cad'] else '-'}</td>"
                    f"<td>{f'{cs['at80']:.0%}' if cs['at80'] is not None else '-'}</td><td>{cs['z2']:.0%}</td><td>{f'{r['hr']:.0f}' if r['hr'] else '-'}</td></tr>")
    h.append("<h2>Cardio</h2>" + ("<table><tr><th>Day</th><th>Session</th><th>Time</th><th>Cadence</th><th>At 80+ rpm</th><th>In Z2</th><th>Avg HR</th></tr>"
                                  + "".join(crow) + "</table>" if crow else "<div class='card muted'>No bike, run or swim this week.</div>"))
    if not any(s["mins"] >= 30 for d, s in cardio):
        notes.append("No cardio session of 30+ min: add one long, easy Z2 ride or run.")
    rm = sum(s["mins"] for d, s in cardio if s["r"]["sport"] == "running")
    prm = sum(s["mins"] for x in prev for s in x["ss"] if s["kind"] == "cardio" and s["r"]["sport"] == "running")
    if prm and rm > prm * 1.1:
        notes.append(f"Run time up {rm / prm - 1:.0%} on last week (keep it under ~10% a week: knee / ITB).")

    # ---- strength: volume, moves up, PRs, missing weights ----
    lifts = lifts_csv()
    wk_dates = {d.isoformat() for d in days_of(a, b)}
    this = [l for l in lifts if l["date"] in wk_dates and l["kind"] in ("work", "power", "burnout")]
    vol = lambda ls: sum(f(l["reps"]) * f(l["weight_lb"]) for l in ls)
    pvol = vol([l for l in lifts if pa.isoformat() <= l["date"] <= pb.isoformat() and l["kind"] in ("work", "power", "burnout")])
    sessions = sum(1 for x in wk for s in x["ss"] if s["kind"] == "strength")
    ups, prs = [], []
    for ex in sorted({l["exercise"] for l in this}):
        mine = [l for l in this if l["exercise"] == ex]
        before = [l for l in lifts if l["exercise"] == ex and l["date"] < a.isoformat() and l["kind"] in ("work", "power", "burnout")]
        top_now = max(f(l["weight_lb"]) for l in mine)
        if before:
            last_d = max(l["date"] for l in before)
            last = [l for l in before if l["date"] == last_d]
            sc = lambda ls: (max(f(l["weight_lb"]) for l in ls), sum(f(l["reps"]) for l in ls))
            if sc(mine) > sc(last):
                ups.append(ex)
            if top_now and top_now > max(f(l["weight_lb"]) for l in before):
                prs.append(f"{ex} {top_now:g} lb")
    flags = []
    for x in wk:
        for s in x["ss"]:
            if s["kind"] == "strength" and s["coach"] and s["coach"]["sets"]:
                flags += [f"{x['d']:%a} {s['name']}: {n}" for n, v, hr, miss in nr.set_lines(s["coach"]) if miss]
    h.append("<h2>Strength</h2><div class='card'>"
             f"<b>{sessions}</b> session{'s' if sessions != 1 else ''} &middot; volume <b>{vol(this):,.0f} lb</b>"
             + (f" (last week {pvol:,.0f})" if pvol else "") + "<div class='sub' style='margin-top:4px'>"
             + (f"Moved up: {', '.join(ups)}<br>" if ups else "No move beat its last session yet (first time logged, or same as last).<br>")
             + (f"New bests: {', '.join(prs)}<br>" if prs else "")
             + (f"<span class=miss>Missing weights: {', '.join(flags)}</span>" if flags else "") + "</div></div>")

    # ---- recovery (Garmin Connect) ----
    rec = {}
    rp = os.path.join(ir.ROOT, "data", "recovery.csv")
    if os.path.exists(rp):
        rec = {r["date"]: r for r in csv.DictReader(open(rp, encoding="utf-8"))}
    def avg(key, ds):
        v = [f(rec[d.isoformat()][key]) for d in ds if d.isoformat() in rec and rec[d.isoformat()][key]]
        return sum(v) / len(v) if v else None
    r_now, r_prev = avg("rhr", days_of(a, b)), avg("rhr", days_of(pa, pb))
    bb, stress, sleep = avg("body_battery_high", days_of(a, b)), avg("stress", days_of(a, b)), avg("sleep_h", days_of(a, b))
    if r_now:
        h.append("<h2>Recovery</h2><div class='card'>"
                 f"Resting HR <b>{r_now:.0f}</b>" + (f" (last week {r_prev:.0f}{', lower is fitter' if r_now < r_prev else ''})" if r_prev else "")
                 + (f" &middot; Body Battery peak {bb:.0f}" if bb else "") + (f" &middot; stress {stress:.0f}" if stress else "")
                 + (f" &middot; sleep {sleep:.1f} h" if sleep else " &middot; <span class='sub'>sleep / HRV: wear the watch overnight to track</span>") + "</div>")

    # ---- next week ----
    na, nb, nmin, nlabel, npts = nr.week_window(b + dt.timedelta(days=1))
    if pts < tpts:
        notes.insert(0, f"Points {pts}/{tpts}: {tpts - pts} short.")
    if avg_steps < 10000 and steps:
        notes.append(f"Steps averaged {avg_steps:,.0f}: {sum(s < 10000 for s in steps)} days under 10k.")
    h.append(f"<h2>Next week: {nlabel}</h2><div class='card'><b>Targets:</b> {npts} points &middot; {nr.fmt_min(nmin)} training "
             f"({na:%b %d} - {nb:%b %d})<div class='sub' style='margin-top:6px'>"
             + ("<br>".join("&bull; " + n for n in notes[:4]) if notes else "&bull; Every target hit. Keep the same rhythm.") + "</div></div>")
    h.append("</div></body></html>")

    msg = [f"`WEEKLY` **Ironman weekly · {a:%b %d} - {b:%b %d}** · {label}",
           f"**Day score:** {s_tot}/{s_tgt}" + (" · stretch hit" if s_tot >= s_str else " · hit" if s_tot >= s_tgt else " · missed") + f" · {s_hit}/{ndays} days hit",
           f"**Week grade {g}**: day score {s_tot}/{s_tgt} · training {pts}/{tpts} pts · {nr.fmt_min(tm)}/{nr.fmt_min(tmin)}",
           f"**Steps:** avg {avg_steps:,.0f} · {sum(s >= 10000 for s in steps)}/{ndays} days 10k+ · best day {best['d']:%a} ({best['total']} pts)"]
    if prs or ups:
        msg.append("**Strength:** " + ("new bests: " + ", ".join(prs) + " · " if prs else "") + (f"moved up: {', '.join(ups)}" if ups else ""))
    if r_now:
        msg.append(f"**Resting HR** {r_now:.0f}" + (f" (last week {r_prev:.0f})" if r_prev else ""))
    msg.append(f"**Next week ({nlabel}):** {npts} pts · {nr.fmt_min(nmin)}" + (" · fix: " + " / ".join(n.split(':')[0] for n in notes[:3]) if notes else ""))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"weekly_{a:%Y-%m-%d}.html")
    open(path, "w", encoding="utf-8").write("".join(h))
    return path, "\n".join(msg)


def post(day, rows=None, hist=None, open_it=True):
    sys.path.insert(0, ir.DV)
    import discord_voice as dv
    path, msg = build(day, rows, hist)
    if open_it:
        nr.open_chrome(path)
    pngs = [p for p in dv.render_png(path) if not nr.blank(p)]
    res = dv.post(msg, pngs, channel="ironman-progress")
    nr.archive(path, f"`WEEKLY` {os.path.basename(path)}")
    return res


if __name__ == "__main__":
    args = sys.argv[1:]
    day = dt.date.fromisoformat(args[args.index("--date") + 1]) if "--date" in args else dt.date.today()
    if "--post" in args:
        post(day, open_it="--no-open" not in args)
    else:
        path, msg = build(day)
        print(path)
        print(msg)
        if "--no-open" not in args:
            nr.open_chrome(path)
