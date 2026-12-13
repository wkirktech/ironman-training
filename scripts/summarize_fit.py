"""Summarize Garmin FIT activity files into a CSV of sessions (one row per session/leg)."""
import csv
import sys
from pathlib import Path

import fitdecode

FIELDS = [
    "start_time", "sport", "sub_sport", "total_distance", "total_timer_time", "total_elapsed_time",
    "avg_heart_rate", "max_heart_rate", "avg_speed", "enhanced_avg_speed", "max_speed",
    "avg_cadence", "avg_running_cadence", "total_ascent", "total_calories", "total_training_effect",
    "total_anaerobic_training_effect", "training_load_peak", "avg_power", "num_lengths",
    "pool_length", "avg_stroke_distance", "total_strokes", "avg_vertical_oscillation",
    "avg_stance_time", "avg_step_length",
]


def sessions(path):
    rows, zones = [], None
    with fitdecode.FitReader(path) as fr:
        for frame in fr:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            if frame.name == "session":
                r = {"file": path.name}
                for f in FIELDS:
                    r[f] = frame.get_value(f, fallback=None)
                rows.append(r)
            elif frame.name == "time_in_zone" and frame.get_value("reference_mesg", fallback=None) == "session":
                zones = frame.get_value("time_in_hr_zone", fallback=None)
    for r in rows:
        r["time_in_hr_zone"] = zones
    return rows


def main(src, out):
    all_rows = []
    for p in sorted(Path(src).glob("*.fit")):
        try:
            all_rows.extend(sessions(p))
        except Exception as e:  # corrupt / partial file
            print(f"skip {p.name}: {e}", file=sys.stderr)
    keys = ["file"] + FIELDS + ["time_in_hr_zone"]
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(all_rows)
    print(f"{len(all_rows)} sessions -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
