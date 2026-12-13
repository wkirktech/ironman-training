"""IRONMAN 70.3 Oregon progress report (2026-11-24).

python ironman_report.py [--pull] [--no-post]
  --pull     copy new FIT files from the watch (MTP, "Instinct 3 - 45mm") into data/fit/Activity first
  --no-post  build HTML + PNG + voice locally, skip Discord
Data: watch FIT files -> data/sessions.csv (summarize_fit.py). Output: reports/ironman_<date>.html (+ _p*.png, .mp3).
Posts to #ironman-progress through analysis/discord_webhooks.json via the trading repo's discord_voice helper.
Coaching text lives in NOTES / PLAN below: edit it as the plan changes; numbers are recomputed every run.
"""
import ast, csv, datetime as dt, os, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIT = os.path.join(ROOT, "data", "fit", "Activity")
CSV = os.path.join(ROOT, "data", "sessions.csv")
OUT = os.path.join(ROOT, "reports")
DV = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "NinjaTrader 8", "analysis", "research", "scripts")

RACE = dt.date(2027, 7, 18)
GOAL = {"swimming": 1.2, "cycling": 56.0, "running": 13.1}
NAME = {"swimming": "Swim", "cycling": "Bike", "running": "Run", "training": "Strength / cardio"}
COLOR = {"swimming": "#2a78d6", "cycling": "#eb6834", "running": "#1baf7a", "training": "#eda100"}   # dataviz slots 1-4
TZ = dt.timedelta(hours=-8)   # Pacific (PST); good enough for day bucketing


def pull():
    ps = (r"$sh=New-Object -ComObject Shell.Application; $w=$sh.Namespace(17).Items()|?{$_.Name -like 'Instinct*'};"
          r"if(-not $w){'watch not connected';exit 0}; $g=($w.GetFolder.Items()|select -First 1).GetFolder.Items()|?{$_.Name -eq 'GARMIN'};"
          r"$a=$g.GetFolder.Items()|?{$_.Name -eq 'Activity'}; $d=$sh.Namespace('" + FIT + r"');"
          r"foreach($f in $a.GetFolder.Items()){ if(-not (Test-Path (Join-Path '" + FIT + r"' ($f.Name+'.fit')))){ $d.CopyHere($f,0x14); $f.Name } }; Start-Sleep 5")
    os.makedirs(FIT, exist_ok=True)
    print(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip() or "no new files")


def load():
    sys.path.insert(0, HERE)
    import summarize_fit
    summarize_fit.main(FIT, CSV)
    rows = []
    for r in csv.DictReader(open(CSV)):
        f = lambda k: float(r[k]) if r[k] else 0.0
        t = dt.datetime.fromisoformat(r["start_time"]).replace(tzinfo=None) + TZ
        z = ast.literal_eval(r["time_in_hr_zone"]) if r["time_in_hr_zone"] else (0,) * 7
        tot = sum(z) or 1
        rows.append(dict(t=t, sport=r["sport"], mi=f("total_distance") / 1609.34, mins=f("total_timer_time") / 60,
                         hr=f("avg_heart_rate"), maxhr=f("max_heart_rate"),
                         cad=f("avg_running_cadence") * 2 if r["sport"] == "running" else f("avg_cadence"),
                         z2=(z[1] + z[2]) / tot, z3=z[3] / tot, z4=(z[4] + z[5] + z[6]) / tot,
                         file=r["file"], indoor=r["sub_sport"] == "indoor_cycling"))
    return sorted(rows, key=lambda r: r["t"])


def mmss(x):
    return f"{int(x)}:{int(round((x % 1) * 60)):02d}"


def hm(m):
    return f"{int(m // 60)}h {int(m % 60):02d}m" if m >= 60 else f"{int(m)}m"


# ---------- coaching text (edit as things change) ----------
TARGET_RPM = 80   # Bike Coach week-1 cadence target
BOTTOM = ("<b>Bottom line:</b> the indoor bike is now set up properly. The cadence sensor works, and the Bike Coach field on your watch "
          "buzzes when you drop under 80 rpm or go over 132 bpm. In tonight's test you held 80-86 rpm at heart rate 117-125 (Zone 2), which is the effort "
          "base training wants. The gaps haven't changed: <b>still no swim</b>, and this week's training was about an hour. "
          "This week is about turning the indoor bike into real sessions (40-75 min) and getting the first swim done.")
