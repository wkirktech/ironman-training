"""Monthly Ironman report: posted on the last day of each month by the nightly task.

python monthly_report.py [--date YYYY-MM-DD] [--post] [--no-open]
The nightly answers "did I do today", the weekly "am I consistent". This one zooms out: am I on track for race day?
  1 checkpoint scorecard (next checkpoint's targets vs your best since the last one) + plan timeline
  2 readiness per sport (longest session vs race-day leg), month calendar colored by training points
  3 weekly hours vs target, aerobic trend (run pace and bike rpm at easy HR), resting HR trend
  4 strength (estimated max per main lift), injury watch (run volume jumps, knee nights), next month's focus
"""
import csv, datetime as dt, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ironman_report as ir
import nightly_report as nr
import training_log as tl

OUT = os.path.join(ir.ROOT, "reports", "monthly")
PLAN_START = dt.date(2026, 11, 24)
PHASES = [("Foundation", dt.date(2026, 11, 24), dt.date(2027, 1, 4)), ("Base", dt.date(2027, 1, 5), dt.date(2027, 3, 29)),
          ("Build", dt.date(2027, 3, 30), dt.date(2027, 6, 20)), ("Peak + taper", dt.date(2027, 6, 21), ir.RACE)]
PHASE_COL = ["#a8d0f5", "#5ea8ec", "#257de0", "#16529b"]   # one hue, light -> dark = further into the plan
# Checkpoints as numbers: (date, [(sport, unit, target, label)]). unit "mi" = distance, "min" = longest session time.
CHECKS = [(dt.date(2026, 12, 31), [("swimming", "yd", 500, "Swim 500 yd non-stop"), ("cycling", "min", 60, "Ride 60+ min at 80+ rpm, Z2"),
                                   ("running", "mi", 4.5, "Long run 4.5-5 mi in Z2")]),
          (dt.date(2027, 2, 28), [("swimming", "yd", 1000, "Swim 1,000 yd continuous"), ("cycling", "min", 120, "Ride 30 mi (or 2 h indoors)"),
                                  ("running", "mi", 6, "Run 6 mi")]),
          (dt.date(2027, 3, 31), [("swimming", "yd", 1760, "Swim 1 mi in the pool"), ("cycling", "mi", 40, "Ride 40 mi at 14+ mph"),
                                  ("running", "mi", 8, "Run 8 mi")]),
          (dt.date(2027, 5, 31), [("swimming", "yd", 2112, "1.2 mi open water, wetsuit"), ("cycling", "mi", 50, "Ride 50 mi"),
                                  ("running", "mi", 10, "Run 10 mi")]),
          (dt.date(2027, 6, 27), [("swimming", "yd", 2112, "Rehearsal swim 1.2 mi"), ("cycling", "mi", 56, "Rehearsal ride 56 mi at 15 mph"),
                                  ("running", "mi", 4, "Run 3-4 mi off the bike")])]
