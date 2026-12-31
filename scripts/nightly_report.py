"""Nightly Ironman report (Windows task "ZenSniper Ironman Nightly", 11:59 PM).

python nightly_report.py [--no-pull] [--no-post] [--no-open] [--date YYYY-MM-DD]
  Pulls new activities + step files off the watch (if it's plugged in), then builds
  reports/nightly/nightly_<date>.html: today's sessions with Iron Coach sets, steps + grade,
  the last 7 days and the week vs. the plan target. Opens it in the browser and posts
  PNG pages + a short summary to Discord #ironman-progress.
"""
import csv, datetime as dt, os, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ironman_report as ir   # pull(), load(), FIT, TZ, RACE, DV, COLOR, NAME
import fitdecode

ROOT = ir.ROOT
MON = os.path.join(ROOT, "data", "fit", "Monitor")
STEPS_CSV = os.path.join(ROOT, "data", "steps.csv")
OUT = os.path.join(ROOT, "reports", "nightly")

from day_score import STEP_TIERS as TIERS   # C 7.5k / B 10k / A 15k / A+ 20k / A++ 25k / A+++ 30k (rebalance 12-24)
# Training minutes target per plan week (walks don't count: they're recovery / steps).
# Weeks run Monday-Sunday from Dec 14 (user 12-13); Dec 10-13 is a short first week.
# (start, end, training minutes target, label, training points target)
WEEKS = [(dt.date(2026, 12, 1), dt.date(2026, 12, 9), 0, "Sick (paused)", 0),
         (dt.date(2026, 12, 10), dt.date(2026, 12, 13), 70, "Comeback week 1 (short)", 12),
         (dt.date(2026, 12, 14), dt.date(2026, 12, 20), 180, "Comeback week 2", 20),
         (dt.date(2026, 12, 21), dt.date(2026, 12, 27), 180, "Comeback week 3", 32),
         (dt.date(2026, 12, 28), dt.date(2027, 1, 3), 150, "Max tests + easy week", 29),
         # Foundation blocks (plans/blocks_2027-01_02.md): 3 lift weeks (D1-D4) + a dead week with no main lifts
         (dt.date(2027, 1, 4), dt.date(2027, 1, 10), 300, "Block 1 week 1", 45),
         (dt.date(2027, 1, 11), dt.date(2027, 1, 17), 330, "Block 1 week 2", 45),
         (dt.date(2027, 1, 18), dt.date(2027, 1, 24), 360, "Block 1 week 3", 45),
         (dt.date(2027, 1, 25), dt.date(2027, 1, 31), 240, "Dead week (no main lifts)", 32),
         (dt.date(2027, 2, 1), dt.date(2027, 2, 7), 330, "Block 2 week 1 (max tests)", 45),
         (dt.date(2027, 2, 8), dt.date(2027, 2, 14), 360, "Block 2 week 2", 45),
         (dt.date(2027, 2, 15), dt.date(2027, 2, 21), 390, "Block 2 week 3", 45),
         (dt.date(2027, 2, 22), dt.date(2027, 2, 28), 270, "Dead week (no main lifts)", 32),
         # Mar 1 -> race (points v2 12-26): minutes from ir.PLAN hours (Base 5-7 h, Build 7-10 h, a lighter 4th week, Peak 8 -> 4 h); pts = 15 + 5 per hour
         (dt.date(2027, 3, 1), dt.date(2027, 3, 7), 360, "Base week 1", 45),
         (dt.date(2027, 3, 8), dt.date(2027, 3, 14), 390, "Base week 2", 48),
         (dt.date(2027, 3, 15), dt.date(2027, 3, 21), 420, "Base week 3", 50),
         (dt.date(2027, 3, 22), dt.date(2027, 3, 28), 300, "Base easy week", 40),
         (dt.date(2027, 3, 29), dt.date(2027, 4, 4), 420, "Build week 1", 50),
         (dt.date(2027, 4, 5), dt.date(2027, 4, 11), 480, "Build week 2", 55),
         (dt.date(2027, 4, 12), dt.date(2027, 4, 18), 540, "Build week 3", 60),
         (dt.date(2027, 4, 19), dt.date(2027, 4, 25), 360, "Build easy week", 45),
         (dt.date(2027, 4, 26), dt.date(2027, 5, 2), 450, "Build week 5", 52),
         (dt.date(2027, 5, 3), dt.date(2027, 5, 9), 510, "Build week 6", 58),
         (dt.date(2027, 5, 10), dt.date(2027, 5, 16), 570, "Build week 7", 62),
         (dt.date(2027, 5, 17), dt.date(2027, 5, 23), 390, "Build easy week", 48),
         (dt.date(2027, 5, 24), dt.date(2027, 5, 30), 480, "Build week 9", 55),
         (dt.date(2027, 5, 31), dt.date(2027, 6, 6), 540, "Build week 10", 60),
         (dt.date(2027, 6, 7), dt.date(2027, 6, 13), 600, "Build week 11", 65),
         (dt.date(2027, 6, 14), dt.date(2027, 6, 20), 420, "Build easy week", 50),
         (dt.date(2027, 6, 21), dt.date(2027, 6, 27), 480, "Peak week (race rehearsal ~Sun Jun 27)", 55),
         (dt.date(2027, 6, 28), dt.date(2027, 7, 4), 360, "Taper week 1", 45),
         (dt.date(2027, 7, 5), dt.date(2027, 7, 11), 300, "Taper week 2 (easy)", 40),
         (dt.date(2027, 7, 12), dt.date(2027, 7, 18), 240, "Race week (easy taper)", 35)]   # pts targets x1.6 for points v2 (user 12-26; were 20 / 18 / 28 / 20)
FOUNDATION_PTS = 28
# Comeback weeks = the 3-week plan after being sick (plans/restart_2026-12-10.md): ~2 h, then ~3 h, easy.
FOUNDATION_MIN = 180   # after the restart: Foundation 3-5 h a week (Mon-Sun)

# Iron Coach names (mirror of garmin-lift-coach source/Program.mc; update both together)
LIFT_DAYS = [("D1 Squat", "Front Squat", "Double-KB Front Squat"),
             ("D2 Bench", "Bench Press", "Ring Push-ups"),
             ("D3 Deadlift", "Deadlift", "Double-KB Deadlift"),   # conventional barbell (user 12-31; was Trap Bar)
             ("D4 Press", "Overhead Press", "Double-KB Press")]
HOME = {2: ("Home A Vest", ["Vest Pull-ups", "Vest Dips", "Negative Pull-ups", "Weighted Knee Raise", "Plank", "Plank Burnout", "Vest Push-ups"]),
        3: ("Home B", ["Back Extension", "Lunge (1 KB)", "SL Deadlift", "Wall Sit", "Wall Sit Burnout", "KB Gorilla Row", "Single KB Swing"]),
        10: ("Home B2", ["Back Extension", "Lunge (2 KB)", "SL Deadlift", "Wall Sit", "Wall Sit Burnout", "KB Gorilla Row", "Two-Hand KB Swing"]),
        4: ("Home A BW", ["Pull-ups", "Dips", "OH Reverse Lunge", "Negative Pull-ups", "Hanging Leg Raise", "Plank", "Plank Burnout", "Push-ups"]),
        7: ("Bands A", ["Banded Knee Raise", "Band Side Shuffle", "Banded Side Plank", "Banded Back Kick"]),
        8: ("Bands B", ["Band Knee Drive", "Band Side Steps", "Standing Hip Abduction", "Lateral Squat Walk", "Squat + Leg Abduction", "Banded Mini Squat"]),
        9: ("Run Drills", ["A-Skip", "B-Skip", "C-Skip", "D-Skip"])}
# Home moves that carry a weight on the watch (default weight > 0 in Program.mc): a set logged at 0 lb gets flagged.
WEIGHTED = {"Vest Pull-ups", "Vest Dips", "Weighted Knee Raise", "Vest Push-ups", "Weighted Lunge", "SL Deadlift",
            "KB Gorilla Row", "OH Reverse Lunge",
            "Lunge (1 KB)", "Lunge (2 KB)", "Single KB Swing", "Two-Hand KB Swing"}
RUN_CAD = 70      # FIT cadence is strides/min: a minute averaging 70+ (140 steps/min) inside a walk = running
RUN_MIN = 2       # a walk with this many running minutes is labeled Walk/Run (user 12-22: one card, same chart)
SHORT_MIN = 3     # non-walk sessions shorter than this are tests / mis-starts: left out of the report
YOGA_MIN = 10     # a yoga session counts as done at 10+ minutes (pose hold times come with the watch countdown)
WALK_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]   # dataviz categorical order
KIND = {0: "Warm-up", 1: "Work", 2: "Aux round", 3: "Knee move", 5: "Power", 7: "Burnout", 9: "Yoga pose"}
# Aux moves per lift day: (4 slots, {slot: every-other-time alternate}). Watch 12-22a logs aux sets with
# exercise = 1 + slot (+10 = the alternate); 0 = older builds (shown as "Aux round").
AUX = [(["KB Top Press", "2-Arm KB Swings", "SA Anti-Rotation", "Face Pulls"], {}),
       (["SL Deadlift (slow)", "Two-Arm Row", "Hip Thrusts", "SL Stair Steps"], {0: "SL Deadlift (bar)"}),
       (["Quarter Squat (fast)", "Weighted Pull-up", "Suitcase Carry", "Toes to Bar"], {0: "Box Squat (explode)"}),
       (["Bulgarian Split Squat", "Low Row", "Farmers Carry", "KB Snatch"], {0: "OH Reverse Lunge"})]
