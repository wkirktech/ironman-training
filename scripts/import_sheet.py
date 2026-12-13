"""One-time import of the old "Wes Kirk Pro Workout" Google Sheet (2024 - Aug 2026) into data/lifts_history.csv.

python import_sheet.py [data/history/pro_workout_<date>.xlsx]

Each tab is a 4-day x 3-week block. For every "reps | Load | VL" header it reads the main-lift sets below it
(rows where reps and load are both filled = sets actually done), the lift name above it, and the auxiliary
circuit weights (a/b per round). Dates come from the tab's date row when they fit the block; tabs that
copied old dates get an estimate (block start + week + day) and date_est = 1.
"""
import csv, datetime as dt, glob, os, re, sys

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "lifts_history.csv")
FIELDS = ["date", "date_est", "source", "workout", "exercise", "kind", "set", "reps", "weight_lb", "hold_s", "note"]
SKIP_NAME = ("3 warm-up", "2-3 min", "strength block", "reps")


def tab_date(title):
    t = title.strip()
    m = re.match(r"(\d{2})/?(\d{2})/?(\d{4})$", t)
    if m:
        return dt.date(int(m[3]), int(m[1]), int(m[2]))
    m = re.match(r"([A-Za-z]+)\b.*?(\d{4})", t)   # "Feb-March 2024"
    if m:
        return dt.datetime.strptime(m[1][:3] + " 1 " + m[2], "%b %d %Y").date()
    return None


def num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d+(\.\d+)?", str(v))
    return float(m[0]) if m else None


def text(v):
    return str(v).strip() if v is not None and not isinstance(v, bool) else ""


def block_sets(ws, r, c):
    """[(reps, load)] under one reps/Load header, as written."""
    out = []
    for rr in range(r + 1, r + 6):
        reps, load = ws.cell(rr, c).value, ws.cell(rr, c + 1).value
        if text(reps).upper().startswith("TVL"):
            break
        if num(load) is not None and text(reps):
            out.append((text(reps), num(load)))
    return out


def parse_tab(ws, template=None):
    """template: {(header row, col): sets} of the Template tab. A week that matches it cell for cell is a
    copied plan that was never done (later tabs were made from the Template), so it is skipped."""
    start = tab_date(ws.title)
    if start is None:
        return []
    cell = lambda r, c: ws.cell(r, c).value
    rows = []
    heads = [(r, c) for r in range(1, 60) for c in range(1, 40)
             if text(cell(r, c)).lower() == "reps" and text(cell(r, c + 1)).lower() == "load"]
    for r, c in heads:
        # day block: the "Day N" label left-most at or before c on a row above; week label = "Week N" in column c
        day_lbl, week_lbl, date = "", "", None
        for rr in range(r - 1, 0, -1):
            if not week_lbl and text(cell(rr, c)).lower().startswith("week"):
                week_lbl = text(cell(rr, c))
            if date is None and isinstance(cell(rr, c), dt.datetime):
                date = cell(rr, c).date()
            if not day_lbl:
                for cc in range(c, max(0, c - 9), -1):
                    if text(cell(rr, cc)).lower().startswith("day"):
                        day_lbl = text(cell(rr, cc))
                        break
        wk = int(num(week_lbl) or 1)
        dn = int(num(day_lbl) or 1)
        # the day's first column (week 1) holds the lift name and the aux names
        c0 = c - 3 * (wk - 1)
        name = ""
        for rr in range(r - 1, max(0, r - 4), -1):
            t = text(cell(rr, c0))
            if t and not t.lower().startswith(SKIP_NAME) and num(t) is None:
                name = " ".join(t.split())
                break
        est = 0
        if date is None or not (start - dt.timedelta(days=21) <= date <= start + dt.timedelta(days=150)):
            date, est = start + dt.timedelta(days=7 * (wk - 1) + 2 * (dn - 1)), 1
        workout = f"D{dn} {name}".strip()
        if template is not None and block_sets(ws, r, c) and block_sets(ws, r, c) == template.get((r, c)):
            continue
        n = 0
        for rr in range(r + 1, r + 6):
            reps, load = cell(rr, c), num(cell(rr, c + 1))
            if text(reps).upper().startswith("TVL"):
                break
            if load is None or reps is None or text(reps) == "":
                continue
            reps_n = num(reps)
            note = ""
            if isinstance(reps, str) and "," in reps:   # "5,3,1" = a set of 5, 3, 1 at that load
                note = f"reps {reps.strip()}"
                reps_n = sum(float(x) for x in re.findall(r"\d+", reps))
            n += 1
            rows.append(dict(date=date, date_est=est, source="sheet:" + ws.title.strip(), workout=workout, exercise=name,
                             kind="work", set=n, reps=int(reps_n) if reps_n else "", weight_lb=load, hold_s="", note=note))
        # auxiliary circuit: names on the 2 rows after the header, then an a/b row, then weights per round
        aux = next((rr for rr in range(r + 1, r + 12) if text(cell(rr, c0)).upper().startswith("AUX")), None)
        if aux:
            names = [" ".join(text(cell(aux + 1, c0)).split()), " ".join(text(cell(aux + 2, c0)).split())]
            names = [x if len(x) > 2 else f"Aux {'ab'[i]}" for i, x in enumerate(names)]
            for i in range(2):
                k = 0
                for rr in range(aux + 4, aux + 9):
                    w = num(cell(rr, c + i))
                    if w is None:
                        continue
                    k += 1
                    rows.append(dict(date=date, date_est=est, source="sheet:" + ws.title.strip(), workout=workout,
                                     exercise=names[i], kind="aux", set=k, reps="", weight_lb=w, hold_s="", note="round weight"))
    return rows


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(os.path.join(ROOT, "data", "history", "pro_workout_*.xlsx")))[-1]
    wb = openpyxl.load_workbook(path, data_only=True)
    rows = []
    tw = next(ws for ws in wb.worksheets if ws.title.strip().lower() == "template")
    template = {(r, c): block_sets(tw, r, c) for r in range(1, 60) for c in range(1, 40)
                if text(tw.cell(r, c).value).lower() == "reps" and text(tw.cell(r, c + 1).value).lower() == "load"}
    for ws in wb.worksheets:
        if ws.title.strip().lower() == "template":
            continue
        # the 09/01/2025 block is where the Template's numbers came from: keep it whole
        got = parse_tab(ws, None if ws.title.strip() == "09012025" else template)
        print(f"{ws.title.strip():16s} {len(got):4d} sets")
        rows += got
    rows.sort(key=lambda x: (x["date"], x["workout"], x["kind"] != "work", x["exercise"], x["set"]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for x in rows:
            w.writerow(dict(x, date=x["date"].isoformat()))
    print(f"{len(rows)} rows -> {OUT}")


if __name__ == "__main__":
    main()