NOTES = {
    "working": [
        "<b>Cadence sensor verified.</b> 2 rides today, 0 dropouts and 0 spikes. Every second of pedaling was recorded.",
        "<b>Bike Coach is live on the watch:</b> time, cadence and heart rate on one screen. SPIN alert under 80 rpm, EASY alert over 132 bpm, quiet during the 3-minute warm-up.",
        "<b>Cadence is already improving:</b> the average went from 75 to 79 rpm between the first and second ride. In the last 5 minutes of the second ride you held 81-86.",
        "<b>80+ rpm costs very little:</b> HR 117-125 while spinning 81-86 is middle of Zone 2. That means long indoor rides at this cadence will stay aerobic.",
        "<b>The run is holding:</b> Nov 24 was 4.11 mi at 9:52/mi and HR 130, still your most efficient run.",
    ],
    "risks": [
        "<b>Still no swim.</b> The first swim planned for Nov 25 didn't happen. You have a gym pool, and the swim is the leg with the hard cutoff, so it is the #1 item this week.",
        "<b>The bike is still short.</b> Both indoor rides were 10-minute tests. Your longest ride is still 22 mi (outdoors); race day is 56. Next step: 40-75 min indoor rides.",
        "<b>Total volume is low:</b> about an hour of training this week. The Foundation phase target is 3-5 h a week.",
        "<b>Indoor rides show no miles.</b> With a cadence-only sensor, indoor rides count by time, heart rate and cadence, not distance. Judge bike progress by minutes in Zone 2 and minutes at 80+ rpm.",
    ],
}
PROJECTION = [   # (leg, today's fitness, goal by race day)
    ("Swim 1.2 mi (downriver)", "untested", "40-50 min"),
    ("T1 + T2", "15 min", "10 min"),
    ("Bike 56 mi", "4:20-4:30 at 12.5-13 mph", "3:30-3:45 at 15-16 mph"),
    ("Run 13.1 mi (run/walk)", "2:45-3:00 at about 13:00/mi", "2:20-2:30 at about 11:00/mi"),
    ("Finish", "about 8:00-8:45 (cutoff 8:30)", "about 6:45-7:15"),
]
PLAN = [   # (phase, dates, hours/week, focus)
    ("Foundation", "Nov 24 - Jan 4", "3-5 h", "Learn to swim laps (2x/wk), indoor bike 2-3x/wk in Z2 at 80+ rpm (Bike Coach), run/walk 3x/wk in Z2, long run 4-5 mi, hips/strength 2x 20 min"),
    ("Base", "Jan 5 - Mar 29", "5-7 h", "Swim 3x/wk to 1 mi continuous, long ride to 35-40 mi (or 2-2.5 h indoors), cadence target rising to 88, long run to 7-8 mi (+10%/wk, a lighter week every 4th)"),
    ("Build", "Mar 30 - Jun 20", "7-10 h", "Open-water + wetsuit swims, long ride 50-60 mi outdoors, bike-to-run 'bricks', long run 10-11 mi, race-pace blocks, practice race fueling"),
    ("Peak + taper", "Jun 21 - Jul 18", "8 h to 4 h", "One race rehearsal (1.2 / 56 / 4 mi) about Jun 27, then cut volume and keep the intensity"),
]
MILESTONES = [
    ("Dec 31", "Swim 500 yd without stopping; indoor rides of 60+ min at 80+ rpm in Z2; long run 4.5-5 mi in Z2"),
    ("Feb 28", "Swim 1,000 yd continuous; ride 30 mi (or 2 h indoors); cadence target 88; run 6 mi"),
    ("Mar 31", "Swim 1 mi in the pool; ride 40 mi at 14+ mph; run 8 mi"),
    ("May 31", "1.2 mi open-water swim in a wetsuit; ride 50 mi; run 10 mi"),
    ("Jun 27", "Race rehearsal: swim 1.2, ride 56 at 15 mph, run 3-4 mi off the bike"),
]
WEEK = [   # next 7 days
    ("Mon 11/30", "Done: 2 indoor test rides (cadence sensor + Bike Coach)"),
    ("Tue 12/1", "<b>First swim</b>, 30 min at the gym pool: 10-12 x 25 yd easy with 30 s rest, plus kick drills. Log it as Pool Swim on the watch."),
    ("Wed 12/2", "Indoor ride 40 min with Bike Coach: Z2, 80+ rpm, light resistance"),
    ("Thu 12/3", "Run/walk 35 min, Z2 only (HR under 132) + 20 min hips/strength"),
    ("Fri 12/4", "Swim #2, 30 min (same as Tue)"),
    ("Sat 12/5", "Long indoor ride 60-75 min, Z2 at 80+ rpm (or 16-18 mi outside)"),
    ("Sun 12/6", "Long run 4.5 mi easy (your 5 mi under an hour fits next week: +10% keeps the knee safe)"),
]
QUESTIONS = [
    "Did you feel the SPIN buzzes about 3:15 and 4:25 into tonight's ride? Too weak, too naggy, or right?",
    "Is the Bike Coach screen easy to read mid-ride?",
    "What's stopping the first swim: time, gear (goggles/cap), or nerves about the pool? We'll plan around it.",
]
DISCORD = ("**IRONMAN 70.3 Oregon: progress {date}** ({days} days to go)\n"
           "Indoor bike is set up: cadence sensor verified, Bike Coach live on the watch. Tonight: 80-86 rpm at HR 117-125 (Zone 2). "
           "Gaps: still no swim, about 1 h of training this week. Full report + this week's plan below.")


