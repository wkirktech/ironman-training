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
# Plan weeks: mirror of nightly_report.WEEKS (start, end, training min target, label, points target).
# Copied, not imported, so the phone server never loads the FIT stack. Update both together.
WEEKS = [(dt.date(2026, 12, 1), dt.date(2026, 12, 9), 0, "Sick (paused)", 0),
         (dt.date(2026, 12, 10), dt.date(2026, 12, 13), 70, "Comeback week 1 (short)", 12),
         (dt.date(2026, 12, 14), dt.date(2026, 12, 20), 180, "Comeback week 2", 20),
         (dt.date(2026, 12, 21), dt.date(2026, 12, 27), 180, "Comeback week 3", 20),
         (dt.date(2026, 12, 28), dt.date(2027, 1, 3), 120, "Dead week", 14)]
FOUNDATION_MIN, FOUNDATION_PTS = 180, 28
PHASES = [("Restart plan", dt.date(2026, 12, 10), dt.date(2027, 1, 3)), ("Foundation", dt.date(2027, 1, 4), RACE)]
STEP_GOAL = 10000
WEEK_GOALS = {"Grip": 3, "Bands": 3, "Knee night": 7}
# Main lifts: every name they had in the old sheet and on the watch.
LIFTS = {"Front squat": ("BB Front Squats", "Front Squat", "BB Front Squats/Power Clean"),
         "Bench": ("BB Bench Press", "Bench Press", "Bench Press pyramid", "BB Bench Press + Snatch Balance"),
         "Deadlift": ("Dead Stop Trap Bar DL", "Trap Bar Deadlift", "BB Deadlift"),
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


def load():
    days = {r["date"]: r for r in _read("days.csv")}
    sessions = _read("sessions.csv")
    e1 = {}   # (lift, date) -> best Epley e1RM that day
    for r in _read("lifts.csv"):
        if r["kind"] not in ("work", "pyramid", "power"):
            continue
        lift = next((k for k, names in LIFTS.items() if r["exercise"] in names), None)
        w, n = _num(r["weight_lb"]), _num(r["reps"])
        if not lift or not w or not n or n > 10:
            continue
        v = w * (1 + n / 30) if n > 1 else w
        key = (lift, r["date"])
        if v > e1.get(key, (0,))[0]:
            e1[key] = (round(v), f"{w:g} x {n:g}")
    grip = [dict(date=r["date"], right=int(r["right"]), left=int(r["left"])) for r in
            csv.DictReader(open(GRIP, encoding="utf-8"))] if os.path.exists(GRIP) else []
    # every calendar day from the first record to today, so gaps show as gaps
    first = min([dt.date.fromisoformat(d) for d in days] or [TODAY()])
    rows, d = [], first
    while d <= max(TODAY(), first):
        r = days.get(d.isoformat(), {})
        it = _items(r.get("scored"))
        rows.append(dict(d=d.isoformat(), steps=_num(r.get("steps")), sg=r.get("step_grade", ""), pts=int(_num(r.get("points")) or 0),
                         g=r.get("training_grade", ""), tm=_num(r.get("training_min")) or 0, wm=_num(r.get("walk_min")) or 0,
                         cm=_num(r.get("cardio_min")) or 0, rpm=_num(r.get("bike_rpm")), spm=_num(r.get("run_spm")),
                         vest=_num(r.get("vest_min")) or 0, it=it, wk=r.get("workouts", "")))
        d += dt.timedelta(days=1)
    for s in sessions:
        for k in ("minutes", "avg_hr", "max_hr", "miles", "sets", "reps", "volume_lb", "top_lb", "z2_min"):
            s[k] = _num(s.get(k))
    e1rm = [dict(lift=k[0], d=k[1], v=v[0], set=v[1]) for k, v in sorted(e1.items(), key=lambda kv: kv[0][1])]
    return rows, sessions, e1rm, grip


def summary(data=None):
    """Right-now numbers: plan week vs targets, today, streak, steps, grip, race countdown (the widget + the hero)."""
    rows, sessions, e1rm, grip = data or load()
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
    lifts = {}
    for x in e1rm:
        lifts.setdefault(x["lift"], []).append(x)
    built = os.path.getmtime(os.path.join(EXPORT, "days.csv")) if os.path.exists(os.path.join(EXPORT, "days.csv")) else 0
    return dict(
        built=dt.datetime.fromtimestamp(built).strftime("%a %H:%M") if built else "",
        today=today.isoformat(), race_days=(RACE - today).days, race=RACE.isoformat(),
        week=dict(label=label, start=a.isoformat(), end=b.isoformat(), day=(today - a).days + 1, days=(b - a).days + 1,
                  pts=pts, pts_target=tpts, pts_pace=pace(pts, tpts), min=round(mins), min_target=tmin, min_pace=pace(mins, tmin),
                  expect_pts=round(tpts * frac, 1), expect_min=round(tmin * frac),
                  grip=count("Grip"), bands=count("Bands"), knee=count("Knee night"), forge=count("Forge"), z2=round(z2wk),
                  daily=[dict(d=r["d"], pts=r["pts"], g=r["g"]) for r in wk]),
        day=dict(pts=t.get("pts", 0), grade=t.get("g", ""), steps=t.get("steps"), mins=t.get("tm", 0), workouts=t.get("wk", "")),
        streak=streak, steps7=round(sum(st7) / len(st7)) if st7 else None, steps7_hit=sum(1 for v in st7 if v >= STEP_GOAL),
        pts7=[dict(d=r.get("d", ""), pts=r.get("pts", 0)) for r in last7],
        grip=dict(date=g["date"], right=g["right"], left=g["left"], right_pr=bool(best("right") and g["right"] > best("right")),
                  left_pr=bool(best("left") and g["left"] > best("left")),
                  right_chg=g["right"] - grip[-2]["right"] if len(grip) > 1 else None,
                  left_chg=g["left"] - grip[-2]["left"] if len(grip) > 1 else None) if g else None,
        lifts={k: dict(best=max(x["v"] for x in v), last=v[-1]["v"], last_d=v[-1]["d"]) for k, v in lifts.items()},
    )


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Iron Coach</title><meta name="theme-color" content="#0b0b0b"><style>
:root{color-scheme:dark;--bg:#0b0b0b;--panel:#191919;--panel2:#202020;--line:rgba(255,255,255,.10);--fg:#efefef;--mute:#9c9c9c;--grid:#303030;--axis:#474747;
--acc:#39ff6a;--good:#0aac23;--goodt:#53c556;--warn:#fbb315;--serious:#f18a59;--bad:#dc3c3d;
--c1:#338ced;--c2:#e76624;--c3:#00a888;--c4:#d28e05;--c5:#e24d8b;--c6:#0aac23;--c7:#9887ef;--c8:#eb6263}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.4 "Segoe UI",system-ui,sans-serif}
.wrap{max-width:1200px;margin:0 auto;padding:18px}
header{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:12px}
h1{font-size:20px;margin:0;font-weight:700;letter-spacing:.06em;color:var(--acc)}h1 small{color:var(--mute);font-weight:400;font-size:12px;letter-spacing:0;margin-left:8px}
.ctrl{display:flex;gap:8px;flex-wrap:wrap}select{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font:inherit}
select:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.hero{display:grid;grid-template-columns:auto 1fr;gap:16px;background:linear-gradient(135deg,#0f1f12,#191919 60%);border:1px solid #1f3a24;border-radius:16px;padding:16px;margin-bottom:12px;align-items:center}
.ring{position:relative;width:150px;height:150px}.ring svg{width:150px;height:150px}.ring .c{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.ring .big{font-size:38px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1}.ring .of{color:var(--mute);font-size:13px}
.hk{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.05em}.hv{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}
.hgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.pbar{height:8px;background:var(--grid);border-radius:4px;position:relative;margin-top:6px}.pbar i{position:absolute;left:0;top:0;bottom:0;border-radius:4px}
.pbar b{position:absolute;top:-3px;width:2px;height:14px;background:var(--fg);opacity:.7}
.badge{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;border:1px solid currentColor}
.ok{color:var(--goodt)}.warnc{color:var(--warn)}.badc{color:var(--serious)}.mute{color:var(--mute)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:12px}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:11px 13px;min-width:0}
.tile .k{color:var(--mute);font-size:11px;text-transform:uppercase;letter-spacing:.05em}.tile .v{font-size:24px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:2px;white-space:nowrap}
.tile .v small{font-size:13px;color:var(--mute);font-weight:400}.tile .d{color:var(--mute);font-size:12px}
.dots{display:flex;gap:4px;margin-top:6px}.dots i{width:14px;height:14px;border-radius:50%;border:2px solid var(--axis)}.dots i.on{background:var(--acc);border-color:var(--acc)}
.sec{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.08em;margin:18px 0 8px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));gap:12px;margin-bottom:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px;position:relative;min-width:0}
.card h2{font-size:15px;margin:0 0 2px;font-weight:600}.card .sub{color:var(--mute);font-size:12px;margin:0 0 8px}
.chart{position:relative;min-height:200px}svg{display:block;width:100%;overflow:visible}
.ax text{fill:var(--mute);font-size:11px}.ax line{stroke:var(--grid)}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--mute);margin:0 0 6px}.legend span{display:inline-flex;align-items:center;gap:5px}.legend i{width:10px;height:10px;border-radius:3px;display:inline-block}
.tip{position:absolute;pointer-events:none;background:#262626;border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:12px;white-space:nowrap;box-shadow:0 6px 18px #000a;display:none;z-index:5}
.heat{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,1fr);gap:3px;overflow-x:auto;padding-bottom:4px}
.heat i{width:18px;height:18px;border-radius:4px;background:var(--panel2);position:relative}.heat i.today{outline:2px solid var(--acc);outline-offset:1px}
.hwrap{display:flex;gap:6px}.hlab{display:grid;grid-template-rows:repeat(7,18px);gap:3px;color:var(--mute);font-size:10px;line-height:18px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);white-space:nowrap}
th{color:var(--mute);font-weight:500;font-size:12px}td.n,th.n{text-align:right}.tbox{max-height:60vh;overflow:auto;border-radius:8px}.tbox th{position:sticky;top:0;background:var(--panel);z-index:1}
.tag{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px}.empty{color:var(--mute);padding:30px 0;text-align:center}
.foot{color:var(--mute);font-size:12px;margin-top:10px}details summary{cursor:pointer;color:var(--mute)}
@media (max-width:600px){.wrap{padding:10px}.hero{grid-template-columns:1fr;justify-items:center;text-align:center}.hero .hgrid{width:100%;text-align:left}
.tiles{grid-template-columns:1fr 1fr;gap:8px}.tile .v{font-size:21px}.chart{min-height:170px}h1{font-size:18px}}
</style></head><body><div class="wrap" id="drop">
<header><h1>IRON COACH<small id="hsub"></small></h1>
<div class="ctrl"><select id="range" aria-label="Date range"><option value="week">This plan week</option><option value="phase">Plan phase</option><option value="restart" selected>Since restart 12-10</option><option value="30">Last 30 days</option><option value="all">All</option></select>
<select id="type" aria-label="Session type"><option value="all">All training</option><option value="strength">Strength</option><option value="cardio">Cardio</option><option value="yoga">Yoga</option><option value="walkrun">Walks &amp; runs</option></select></div></header>
<section class="hero" id="hero"></section>
<div class="sec">This week</div><div class="tiles" id="wtiles"></div>
<div class="sec" id="rlab">Range</div><div class="tiles" id="tiles"></div>
<div class="card" style="margin-bottom:12px"><h2>Consistency</h2><p class="sub">Points per day, last 16 weeks · darker = more points · ring = today</p><div class="hwrap"><div class="hlab"><span>M</span><span></span><span>W</span><span></span><span>F</span><span></span><span>S</span></div><div class="heat" id="heat"></div></div></div>
<div class="grid2">
<div class="card"><h2>Points per day</h2><p class="sub">Bars by grade · dashed = daily share of the week target</p><div class="chart" id="cpts"></div></div>
<div class="card"><h2>Minutes by type</h2><div class="legend" id="lmin"></div><div class="chart" id="cmin"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Steps</h2><p class="sub">Daily steps · dashed = 10k goal</p><div class="chart" id="csteps"></div></div>
<div class="card"><h2>Zone 2 minutes</h2><p class="sub">Cardio time at HR 113-132 per day (the aerobic base)</p><div class="chart" id="cz2"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Estimated 1-rep max</h2><p class="sub">Best set per day, Epley (weight × (1 + reps/30)) · lb</p><div class="legend" id="le1"></div><div class="chart" id="ce1"></div></div>
<div class="card"><h2>Grip strength</h2><p class="sub">Weekly high score per hand · lb</p><div class="legend"><span><i style="background:var(--c1)"></i>Right</span><span><i style="background:var(--c2)"></i>Left</span></div><div class="chart" id="cgrip"></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Bike cadence</h2><p class="sub">Average rpm per ride · dashed = 80 target</p><div class="chart" id="crpm"></div></div>
<div class="card"><h2>Run cadence</h2><p class="sub">Average steps per minute per run · dashed = 160 target</p><div class="chart" id="cspm"></div></div>
</div>
<div class="card"><h2>Sessions <small id="nses" style="color:var(--mute);font-weight:400"></small></h2><p class="sub">Newest first</p><div class="tbox"><table id="ses"></table></div></div>
<details class="foot"><summary>How the numbers are worked out</summary><p>Points and grades are the nightly report's (lift day 4, home 3, yoga 2, cardio 1 per 10 min up to 6, bands / knee / drills / Forge / grip 1 each, cadence and easy-Z2 bonuses 1). Pace compares the week so far with a straight line to the target. Z2 = HR 113-132. e1RM uses sets of 10 reps or fewer. Plan weeks mirror nightly_report.WEEKS.</p></details>
<p class="foot" id="gen"></p></div>
<script>
const D = __DATA__, S = __SUMMARY__, GEN = "__GEN__";
const $ = s => document.querySelector(s), esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const TYPES = {strength: ["Strength", "var(--c1)"], cardio: ["Cardio", "var(--c2)"], addon: ["Bands / knee", "var(--c3)"], yoga: ["Yoga", "var(--c4)"], walk: ["Walks", "var(--c5)"], other: ["Other", "var(--c7)"]};
const LIFTC = {"Front squat": "var(--c1)", "Bench": "var(--c2)", "Deadlift": "var(--c3)", "Press": "var(--c4)"};
const GRADEC = g => ({"A+++": "#5fd16f", "A+": "#3fbf52", "A": "#22a63a", "B": "#1a8a2e", "C": "#1d6b2a"}[g] || "#3a4a3d");
const PACE = {done: ["✓ target hit", "ok"], ahead: ["▲ ahead", "ok"], "on track": ["● on track", "ok"], behind: ["▼ behind", "badc"], rest: ["rest week", "mute"]};
const hm = m => m >= 60 ? `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, "0")}m` : `${Math.round(m)}m`;
const md = d => { const x = new Date(d + "T12:00"); return x.toLocaleDateString("en-US", {month: "short", day: "numeric"}); };
const wd = d => new Date(d + "T12:00").toLocaleDateString("en-US", {weekday: "short"});
function el(tag, a, txt) { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in a) e.setAttribute(k, a[k]); if (txt != null) e.textContent = txt; return e; }
function tipper(box) { let t = box.querySelector(".tip"); if (!t) { t = document.createElement("div"); t.className = "tip"; box.appendChild(t); } return t; }
function showTip(box, tip, x, y, html) { tip.innerHTML = html; tip.style.display = "block"; const w = tip.offsetWidth, bw = box.clientWidth;
  tip.style.left = Math.max(0, Math.min(bw - w, x - w / 2)) + "px"; tip.style.top = Math.max(0, y - tip.offsetHeight - 10) + "px"; }