# Bonus sets (set_kind 14, exercise = index; mirror of Program.BONUS, only ever appended to)
BONUS = ["Hip Thrust", "Leg Extension", "Leg Curl", "Hip Abductor", "Hip Adductor", "Dips", "Rope Dips", "Pull-ups",
         "Weighted Pull-ups", "Ab Slider", "Back Extension", "Weighted Back Ext", "Side Leg Raise",
         "SL Deadlift", "Pistol Squat", "BOSU Pistol Squat"]
# Forge app (was "Bonus"; session_mode 20, user 12-23). set_kind 20 = a set, exercise = index (mirror of Moves.ALL, only ever
# appended to; section 3 = grip). set_kind 21 = grip test squeeze: exercise 0 right / 1 left, set_weight = lb.
BX = [("Slant-Board Squat", 0), ("Hip Thrust", 0), ("SL Deadlift", 0), ("Leg Extension", 0), ("Leg Curl", 0),
      ("Hip Abductor", 0), ("Hip Adductor", 0), ("Pistol Squat", 0), ("BOSU Pistol Squat", 0), ("Side Leg Raise", 0),
      ("Pull-ups", 1), ("Weighted Pull-ups", 1), ("Dips", 1), ("Rope Dips", 1), ("Ab Slider", 2), ("Back Extension", 2),
      ("Weighted Back Ext", 2), ("Grip Test", 3), ("CoC Gripper 1.5", 3), ("Wrist Roller", 3), ("Rope Pull-ups", 3),
      ("Rope Hang", 3), ("Deep Push-ups", 1), ("Weighted Calf Raise", 0), ("Hanging Leg Raises", 2),
      ("KB Tib Raise", 0), ("KB Foot March", 0), ("KB Windmill", 2), ("KB Circles", 2), ("KB Overhead March", 2),
      ("KB Side Dip", 2), ("DB Curl + Press", 1), ("Mtn Climber Push-ups", 1), ("Arnold Press", 1), ("Commandos", 1),
      ("DB Hammer Curls", 1), ("SA KB Step-ups", 4), ("SA KB Bulgarian Split", 4), ("Single Leg Box Dips", 4),
      ("Pike Crawl + Taps", 4), ("Incline Push-ups", 4), ("Burpee Box Jumps", 4), ("KB Challenge 1", 5),
      ("KB Sumo Squats", 5), ("Russian KB Swings", 5), ("Goblet Reverse Lunges", 5), ("Alt KB Snatches", 5), ("Push-ups", 5),
      ("KB Challenge 2", 5), ("Walking Lunge + Kickback", 5), ("Duck Walk", 5), ("Sumo Squat + RDL", 5), ("B Stance RDL", 5),
      ("Cossack Squat", 5), ("KB Challenge 3", 5), ("Invisible Chair Step-ups", 5), ("Sumo Squat to Jump Squat", 5),
      ("OH Front to Back Lunges", 5), ("Single Leg Deadlifts", 5), ("Alt Lateral Low Lunges", 5), ("American KB Swings", 5),
      ("Single Leg Glute Bridges", 5), ("Wall Sit", 0)]
BX_MODE = 20
BX_FULL = {"CoC Gripper 1.5": 6, "KB Tib Raise": 6, "KB Foot March": 6, "KB Windmill": 6, "KB Circles": 6,
           "KB Overhead March": 6, "KB Side Dip": 6, "SA KB Step-ups": 6, "SA KB Bulgarian Split": 6,
           "KB Challenge 1": 1, "KB Challenge 2": 1, "KB Challenge 3": 1}   # challenge: one entry per finished round (hold_s = round seconds)   # entries for a finished move (per-hand moves log right and left); others 3
GRIP_CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "grip_tests.csv")


# ---------- watch ----------

def pull_monitor():
    """Copy GARMIN/Monitor (all-day steps) off the watch, overwriting: the files grow during the day."""
    os.makedirs(MON, exist_ok=True)
    ps = (r"$sh=New-Object -ComObject Shell.Application; $w=$sh.Namespace(17).Items()|?{$_.Name -like 'Instinct*'};"
          r"if(-not $w){exit 0}; $g=($w.GetFolder.Items()|select -First 1).GetFolder.Items()|?{$_.Name -eq 'GARMIN'};"
          r"$m=$g.GetFolder.Items()|?{$_.Name -eq 'Monitor'}; $d=$sh.Namespace('" + MON + r"');"
          r"foreach($f in $m.GetFolder.Items()){ $d.CopyHere($f,0x14); $f.Name }; Start-Sleep 5")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)


def monitor_steps():
    """{local date: steps} from the watch's monitoring files (cumulative per activity type, reset at midnight)."""
    best = defaultdict(lambda: defaultdict(int))
    for fn in sorted(os.listdir(MON)) if os.path.isdir(MON) else []:
        if not fn.upper().endswith(".FIT"):
            continue
        base = None
        try:
            with fitdecode.FitReader(os.path.join(MON, fn)) as fr:
                for f in fr:
                    if not isinstance(f, fitdecode.FitDataMessage) or f.name != "monitoring":
                        continue
                    ts = f.get_value("timestamp", fallback=None)
                    if ts is not None:
                        base = ts
                    else:
                        t16 = f.get_value("timestamp_16", fallback=None)
                        if base is None or t16 is None:
                            continue
                        b = int(base.timestamp()) - 631065600   # timestamp_16 counts from the FIT epoch (1989-12-31)
                        ts = base + dt.timedelta(seconds=(t16 - (b & 0xFFFF)) & 0xFFFF)
                    kind = f.get_value("activity_type", fallback=None)
                    steps = f.get_value("steps", fallback=None)
                    if steps is None and kind in ("walking", "running"):
                        cyc = f.get_value("cycles", fallback=None)
                        steps = int(cyc * 2) if cyc is not None else None
                    if steps is None or kind is None:
                        continue
                    day = (ts.replace(tzinfo=None) + ir.TZ).date()
                    best[day][kind] = max(best[day][kind], int(steps))
        except Exception as e:   # a half-written file mid-sync: skip it
            print("monitor:", fn, e)
    return {d: sum(v.values()) for d, v in best.items()}


def steps_history():
    """Merge today's monitor read into data/steps.csv (the watch only keeps a few days of files)."""
    hist = {}
    if os.path.exists(STEPS_CSV):
        for r in csv.DictReader(open(STEPS_CSV)):
            hist[dt.date.fromisoformat(r["date"])] = int(r["steps"])
    for d, s in monitor_steps().items():
        hist[d] = max(hist.get(d, 0), s)
    with open(STEPS_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "steps"])
        for d in sorted(hist):
            w.writerow([d.isoformat(), hist[d]])
    return hist


VEST_BOOST = [20, 30, 45]   # vest-walk minutes for +1 / +2 / +3 grades, once 10k is reached (same as the watch)


def grade(steps, vest=0):
    """Step grade with the vest boost: C 7.5k / B 10k / A 15k / A+ 20k / A++ 25k / A+++ 30k,
    +1 per vest tier once 10k is reached, capped at A+++."""
    up = [g for t, g in reversed(TIERS)]   # C, B, A, A+, A++, A+++
    i = sum(steps >= t for t, g in TIERS) - 1
    if i < 0:
        return "<C"
    boost = sum(vest >= m for m in VEST_BOOST) if steps >= 10000 else 0
    return up[min(i + boost, len(up) - 1)] + (f" (vest {vest:.0f}m)" if boost else "")


def vest_min(ss):
    return sum(x["mins"] for x in ss if x["coach"] and x["coach"]["session_mode"] == 6)


# ---------- Iron Coach detail ----------

ZONES = [(0, "Z1", "#9aa4b5"), (113, "Z2", "#1baf7a"), (132, "Z3", "#eda100"), (150, "Z4", "#eb6834"), (169, "Z5", "#d03b3b")]


def read_fit(path):
    """(session dev fields, per-second [(sec, hr, cad)], sets with peak/avg HR since the previous set)."""
    ses, recs, sets, last, t0 = {}, [], [], 0, None
    with fitdecode.FitReader(path) as fr:
        for f in fr:
            if not isinstance(f, fitdecode.FitDataMessage):
                continue
            if f.name == "session":
                ses = {k: f.get_value(k, fallback=None) for k in
                       ("session_mode", "lift_day", "at_home", "walk_steps", "vest_lb", "done_flags", "sport_profile_name", "sub_sport")}
            elif f.name == "record":
                ts = f.get_value("timestamp", fallback=None)
                if ts is None:
                    continue
                t0 = t0 or ts
                sec = int((ts - t0).total_seconds())
                recs.append((sec, f.get_value("heart_rate", fallback=None), f.get_value("cadence", fallback=None)))
                n = f.get_value("set_count", fallback=None)
                if n and n != last:
                    last = n
                    s_ = {k: f.get_value(k, fallback=0) or 0 for k in ("set_kind", "exercise", "set_weight", "set_reps", "hold_s")}
                    s_["sec"], s_["n"] = sec, n
                    sets.append(s_)
    prev = 0
    for s_ in sets:   # HR from the end of the previous set to this one (the set + the rest before it)
        hrs = [h for t, h, c in recs if prev < t <= s_["sec"] and h]
        s_["peak"], s_["avg"] = (max(hrs), sum(hrs) / len(hrs)) if hrs else (0, 0)
        prev = s_["sec"]
    return ses, recs, sets


