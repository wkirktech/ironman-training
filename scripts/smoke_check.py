"""Smoke check: run after any change to dashboard.py / nightly_report.py (and nightly, see health_note).

  python scripts/smoke_check.py            all checks, one line each, exit 1 on any failure

Checks:
  1. phone server endpoints answer 200 (the /ironman page broke twice in December from module loading)
  2. dashboard.py loads the way phone_server loads it (by path, as "ironman_dashboard") and as a plain import
  3. nightly BX list matches the Forge watch app's Moves.ALL name for name (the FIT exercise index)
  4. nightly builds a past day without pulling or posting
"""
import datetime as dt
import importlib.util
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PHONE = "http://127.0.0.1:8787"
ENDPOINTS = ["/ironman", "/ironman/summary.json", "/ironman/month.json", "/ironman/card.png"]
MOVES_MC = os.path.join(os.path.expanduser("~"), "garmin-bonus-coach", "source", "Moves.mc")


def check_endpoints():
    bad = []
    for e in ENDPOINTS:
        try:
            code = urllib.request.urlopen(PHONE + e, timeout=30).status
        except Exception as ex:
            code = getattr(ex, "code", type(ex).__name__)
        if code != 200:
            bad.append(f"{e} {code}")
    return bad


def check_dashboard_load():
    bad = []
    for name in ("ironman_dashboard", "ironman_dashboard"):   # twice: phone_server reloads per request
        try:
            spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, "dashboard.py"))
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        except Exception as ex:
            bad.append(f"load by path: {type(ex).__name__}: {ex}")
            break
    return bad


def check_bx():
    sys.path.insert(0, HERE)
    import nightly_report as n
    src = open(MOVES_MC, encoding="utf-8").read()
    names = re.findall(r'^\s*\["([^"]+)"', src[src.index("const ALL = ["):], re.M)
    bad = [f"#{i} watch {a!r} vs nightly {b[0]!r}" for i, (a, b) in enumerate(zip(names, n.BX)) if a != b[0]]
    if len(n.BX) < len(names):
        bad.append(f"nightly BX has {len(n.BX)} moves, watch has {len(names)}: add the new ones to BX")
    return bad


def check_nightly_build():
    sys.path.insert(0, HERE)
    import nightly_report as n
    import ironman_report as ir
    day = dt.date.today() - dt.timedelta(days=1)
    try:
        n.build(ir.load(), day, n.steps_history())
        return []
    except Exception as ex:
        return [f"build {day}: {type(ex).__name__}: {ex}"]


def health_note():
    """One line for the nightly Discord post, only when the phone page is broken (no silent failures)."""
    bad = check_endpoints() + check_dashboard_load()
    return f"\n⚠️ phone dashboard: {'; '.join(bad)}" if bad else ""


def main():
    fails = 0
    for label, fn in [("phone endpoints", check_endpoints), ("dashboard load", check_dashboard_load),
                      ("Forge move list", check_bx), ("nightly build", check_nightly_build)]:
        try:
            bad = fn()
        except Exception as ex:
            bad = [f"{type(ex).__name__}: {ex}"]
        print(f"{'OK  ' if not bad else 'FAIL'} {label}" + ("" if not bad else ": " + "; ".join(bad)))
        fails += bool(bad)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
