# Ironman training

Training tracker for IRONMAN 70.3 Oregon (Jul 18, 2027). It reads Garmin FIT files (including the set data the
[Iron Coach](https://github.com/wkirktech/garmin-iron-coach) watch app records) and posts reports to Discord.

| Script | What it does |
|---|---|
| `garmin_sync.py` | Pulls activities, steps and resting HR from Garmin Connect (no cable) |
| `nightly_report.py` | Nightly: today's workouts, step grade, training points, week pace |
| `weekly_report.py` | Weekly: grade vs targets, habit grid, cardio (rpm, Z2), strength, recovery |
| `monthly_report.py` | Monthly: checkpoint scorecard, race readiness, aerobic trend, plan timeline |
| `training_log.py` | Lift history charts (estimated max) + CSV export |
| `import_sheet.py` | One-time import of an old Google Sheet lift log |

Training data (`data/`) and generated reports (`reports/`) are not in the repo. Discord posting uses a private helper
outside this repo. Enable the secret check with `git config core.hooksPath .githooks`.