def coach(path):
    """Iron Coach session fields + logged sets + records, or None for other activities."""
    ses, recs, sets = read_fit(path)
    if ses.get("session_mode") is None:
        if not (sets and str(ses.get("sub_sport")) == "yoga"):
            return None
        ses["session_mode"] = 1   # Iron Coach yoga saved without its session fields (seen 12-12)
    return dict(ses, sets=sets, recs=recs, file=os.path.basename(path), presses=max((x["n"] for x in sets), default=0))


def zone_split(recs):
    """Seconds per HR zone (smart recording gaps filled with the last value)."""
    out, last_t, last_h = [0] * len(ZONES), None, None
    for t, h, c in recs:
        if last_t is not None and last_h:
            i = max(j for j, z in enumerate(ZONES) if last_h >= z[0])
            out[i] += min(t - last_t, 10)
        last_t, last_h = t, h
    return out


def zone_bar(recs):
    z = zone_split(recs)
    tot = sum(z)
    if not tot:
        return ""
    segs = "".join(f"<div style='width:{v / tot * 100:.1f}%;background:{ZONES[i][2]}'></div>" for i, v in enumerate(z) if v)
    legend = " &middot; ".join(f"<span style='color:{ZONES[i][2]}'>&#9632;</span> {ZONES[i][1]} {v / 60:.0f}m" for i, v in enumerate(z) if v)
    return f"<div class='zbar'>{segs}</div><div class='sub'>{legend}</div>"


def minute_series(recs):
    """[(avg hr, avg cad)] per minute."""
    out = []
    for m in range((recs[-1][0] // 60 + 1) if recs else 0):
        seg = [(h, c) for t, h, c in recs if m * 60 <= t < (m + 1) * 60]
        hs = [h for h, c in seg if h]
        cs = [c for h, c in seg if c]
        out.append((sum(hs) / len(hs) if hs else None, sum(cs) / len(cs) if cs else None))
    return out


def chart(recs, cadence):
    """Inline SVG: HR per minute (red) with the Z2 band shaded; cadence (blue, right axis) for rides."""
    ser = minute_series(recs)
    if len(ser) < 3:
        return ""
    W, H, L, R, T, B = 700, 150, 34, 34, 8, 20
    lo, hi = 60, 180
    x = lambda i: L + i * (W - L - R) / (len(ser) - 1)
    y = lambda v, a, b: T + (H - T - B) * (1 - (min(max(v, a), b) - a) / (b - a))
    def line(vals, a, b, color):
        pts = " ".join(f"{x(i):.1f},{y(v, a, b):.1f}" for i, v in enumerate(vals) if v is not None)
        return f"<polyline fill='none' stroke='{color}' stroke-width='2' points='{pts}'/>"
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='background:#fff;border:1px solid #e3e6ec;border-radius:8px;margin-top:6px'>",
         f"<rect x='{L}' y='{y(132, lo, hi):.1f}' width='{W - L - R}' height='{y(113, lo, hi) - y(132, lo, hi):.1f}' fill='#1baf7a' opacity='0.12'/>"]
    for v in (80, 113, 132, 150, 170):
        g.append(f"<text x='{L - 4}' y='{y(v, lo, hi) + 4:.1f}' font-size='10' text-anchor='end' fill='#8a92a3'>{v}</text>")
    if cadence:
        g.append(f"<line x1='{L}' x2='{W - R}' y1='{y(80, 40, 110):.1f}' y2='{y(80, 40, 110):.1f}' stroke='#2a78d6' stroke-dasharray='4 4' opacity='0.5'/>")
        for v in (60, 80, 100):
            g.append(f"<text x='{W - R + 4}' y='{y(v, 40, 110) + 4:.1f}' font-size='10' fill='#2a78d6'>{v}</text>")
        g.append(line([c for h, c in ser], 40, 110, "#2a78d6"))
    g.append(line([h for h, c in ser], lo, hi, "#d03b3b"))
    for i in range(0, len(ser), 5 if len(ser) <= 40 else 10):
        g.append(f"<text x='{x(i):.1f}' y='{H - 5}' font-size='10' text-anchor='middle' fill='#8a92a3'>{i}m</text>")
    g.append("</svg><div class='sub'><span style='color:#d03b3b'>&#9632;</span> HR per minute (green band = Z2 113-132)"
             + (" &middot; <span style='color:#2a78d6'>&#9632;</span> cadence rpm (dashed = 80 target)" if cadence else "") + "</div>")
    return "".join(g)


def walk_chart(walks):
    """One SVG for all of today's walks: HR per minute, one colored line per walk, Z2 band shaded."""
    sers = [[h for h, c in minute_series(recs)] for t, recs in walks]
    n = max((len(x) for x in sers), default=0)
    if n < 3:
        return ""
    W, H, L, R, T, B = 700, 160, 34, 70, 8, 20
    lo, hi = 60, 160
    x = lambda i: L + i * (W - L - R) / (n - 1)
    y = lambda v: T + (H - T - B) * (1 - (min(max(v, lo), hi) - lo) / (hi - lo))
    g = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='background:#fff;border:1px solid #e3e6ec;border-radius:8px;margin-top:6px'>",
         f"<rect x='{L}' y='{y(132):.1f}' width='{W - L - R}' height='{y(113) - y(132):.1f}' fill='#1baf7a' opacity='0.12'/>"]
    for v in (80, 100, 113, 132, 150):
        g.append(f"<text x='{L - 4}' y='{y(v) + 4:.1f}' font-size='10' text-anchor='end' fill='#8a92a3'>{v}</text>")
    for k, ((t, recs), ser) in enumerate(zip(walks, sers)):
        col = WALK_COLORS[k % len(WALK_COLORS)]
        pts = [(x(i), y(v)) for i, v in enumerate(ser) if v is not None]
        if not pts:
            continue
        g.append(f"<polyline fill='none' stroke='{col}' stroke-width='2' points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)}'/>")
        g.append(f"<text x='{pts[-1][0] + 6:.1f}' y='{pts[-1][1] + 4:.1f}' font-size='11' fill='#1d2433'>{t}</text>")
    for i in range(0, n, 5):
        g.append(f"<text x='{x(i):.1f}' y='{H - 5}' font-size='10' text-anchor='middle' fill='#8a92a3'>{i}m</text>")
    leg = " &middot; ".join(f"<span style='color:{WALK_COLORS[k % len(WALK_COLORS)]}'>&#9632;</span> {t}" for k, (t, r) in enumerate(walks))
    return "".join(g) + f"</svg><div class='sub'>HR per minute: {leg} (green band = Z2 113-132)</div>"


def run_minutes(recs):
    """Minutes whose average cadence is running pace (unrecorded running inside a walk)."""
    return sum(1 for h, c in minute_series(recs) if c and c >= RUN_CAD)


def coach_name(c):
    m = c["session_mode"]
    if m == 0:
        return LIFT_DAYS[(c["lift_day"] or 1) - 1][0] + (" (home)" if c["at_home"] else "")
    if m == 1:
        return "Yoga"
    if m == BX_MODE:   # Bonus app: named by what was done
        kinds = {s["set_kind"] for s in c["sets"]}
        grip = 21 in kinds or any(s["set_kind"] == 20 and s["exercise"] < len(BX) and BX[s["exercise"]][1] == 3 for s in c["sets"])
        other = any(s["set_kind"] == 20 and (s["exercise"] >= len(BX) or BX[s["exercise"]][1] != 3) for s in c["sets"])
        return " + ".join((["Forge"] if other else []) + (["Grip"] if grip else [])) or "Forge"
    if m in (7, 8):
        return "Maintenance: " + HOME[m][0]
    if m in HOME:
        return HOME[m][0]
    return "Vest Walk" if m == 6 else "Walk"


CORRECTIONS = os.path.join(ROOT, "data", "corrections.json")


def corrections():
    """{fit file: {"drop": [names], "rename": {old: new}, "replace": {name: [{"set_reps", "set_weight", "hold_s"}]}}}.
    Fixes the user reports after a session (tests, mislabeled moves, missed weights); the FIT files stay untouched."""
    import json
    return json.load(open(CORRECTIONS, encoding="utf-8")) if os.path.exists(CORRECTIONS) else {}


