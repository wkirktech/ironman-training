"""Day score (user 12-24): one number per day that grows with everything done, workouts AND steps.

    day score = training points (nightly_report.day_points, unchanged) + step points
    step points = 1 per 2,500 steps up to 4 at 10k, +1 at 15k (max 5)
    daily target = 10 Mon-Fri, 6 Sat-Sun (lighter weekends, user 12-24); 0 in a paused (sick) week
    week target = the sum of the daily targets; stretch = +25%

The old week training-points target (WEEKS) still drives the training-minutes bar; it is no longer the headline.
Backup of the version before this: git tag pre-day-score-2026-12-24.
"""
import datetime as dt

STEP_PER_PT, STEP_CAP, BONUS_AT = 2500, 4, 15000
WEEKDAY_TARGET, WEEKEND_TARGET, STRETCH = 10, 6, 1.25


def step_pts(steps):
    if not steps:
        return 0
    return min(STEP_CAP, int(steps // STEP_PER_PT)) + (1 if steps >= BONUS_AT else 0)


def day_target(day, label=""):
    if label.lower().startswith("sick"):
        return 0
    return WEEKEND_TARGET if day.weekday() >= 5 else WEEKDAY_TARGET


def week_target(a, b, label=""):
    n = sum(day_target(a + dt.timedelta(days=i), label) for i in range((b - a).days + 1))
    return n, round(n * STRETCH)


def score(train_pts, steps):
    sp = step_pts(steps)
    return dict(tp=int(train_pts or 0), sp=sp, score=int(train_pts or 0) + sp)