function niceTicks(lo, hi, n = 4) { const span = hi - lo || 1, s0 = span / n, mag = 10 ** Math.floor(Math.log10(s0)), st = [1, 2, 5, 10].map(m => m * mag).find(s => s >= s0);
  const o = []; for (let v = Math.ceil(lo / st) * st; v <= hi + 1e-9; v += st) o.push(+v.toFixed(6)); return o; }
function frame(box, lo, hi, fmt, aria) {
  const W = box.clientWidth, H = 200, m = {l: 40, r: 12, t: 10, b: 22}, tk = niceTicks(lo, hi), y0 = Math.min(lo, tk[0]), y1 = Math.max(hi, tk[tk.length - 1]);
  const y = v => m.t + (H - m.t - m.b) * (1 - (v - y0) / (y1 - y0 || 1)), svg = el("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": aria});
  box.appendChild(svg); const g = el("g", {class: "ax"}); svg.appendChild(g);
  tk.forEach(v => { g.appendChild(el("line", {x1: m.l, x2: W - m.r, y1: y(v), y2: y(v)})); g.appendChild(el("text", {x: m.l - 6, y: y(v) + 4, "text-anchor": "end"}, fmt(v))); });
  svg.appendChild(el("line", {x1: m.l, x2: W - m.r, y1: y(y0), y2: y(y0), stroke: "var(--axis)"}));
  return {svg, W, H, m, y};
}
function xLabels(f, ks, xc) { const every = Math.ceil(ks.length / 7); ks.forEach((k, i) => { if (i % every === 0 || ks.length < 8) f.svg.appendChild(el("text", {x: xc(i), y: f.H - 5, "text-anchor": "middle", fill: "var(--mute)", "font-size": 11}, md(k).replace(/^(\w+) /, ks.length > 10 ? "$1 " : "$1 "))); }); }
function bars(box, days, stacks, opt) {   // stacks: [{key,color,label,get(day)}]; one bar per day, 2px surface gap between segments
  box.innerHTML = ""; if (!days.length) { box.innerHTML = '<div class="empty">Nothing in this range.</div>'; return; }
  const tot = d => stacks.reduce((a, s) => a + (s.get(d) || 0), 0), mx = Math.max(opt.ref || 0, ...days.map(tot), 1);
  const f = frame(box, 0, mx, opt.fmt || (v => v), opt.aria), step = (f.W - f.m.l - f.m.r) / days.length, bw = Math.max(2, Math.min(22, step - 3)), tip = tipper(box);
  const xc = i => f.m.l + step * i + step / 2;
  if (opt.ref) f.svg.appendChild(el("line", {x1: f.m.l, x2: f.W - f.m.r, y1: f.y(opt.ref), y2: f.y(opt.ref), stroke: "var(--fg)", "stroke-dasharray": "4 4", opacity: .45}));
  days.forEach((d, i) => { let base = 0; const g = el("g", {}); f.svg.appendChild(g);
    stacks.forEach(s => { const v = s.get(d) || 0; if (!v) return; const top = f.y(base + v), bot = f.y(base);
      g.appendChild(el("rect", {x: xc(i) - bw / 2, y: top, width: bw, height: Math.max(1, bot - top - (base ? 2 : 0)), rx: Math.min(3, bw / 3), fill: s.color(d)})); base += v; });
    const hit = el("rect", {x: f.m.l + step * i, y: f.m.t, width: step, height: f.H - f.m.t - f.m.b, fill: "transparent"}); f.svg.appendChild(hit);
    hit.addEventListener("pointerenter", () => { g.setAttribute("opacity", .75); const b = f.svg.getBoundingClientRect(); showTip(box, tip, xc(i) * b.width / f.W, f.y(tot(d)) * b.height / f.H, opt.tip(d)); });
    hit.addEventListener("pointerleave", () => { g.setAttribute("opacity", 1); tip.style.display = "none"; }); });
  xLabels(f, days.map(d => d.d), xc);
}
function lines(box, series, opt) {   // series: [{name,color,pts:[{d,v,info}]}] on a shared date axis; crosshair hover
  box.innerHTML = ""; const all = series.flatMap(s => s.pts); if (!all.length) { box.innerHTML = `<div class="empty">${opt.empty || "No data in this range."}</div>`; return; }
  const ds = [...new Set(all.map(p => p.d))].sort(), t0 = +new Date(ds[0]), t1 = +new Date(ds[ds.length - 1]);
  const vs = all.map(p => p.v).concat(opt.ref ? [opt.ref] : []), lo = Math.min(...vs), hi = Math.max(...vs), pad = (hi - lo) * .12 || 5;
  const f = frame(box, Math.max(0, lo - pad), hi + pad, v => v, opt.aria), x = d => t1 === t0 ? (f.m.l + f.W - f.m.r) / 2 : f.m.l + (f.W - f.m.l - f.m.r - 50) * (new Date(d) - t0) / (t1 - t0);
  if (opt.ref) f.svg.appendChild(el("line", {x1: f.m.l, x2: f.W - f.m.r, y1: f.y(opt.ref), y2: f.y(opt.ref), stroke: "var(--fg)", "stroke-dasharray": "4 4", opacity: .45}));
  series.forEach(s => { if (!s.pts.length) return; const d = s.pts.map((p, k) => (k ? "L" : "M") + x(p.d).toFixed(1) + "," + f.y(p.v).toFixed(1)).join("");
    f.svg.appendChild(el("path", {d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round"}));
    if (s.pts.length < 40) s.pts.forEach(p => f.svg.appendChild(el("circle", {cx: x(p.d), cy: f.y(p.v), r: 4, fill: s.color, stroke: "var(--panel)", "stroke-width": 2})));
    const l = s.pts[s.pts.length - 1]; if (opt.label !== false) f.svg.appendChild(el("text", {x: x(l.d) + 8, y: f.y(l.v) + 4, fill: "var(--fg)", "font-size": 11}, `${opt.short ? "" : s.name + " "}${l.v}`)); });
  const step = Math.max(1, Math.ceil(ds.length / 6)); ds.forEach((d, i) => { if (i % step === 0) f.svg.appendChild(el("text", {x: x(d), y: f.H - 5, "text-anchor": "middle", fill: "var(--mute)", "font-size": 11}, ds.length && (t1 - t0) > 2e10 ? d.slice(2, 7) : md(d))); });
  const cross = el("line", {y1: f.m.t, y2: f.H - f.m.b, stroke: "var(--mute)", "stroke-dasharray": "3 3", opacity: 0}); f.svg.appendChild(cross);
  const tip = tipper(box);
  f.svg.addEventListener("pointermove", e => { const r = f.svg.getBoundingClientRect(), mx = (e.clientX - r.left) * f.W / r.width;
    const d = ds.reduce((a, b) => Math.abs(x(b) - mx) < Math.abs(x(a) - mx) ? b : a); cross.setAttribute("x1", x(d)); cross.setAttribute("x2", x(d)); cross.setAttribute("opacity", .6);
    const rows = series.map(s => { const p = s.pts.find(p => p.d === d); return p ? `<span class="tag" style="background:${s.color}"></span>${esc(s.name)} <b>${p.v}</b>${p.info ? " · " + esc(p.info) : ""}` : ""; }).filter(Boolean);
    showTip(box, tip, x(d) * r.width / f.W, 20, `<b>${md(d)} ${d.slice(0, 4)}</b><br>` + rows.join("<br>")); });
  f.svg.addEventListener("pointerleave", () => { tip.style.display = "none"; cross.setAttribute("opacity", 0); });
}

function hero() {
  const w = S.week, p = w.pts_target ? Math.min(1, w.pts / w.pts_target) : 0, ex = w.pts_target ? Math.min(1, w.expect_pts / w.pts_target) : 0;
  const R = 62, C = 2 * Math.PI * R, pc = PACE[w.pts_pace] || ["", "mute"], mc = PACE[w.min_pace] || ["", "mute"];
  const tick = a => { const ang = a * 2 * Math.PI - Math.PI / 2; return `<line x1="${75 + 54 * Math.cos(ang)}" y1="${75 + 54 * Math.sin(ang)}" x2="${75 + 71 * Math.cos(ang)}" y2="${75 + 71 * Math.sin(ang)}" stroke="#efefef" stroke-width="2" opacity=".7"/>`; };
  const mp = w.min_target ? Math.min(1, w.min / w.min_target) * 100 : 0, me = w.min_target ? Math.min(1, w.expect_min / w.min_target) * 100 : 0;
  const st = S.day.steps, g = S.grip;
  $("#hero").innerHTML = `<div class="ring" title="Week points vs target; the tick is where you should be by today">
    <svg viewBox="0 0 150 150"><circle cx="75" cy="75" r="${R}" fill="none" stroke="#303030" stroke-width="12"/>
    <circle cx="75" cy="75" r="${R}" fill="none" stroke="var(--acc)" stroke-width="12" stroke-linecap="round" stroke-dasharray="${C * p} ${C}" transform="rotate(-90 75 75)"/>${w.pts_target ? tick(ex) : ""}</svg>
    <div class="c"><div class="big">${w.pts}</div><div class="of">of ${w.pts_target} pts</div></div></div>
    <div class="hgrid">
     <div><div class="hk">${esc(w.label)} · day ${w.day}/${w.days}</div><div class="hv"><span class="badge ${pc[1]}">${pc[0]}</span></div><div class="d mute" style="font-size:12px;margin-top:4px">${w.expect_pts} pts expected by today</div></div>
     <div><div class="hk">Training</div><div class="hv">${hm(w.min)} <small class="mute" style="font-size:13px">/ ${hm(w.min_target)}</small></div><div class="pbar"><i style="width:${mp}%;background:var(--c1)"></i>${w.min_target ? `<b style="left:${me}%"></b>` : ""}</div><div class="${mc[1]}" style="font-size:12px;margin-top:4px">${mc[0]}</div></div>
     <div><div class="hk">Today</div><div class="hv">${S.day.pts} pts <small class="mute" style="font-size:13px">${esc(S.day.grade || "")}</small></div><div class="mute" style="font-size:12px">${st == null ? "steps sync tonight" : st.toLocaleString() + " steps"}${S.day.workouts ? " · " + esc(S.day.workouts) : ""}</div></div>
     <div><div class="hk">Streak</div><div class="hv">${S.streak} day${S.streak === 1 ? "" : "s"}</div><div class="mute" style="font-size:12px">in a row with points</div></div>
     <div><div class="hk">Race day</div><div class="hv">${S.race_days} days</div><div class="mute" style="font-size:12px">70.3 · ${md(S.race)} ${S.race.slice(0, 4)} · ${Math.floor(S.race_days / 7)} weeks</div></div>
    </div>`;
  const dots = (n, goal) => `<div class="dots">${Array.from({length: goal}, (_, i) => `<i class="${i < n ? "on" : ""}"></i>`).join("")}</div>`;
  const t = (k, v, d, extra) => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div>${extra || ""}<div class="d">${d || ""}</div></div>`;
  const chg = v => v == null ? "" : v > 0 ? ` <span class="ok">+${v}</span>` : v < 0 ? ` <span class="badc">${v}</span>` : "";
  $("#wtiles").innerHTML =
    t("Grip sessions", `${w.grip}<small> / 3</small>`, "Mon test + Wed/Fri", dots(w.grip, 3)) +
    t("Bands A / B", `${w.bands}<small> / 3</small>`, "Tue / Thu / Sat", dots(w.bands, 3)) +
    t("Knee nights", `${w.knee}<small> / ${w.days}</small>`, "7:15 PM routine", dots(w.knee, w.days)) +
    t("Zone 2", `${w.z2}<small> min</small>`, "cardio at HR 113-132") +
    t("Avg steps · 7 d", S.steps7 == null ? "–" : S.steps7.toLocaleString(), `${S.steps7_hit}/7 days at 10k`) +
    (g ? t("Grip high score", `${g.right}<small> R</small> · ${g.left}<small> L</small>`, `${md(g.date)}${g.right_pr && g.left_pr ? " · PR both hands 🏆" : g.right_pr ? " · right PR 🏆" : g.left_pr ? " · left PR 🏆" : ""}`, `<div class="d">change${chg(g.right_chg)} R ·${chg(g.left_chg)} L</div>`) : "");
}

function pick() {
  const r = $("#range").value, today = S.today; let lo;
  if (r === "week") lo = S.week.start; else if (r === "phase") lo = D.phases.filter(p => p[1] <= today).pop()?.[1] || "2026-12-10";
  else if (r === "restart") lo = "2026-12-10"; else if (r === "30") { const x = new Date(today + "T12:00"); x.setDate(x.getDate() - 29); lo = x.toISOString().slice(0, 10); } else lo = "0000";
  return {lo, days: D.days.filter(d => d.d >= lo), ses: D.sessions.filter(s => s.date >= lo)};
}
function typeOk(s) { const t = $("#type").value; return t === "all" ? true : t === "strength" ? ["strength", "addon", "other"].includes(s.type) :
  t === "walkrun" ? s.type === "walk" || /run/i.test(s.workout) : s.type === t; }
function weekTarget(d) { const w = D.weeks.find(w => w[0] <= d && d <= w[1]); return w ? [w[4], (new Date(w[1]) - new Date(w[0])) / 864e5 + 1] : [D.fpts, 7]; }

function render() {
  const {lo, days, ses} = pick(), sx = ses.filter(typeOk), r = $("#range");
  $("#rlab").textContent = r.options[r.selectedIndex].text + ($("#type").value !== "all" ? " · " + $("#type").options[$("#type").selectedIndex].text : "");
  const pts = days.reduce((a, d) => a + d.pts, 0), act = days.filter(d => d.pts > 0).length, trainMin = sx.filter(s => s.type !== "walk" || $("#type").value === "walkrun").reduce((a, s) => a + (s.minutes || 0), 0);
  const st = days.filter(d => d.steps != null), avgSt = st.length ? Math.round(st.reduce((a, d) => a + d.steps, 0) / st.length) : null;
  const z2 = sx.filter(s => s.type === "cardio").reduce((a, s) => a + (s.z2_min || 0), 0);
  const gc = {}; days.forEach(d => d.g && (gc[d.g] = (gc[d.g] || 0) + 1));
  const avgP = act ? pts / days.length : 0, grade = [[11, "A+++"], [9, "A+"], [7, "A"], [5, "B"], [3, "C"]].find(g => avgP >= g[0])?.[1] || "<C";
  const rides = sx.filter(s => /bike/i.test(s.workout)), runs = sx.filter(s => /^run$/i.test(s.workout));
  const rpm = days.filter(d => d.rpm).map(d => d.rpm), spm = days.filter(d => d.spm).map(d => d.spm), avg = a => a.length ? Math.round(a.reduce((x, y) => x + y, 0) / a.length) : null;
  const vol = sx.reduce((a, s) => a + (s.volume_lb || 0), 0), miles = sx.reduce((a, s) => a + (s.miles || 0), 0);
  const knee = days.filter(d => d.it["Knee night"]).length, forge = days.filter(d => d.it["Forge"]).length;
  const t = (k, v, d) => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${d || ""}</div></div>`;
  const lastE = {}; D.e1rm.forEach(x => lastE[x.lift] = x); const bestE = {}; D.e1rm.forEach(x => bestE[x.lift] = Math.max(bestE[x.lift] || 0, x.v));
  const rangeE = {}; D.e1rm.filter(x => x.d >= lo).forEach(x => rangeE[x.lift] = Math.max(rangeE[x.lift] || 0, x.v));
  $("#tiles").innerHTML = t("Points", pts, `${act} active days of ${days.length}`) + t("Avg grade", grade, `${avgP.toFixed(1)} pts / day`) +
    t("Training time", hm(trainMin), `${sx.length} sessions`) + t("Avg steps", avgSt == null ? "–" : avgSt.toLocaleString(), `${st.filter(d => d.steps >= 1e4).length}/${st.length} days at 10k`) +
    t("Zone 2", `${Math.round(z2)}<small> min</small>`, "cardio, HR 113-132") + t("Bike cadence", rpm.length ? `${avg(rpm)}<small> rpm</small>` : "–", `${rides.length} rides · target 80`) +
    t("Run cadence", spm.length ? `${avg(spm)}<small> spm</small>` : "–", `${runs.length} runs · ${miles.toFixed(1)} mi moved`) +
    t("Knee nights", knee, forge ? `Forge moves on ${forge} days` : "") + t("Lifted", vol ? `${(vol / 1000).toFixed(1)}<small>k lb</small>` : "–", "work-set volume (reps × lb)") +
    Object.keys(LIFTC).map(k => t(`e1RM ${k}`, rangeE[k] ? `${rangeE[k]}<small> lb</small>` : lastE[k] ? `<span class="mute">${lastE[k].v}</span>` : "–",
      rangeE[k] ? (rangeE[k] >= bestE[k] ? "all-time best 🏆" : `best ever ${bestE[k]}`) : lastE[k] ? `last ${md(lastE[k].d)} ${lastE[k].d.slice(0, 4)}` : "")).join("");
  // heatmap: last 16 weeks Mon-Sun
  const hb = $("#heat"); hb.innerHTML = ""; const end = new Date(S.today + "T12:00"), start = new Date(end); start.setDate(start.getDate() - ((end.getDay() + 6) % 7) - 15 * 7);
  const byD = Object.fromEntries(D.days.map(d => [d.d, d])), ht = tipper(hb.parentElement.parentElement);
  for (let x = new Date(start); x <= end; x.setDate(x.getDate() + 1)) { const k = x.toISOString().slice(0, 10), d = byD[k], i = document.createElement("i");
    if (d && d.pts) i.style.background = GRADEC(d.g || "C"); else if (d && d.steps >= 1e4) i.style.background = "#24302a"; if (k === S.today) i.className = "today";
    i.addEventListener("pointerenter", () => { const b = i.getBoundingClientRect(), c = hb.parentElement.parentElement.getBoundingClientRect();
      showTip(hb.parentElement.parentElement, ht, b.left - c.left + 9, b.top - c.top, `<b>${wd(k)} ${md(k)}</b><br>${d && d.pts ? d.pts + " pts · " + esc(d.g) : "no points"}${d && d.steps != null ? " · " + d.steps.toLocaleString() + " steps" : ""}${d && d.wk ? "<br>" + esc(d.wk) : ""}`); });
    i.addEventListener("pointerleave", () => ht.style.display = "none"); hb.appendChild(i); }
  bars($("#cpts"), days, [{color: d => GRADEC(d.g), get: d => d.pts}], {aria: "Points per day", ref: (() => { const [p, n] = weekTarget(S.today); return p / n; })(),
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>${d.pts} pts${d.g ? " · " + esc(d.g) : ""}${Object.keys(d.it).length ? "<br>" + Object.entries(d.it).map(([k, v]) => esc(k) + " " + v).join(" · ") : ""}`});
  const keys = Object.keys(TYPES).filter(k => sx.some(s => s.type === k)); const mins = {}; sx.forEach(s => { (mins[s.date] ??= {})[s.type] = (mins[s.date][s.type] || 0) + (s.minutes || 0); });
  $("#lmin").innerHTML = keys.map(k => `<span><i style="background:${TYPES[k][1]}"></i>${TYPES[k][0]}</span>`).join("");
  bars($("#cmin"), days, keys.map(k => ({color: () => TYPES[k][1], get: d => (mins[d.d] || {})[k]})), {aria: "Minutes by type per day", fmt: v => v + "m",
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>` + (keys.filter(k => (mins[d.d] || {})[k]).map(k => `<span class="tag" style="background:${TYPES[k][1]}"></span>${TYPES[k][0]} ${hm(mins[d.d][k])}`).join("<br>") || "rest")});
  bars($("#csteps"), days.filter(d => d.steps != null), [{color: d => d.steps >= 1e4 ? "var(--good)" : "#4a4a4a", get: d => d.steps}], {aria: "Steps per day", ref: 1e4, fmt: v => v >= 1000 ? v / 1000 + "k" : v,
    tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>${d.steps.toLocaleString()} steps${d.sg ? " · " + esc(d.sg) : ""}`});
  const z2d = {}; sx.filter(s => s.type === "cardio").forEach(s => z2d[s.date] = (z2d[s.date] || 0) + (s.z2_min || 0));
  bars($("#cz2"), days, [{color: () => "var(--c3)", get: d => z2d[d.d]}], {aria: "Zone 2 minutes per day", fmt: v => v + "m", tip: d => `<b>${wd(d.d)} ${md(d.d)}</b><br>${Math.round(z2d[d.d] || 0)} min in Z2`});
  const eS = Object.keys(LIFTC).map(k => ({name: k, color: LIFTC[k], pts: D.e1rm.filter(x => x.lift === k && x.d >= lo).map(x => ({d: x.d, v: x.v, info: x.set}))}));
  $("#le1").innerHTML = eS.filter(s => s.pts.length).map(s => `<span><i style="background:${s.color}"></i>${s.name}</span>`).join("");
  lines($("#ce1"), eS, {aria: "Estimated 1RM per lift", label: false, empty: "No main-lift sets in this range (try All)."});
  lines($("#cgrip"), [{name: "Right", color: "var(--c1)", pts: D.grip.filter(g => g.date >= lo).map(g => ({d: g.date, v: g.right}))}, {name: "Left", color: "var(--c2)", pts: D.grip.filter(g => g.date >= lo).map(g => ({d: g.date, v: g.left}))}], {aria: "Grip strength", empty: "No grip tests in this range."});
  lines($("#crpm"), [{name: "rpm", color: "var(--c1)", pts: days.filter(d => d.rpm).map(d => ({d: d.d, v: d.rpm}))}], {aria: "Bike cadence", ref: 80, short: true, empty: "No rides in this range."});
  lines($("#cspm"), [{name: "spm", color: "var(--c2)", pts: days.filter(d => d.spm).map(d => ({d: d.d, v: d.spm}))}], {aria: "Run cadence", ref: 160, short: true, empty: "No runs in this range."});
  const R = sx.slice().reverse(); $("#nses").textContent = R.length ? `${R.length}` : "";
  $("#ses").innerHTML = "<thead><tr><th>Date</th><th>Start</th><th>Workout</th><th class=n>Min</th><th class=n>Avg HR</th><th class=n>Z2</th><th class=n>Mi</th><th class=n>Sets</th><th class=n>Top lb</th><th class=n>Volume</th></tr></thead><tbody>" +
    (R.map(s => `<tr><td>${wd(s.date)} ${md(s.date)}</td><td>${esc(s.start)}</td><td><span class="tag" style="background:${(TYPES[s.type] || TYPES.other)[1]}"></span>${esc(s.workout)}</td><td class=n>${Math.round(s.minutes || 0)}</td>
    <td class=n>${s.avg_hr || "–"}</td><td class=n>${s.z2_min ? Math.round(s.z2_min) : "–"}</td><td class=n>${s.miles ? s.miles.toFixed(2) : "–"}</td><td class=n>${s.sets || "–"}</td><td class=n>${s.top_lb || "–"}</td><td class=n>${s.volume_lb ? s.volume_lb.toLocaleString() : "–"}</td></tr>`).join("")
    || '<tr><td colspan="10" class="empty">No sessions.</td></tr>') + "</tbody>";
}
$("#hsub").textContent = `${S.race_days} days to race · data ${S.built}`;
$("#range").addEventListener("change", render); $("#type").addEventListener("change", render);
let rt; window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(render, 150); });
$("#gen").textContent = `Built ${GEN} from data/export (the nightly refreshes it at 11:59 PM).`;
hero(); render();
</script></body></html>"""


def page():
    data = load()
    rows, sessions, e1rm, grip = data
    payload = dict(days=rows, sessions=sessions, e1rm=e1rm, grip=grip,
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
    gc = {"A+++": "#5fd16f", "A+": "#3fbf52", "A": "#22a63a", "B": "#1a8a2e", "C": "#1d6b2a"}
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
{tile("Avg steps 7 d", f'{s["steps7"]:,}' if s["steps7"] else "–", f'{s["steps7_hit"]}/7 at 10k')}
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
    if "--card" in sys.argv:
        print(card(post="--post" in sys.argv))
    elif "--summary" in sys.argv:
        print(json.dumps(summary(), indent=1))
    else:
        build("--open" in sys.argv)
