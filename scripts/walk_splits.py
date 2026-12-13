"""Step splits for a walk (or run): time to each 1,000 steps, stride, pace, and how long N more steps take.

  python scripts/walk_splits.py            # newest walk/run in data/fit/Activity
  python scripts/walk_splits.py --pull     # copy new FIT files off the watch first
  python scripts/walk_splits.py FILE.fit   # a specific file

Steps come from the per-second cadence in the FIT records (Garmin stores strides/min; 1 stride = 2 steps),
scaled to the session's total_strides so the total matches what the watch reports.
"""
import argparse
import glob
import os
import sys

import fitdecode

sys.path.insert(0, os.path.dirname(__file__))
from ironman_report import FIT, pull  # noqa: E402

M_PER_MI = 1609.344


def read(path):
    recs, sess = [], {}
    with fitdecode.FitReader(path) as fr:
        for f in fr:
            if not isinstance(f, fitdecode.FitDataMessage):
                continue
            if f.name == "record":
                d = {k: f.get_value(k) for k in ("timestamp", "cadence", "fractional_cadence", "distance") if f.has_field(k)}
                recs.append(d)
            elif f.name == "session":
                sess = {fl.name: fl.value for fl in f.fields}
    return recs, sess


def splits(recs, sess, every=1000):
    steps, moving, prev, rows = 0.0, 0.0, recs[0]["timestamp"], []
    for r in recs:
        dt = (r["timestamp"] - prev).total_seconds()
        prev = r["timestamp"]
        if dt <= 0 or dt > 10:  # skip pauses / gaps (moving time only, like the watch timer)
            continue
        cad = (r.get("cadence") or 0) + (r.get("fractional_cadence") or 0)
        steps += 2 * cad * dt / 60
        moving += dt
        rows.append((moving, steps, r.get("distance")))
    total = (sess.get("total_strides") or 0) * 2
    scale = total / steps if total and steps else 1.0
    out, nxt = [], every
    for sec, s, dist in rows:
        if s * scale >= nxt:
            out.append((nxt, sec, dist))
            nxt += every
    return out, steps * scale


def mm(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--pull", action="store_true")
    a = ap.parse_args()
    if a.pull:
        pull()
    path = a.file
    if not path:
        files = sorted(glob.glob(os.path.join(FIT, "*.fit")), key=os.path.getmtime, reverse=True)
        for f in files:
            _, s = read(f)
            if str(s.get("sport")) in ("walking", "running", "hiking"):
                path = f
                break
    if not path:
        raise SystemExit("no walk/run found")
    recs, sess = read(path)
    rows, total = splits(recs, sess)
    timer = sess.get("total_timer_time") or 0
    dist = sess.get("total_distance") or 0
    print(f"{os.path.basename(path)}  {sess.get('sport')}  {sess.get('start_time')}")
    print(f"{total:,.0f} steps  {dist / M_PER_MI:.2f} mi  {mm(timer)}  "
          f"avg {total / (timer / 60):.0f} steps/min  stride {dist / total:.2f} m" if total and timer else "no step data")
    print("\n steps   time    split")
    last = 0
    for n, sec, _ in rows:
        print(f"{n:6,}  {mm(sec):>7}  {mm(sec - last):>6}")
        last = sec
    if total and timer:
        rate = total / timer  # steps per second while moving
        print("\nAt this pace:")
        for n in (1000, 3000, 5000, 10000):
            print(f"  {n:6,} steps = {mm(n / rate)}  ({n * dist / total / M_PER_MI:.1f} mi)")


if __name__ == "__main__":
    main()
