"""Day score (user 12-24): one number per day that grows with everything done, workouts AND steps.

    day score = training points (nightly_report.day_points) + step points
    step points = 7.5k 1, 10k 3, then +1 per 5k, no cap (points v2 12-26; was 1 per 2.5k to 4 at 10k, +1 per 5k to 8)
    daily target = 10 Mon-Fri, 8 Sat, 7 Sun (was 6/6 until 12-26); 8 / 6 in easy weeks (max tests, dead weeks); 0 in a paused (sick) week
    week target = the sum of the daily targets; stretch = +25%
    day grade = day score vs its target: C 70%, B 85%, A 100%, A+ 130%, A++ 160%, A+++ 200% (points v2 12-26; was 120/140/160)

Step grade (rebalance 12-24, user: 10k should be a solid B, big days highly rewarded):
    C 7.5k, B 10k, A 15k, A+ 20k, A++ 25k, A+++ 30k. Same tiers in the watch's Steps.mc and the widget.

Backups: git tag pre-rebalance-2026-12-24 (before this), pre-day-score-2026-12-24 (before the day score).
"""
import datetime as dt

STEP_TIERS = [(30000, "A+++"), (25000, "A++"), (20000, "A+"), (15000, "A"), (10000, "B"), (7500, "C")]
STEP_PER_PT, STEP_CAP, BONUS_EVERY, BONUS_MAX = 2500, 4, 5000, 30000
WEEKDAY_TARGET, WEEKEND_TARGET, SUNDAY_TARGET, STRETCH = 10, 8, 7, 1.25   # points v2 12-26: Sat 8, Sun 7 (light day; was 6/6)
EASY_WEEKDAY, EASY_WEEKEND = 8, 6   # easy weekend 5 -> 6 (12-26)          # plan weeks whose label says max tests / dead / easy
GRADE_RATIOS = [(2.0, "A+++"), (1.6, "A++"), (1.3, "A+"), (1.0, "A"), (0.85, "B"), (0.7, "C")]


def step_pts(steps):
    """Points v2 12-26 (user: steps were too generous): 7.5k = 1, 10k = 3, then +1 per 5k (15k = 4, 20k = 5, ...)."""
    if not steps or steps < 7500:
        return 0
    return 1 if steps < 10000 else 3 + int((steps - 10000) // 5000)   # 10k = 3 (user 12-26)


def easy_week(label):
    lb = label.lower()
    return any(k in lb for k in ("max test", "dead week", "easy"))


def day_target(day, label=""):
    if label.lower().startswith("sick"):
        return 0
    wkend = day.weekday() >= 5
    if easy_week(label):
        return EASY_WEEKEND if wkend else EASY_WEEKDAY
    return (SUNDAY_TARGET if day.weekday() == 6 else WEEKEND_TARGET) if wkend else WEEKDAY_TARGET


def week_target(a, b, label=""):
    n = sum(day_target(a + dt.timedelta(days=i), label) for i in range((b - a).days + 1))
    return n, round(n * STRETCH)


def ratio_grade(ratio):
    return next((g for t, g in GRADE_RATIOS if ratio >= t), "<C")


def day_grade(score_, target):
    return ratio_grade(score_ / target) if target else "-"


def score(train_pts, steps):
    sp = step_pts(steps)
    return dict(tp=int(train_pts or 0), sp=sp, score=int(train_pts or 0) + sp)