def indoor_stats(rows):
    """Cadence detail for indoor rides, read from each ride's FIT records."""
    import fitdecode
    out = []
    for r in rows:
        if r["sport"] != "cycling" or not r["indoor"]:
            continue
        recs = []
        with fitdecode.FitReader(os.path.join(FIT, r["file"])) as fr:
            for f in fr:
                if isinstance(f, fitdecode.FitDataMessage) and f.name == "record":
                    recs.append((f.get_value("timestamp"), f.get_value("heart_rate", fallback=None), f.get_value("cadence", fallback=None)))
        if not recs:
            continue
        t0, sec, last = recs[0][0], {}, (None, None)
        for ts, hr, cad in recs:
            sec[int((ts - t0).total_seconds())] = (hr, cad)
        series = []
        for t in range(max(sec) + 1):   # fill smart-recording gaps
            last = sec.get(t, last)
            series.append(last)
        ped = [c for h, c in series[180:] if c and c >= 30]
        mins = []
        for m in range(len(series) // 60 + 1):
            seg = [x for x in series[m * 60:(m + 1) * 60] if x[1] is not None]
            if len(seg) >= 20:
                mins.append((sum(x[1] for x in seg) / len(seg), sum((x[0] or 0) for x in seg) / len(seg)))
        out.append(dict(r, on=(sum(c >= TARGET_RPM for c in ped) / len(ped)) if ped else 0,
                        maxcad=max((c or 0) for h, c in series), permin=mins))
    return out


def build(rows, today):
    days = (RACE - today).days
    longest = {s: max([r["mi"] for r in rows if r["sport"] == s] or [0]) for s in GOAL}
    last = {s: max([r["t"] for r in rows if r["sport"] == s] or [None], key=lambda x: x or dt.datetime.min) for s in GOAL}
    wk = defaultdict(lambda: defaultdict(float))
    first = rows[0]["t"].date() - dt.timedelta(days=rows[0]["t"].weekday())
    monday = today - dt.timedelta(days=today.weekday())
    d = first
    while d <= monday:
        wk[d]; d += dt.timedelta(days=7)
    for r in rows:
        w = r["t"].date() - dt.timedelta(days=r["t"].weekday())
        wk[w][r["sport"]] += r["mins"]
    last4 = [sum(wk[monday - dt.timedelta(days=7 * k)].values()) for k in range(1, 5)]
    runs = [r for r in rows if r["sport"] == "running" and r["mi"] >= 2]

    css = """body{margin:0;background:#fff;color:#0b0b0b;font:15px/1.45 -apple-system,Segoe UI,Roboto,sans-serif}
.w{max-width:760px;margin:0 auto;padding:22px 20px}h1{font-size:24px;margin:0 0 2px}h2{font-size:17px;margin:26px 0 10px;border-bottom:1px solid #e4e3df;padding-bottom:4px}
.sub{color:#52514e;font-size:13px}.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:14px}
.t{background:#f3f2ef;border-radius:10px;padding:10px 12px}.t b{display:block;font-size:24px}.t span{color:#52514e;font-size:12px}
.bar{display:flex;align-items:center;gap:10px;margin:8px 0}.bar .l{width:120px;font-weight:600}.trk{flex:1;height:14px;background:#ebeae6;border-radius:7px;overflow:hidden}
.fill{height:100%;border-radius:7px}.bar .v{width:200px;font-size:13px;color:#52514e;text-align:right}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:5px 6px;border-bottom:1px solid #ecebe7;text-align:left;vertical-align:top}th{color:#52514e;font-weight:600}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}ul{padding-left:20px;margin:6px 0}li{margin:5px 0}
.chart{display:flex;align-items:flex-end;gap:3px;height:150px;border-bottom:1px solid #b9b8b2;padding-top:6px}.col{flex:1;display:flex;flex-direction:column-reverse;gap:2px}
.seg{border-radius:0}.col .seg:last-child{border-radius:4px 4px 0 0}.xl{display:flex;gap:3px;font-size:10px;color:#52514e}.xl div{flex:1;text-align:center}
.leg{display:flex;gap:14px;font-size:12px;color:#52514e;margin:6px 0}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.call{background:#fff4e5;border-left:4px solid #eda100;padding:10px 12px;border-radius:6px;margin-top:12px}"""
    h = [f"<!doctype html><html><head><meta charset='utf-8'><title>IRONMAN 70.3 Progress</title><style>{css}</style></head><body><div class='w'>",
         f"<h1>IRONMAN 70.3 Oregon: progress</h1><div class='sub'>Salem · Sun Jul 18, 2027 · 1.2 mi swim / 56 mi bike / 13.1 mi run · report {today:%b %d, %Y} · source: watch FIT files ({len(rows)} activities since {rows[0]['t']:%b %d})</div>",
         "<div class='tiles'>",
         f"<div class='t'><b>{days}</b><span>days to race ({days // 7} weeks)</span></div>",
         f"<div class='t'><b>{hm(sum(last4) / 4)}</b><span>avg per week, last 4 weeks</span></div>",
         f"<div class='t'><b>{sum(1 for r in rows if r['t'].date() >= today - dt.timedelta(days=28))}</b><span>workouts, last 28 days</span></div></div>",
         f"<div class='call'>{BOTTOM}</div>",
         "<h2>Longest single effort vs race distance</h2>"]
    for s in GOAL:
        p = min(longest[s] / GOAL[s], 1)
        n = (today - last[s].date()).days if last[s] else None
        ago = " · never" if n is None else " · today" if n == 0 else f" · {n}d ago"
        h.append(f"<div class='bar'><div class='l'>{NAME[s]}</div><div class='trk'><div class='fill' style='width:{max(p * 100, 1):.0f}%;background:{COLOR[s]}'></div></div>"
                 f"<div class='v'>{longest[s]:.1f} / {GOAL[s]} mi ({p:.0%}){ago}</div></div>")

    weeks = sorted(wk)
    top = max(sum(wk[w].values()) for w in weeks) or 1
    h.append("<h2>Training minutes per week</h2><div class='leg'>" + "".join(f"<span><i style='background:{COLOR[s]}'></i>{NAME[s]}</span>" for s in ("swimming", "cycling", "running", "training")) + "</div><div class='chart'>")
    for w in weeks:
        segs = "".join(f"<div class='seg' style='height:{wk[w][s] / top * 140:.1f}px;background:{COLOR[s]}'></div>" for s in ("training", "running", "cycling", "swimming") if wk[w][s] > 0)
        h.append(f"<div class='col'>{segs}</div>")
    h.append("</div><div class='xl'>" + "".join(f"<div>{w:%m/%d}</div>" for w in weeks) + "</div>")
    h.append(f"<div class='sub' style='margin-top:4px'>Peak week: {hm(top)}. Race-ready athletes usually train 6-10 h a week at peak.</div>")

    h.append("<h2>Runs over 2 miles</h2><table><tr><th>Date</th><th class='n'>Miles</th><th class='n'>Pace</th><th class='n'>Avg HR</th><th class='n'>Cadence</th><th class='n'>Time in Z2</th><th class='n'>Z4+</th></tr>")
    for r in runs:
        h.append(f"<tr><td>{r['t']:%a %b %d}</td><td class='n'>{r['mi']:.2f}</td><td class='n'>{mmss(r['mins'] / r['mi'])}</td><td class='n'>{r['hr']:.0f}</td>"
                 f"<td class='n'>{r['cad']:.0f}</td><td class='n'>{r['z2']:.0%}</td><td class='n'>{r['z4']:.0%}</td></tr>")
    h.append("</table>")
    rides = [r for r in rows if r["sport"] == "cycling"]
    h.append("<h2>Rides</h2><table><tr><th>Date</th><th>Where</th><th class='n'>Miles</th><th class='n'>Time</th><th class='n'>mph</th><th class='n'>Avg HR</th><th class='n'>Cadence</th></tr>")
    for r in rides:
        miles = "-" if r["indoor"] else f"{r['mi']:.1f}"
        mph = "-" if r["indoor"] or not r["mins"] else f"{r['mi'] / (r['mins'] / 60):.1f}"
        cad = f"{r['cad']:.0f}" if r["cad"] else "-"
        h.append(f"<tr><td>{r['t']:%a %b %d}</td><td>{'Indoor' if r['indoor'] else 'Outdoor'}</td><td class='n'>{miles}</td>"
                 f"<td class='n'>{hm(r['mins'])}</td><td class='n'>{mph}</td><td class='n'>{r['hr']:.0f}</td><td class='n'>{cad}</td></tr>")
    h.append("</table>")

    ind = indoor_stats(rows)
    if ind:
        h.append(f"<h2>Indoor bike: cadence (Magene sensor + Bike Coach)</h2><table><tr><th>Date</th><th class='n'>Time</th><th class='n'>Avg rpm</th><th class='n'>Max rpm</th>"
                 f"<th class='n'>At {TARGET_RPM}+ rpm*</th><th class='n'>Avg HR</th><th class='n'>Time in Z2</th></tr>")
        for r in ind:
            h.append(f"<tr><td>{r['t']:%a %b %d %H:%M}</td><td class='n'>{hm(r['mins'])}</td><td class='n'>{r['cad']:.0f}</td><td class='n'>{r['maxcad']:.0f}</td>"
                     f"<td class='n'>{r['on']:.0%}</td><td class='n'>{r['hr']:.0f}</td><td class='n'>{r['z2']:.0%}</td></tr>")
        h.append("</table><div class='sub' style='margin-top:4px'>* share of pedaling time after the 3-minute warm-up, the same rule Bike Coach uses.</div>")
        lr = ind[-1]
        top, base = max(max(c for c, _ in lr["permin"]), 100), 50   # bars start at 50 rpm so changes show
        h.append(f"<div class='sub' style='margin:14px 0 4px'><b>Latest ride, minute by minute.</b> Bar = cadence (orange at {TARGET_RPM}+ rpm, grey under), number under each bar = heart rate.</div>"
                 "<div class='chart' style='position:relative'>")
        h.append(f"<div style='position:absolute;left:0;right:0;bottom:{(TARGET_RPM - base) / (top - base) * 140:.0f}px;border-top:2px dashed #0b0b0b;opacity:.5'></div>")
        for c, hr in lr["permin"]:
            col = COLOR["cycling"] if c >= TARGET_RPM else "#b9b8b2"
            h.append(f"<div class='col'><div class='seg' style='height:{max(c - base, 2) / (top - base) * 140:.0f}px;background:{col};border-radius:4px 4px 0 0'></div></div>")
        h.append("</div><div class='xl'>" + "".join(f"<div><b>{hr:.0f}</b><br>{m}'</div>" for m, (c, hr) in enumerate(lr["permin"])) + "</div>"
                 f"<div class='sub'>Bottom row: heart rate, then minute of the ride. Dashed line = {TARGET_RPM} rpm target. Bars start at 50 rpm.</div>")

    h.append("<h2>What's working</h2><ul>" + "".join(f"<li>{x}</li>" for x in NOTES["working"]) + "</ul>")
    h.append("<h2>Risks / gaps</h2><ul>" + "".join(f"<li>{x}</li>" for x in NOTES["risks"]) + "</ul>")
    h.append("<h2>Finish projection</h2><table><tr><th>Leg</th><th>Today's fitness</th><th>Race-day goal</th></tr>"
             + "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in PROJECTION)
             + "</table><div class='sub' style='margin-top:4px'>Standard 70.3 cutoffs: swim 1:10, bike done by 5:30, finish 8:30 from your start. Confirm in the athlete guide.</div>")
    h.append(f"<h2>Plan: {days // 7} weeks</h2><table><tr><th>Phase</th><th>Dates</th><th>Hours/wk</th><th>Focus</th></tr>"
             + "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td><td>{d_}</td></tr>" for a, b, c, d_ in PLAN) + "</table>")
    h.append("<h2>Checkpoints</h2><table>" + "".join(f"<tr><td style='width:70px'><b>{a}</b></td><td>{b}</td></tr>" for a, b in MILESTONES) + "</table>")
    h.append("<h2>This week</h2><table>" + "".join(f"<tr><td style='width:90px'><b>{a}</b></td><td>{b}</td></tr>" for a, b in WEEK) + "</table>")
    h.append("<h2>Questions for you</h2><ul>" + "".join(f"<li>{q}</li>" for q in QUESTIONS) + "</ul>")
    h.append("<div class='sub' style='margin:24px 0 8px'>Zones are from the watch: max HR 188, Z2 113-132, Z3 132-150, Z4 150-169. This is training guidance, not medical advice. Check knee pain with whoever guides your hip routine.</div></div></body></html>")
    return "\n".join(h), days, longest


