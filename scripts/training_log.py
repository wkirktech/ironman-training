"""Training Log page for Discord #ironman-data, built from the export CSVs.

python training_log.py [--post]   writes reports/training_log.html (+ PNG pages) and data/export/ironman_data.zip

Page 1: main-lift progress (top set + estimated max, 2024 -> now), last 3 sessions per strength move with a trend
mark and personal best. Page 2: the last 14 days (steps, grade, points, workouts).
"""
import csv, datetime as dt, os, sys, zipfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ironman_report as ir

EXP = os.path.join(ir.ROOT, "data", "export")
HTML = os.path.join(ir.ROOT, "reports", "training_log.html")
ZIP = os.path.join(EXP, "ironman_data.zip")
MAIN = ["Front Squat", "Bench Press", "Deadlift", "Overhead Press"]
TOP, EST = "#257de0", "#f47230"   # dataviz categorical slots 1-2
CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#f6f7f9;color:#1d2433;margin:0}
.wrap{max-width:760px;margin:0 auto;padding:20px}h1{font-size:24px;margin:0}h2{font-size:17px;margin:22px 0 8px}
.sub{color:#5b6475;font-size:13px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.card{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:10px 12px}.card h3{margin:0;font-size:15px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ec;border-radius:8px;font-size:13px}
th,td{padding:6px 8px;border-bottom:1px solid #eef0f4;text-align:left;vertical-align:top}th{background:#f0f2f6;font-weight:600}
td:nth-child(1),td:nth-child(3){white-space:nowrap}.up{color:#008a17;font-weight:600}.down{color:#d03b3b;font-weight:600}.muted{color:#8a92a3}"""


def canon(ex):
    """Old-sheet and watch names -> one name per main lift (None for everything else)."""
    e = ex.lower()
    if "kb" in e or "single" in e or e.startswith("sl "):
        return None
    if "front squat" in e:
        return "Front Squat"
    if "bench" in e:
        return "Bench Press"
    if "deadlift" in e:
        return "Deadlift"
    if "oh press" in e or "overhead press" in e:
        return "Overhead Press"
    return None


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def e1rm(w, r):
    return w * (1 + min(r, 12) / 30) if r else w


def lift_chart(pts):
    """pts = [(date, top, est)] -> inline SVG, one axis (lb), two lines."""
    if not pts:
        return "<div class='muted' style='padding:30px 0'>No sets yet</div>"
    W, H, L, R, T, B = 340, 150, 34, 12, 10, 22
    d0, d1 = pts[0][0], pts[-1][0]
    span = max(1, (d1 - d0).days)
    vals = [v for p in pts for v in p[1:]]
    lo, hi = min(vals) * 0.9, max(vals) * 1.05
    x = lambda d: L + (d - d0).days / span * (W - L - R)
    y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo or 1))
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%'>"]
    for v in (lo + (hi - lo) * k / 3 for k in range(4)):
        g.append(f"<line x1='{L}' x2='{W - R}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='#eef0f4'/>"
                 f"<text x='{L - 4}' y='{y(v) + 4:.1f}' font-size='10' text-anchor='end' fill='#8a92a3'>{v:.0f}</text>")
    for col, i in ((EST, 2), (TOP, 1)):
        g.append(f"<polyline fill='none' stroke='{col}' stroke-width='2' points='{' '.join(f'{x(p[0]):.1f},{y(p[i]):.1f}' for p in pts)}'/>")
        for p in pts:
            g.append(f"<circle cx='{x(p[0]):.1f}' cy='{y(p[i]):.1f}' r='2.5' fill='{col}' stroke='#fff' stroke-width='1'/>")
    for d in sorted({dt.date(d0.year, 1, 1)} | {dt.date(yy, 1, 1) for yy in range(d0.year + 1, d1.year + 1)}):
        if d0 <= d <= d1:
            g.append(f"<text x='{x(d):.1f}' y='{H - 6}' font-size='10' text-anchor='middle' fill='#8a92a3'>{d.year}</text>")
    g.append(f"<text x='{L}' y='{H - 6}' font-size='10' fill='#8a92a3'>{d0:%b %y}</text>"
             f"<text x='{W - R}' y='{H - 6}' font-size='10' text-anchor='end' fill='#8a92a3'>{d1:%b %y}</text></svg>")
    return "".join(g)


def compact(sets):
    """[(reps, weight, hold)] -> '3×6 @ 60' / '30 + 10' / '2×60s'."""
    if not any(r or h for r, w, h in sets):   # old-sheet aux: weights per round only
        ws = [w for r, w, h in sets if w]
        return f"{len(sets)} rounds @ " + (f"{min(ws):g}" if min(ws) == max(ws) else f"{min(ws):g}-{max(ws):g}")
    vals = [f"{int(h)}s" if h else (str(int(r)) if r else "-") for r, w, h in sets]
    ws = {w for r, w, h in sets}
    s = f"{len(vals)}×{vals[0]}" if len(vals) > 1 and len(set(vals)) == 1 else " + ".join(vals)
    return s + (f" @ {ws.pop():g}" if len(ws) == 1 and next(iter(ws)) else "")


def score(sets):
    return sum((r or 1) * (w or 1) + h for r, w, h in sets)


def build():
    lifts = list(csv.DictReader(open(os.path.join(EXP, "lifts.csv"), encoding="utf-8")))
    days = {r["date"]: r for r in csv.DictReader(open(os.path.join(EXP, "days.csv"), encoding="utf-8"))}

    # ---- main lifts: per session date, top set weight + best estimated max ----
    per = defaultdict(lambda: defaultdict(list))
    for l in lifts:
        c = canon(l["exercise"])
        if c and l["kind"] == "work" and f(l["weight_lb"]):
            per[c][l["date"]].append((f(l["reps"]), f(l["weight_lb"])))
    cards = []
    for name in MAIN:
        pts = sorted((dt.date.fromisoformat(d), max(w for r, w in ss), max(e1rm(w, r) for r, w in ss)) for d, ss in per[name].items())
        best = max(pts, key=lambda p: p[1]) if pts else None
        last = pts[-1] if pts else None
        head = (f"best {best[1]:g} lb ({best[0]:%b %Y}) &middot; last {last[1]:g} ({last[0]:%b %d %Y})" if pts else "")
        cards.append(f"<div class='card'><h3>{name}</h3><div class='sub'>{head}</div>{lift_chart(pts)}</div>")

    # ---- strength moves (watch + old aux): last 3 sessions, trend, personal best ----
    moves = defaultdict(lambda: defaultdict(list))
    for l in lifts:
        if ":" in l["exercise"] or canon(l["exercise"]) or l["kind"] not in ("work", "burnout", "hold", "aux"):
            continue
        if l["source"].startswith("sheet") and dt.date.fromisoformat(l["date"]) < dt.date.today() - dt.timedelta(days=120):
            continue   # old aux moves only while recent; the watch keeps everything
        if not (f(l["reps"]) or f(l["weight_lb"]) or f(l["hold_s"])):
            continue   # empty taps (e.g. aux rounds ticked with no reps)
        moves[l["exercise"]][l["date"]].append((f(l["reps"]), f(l["weight_lb"]), f(l["hold_s"])))
    rows = []
    for ex, by in sorted(moves.items(), key=lambda kv: max(kv[1]), reverse=True):
        ds = sorted(by)
        last3 = ds[-3:]
        cells = " &rarr; ".join(compact(by[d]) for d in last3)
        tr = ""
        if len(ds) >= 2:
            a, b = score(by[ds[-2]]), score(by[ds[-1]])
            tr = "<span class=up>&uarr;</span>" if b > a else "<span class=down>&darr;</span>" if b < a else "="
        allsets = [s for d in ds for s in by[d]]
        w = max(s[1] for s in allsets)
        pb = f"{w:g} lb" if w else (f"{max(s[2] for s in allsets):g}s" if any(s[2] for s in allsets) else f"{max(s[0] for s in allsets):g} reps")
        rows.append(f"<tr><td>{ex}</td><td>{cells}</td><td>{tr or '<span class=muted>new</span>'}</td><td>{pb}</td>"
                    f"<td>{dt.date.fromisoformat(ds[-1]):%b %d}</td></tr>")

    # ---- last 14 days ----
    today = dt.date.today()
    drows = []
    for i in range(13, -1, -1):
        d = (today - dt.timedelta(days=i)).isoformat()
        r = days.get(d, {})
        dash = "<span class=muted>-</span>"
        steps = f"{int(r['steps']):,}" if r.get("steps") else dash
        drows.append(f"<tr><td>{dt.date.fromisoformat(d):%a %b %d}</td><td>{steps}</td><td>{(r.get('step_grade') or '-').replace('<', '&lt;')}</td>"
                     f"<td>{r.get('points') if r.get('points') not in (None, '', '0') else dash}</td>"
                     f"<td>{(r.get('training_grade') or '-').replace('<', '&lt;')}</td><td>{r.get('workouts') or dash}</td></tr>")

    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Training log {today}</title><style>{CSS}</style></head><body><div class='wrap'>",
         f"<h1>Training log</h1><div class='sub'>{today:%a %b %d %Y} &middot; old Google Sheet (2024 - 2026) + Iron Coach watch</div>",
         "<h2>Main lifts</h2><div class='sub'><span style='color:#257de0'>&#9632;</span> top set (lb) &middot; "
         "<span style='color:#f47230'>&#9632;</span> estimated max (top set reps, Epley)</div><div class='grid' style='margin-top:6px'>" + "".join(cards) + "</div>",
         "<h2>Strength moves</h2><table><tr><th>Move</th><th>Last 3 sessions</th><th>Trend</th><th>Best</th><th>Last</th></tr>"
         + ("".join(rows) or "<tr><td colspan=5 class=muted>No sets yet</td></tr>") + "</table>",
         "<h2>Last 14 days</h2><table><tr><th>Day</th><th>Steps</th><th>Step grade</th><th>Points</th><th>Training</th><th>Workouts</th></tr>"
         + "".join(drows) + "</table><div class='sub'>Raw data: ironman_data.zip (lifts, days, sessions CSV).</div></div></body></html>"]
    os.makedirs(os.path.dirname(HTML), exist_ok=True)
    open(HTML, "w", encoding="utf-8").write("".join(h))
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for n in ("lifts", "days", "sessions"):
            z.write(os.path.join(EXP, n + ".csv"), n + ".csv")
    return HTML, ZIP


def post(day=None):
    """Render and post to #ironman-data: PNG pages + the HTML file + the CSV zip."""
    sys.path.insert(0, ir.DV)
    import discord_voice as dv
    from nightly_report import blank
    html, z = build()
    pngs = [p for p in dv.render_png(html) if not blank(p)]
    day = day or dt.date.today()
    return dv.post(f"`TRAINING LOG` **Training log · {day:%a %b %d}** · lift progress, strength moves, last 14 days. "
                   "Open the .html on the PC; the .zip has the raw CSVs.", pngs + [html, z], channel="ironman-data")


if __name__ == "__main__":
    if "--post" in sys.argv:
        post()
    else:
        print(build())