RACE_LEG_MIN = {"swimming": 55, "cycling": 265, "running": 170}   # realistic race-day leg times (ironman_report.PROJECTION)
SEQ = ["#eef0f4", "#c4ebd9", "#7fd3ae", "#1baf7a", "#0a7a52"]       # calendar: 0, 1-2, 3-4, 5-6, 7+ points
GREEN, ORANGE, BLUE, INK, MUTED = "#008a17", "#eb6834", "#257de0", "#1d2433", "#8a92a3"


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def month_days(day):
    a = day.replace(day=1)
    b = (a + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    return a, b


def value(r, unit):
    return r["mi"] * 1760 if unit == "yd" else r["mi"] if unit == "mi" else r["mins"]


def fmt_val(v, unit):
    return f"{v:,.0f} yd" if unit == "yd" else f"{v:.1f} mi" if unit == "mi" else nr.fmt_min(v)


def calendar(a, b, pts):
    """Month grid, Mon-Sun rows, each day colored by its training points (one hue, darker = more)."""
    lvl = lambda p: 0 if not p else 1 if p < 3 else 2 if p < 5 else 3 if p < 7 else 4
    cells = ["<table style='table-layout:fixed;text-align:center'><tr>" + "".join(f"<th style='text-align:center'>{d}</th>" for d in "MTWTFSS") + "</tr><tr>"]
    cells += ["<td></td>"] * a.weekday()
    d = a
    while d <= b:
        p = pts.get(d)
        col = SEQ[lvl(p)] if p is not None else "#fafbfc"
        ink = "#fff" if p is not None and lvl(p) >= 3 else INK
        cells.append(f"<td style='background:{col};color:{ink};border:2px solid #fff;border-radius:6px;padding:6px 0'>"
                     f"<div style='font-size:11px;opacity:.7'>{d.day}</div><b>{p if p else ('-' if p is not None else '')}</b></td>")
        if d.weekday() == 6 and d != b:
            cells.append("</tr><tr>")
        d += dt.timedelta(days=1)
    return "".join(cells) + "</tr></table>"


def timeline(day):
    """Plan phases as one bar, checkpoints as ticks, a marker for today."""
    W, H, L, R = 700, 70, 10, 10
    t0, t1 = PHASES[0][1], ir.RACE
    x = lambda d: L + (d - t0).days / (t1 - t0).days * (W - L - R)
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%'>"]
    for (name, a, b), col in zip(PHASES, PHASE_COL):
        g.append(f"<rect x='{x(a) + 1:.1f}' y='22' width='{x(b) - x(a) - 2:.1f}' height='16' rx='4' fill='{col}'/>"
                 f"<text x='{(x(a) + x(b)) / 2:.1f}' y='16' font-size='11' text-anchor='middle' fill='{INK}'>{name}</text>")
    for d, _ in CHECKS:
        g.append(f"<line x1='{x(d):.1f}' x2='{x(d):.1f}' y1='20' y2='44' stroke='{INK}' stroke-width='1.5'/>"
                 f"<text x='{x(d):.1f}' y='58' font-size='10' text-anchor='middle' fill='{MUTED}'>{d:%b %d}</text>")
    xd = x(min(max(day, t0), t1))
    g.append(f"<circle cx='{xd:.1f}' cy='30' r='6' fill='{ORANGE}' stroke='#fff' stroke-width='2'/>"
             "</svg>")
    return "".join(g)


def bars(vals, labels, hi, line=None, colors=None, fmt=str, W=340, H=140, ticks=None):
    L, T, B = 8, 14, 22
    n = max(1, len(vals))
    bw = (W - 2 * L) / n
    y = lambda v: T + (H - T - B) * (1 - min(v, hi) / hi) if hi else H - B
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%'>"]
    for i, v in enumerate(vals):
        x0 = L + i * bw + bw * 0.2
        if v:
            g.append(f"<rect x='{x0:.1f}' y='{y(v):.1f}' width='{bw * 0.6:.1f}' height='{H - B - y(v):.1f}' rx='4' fill='{(colors or [BLUE] * n)[i]}'/>"
                     f"<text x='{x0 + bw * 0.3:.1f}' y='{y(v) - 3:.1f}' font-size='10' text-anchor='middle' fill='{INK}'>{fmt(v)}</text>")
        g.append(f"<text x='{x0 + bw * 0.3:.1f}' y='{H - 6}' font-size='10' text-anchor='middle' fill='{MUTED}'>{labels[i]}</text>")
    for i, t in enumerate(ticks or []):   # per-bar target: a short dashed line across the bar
        if t:
            x0 = L + i * bw + bw * 0.1
            g.append(f"<line x1='{x0:.1f}' x2='{x0 + bw * 0.8:.1f}' y1='{y(t):.1f}' y2='{y(t):.1f}' stroke='{INK}' stroke-width='1.5' stroke-dasharray='4 3'/>")
    if line:
        g.append(f"<line x1='{L}' x2='{W - L}' y1='{y(line):.1f}' y2='{y(line):.1f}' stroke='{INK}' stroke-dasharray='4 3' opacity='0.5'/>")
    return "".join(g) + "</svg>"


def rhr_chart(rec, a, b):
    """Daily resting HR (grey dots) + 7-day average (blue line), the last 60 days up to b."""
    days = [b - dt.timedelta(days=i) for i in range(59, -1, -1)]
    pts = [(d, f(rec[d.isoformat()]["rhr"])) for d in days if d.isoformat() in rec and f(rec[d.isoformat()]["rhr"])]
    if len(pts) < 5:
        return "<div class='muted'>Not enough resting HR data yet.</div>"
    W, H, L, R, T, B = 340, 140, 28, 8, 10, 22
    vals = [v for d, v in pts]
    lo, hi = min(vals) - 2, max(vals) + 2
    x = lambda d: L + (d - days[0]).days / 59 * (W - L - R)
    y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%'>"]
    for v in (lo + (hi - lo) * k / 3 for k in range(4)):
        g.append(f"<line x1='{L}' x2='{W - R}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='#eef0f4'/>"
                 f"<text x='{L - 4}' y='{y(v) + 4:.1f}' font-size='10' text-anchor='end' fill='{MUTED}'>{v:.0f}</text>")
    for d, v in pts:
        g.append(f"<circle cx='{x(d):.1f}' cy='{y(v):.1f}' r='2.5' fill='#c9ced8'/>")
    avg = []
    for d, v in pts:
        win = [w for dd, w in pts if 0 <= (d - dd).days < 7]
        avg.append((d, sum(win) / len(win)))
    g.append(f"<polyline fill='none' stroke='{BLUE}' stroke-width='2' points='{' '.join(f'{x(d):.1f},{y(v):.1f}' for d, v in avg)}'/>")
    g.append(f"<text x='{L}' y='{H - 6}' font-size='10' fill='{MUTED}'>{days[0]:%b %d}</text>"
             f"<text x='{W - R}' y='{H - 6}' font-size='10' text-anchor='end' fill='{MUTED}'>{days[-1]:%b %d}</text></svg>")
    return "".join(g)


def build(day, rows=None, hist=None):
    rows = rows if rows is not None else ir.load()
    hist = hist if hist is not None else nr.steps_history()
    a, b = month_days(day)
    pa, pb = month_days(a - dt.timedelta(days=1))
    end = min(b, day)
    span = [a + dt.timedelta(days=i) for i in range((end - a).days + 1)]

    # ---- points, minutes, targets per day (each plan week's target spread over its days) ----
    pts, mins, exp_pts, exp_min = {}, {}, 0.0, 0.0
    for d in span:
        ss, _ = nr.day_sessions(rows, d)
        pts[d] = sum(v for k, v in nr.day_points(ss))
        mins[d] = sum(x["mins"] for x in ss if x["kind"] != "walk")
        wa, wb, wmin, wl, wpts = nr.week_window(d)
        n = (wb - wa).days + 1
        exp_pts += wpts / n
        exp_min += wmin / n
    tot_pts, tot_min = sum(pts.values()), sum(mins.values())
    trained = sum(p >= 3 for p in pts.values())
    steps = [hist[d] for d in span if hist.get(d) is not None]
    g = nr.pt_grade  # noqa
    ratio = tot_pts / exp_pts if exp_pts else 0
    mgrade = next((gr for t, gr in ((1.4, "A+++"), (1.2, "A+"), (1.0, "A"), (0.85, "B"), (0.7, "C")) if ratio >= t), "<C")

    css = nr.CSS + """.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}.hit{color:#008a17;font-weight:600}
.miss{color:#d03b3b;font-weight:600}.muted{color:#8a92a3}"""
    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Monthly {a:%Y-%m}</title><style>{css}</style></head><body><div class='wrap'>",
         f"<h1>{a:%B %Y}: race readiness</h1><div class='sub'>{(ir.RACE - end).days} days to IRONMAN 70.3 Oregon (Jul 18)"
         + (" &middot; month in progress" if end < b else "") + "</div>"]
    tiles = [(mgrade.replace("<", "&lt;"), f"month grade ({tot_pts:.0f} / {exp_pts:.0f} pts)"),
             (nr.fmt_min(tot_min), f"training (target {nr.fmt_min(exp_min)})"),
             (f"{trained}/{len(span)}", "days at C or better"),
             (f"{sum(steps) / len(steps):,.0f}" if steps else "n/a", f"avg steps &middot; {sum(s >= 10000 for s in steps)} days 10k+")]
    h.append("<div class='tiles'>" + "".join(f"<div class='tile'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for v, l in tiles) + "</div>")

    # ---- plan timeline + checkpoint scorecard ----
    nxt = next(((d, items) for d, items in CHECKS if d >= end), CHECKS[-1])
    prev_ck = max([d for d, _ in CHECKS if d < nxt[0]] + [PLAN_START])
    phase = next((p for p in PHASES if p[1] <= end <= p[2]), PHASES[0])
    h.append(f"<h2>Where you are: {phase[0]}</h2><div class='card'>{timeline(end)}"
             f"<div class='sub'>Orange dot = today. Ticks = checkpoints. The bar ends on race day, Jul 18.</div></div>")
    since = [r for r in rows if prev_ck <= r["t"].date() <= end]
    sc, on = [], 0
    for sport, unit, target, label in nxt[1]:
        mine = [r for r in since if r["sport"] == sport]
        best = max(mine, key=lambda r: value(r, unit)) if mine else None
        v = value(best, unit) if best else 0
        pct = min(1, v / target)
        on += v >= target
        col = GREEN if v >= target else (BLUE if pct >= 0.6 else ORANGE)
        extra = f" &middot; {best['cad']:.0f} rpm" if best and sport == "cycling" and best["cad"] else ""
        sc.append(f"<tr><td style='width:200px'>{label}</td><td><div class='bar'><div style='width:{pct * 100:.0f}%;background:{col}'></div></div></td>"
                  f"<td style='width:150px'>{fmt_val(v, unit) if best else '<span class=muted>not yet</span>'}{extra}</td>"
                  f"<td style='width:60px' class='{'hit' if v >= target else 'miss'}'>{pct:.0%}</td></tr>")
    days_to = (nxt[0] - end).days
    h.append(f"<h2>Checkpoint {nxt[0]:%b %d}: {on}/{len(nxt[1])} hit &middot; {days_to} days left</h2>"
             f"<table>{''.join(sc)}</table><div class='sub'>Best session since {prev_ck:%b %d} vs the checkpoint target.</div>")

    # ---- readiness per sport ----
    rd = []
    for sport in ("swimming", "cycling", "running"):
        mine = [r for r in rows if r["sport"] == sport and r["t"].date() <= end]
        month = [r for r in mine if a <= r["t"].date() <= end]
        longest = max((r["mins"] for r in mine if r["t"].date() >= end - dt.timedelta(days=42)), default=0)
        pct = min(1, longest / RACE_LEG_MIN[sport])
        rd.append(f"<tr><td style='width:70px'><b>{ir.NAME[sport]}</b></td><td><div class='bar'><div style='width:{pct * 100:.0f}%;background:{ir.COLOR[sport]}'></div></div></td>"
                  f"<td style='width:110px'>{nr.fmt_min(longest) if longest else '-'} / {nr.fmt_min(RACE_LEG_MIN[sport])}</td>"
                  f"<td style='width:150px' class='sub'>{len(month)} session{'s' if len(month) != 1 else ''}, {nr.fmt_min(sum(r['mins'] for r in month)) if month else '0m'} this month</td></tr>")
    h.append("<h2>Race readiness</h2><table>" + "".join(rd) + "</table>"
             "<div class='sub'>Longest session in the last 6 weeks vs your realistic race-day time for that leg. 100% = you've done the full leg's time.</div>")

    # ---- calendar + weekly hours ----
    weeks = defaultdict(float)
    wexp = defaultdict(float)   # each week's target = the daily share of its plan week's minutes (sick days = 0)
    for d in span:
        mon = d - dt.timedelta(days=d.weekday())
        weeks[mon] += mins[d] / 60
        wa, wb, wmin, wl, wpts = nr.week_window(d)
        wexp[mon] += wmin / 60 / ((wb - wa).days + 1)
    wk = sorted(weeks)
    h.append("<div class='grid2' style='margin-top:14px'>"
             f"<div class='card'><h3>Training points by day</h3><div class='sub'>darker = more points &middot; 3+ = grade C</div>{calendar(a, end, pts)}</div>"
             f"<div class='card'><h3>Training hours by week</h3><div class='sub'>dashed = that week's target (walks not counted; sick days 0)</div>"
             + bars([weeks[w] for w in wk], [f"{w:%b %d}" for w in wk], max([3.5] + [weeks[w] * 1.2 for w in wk] + [max(wexp.values()) * 1.2]),
                    None, [GREEN if weeks[w] >= wexp[w] else ORANGE for w in wk], lambda v: f"{v:.1f}h", ticks=[wexp[w] for w in wk]) + "</div></div>")

    # ---- aerobic trend: run pace and bike rpm at easy HR, per month (last 4) ----
    months = []
    m = a
    for _ in range(4):
        months.insert(0, m)
        m = month_days(m - dt.timedelta(days=1))[0]
    trend = []
    for m0 in months:
        m1 = month_days(m0)[1]
        runs = [r for r in rows if r["sport"] == "running" and m0 <= r["t"].date() <= m1 and r["mi"] >= 1 and r["hr"] and r["hr"] <= 135]
        rides = [r for r in rows if r["sport"] == "cycling" and m0 <= r["t"].date() <= m1 and r["mins"] >= 10 and r["cad"]]
        pace = sum(r["mins"] for r in runs) / sum(r["mi"] for r in runs) if runs else None
        rhr = sum(r["hr"] for r in runs) / len(runs) if runs else None
        rpm = sum(r["cad"] * r["mins"] for r in rides) / sum(r["mins"] for r in rides) if rides else None
        trend.append(f"<tr><td>{m0:%b %Y}</td><td>{ir.mmss(pace) + '/mi' if pace else '-'}</td><td>{f'{rhr:.0f}' if rhr else '-'}</td>"
                     f"<td>{len(runs) or '-'}</td><td>{f'{rpm:.0f}' if rpm else '-'}</td><td>{len(rides) or '-'}</td></tr>")
    h.append("<h2>Aerobic engine</h2><table><tr><th>Month</th><th>Easy run pace</th><th>Avg HR</th><th>Runs</th><th>Bike rpm</th><th>Rides</th></tr>"
             + "".join(trend) + "</table><div class='sub'>Easy runs = 1+ mi at avg HR 135 or under. Faster pace at the same HR = fitter. "
             "Bike rpm is time-weighted; the target is 80 now, 88 by Feb 28.</div>")

    # ---- recovery ----
    rec = {}
    rp = os.path.join(ir.ROOT, "data", "recovery.csv")
    if os.path.exists(rp):
        rec = {r["date"]: r for r in csv.DictReader(open(rp, encoding="utf-8"))}
    def mavg(key, m0, m1):
        v = [f(r[key]) for k, r in rec.items() if m0.isoformat() <= k <= m1.isoformat() and f(r[key])]
        return sum(v) / len(v) if v else None
    rh, rhp = mavg("rhr", a, end), mavg("rhr", pa, pb)
    bb, st = mavg("body_battery_high", a, end), mavg("stress", a, end)
    # ---- strength ----
    lifts = list(csv.DictReader(open(os.path.join(tl.EXP, "lifts.csv"), encoding="utf-8"))) if os.path.exists(os.path.join(tl.EXP, "lifts.csv")) else []
    best = defaultdict(dict)
    for l in lifts:
        c = tl.canon(l["exercise"])
        if c and l["kind"] == "work" and f(l["weight_lb"]):
            dd = dt.date.fromisoformat(l["date"])
            key = "now" if a <= dd <= end else "before" if dd < a else None
            if key:
                best[c][key] = max(best[c].get(key, 0), tl.e1rm(f(l["weight_lb"]), f(l["reps"])))
    srows = []
    for name in tl.MAIN:
        bn, bp = best[name].get("now"), best[name].get("before")
        delta = f"<span class=hit>+{bn - bp:.0f}</span>" if bn and bp and bn > bp else (f"{bn - bp:.0f}" if bn and bp else "")
        srows.append(f"<tr><td>{name}</td><td>{f'{bn:.0f}' if bn else '<span class=muted>not lifted</span>'}</td><td>{f'{bp:.0f}' if bp else '-'}</td><td>{delta}</td></tr>")
    h.append("<div class='grid2' style='margin-top:14px'>"
             f"<div class='card'><h3>Resting HR</h3><div class='sub'>grey = daily, blue = 7-day average &middot; lower = fitter"
             + (f" &middot; {a:%b} avg {rh:.0f}" if rh else "") + (f" vs {pa:%b} {rhp:.0f}" if rhp else "") + "</div>"
             + rhr_chart(rec, a, end)
             + (f"<div class='sub'>Body Battery peak avg {bb:.0f} &middot; stress avg {st:.0f}. Sleep and HRV need the watch on overnight.</div>" if bb else "")
             + "</div><div class='card'><h3>Strength: estimated max (lb)</h3><table><tr><th>Lift</th><th>This month</th><th>Best before</th><th></th></tr>"
             + "".join(srows) + "</table><div class='sub'>Epley from your best set. Self-reported lifts count.</div></div></div>")

    # ---- injury watch ----
    notes = []
    run_wk = defaultdict(float)
    for r in rows:
        d = r["t"].date()
        if r["sport"] == "running" and a - dt.timedelta(days=28) <= d <= end:
            run_wk[d - dt.timedelta(days=d.weekday())] += r["mins"]
    rw = sorted(run_wk)
    for p, q in zip(rw, rw[1:]):
        if q >= a - dt.timedelta(days=a.weekday()) and run_wk[p] >= 20 and run_wk[q] > run_wk[p] * 1.1:
            notes.append(f"Run time week of {q:%b %d}: {run_wk[q]:.0f} min, up {run_wk[q] / run_wk[p] - 1:.0%} (keep jumps near 10%: ITB).")
    knee = sum(1 for d in span if "Knee night" in dict(nr.day_points(nr.day_sessions(rows, d)[0])))
    h.append("<h2>Injury watch</h2><div class='card'>"
             f"Knee nights: <b>{knee}</b> of {len(span)} days ({knee / len(span):.0%}, aim 5 a week)<div class='sub' style='margin-top:4px'>"
             + ("<br>".join(notes) if notes else "Run volume rose safely (no week jumped more than ~10%).") + "</div></div>")

    # ---- next month ----
    na = b + dt.timedelta(days=1)
    mid = na + dt.timedelta(days=14)   # the phase covering most of next month
    nphase = next((p for p in PHASES if p[1] <= mid <= p[2]), PHASES[-1])
    focus = next((x[3] for x in ir.PLAN if x[0] == nphase[0]), "")
    hours = next((x[2] for x in ir.PLAN if x[0] == nphase[0]), "")
    fixes = [label for sport, unit, target, label in nxt[1]
             if max((value(r, unit) for r in since if r["sport"] == sport), default=0) < target]
    h.append(f"<h2>Next month: {na:%B} ({nphase[0]}, {hours} a week)</h2><div class='card'>{focus}"
             + (f"<div class='sub' style='margin-top:6px'><b>Still open for {nxt[0]:%b %d}:</b> {'; '.join(fixes)}</div>" if fixes else "")
             + "</div>")
    if any(end == d for d, _ in CHECKS):
        h.append("<div class='card' style='margin-top:10px;border-color:#257de0'><b>Checkpoint day.</b> Open a Claude session for the written "
                 "review: what worked, what to change, and the plan for the next block.</div>")
    h.append("</div></body></html>")

    msg = [f"`MONTHLY` **Ironman monthly · {a:%B %Y}** · {phase[0]} · {(ir.RACE - end).days} days to go",
           f"**Month grade {mgrade}**: {tot_pts:.0f}/{exp_pts:.0f} pts · training {nr.fmt_min(tot_min)}/{nr.fmt_min(exp_min)} · {trained} days at C+",
           f"**Checkpoint {nxt[0]:%b %d}:** {on}/{len(nxt[1])} targets hit, {days_to} days left"
           + (f" · open: {'; '.join(fixes)}" if fixes else ""),
           ]
    if rh:
        msg.append(f"**Resting HR** {rh:.0f}" + (f" (vs {rhp:.0f} in {pa:%b})" if rhp else ""))
    msg.append(f"**Next month:** {nphase[0]}, {hours} a week")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"monthly_{a:%Y-%m}.html")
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
    nr.archive(path, f"`MONTHLY` {os.path.basename(path)}")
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