def voice(days, longest):
    return (f"Ironman progress check. {days} days to Salem. "
            f"Big step for the bike today: the cadence sensor works and your Bike Coach field is live on the watch. "
            f"In tonight's test ride you held eighty to eighty-six r p m at a heart rate of one seventeen to one twenty-five. That's Zone 2, "
            f"so you can ride long indoors at that cadence and stay aerobic. Your average cadence went from seventy-five to seventy-nine between the two rides. "
            f"The gaps haven't moved: still no swim, and about an hour of training this week. Your longest ride is still {longest['cycling']:.0f} miles. "
            f"This week: first swim Tuesday, a forty minute indoor ride Wednesday, run walk Thursday, swim two Friday, a sixty to seventy-five minute indoor ride Saturday, "
            f"and a four and a half mile easy run Sunday. Your five miles under an hour fits the week after. "
            f"Tell me if you felt the spin buzzes tonight and whether the screen is easy to read.")


def main():
    args = sys.argv[1:]
    if "--pull" in args: pull()
    rows = load()
    today = dt.date.today()
    html, days, longest = build(rows, today)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"ironman_{today:%Y-%m-%d}.html")
    open(path, "w", encoding="utf-8").write(html)
    print("html:", path)
    sys.path.insert(0, DV)
    import discord_voice as dv
    dv.AUDIO = OUT   # keep the mp3 with the report, not in the trading journal
    pngs = dv.render_png(path)
    mp3 = dv.speak(voice(days, longest), f"ironman_{today:%Y-%m-%d}")
    print("png:", pngs, "mp3:", mp3)
    if "--no-post" not in args:
        dv.post(DISCORD.format(date=f"{today:%b %d}", days=days),
                [mp3] + pngs, channel="ironman-progress")


if __name__ == "__main__":
    main()