def set_groups(c):
    """(order, {exercise: [sets]}) in logged order, corrections applied. Shared by the report and the CSV export."""
    m, groups, order = c["session_mode"], {}, []
    fix = corrections().get(c.get("file", ""), {})
    for s in c["sets"]:
        k = s["set_kind"]
        if k == 4:   # warm-up done marker
            continue
        if k in (10, 11, 12):   # add-on (Run Drills / Maintenance) on any day: exercise = list * 20 + item
            lst, it = divmod(s["exercise"], 20)
            names = HOME.get(7 + lst, ("", []))[1]
            name = (HOME.get(7 + lst, ("Add-on",))[0] + ": " + (names[it] if it < len(names) else f"move {it + 1}"))
        elif m in HOME and k in (6, 7, 8):
            names = HOME[m][1]
            name = names[s["exercise"]] if s["exercise"] < len(names) else f"Exercise {s['exercise'] + 1}"
        elif m == 0 and k in (0, 1, 13, 22):   # 22 = monthly max test attempt (reps 1 made / 0 missed)
            d = LIFT_DAYS[(c["lift_day"] or 1) - 1]
            name = (d[2] if c["at_home"] else d[1]) + {0: " warm-up", 1: "", 13: " pyramid", 22: " max test"}[k]
        elif k == 20:
            e = s["exercise"]
            nm, sec = BX[e] if e < len(BX) else (f"move {e + 1}", 0)
            name = ("Grip: " if sec == 3 else "Forge: ") + nm
        elif k == 21:
            name = "Grip test " + ("L" if s["exercise"] else "R")
        elif k == 14:
            e = s["exercise"]
            name = "Bonus: " + (BONUS[e] if e < len(BONUS) else f"move {e + 1}")
        elif k == 2 and s["exercise"] and m == 0:
            slot, alt = (s["exercise"] - 1) % 10, s["exercise"] > 10
            names, alts = AUX[(c["lift_day"] or 1) - 1]
            name = "Aux: " + (alts.get(slot) if alt and slot in alts else names[slot] if slot < len(names) else f"move {slot + 1}")
        else:
            name = KIND.get(k, f"Kind {k}")
        name = fix.get("rename", {}).get(name, name)
        if name in fix.get("drop", []):
            continue
        if name not in groups:
            groups[name] = []
            order.append(name)
        groups[name].append(s)
    for name, rep in fix.get("replace", {}).items():
        old = groups.get(name, [])
        groups[name] = [{**{"set_reps": 0, "set_weight": 0, "hold_s": 0, "peak": 0}, **(old[i] if i < len(old) else {}), **r}
                        for i, r in enumerate(rep)]
        if name not in order:
            order.append(name)
    return order, groups


def set_lines(c):
    """[(exercise, '8, 7, 6 @ 40 lb', hr, missing weight)] grouped in logged order, corrections applied."""
    m = c["session_mode"]
    order, groups = set_groups(c)
    out = []
    for name in order:
        ss = groups[name]
        pk = [s["peak"] for s in ss if s.get("peak")]
        hr = f"{max(pk)} peak / {sum(pk) / len(pk):.0f} avg peak" if pk else "-"
        if name.startswith("Grip test"):
            lbs = [s["set_weight"] for s in ss]
            out.append((name, f"best {max(lbs)} lb (" + ", ".join(map(str, lbs)) + ")", hr, False))
            continue
        miss = (name in WEIGHTED or (m == 0 and name in (d[1] for d in LIFT_DAYS))) and all(not s["set_weight"] for s in ss)
        if all(not s["set_reps"] and not s["hold_s"] for s in ss):
            out.append((name, f"{len(ss)} done", hr, miss))
            continue
        vals = [f"{s['hold_s']}s" if s["hold_s"] else str(s["set_reps"]) for s in ss]
        ws = {s["set_weight"] for s in ss}
        if len(ws) == 1:
            w = ws.pop()
            out.append((name, ", ".join(vals) + (f" @ {w} lb" if w else ""), hr, miss))
        else:
            out.append((name, ", ".join(f"{v}x{s['set_weight']}" if s["set_weight"] else v for v, s in zip(vals, ss)), hr, miss))
    return out


# ---------- report ----------

def week_window(day):
    """(start, end, minutes target, label, points target) of the plan week holding day."""
    for w in WEEKS:
        if w[0] <= day <= w[1]:
            return w
    mon = day - dt.timedelta(days=day.weekday())
    return mon, mon + dt.timedelta(days=6), FOUNDATION_MIN, "Foundation week", FOUNDATION_PTS


def pace(actual, target, a, b, day, exp=None):
    """('on track' | 'ahead' | 'behind', text) against a straight line from week start to week end (end of day),
    or against exp when given (the day score: the sum of the daily targets so far, weekends lighter, like the widget)."""
    frac = ((day - a).days + 1) / ((b - a).days + 1)
    exp = target * frac if exp is None else exp
    if actual >= target:
        return "done", "target hit"
    if actual >= exp:
        return "ahead" if actual >= exp * 1.15 else "on track", f"{actual:.0f} vs {exp:.0f} expected by today"
    return "behind", f"{exp - actual:.0f} behind pace ({actual:.0f} vs {exp:.0f} expected by today)"


def pace_bar(label, actual, target, a, b, day, unit="", exp=None):
    """A progress bar with a tick where you should be by today, and the status in words."""
    st, txt = pace(actual, target, a, b, day, exp)
    col = {"done": "#008a17", "ahead": "#008a17", "on track": "#1baf7a", "behind": "#eb6834"}[st]
    frac = ((day - a).days + 1) / ((b - a).days + 1) if exp is None else (exp / target if target else 0)
    return (f"<div style='margin-top:8px'><b>{label}</b> {actual:.0f}{unit} / {target:.0f}{unit} &middot; "
            f"<span style='color:{col};font-weight:600'>{st}</span> <span class='sub'>({txt})</span>"
            f"<div class='bar' style='position:relative;margin-top:4px'><div style='width:{min(1, actual / target) * 100 if target else 0:.0f}%;background:{col}'></div>"
            f"<span style='position:absolute;left:{frac * 100:.0f}%;top:-3px;width:2px;height:18px;background:#1d2433'></span></div></div>")


def fmt_min(m):
    return f"{int(m // 60)}h {int(m % 60):02d}m" if m >= 60 else f"{int(round(m))}m"


CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#f6f7f9;color:#1d2433;margin:0}
.wrap{max-width:760px;margin:0 auto;padding:20px}h1{font-size:24px;margin:0}h2{font-size:17px;margin:22px 0 8px}
.sub{color:#5b6475;font-size:13px}.tiles{display:flex;gap:10px;margin-top:14px}
.tile{flex:1;background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:10px 12px}
.tile .v{font-size:22px;font-weight:600}.tile .l{font-size:12px;color:#5b6475}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ec;border-radius:8px;font-size:14px}
th,td{padding:6px 10px;border-bottom:1px solid #eef0f4;text-align:left;vertical-align:top}th{background:#f0f2f6;font-weight:600}
.bar{background:#e8ebf0;border-radius:6px;height:12px;overflow:hidden}.bar div{height:12px;background:#1baf7a}
.card{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:10px 14px;margin-bottom:10px}
.card h3{margin:0 0 6px;font-size:15px}.zbar{display:flex;height:10px;border-radius:5px;overflow:hidden;margin-top:8px}.card table{margin-top:8px}.muted{color:#8a92a3}"""


def session(r, cache={}):
    """One activity -> dict(kind, name, mins, coach). kind: strength / addon / yoga / walk / cardio / other."""
    if r["file"] not in cache:
        c = coach(os.path.join(ir.FIT, r["file"])) if r["sport"] in ("training", "walking") else None
        m = c["session_mode"] if c else None
        if r["sport"] == "walking" or m in (5, 6):
            kind, name = "walk", (coach_name(c) if c else "Walk")
        elif m == 1:
            kind, name = "yoga", "Yoga"
        elif m in (7, 8, 9):
            kind, name = "addon", HOME[m][0]
        elif c and m == 0 and not any(x["set_kind"] in (0, 1, 5) for x in c["sets"]):
            # lift day opened but no main lift: name it by what was logged (add-ons / aux only)
            adds = []
            for ln in set_lines(c):   # corrected names: "Bands A: Banded Knee Raise" -> "Bands A"
                nm = ln[0].split(":")[0] if ":" in ln[0] else None
                if nm and nm not in adds:
                    adds.append(nm)
            aux = any(x["set_kind"] == 2 for x in c["sets"])
            knee = any(x["set_kind"] == 3 for x in c["sets"])
            kind = "addon" if (adds or knee) else "strength"
            name = " + ".join(([LIFT_DAYS[(c["lift_day"] or 1) - 1][0].split()[0] + " aux"] if aux else []) + adds
                              + (["Knee night"] if knee else [])) or coach_name(c)
        elif c:
            kind, name = "strength", coach_name(c)
        elif r["sport"] in ("cycling", "running", "swimming"):
            kind = "cardio"
            name = "Indoor bike" if r["sport"] == "cycling" and r["indoor"] else ir.NAME.get(r["sport"], r["sport"].title())
        else:
            kind, name = "other", ir.NAME.get(r["sport"], r["sport"].title())
        run_min = 0
        if kind == "walk":   # jogging inside a walk = cardio minutes (rebalance 12-24)
            recs = c["recs"] if c else read_fit(os.path.join(ir.FIT, r["file"]))[1]
            run_min = run_minutes(recs)
        cache[r["file"]] = dict(kind=kind, name=name, coach=c, walk_run=run_min)
    x = cache[r["file"]]
    return dict(x, r=r, mins=forge_active_min(x["coach"]) if x["coach"] and x["coach"]["session_mode"] == BX_MODE and x["coach"]["sets"] else r["mins"])


FORGE_MAX_MIN = 60   # one Forge/Grip session never counts more than an hour (user 12-26)


def forge_active_min(c, gap_cap=5):
    """Forge/Grip minutes = time between sets, each gap capped at 5 min, + 1 (user 12-26: a session left running on the
    watch counted 144 min for 13 sets). The first set's time from the start counts too, capped the same way."""
    secs = [0] + [s["sec"] for s in c["sets"]]
    return min(FORGE_MAX_MIN, 1 + sum(min(b - a, gap_cap * 60) for a, b in zip(secs, secs[1:])) / 60)


def day_sessions(rows, d):
    """Sessions on day d, without short non-walk tests; (kept, number dropped)."""
    ss = [session(r) for r in rows if r["t"].date() == d]
    keep = [x for x in ss if x["kind"] == "walk" or x["mins"] >= SHORT_MIN
            or (x["kind"] == "cardio" and x["mins"] >= 1)   # warm-up runs count (user 12-23: 2-min treadmill warm-up)
            or (x["coach"] and x["coach"]["session_mode"] == BX_MODE and x["coach"]["sets"])]
    return keep, len(ss) - len(keep)


def knee_done(ss):
    return any(x["coach"] and ((x["coach"].get("done_flags") or 0) & 16 or any(s["set_kind"] == 3 for s in x["coach"]["sets"])) for x in ss)


def yoga_held(c):
    """Poses held 10 s+ (watch 12-13a logs hold_s per pose); None for older builds that logged no hold time."""
    ys = [s for s in (c["sets"] if c else []) if s.get("set_kind") == 9]
    if not any(s.get("hold_s") for s in ys):
        return None
    return sum((s.get("hold_s") or 0) >= 10 for s in ys)


def yoga_text(x):
    c = x["coach"]
    poses = c["presses"] if c else 0
    h = yoga_held(c)
    ok = x["mins"] >= YOGA_MIN
    return ("&#10003;" if ok else "&#10007;") + f" Yoga {fmt_min(x['mins'])}" + (f" &middot; {poses} poses" if poses else "") + (f", {h} held 10s+" if h is not None else ""), ok


def strength_cell(x):
    c = x["coach"]
    moves = len({n for n, *_ in set_lines(c)}) if c and c["sets"] else 0
    return x["name"] + (f" ({moves} moves)" if moves else f" {fmt_min(x['mins'])}")


# ---------- training points (trial, user 12-12) ----------
PT_GRADES = [(14, "A+++"), (10, "A+"), (7, "A"), (5, "B"), (3, "C")]


# Points v2 (user 12-26): Forge work earns real points, no daily cap. Reps are summed over the day.
FORGE_REPS = {"Pull-ups": 15, "Deep Push-ups": 40, "Push-ups": 50, "Pistol Squat": 18, "BOSU Pistol Squat": 15,
              "Side Leg Raise": 24, "Dips": 30, "Rope Dips": 15, "Hanging Leg Raises": 30, "Ab Slider": 24,
              "Back Extension": 30, "Mtn Climber Push-ups": 20, "Commandos": 30}   # reps for 1 pt (per leg/side where the move says so); 2x = 2 pts
CALF_BW_REPS = 40         # Weighted Calf Raise done at 0 lb: 40 reps per calf = 1 pt
CHAL_ROUNDS = {"KB Challenge 1": 2, "KB Challenge 2": 4, "KB Challenge 3": 5}
CHAL_FULL = {"KB Challenge 3": 6}   # 35-min EMOM pays more (user 12-26); others CHAL_PTS
CHAL_PTS, PLYO_PTS, GRIP_PER_PT = 4, 4, 3   # full challenge 4 (partial by rounds); Plyo 1 per move up to 4; 3 grip moves = 1 pt


def cardio_pts(mins):
    """Points v2 12-26 (Ironman volume, no cap): 1 per 10 min for the first hour, then 1 per 20 min. 3 h ride = 12."""
    return int(min(mins, 60) // 10) + int(max(0, mins - 60) // 20)


def forge_points(groups, detail=None):
    """{"Forge": n, "Plyo box": n, "KB Challenge": n, "Grip": n} from the day's pooled Forge set groups.
    Weighted move: 1 per finished move (all sets; repeats count). Bodyweight move in FORGE_REPS: total reps // threshold,
    other bodyweight moves 1 per finished move. Plyo box: 1 per finished move, 4 per 6 (full section). Challenge: 4 x rounds/total.
    Grip: 1 per 3 finished grip moves. Challenge moves (hidden) and the grip test score nothing on their own."""
    sec = {nm: sc for nm, sc in BX}
    by_name = {m[0]: m for m in BX}
    out = {"Forge": 0, "Plyo box": 0, "KB Challenge": 0, "Grip": 0}
    plyo = grip = 0
    det = {"Forge": [], "Plyo box": [], "KB Challenge": [], "Grip": []}
    for nm, ss_ in groups.items():
        part, _, move = nm.partition(": ")
        if part not in ("Forge", "Grip") or move not in by_name:
            continue
        done = len(ss_) // BX_FULL.get(move, 3)   # finished moves
        reps = sum(s.get("set_reps") or 0 for s in ss_)
        full = BX_FULL.get(move, 3)
        sets_note = "" if len(ss_) % full == 0 else f" ({len(ss_) % full}/{full} sets)"
        if move in CHAL_ROUNDS:
            p_ = CHAL_FULL.get(move, CHAL_PTS) * len(ss_) // CHAL_ROUNDS[move]
            out["KB Challenge"] += p_
            det["KB Challenge"].append(f"{move} {p_} ({len(ss_)}/{CHAL_ROUNDS[move]} rounds)")
        elif sec[move] == 5:
            continue
        elif sec[move] == 3:
            grip += done
        elif sec[move] == 4:
            plyo += done
        elif move in FORGE_REPS or (move == "Weighted Calf Raise" and not any(s.get("set_weight") for s in ss_)):
            need = FORGE_REPS.get(move, CALF_BW_REPS)
            out["Forge"] += reps // need
            det["Forge"].append(f"{move} {reps // need} ({reps} reps)" if reps >= need else f"{move} 0 ({reps}/{need} reps)")
        else:
            out["Forge"] += done
            det["Forge"].append(f"{move} {done}{sets_note}")
    out["Plyo box"] = PLYO_PTS * (plyo // 6) + min(PLYO_PTS, plyo % 6)
    out["Grip"] = grip // GRIP_PER_PT
    if plyo:
        det["Plyo box"].append(f"{plyo} move{'s' if plyo > 1 else ''}" + (f", {6 - plyo % 6} more for the full box" if plyo % 6 else ""))
    if grip:
        det["Grip"].append(f"{grip} move{'s' if grip > 1 else ''}, {GRIP_PER_PT - grip % GRIP_PER_PT} more = +1")
    if detail is not None:
        detail.update({k: v for k, v in det.items() if v})
    return {k: v for k, v in out.items() if v}


def day_points(ss, detail=None):
    """[(item, points)] for one day; each item counts once. Only complete work scores."""
    items, names, cardio_min, forge = {}, {}, [0.0], {}
    for x in ss:
        c, k = x["coach"], x["kind"]
        lines = set_lines(c) if c and c["sets"] else []
        for ln in lines:
            names.setdefault(ln[0].split(":")[0] if ":" in ln[0] else "", set()).add(ln[0])
        if k == "strength" and c and c["session_mode"] == 0 and any(s["set_kind"] == 1 or (s["set_kind"] == 22 and s["set_reps"])
                                                                     for s in c["sets"]):   # a made max test counts as the lift
            items[x["name"]] = 6   # points v2 12-26: was 4
        elif k == "strength" and c and c["session_mode"] == BX_MODE:   # Forge: pooled over the day, scored after the loop
            for nm, ss_ in set_groups(c)[1].items():
                forge.setdefault(nm, []).extend(ss_)
        elif k == "strength" and c and c["session_mode"] in (2, 3, 4, 10):
            if len(lines) >= 0.8 * len(HOME[c["session_mode"]][1]):
                items[x["name"]] = 3
        elif k == "cardio":   # 1 pt per 10 min first hour, then per 20 min, no cap (all cardio together) + cadence and easy-zone bonuses
            cardio_min[0] += x["mins"]
            items[x["name"]] = items.get(x["name"], 0)
            r = x["r"]
            if r["sport"] == "cycling" and r["cad"] >= 80:
                items["Cadence 80+ rpm"] = 1
            if r["sport"] == "running" and r["cad"] >= 160:
                items["Run cadence 160+"] = 1
            z = zone_split(read_fit(os.path.join(ir.FIT, r["file"]))[1])
            if sum(z) and z[1] / sum(z) >= 0.5:
                items["Easy Z2"] = 1
        elif k == "walk" and x.get("walk_run"):   # jog minutes inside a walk (140+ spm) score like a run
            cardio_min[0] += x["walk_run"]
        elif k == "yoga" and (x["mins"] >= 20 or (c and c["presses"] >= 48)):
            items["Yoga"] = 2
    cardio = [x["name"] for x in ss if x["kind"] == "cardio"] + ["Walk/Run jog" for x in ss if x["kind"] == "walk" and x.get("walk_run")]
    if cardio:   # minutes points go on the first cardio session's name
        for n in cardio:
            items.pop(n, None)
        key, m_ = cardio[0] if len(set(cardio)) == 1 else "Cardio", cardio_min[0]
        items[key] = cardio_pts(m_)
        if detail is not None:
            nxt = (int(m_ // 10) + 1) * 10 if m_ < 60 else 60 + (int((m_ - 60) // 20) + 1) * 20
            detail[key] = [f"{m_:.0f} min, {nxt:.0f} min = +1"]
    for lst in ("Bands A", "Bands B"):
        need = len(HOME[7 if lst == "Bands A" else 8][1])
        if len(names.get(lst, ())) >= need - 1:   # bands A and B each score (user 12-12)
            items[lst] = 1
    if len(names.get("Run Drills", ())) >= 4:
        items["Run Drills"] = 1
    if knee_done(ss):
        items["Knee night"] = 1
    items.update(forge_points(forge, detail))
    bonus = ("Cadence 80+ rpm", "Run cadence 160+", "Easy Z2")
    return sorted([(k, v) for k, v in items.items() if v], key=lambda kv: kv[0] in bonus)


def points_rows(pts_items, detail, steps, sp):
    """[(item, pts, note)] for the breakdown: earned items, items with progress but 0 pts yet (e.g. 2 grip moves), then steps."""
    have = dict(pts_items)
    rows = [(k, v, ", ".join(detail.get(k, []))) for k, v in pts_items] + [(k, 0, ", ".join(d)) for k, d in detail.items() if k not in have]
    if steps is not None:
        nxt = next(t for t in (7500, 10000) + tuple(range(15000, 200001, 5000)) if steps < t)
        rows.append(("Steps", sp, f"{steps:,}, {nxt / 1000:g}k = +{2 if nxt == 10000 else 1}"))
    return rows


def pt_grade(p):
    for t, g in PT_GRADES:
        if p >= t:
            return g
    return "<C"


def week_grid(rows, a, day, hist):
    h = ["<table><tr><th>Day</th><th>Strength</th><th>Cardio</th><th>Yoga</th><th>Knee</th><th>Walks</th><th>Steps</th><th>Grade</th><th>Points</th></tr>"]
    d = a
    while d <= day:
        ss, _ = day_sessions(rows, d)
        st = ([strength_cell(x) for x in ss if x["kind"] == "strength"] + [f"{x['name']} {fmt_min(x['mins'])}" for x in ss if x["kind"] == "other"]
              + [x["name"] for x in ss if x["kind"] == "addon"])
        cardio = [f"{x['name']} {fmt_min(x['mins'])}" + (f" &middot; {x['r']['cad']:.0f} {'rpm' if x['r']['sport'] == 'cycling' else 'spm'}" if x["r"]["cad"] else "")
                  for x in ss if x["kind"] == "cardio"]
        yoga = [x for x in ss if x["kind"] == "yoga"]
        yok = any(yoga_text(x)[1] for x in yoga)
        walks = [x for x in ss if x["kind"] == "walk"]
        wk = f"{len(walks)} &middot; {fmt_min(sum(x['mins'] for x in walks))}" if walks else "-"
        s = hist.get(d)
        dash = "<span class=muted>-</span>"
        h.append(f"<tr><td>{d:%a %b %d}</td><td>{'<br>'.join(st) or dash}</td><td>{'<br>'.join(cardio) or dash}</td>"
                 f"<td>{'&#10003; ' + fmt_min(sum(x['mins'] for x in yoga)) if yok else dash}</td><td>{'&#10003;' if knee_done(ss) else dash}</td>"
                 f"<td>{wk}</td><td>{f'{s:,}' if s is not None else '-'}</td><td>{grade(s, vest_min(ss)).replace("<", "&lt;") if s is not None else '-'}</td>"
                 f"<td>{(lambda p: f'{p} &middot; ' + pt_grade(p).replace('<', '&lt;') if p else '-')(sum(v for k, v in day_points(ss)))}</td></tr>")
        d += dt.timedelta(days=1)
    return "".join(h) + "</table>"


def build(rows, day, hist):
    today, dropped = day_sessions(rows, day)
    a, b, target, label, week_target = week_window(day)
    train = lambda ss: sum(x["walk_run"] if x["kind"] == "walk" else x["mins"] for x in ss)   # jogs inside walks count
    week_min, d = 0, a
    while d <= day:
        week_min += train(day_sessions(rows, d)[0])
        d += dt.timedelta(days=1)
    steps = hist.get(day)
    days_left = (ir.RACE - day).days
    pts_detail = {}
    pts_items = day_points(today, pts_detail)
    pts = sum(v for k, v in pts_items)
    week_pts, d = 0, a
    while d <= day:
        week_pts += sum(v for k, v in day_points(day_sessions(rows, d)[0]))
        d += dt.timedelta(days=1)

    # day score (user 12-24, day_score.py): training points + step points vs a daily target
    import day_score as ds
    sc, d_tgt = ds.score(pts, steps), ds.day_target(day, label)
    wk_sc, wk_hit, d = 0, 0, a
    while d <= day:
        x = ds.score(sum(v for k, v in day_points(day_sessions(rows, d)[0])), hist.get(d))["score"]
        wk_sc += x
        wk_hit += 1 if ds.day_target(d, label) and x >= ds.day_target(d, label) else 0
        d += dt.timedelta(days=1)
    s_tgt, s_str = ds.week_target(a, b, label)
    s_exp = sum(ds.day_target(a + dt.timedelta(days=i), label) for i in range((day - a).days + 1))   # targets so far
    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Ironman nightly {day}</title><style>{CSS}</style></head><body><div class='wrap'>",
         f"<h1>Ironman nightly: {day:%a %b %d}</h1><div class='sub'>{days_left} days to IRONMAN 70.3 Oregon</div>"]
    tiles = [(f"{ds.day_grade(sc['score'], d_tgt).replace('<', '&lt;')} &middot; {sc['score']}/{d_tgt}", "day grade (score vs target)"),
             (f"{pt_grade(pts).replace('<', '&lt;')} &middot; {pts} pts", f"training grade ({fmt_min(train(today))})"),
             (f"{steps:,}" if steps is not None else "n/a", "steps today"),
             (grade(steps, vest_min(today)).replace("<", "&lt;") if steps is not None else "n/a", "step grade (B = 10k)"),
             (f"{int(week_min // 60)}:{int(week_min % 60):02d} / {target // 60}:{target % 60:02d}", label + " (h:mm)")]
    h.append("<div class='tiles'>" + "".join(f"<div class='tile'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for v, l in tiles) + "</div>")
    h.append(f"<div class='card' style='margin-top:12px'><b>{label}</b> <span class='sub'>{a:%a %b %d} - {b:%a %b %d} &middot; "
             f"the black tick is where you should be by tonight</span>"
             + pace_bar("Day score", wk_sc, s_tgt, a, b, day, exp=s_exp) + f"<div class='sub'>{wk_hit} of {(day - a).days + 1} days hit &middot; stretch {s_str}</div>"
             + pace_bar("Training points", week_pts, week_target, a, b, day)
             + pace_bar("Training", week_min, target, a, b, day, " min") + "</div>")

    rows_ = points_rows(pts_items, pts_detail, steps, sc["sp"])
    h.append(f"<div class='card' style='margin-top:12px'><b>Points: {sc['score']} / {d_tgt}</b> "
             f"<span class='sub'>{sc['tp']} training + {sc['sp']} steps</span><table>"
             + "".join(f"<tr><td>{k}</td><td style='text-align:right'><b>{v}</b></td><td class='sub'>{n}</td></tr>" for k, v, n in rows_)
             + "</table><div class='sub'>Full table: plans/points-table.html</div></div>")
    h.append("<h2>Today</h2>")
    summary, flags = [], []
    if not today:
        h.append("<div class='card muted'>No activities found for today.</div>")

    walks = [x for x in today if x["kind"] == "walk"]
    is_run = lambda x: x["kind"] == "cardio" and x["r"]["sport"] == "running"
    moves = [x for x in today if x["kind"] == "walk" or is_run(x)]   # walks + runs share one card and chart
    for x in moves:
        x["recs"] = x["coach"]["recs"] if x["coach"] else read_fit(os.path.join(ir.FIT, x["r"]["file"]))[1]
        x["run_min"] = x["mins"] if is_run(x) else run_minutes(x["recs"])
        x["label"] = "Run" if is_run(x) else (x["name"] + "/Run" if x["run_min"] >= RUN_MIN else x["name"])
    if moves:
        counts = {}
        for x in moves:
            k = "run" if is_run(x) else ("walk/run" if x["label"].endswith("/Run") else "walk")
            counts[k] = counts.get(k, 0) + 1
        head = ", ".join(f"{n} {k}{'s' if n > 1 else ''}" for k, n in counts.items()) + f" &middot; {fmt_min(sum(x['mins'] for x in moves))}"
        rows_t = []
        for x in moves:
            r, c = x["r"], x["coach"]
            rows_t.append(f"<tr><td>{r['t'].strftime('%I:%M %p').lstrip('0')}</td><td>{x['label']}{f" ({c['vest_lb']} lb)" if c and c.get("vest_lb") else ""}</td><td>{fmt_min(x['mins'])}</td>"
                          f"<td>{fmt_min(x['run_min']) if x['run_min'] else '-'}</td>"
                          f"<td>{r['mi']:.2f}</td><td>{f'{r['hr']:.0f} / {r['maxhr']:.0f}' if r['hr'] else '-'}</td></tr>")
        series = [(x["r"]["t"].strftime('%I:%M %p').lstrip('0') + " " + x["label"], x["recs"]) for x in moves]
        h.append(f"<div class='card'><h3>Walks &amp; runs &middot; {head}</h3>" + walk_chart(series)
                 + "<table><tr><th>Start</th><th>Type</th><th>Time</th><th>Running</th><th>mi</th><th>HR avg / max</th></tr>" + "".join(rows_t) + "</table>"
                 + f"<div class='sub'>Walk/Run = a walk with {RUN_MIN}+ minutes at running cadence (140+ steps/min). Jog minutes inside a walk count as cardio points and training minutes; the walking part counts as steps only.</div></div>")
        summary.append(head.replace(" &middot; ", ", "))

    for x in today:
        if x in moves:
            continue
        r, c = x["r"], x["coach"]
        when = r["t"].strftime('%I:%M %p').lstrip('0')
        if x["kind"] == "yoga":
            txt, ok = yoga_text(x)
            h.append(f"<div class='card'><h3>{when} &middot; {txt}</h3><div class='sub'>{'Done' if ok else f'Under {YOGA_MIN} min: not counted as done'}</div></div>")
            summary.append(f"Yoga {fmt_min(x['mins'])}" + (" (done)" if ok else ""))
            continue
        bits = [fmt_min(x["mins"])]
        if r["hr"]:
            bits.append(f"HR {r['hr']:.0f} avg / {r['maxhr']:.0f} max")
        if r["mi"] >= 0.05:
            bits.append(f"{r['mi']:.2f} mi")
        body = ""
        if x["kind"] in ("strength", "addon"):
            if c and c["sets"]:
                lines = set_lines(c)
                for n, v, hr, miss in lines:
                    if miss:
                        flags.append(f"{x['name']}: {n}")
                body = "<table><tr><th>Exercise</th><th>Sets (reps or seconds)</th><th>Peak HR</th></tr>" + "".join(
                    f"<tr><td>{n}</td><td>{v}{' <b style=color:#d03b3b>&#9888; no weight logged</b>' if miss else ''}</td><td>{hr.split(' ')[0]}</td></tr>"
                    for n, v, hr, miss in lines) + "</table>"
        else:   # cardio: HR zones + chart (cadence for rides)
            recs = read_fit(os.path.join(ir.FIT, r["file"]))[1]
            if r["sport"] == "cycling":
                if r["cad"]:
                    bits.append(f"{r['cad']:.0f} rpm")
                cads = [cd for t, hh, cd in recs[180:] if cd and cd >= 30]
                if cads:
                    bits.append(f"{sum(cd >= 80 for cd in cads) / len(cads):.0%} of pedaling at 80+ rpm, max {max(cd for t, hh, cd in recs if cd)}")
            body = zone_bar(recs) + chart(recs, r["sport"] == "cycling")
        h.append(f"<div class='card'><h3>{when} &middot; {x['name']}</h3><div class='sub'>{' &middot; '.join(bits)}</div>{body}</div>")
        summary.append(f"{x['name']} {fmt_min(x['mins'])}")
    if flags:
        h.append("<div class='card'><b style='color:#d03b3b'>&#9888; Missing weights</b><div class='sub'>" + "<br>".join(flags)
                 + "<br>Reply with the weights in Discord and they get filled in.</div></div>")
    if dropped:
        h.append(f"<div class='sub'>{dropped} session{'s' if dropped > 1 else ''} under {SHORT_MIN} min left out (tests or mis-starts).</div>")

    h.append("</div></body></html>")

    # ---- Discord text: grades first, then what was done ----
    vm = vest_min(today)
    sg = grade(steps, vm) if steps is not None else None
    msg = [f"`NIGHTLY` **Ironman nightly · {day:%a %b %d}** · {days_left} days to go",
           f"**Day grade: {ds.day_grade(sc['score'], d_tgt)}** ({sc['score']}/{d_tgt}) · steps {sg.split(' ')[0] if sg else 'n/a'} · training {pt_grade(pts)}"]
    if steps is not None:
        base = grade(steps)
        nxt = next((t for t, g in sorted(TIERS) if steps < t), None)
        line = f"**Steps:** {steps:,} total"
        if steps < 10000:
            line += (f" = {base}" if steps >= 7500 else "") + f" · {10000 - steps:,} short of B (10k)"
        else:
            line += f" = {base}" + (f", + {vm:.0f} min vest walk = **{sg.split(' ')[0]}**" if sg != base else "")
            if nxt:
                line += f" · next: {nxt // 1000}k = {grade(nxt, vm).split(' ')[0]}"
        msg.append(line)
    msg.append(f"**Points: {sc['score']} / {d_tgt}**" + (" · day hit" if d_tgt and sc['score'] >= d_tgt else f" · {d_tgt - sc['score']} to go")
               + f" ({sc['tp']} training + {sc['sp']} steps)")
    msg += [f"> {k} **{v}**" + (f" · {n}" if n else "") for k, v, n in points_rows(pts_items, pts_detail, steps, sc["sp"])]
    msg.append(f"**Week score:** {wk_sc} / {s_tgt} ({pace(wk_sc, s_tgt, a, b, day, s_exp)[0]}) · {wk_hit} of {(day - a).days + 1} days hit · stretch {s_str}")
    msg.append(f"**{label}:** {week_pts} / {week_target} pts ({pace(week_pts, week_target, a, b, day)[0]}) · "
               f"{fmt_min(week_min)} of {fmt_min(target)} training ({pace(week_min, target, a, b, day)[0]})")

    def compact(v):
        """'6, 6, 6 @ 60 lb' -> '3×6 @ 60 lb'; '60s, 60s' -> '2×60s'."""
        reps, _, w = v.partition(" @ ")
        parts = reps.split(", ")
        out = f"{len(parts)}×{parts[0]}" if len(parts) > 1 and len(set(parts)) == 1 else " + ".join(parts)
        return out + (f" @ {w}" if w else "")
    done = []
    for x in today:
        if x["kind"] == "strength":
            lines = set_lines(x["coach"]) if x["coach"] and x["coach"]["sets"] else []
            done.append(f"• **{x['name']}** {fmt_min(x['mins'])}" + (": " + " · ".join(f"{n} {compact(v)}" for n, v, hr, miss in lines) if lines else ""))
        elif x["kind"] in ("cardio", "other"):
            done.append(f"• **{x['name']}** {fmt_min(x['mins'])}" + (f", {x['r']['mi']:.1f} mi" if x["r"]["mi"] >= 0.1 else ""))
        elif x["kind"] == "yoga":
            c = x["coach"]
            done.append(f"• **Yoga** {fmt_min(x['mins'])}" + (f", {c['presses']} poses" if c and c["presses"] else "")
                        + (f" ({yoga_held(c)} held 10s+)" if yoga_held(c) is not None else ""))
    if walks:
        vw = [x for x in walks if x["coach"] and x["coach"]["session_mode"] == 6]
        done.append(f"• **Walks:** {len(walks)}, {fmt_min(sum(x['mins'] for x in walks))}"
                    + (f", incl. {fmt_min(sum(x['mins'] for x in vw))} vest walking @ {vw[0]['coach'].get('vest_lb') or 40} lb" if vw else "")
                    + (f" · {len(wr)} walk/run ({fmt_min(sum(x['run_min'] for x in wr))} running)" if (wr := [x for x in walks if x["label"].endswith("/Run")]) else ""))
    adds = []
    for x in today:
        if x["kind"] == "addon":
            for part in x["name"].split(" + "):
                part = "Knee night" if part.startswith("Knee") else part
                if part not in adds and not part.endswith(" aux"):
                    adds.append(part)
    if adds:
        done.append("• **Add-ons:** " + ", ".join(adds))
    msg.append("**Done today**" if done else "**Done today:** nothing logged")
    msg += done
    g = grip_line(today, day)
    if g:
        msg.append(g)
    msg += max_test_lines(today, day)
    fp = forge_pr_line(today, day)
    if fp:
        msg.append(fp)
    if flags:
        msg.append("⚠ **Missing weights:** " + ", ".join(flags) + ". Reply with them.")
    return "\n".join(h), "\n".join(msg)


def max_test_lines(today, day):
    """'Max test: Front Squat **235** (was 225, +10) **PR!**' for each lift tested on the watch today.
    'was' = the best max test before today (watch or self-reported in lifts_manual.csv)."""
    import csv
    best = {}
    for x in today:
        c = x["coach"]
        if not (c and c["session_mode"] == 0):
            continue
        d = LIFT_DAYS[(c["lift_day"] or 1) - 1]
        for s in c["sets"]:
            if s["set_kind"] == 22:
                best[d[1]] = max(best.get(d[1], 0), s["set_weight"] if s["set_reps"] else 0)
    if not best:
        return []
    alias = {"Deadlift": ("Trap Bar Deadlift", "Deadlift")}
    prev = {}
    path = os.path.join(ir.ROOT, "data", "export", "lifts.csv")
    if os.path.exists(path):
        for r in csv.DictReader(open(path, encoding="utf-8")):
            if r["kind"] == "max test" and r["date"] < str(day) and r["reps"] and float(r["reps"]) >= 1:
                for lift in best:
                    if r["exercise"] in alias.get(lift, (lift,)):
                        prev[lift] = max(prev.get(lift, 0), float(r["weight_lb"]))
    out = []
    for lift, b in best.items():
        p = prev.get(lift)
        if not b:
            out.append(f"Max test: {lift} no lift made" + (f" (max stays {p:g})" if p else ""))
            continue
        tail = f" (was {p:g}, {b - p:+g})" + (" **PR!**" if b > p else "") if p else ""
        out.append(f"Max test: {lift} **{b:g}**{tail}")
    return out


def forge_best(w, n, h):
    """(sort key, text) for one Forge / Grip set, shared with dashboard.forge_moves (user 12-31): weighted = heaviest lb
    then reps, bodyweight = most reps in a set, hold = longest seconds. None for an empty set."""
    w, n, h = w or 0, n or 0, h or 0
    if h and not w:
        return (0, h, 0), f"{h:g} s"
    if w and n:
        return (1, w, n), f"{w:g} x {n:g}"
    if n:
        return (0, n, 0), f"{n:g} reps"
    return None


def forge_skip(move):
    return move == "Grip Test" or move.startswith("KB Challenge")


def forge_pr_line(today, day):
    """'🏆 Forge PRs: KB Circles 70 x 8 (was 65 x 8) · Wall Sit 75 s (was 70 s)' vs every day before today (lifts.csv);
    moves done for the first time are listed after 'new:'."""
    import csv
    best = {}
    for x in today:
        c = x["coach"]
        if not (c and c["session_mode"] == BX_MODE and c["sets"]):
            continue
        for nm, ss_ in set_groups(c)[1].items():
            part, _, move = nm.partition(": ")
            if part not in ("Forge", "Grip") or forge_skip(move):
                continue
            for st in ss_:
                b = forge_best(st.get("set_weight"), st.get("set_reps"), st.get("hold_s"))
                if b and b > best.get(move, ((-1,), ""))[:2]:
                    best[move] = b
    if not best:
        return None
    prev = {}
    path = os.path.join(ir.ROOT, "data", "export", "lifts.csv")
    if os.path.exists(path):
        num = lambda v: float(v) if v else 0
        for r in csv.DictReader(open(path, encoding="utf-8")):
            part, _, move = r["exercise"].partition(": ")
            if r["date"] < str(day) and part in ("Forge", "Grip") and move in best:
                b = forge_best(num(r["weight_lb"]), num(r["reps"]), num(r["hold_s"]))
                if b and b > prev.get(move, ((-1,), ""))[:2]:
                    prev[move] = b
    prs = [f"{m} **{b[1]}** (was {prev[m][1]})" for m, b in best.items() if m in prev and b[0] > prev[m][0]]
    new = [m for m in best if m not in prev]
    if not prs and not new:
        return None
    return ("🏆 **Forge PRs:** " + (" · ".join(prs) if prs else "none today")
            + (f" · new: {', '.join(new)}" if new else ""))


def grip_line(today, day):
    """Today's grip test (best per hand) vs the best before today; saved to data/grip_tests.csv."""
    import csv
    best = {}
    for x in today:
        c = x["coach"]
        if not (c and c["session_mode"] == BX_MODE):
            continue
        for s in c["sets"]:
            if s["set_kind"] == 21:
                h = "L" if s["exercise"] else "R"
                best[h] = max(best.get(h, 0), s["set_weight"])
    if not best:
        return None
    rows = list(csv.DictReader(open(GRIP_CSV, encoding="utf-8"))) if os.path.exists(GRIP_CSV) else []
    before = [r for r in rows if r["date"] < str(day)]
    rows = before + [r for r in rows if r["date"] > str(day)] + [{"date": str(day), "right": best.get("R", 0), "left": best.get("L", 0)}]
    rows.sort(key=lambda r: r["date"])
    with open(GRIP_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "right", "left"])
        w.writeheader()
        w.writerows(rows)
    parts = []
    for h, col, word in (("R", "right", "Right"), ("L", "left", "Left")):
        if h not in best:
            continue
        prev = max((int(r[col]) for r in before), default=0)
        last = int(before[-1][col]) if before else 0
        tag = " **PR!**" if prev and best[h] > prev else ""
        parts.append(f"{word} {best[h]} lb" + (f" ({best[h] - last:+d})" if last else "") + tag)
    return "💪 **Grip test:** " + " · ".join(parts)


def archive(path, note):
    """#ironman-data gets the downloadable .html of each report; #ironman-progress stays text + images."""
    sys.path.insert(0, ir.DV)
    import discord_voice as dv
    return dv.post(note, [path], channel="ironman-data")


def open_chrome(path):
    """Open a report in Chrome (user 12-12), else the default browser."""
    chrome = next((c for c in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe") if os.path.exists(c)), None)
    subprocess.Popen([chrome, path]) if chrome else os.startfile(path)


def blank(png):
    """True for an empty padding page from the renderer."""
    from PIL import Image
    lo, hi = Image.open(png).convert("L").getextrema()
    return hi - lo < 8


def main():
    args = sys.argv[1:]
    if sys.stdout is None:   # pythonw (the scheduled task): keep a log instead
        os.makedirs(OUT, exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(OUT, "nightly.log"), "a", encoding="utf-8")
        print(f"\n--- {dt.datetime.now():%Y-%m-%d %H:%M}")
    now = dt.datetime.now()
    # runs at 23:59; if the PC slept and it fires after midnight, still report the day that just ended
    default_day = (now - dt.timedelta(days=1)).date() if now.hour < 5 else now.date()
    day = dt.date.fromisoformat(args[args.index("--date") + 1]) if "--date" in args else default_day
    sync_status = ""
    if "--no-pull" not in args:
        import garmin_sync   # phone -> Garmin Connect -> here; no cable needed
        sync_status = garmin_sync.sync()
        print(sync_status)
        ir.pull()            # cable fallback (and all-day step files) when the watch is plugged in
        pull_monitor()
    rows = ir.load()
    hist = steps_history()
    html, msg = build(rows, day, hist)
    try:
        import day_sync   # no silent failures (user 12-24): a broken sync or a stopped day sync shows in the post
        msg += day_sync.health_note(sync_status) if "--no-pull" not in args else ""
    except Exception as e:
        msg += f"\n⚠️ sync health check failed ({type(e).__name__})"
    try:
        import smoke_check   # phone /ironman broke twice in December unnoticed: say so in the post
        msg += smoke_check.health_note()
    except Exception as e:
        msg += f"\n⚠️ phone check failed ({type(e).__name__})"
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"nightly_{day:%Y-%m-%d}.html")
    open(path, "w", encoding="utf-8").write(html)
    print("html:", path)
    print(msg)
    if "--no-open" not in args:
        open_chrome(path)
    if "--no-post" not in args:
        sys.path.insert(0, ir.DV)
        import discord_voice as dv
        pngs = [p for p in dv.render_png(path) if not blank(p)]
        try:   # CSVs first, so the dashboard + its stats card (added to this post) are tonight's numbers
            import export_csv, dashboard
            export_csv.export(rows, hist)
            dashboard.build()
            pngs.append(dashboard.card())
        except Exception as e:
            print("csv export / dashboard:", e)
        dv.post(msg, pngs, channel="ironman-progress")   # progress channel: text + images only
        try:
            archive(path, f"`NIGHTLY` {day:%a %b %d} report (.html)")
        except Exception as e:
            print("archive:", e)
        if day == week_window(day)[1]:   # last day of the plan week (Sunday from Dec 14): weekly + Training Log
            try:
                import weekly_report
                weekly_report.post(day, rows, hist, open_it="--no-open" not in args)
            except Exception as e:
                print("weekly:", e)
            try:
                import training_log
                training_log.post(day)
            except Exception as e:
                print("training log:", e)
        if (day + dt.timedelta(days=1)).day == 1:   # last day of the month: monthly report (Dec 31 = first checkpoint)
            try:
                import monthly_report
                monthly_report.post(day, rows, hist, open_it="--no-open" not in args)
            except Exception as e:
                print("monthly:", e)


if __name__ == "__main__":
    main()
