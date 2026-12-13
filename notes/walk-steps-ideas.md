# Walk / step tracking ideas (brainstorm 2026-12-12)

Goal: know how long 1k / 3k / 10k steps take, check the watch tracks walks properly, and catch up on steps late in the day.

## Built
- **`scripts/walk_splits.py`** (run after any walk): time to each 1,000 steps (moving time), steps/min, stride, and "at this pace" for 1k / 3k / 5k / 10k. `--pull` copies new FIT files off the watch. Tested on the Dec 1 run: 1k splits 6:03-6:16, totals match the watch.

## Already on the watch (no build needed)
- Walk activity records steps, cadence, distance and time.
- Garmin's daily step goal + goal celebration, and the Move bar (inactivity nudge).

## Ideas (pick later)
1. **Walk mode in Milestone Alerts:** buzz every 1,000 steps, "Charge!" at the goal. Screen shows steps, time, and ETA to the goal at your current pace.
2. **Turnaround buzz (out-and-back):** set a target (e.g. 3k) and it buzzes at the halfway point, so you end the walk at home right on target.
3. **"I have N minutes" mode:** pick 20 / 30 / 45 min and see how many steps that gets you at your own pace.
4. **Step catch-up glance:** today's steps vs. a pace line to 10k by a set hour (e.g. 9 PM). "Behind 2,400 = 22 min walk". It uses your real walking rate from walk_splits.
5. **Catch-up nudges:** buzz at set times (e.g. noon, 5 PM) only when behind, with the minutes needed. Same background timer as Race Countdown.
6. **Ironman report:** daily steps and walk minutes as easy recovery volume, plus a weekly step trend. Walking cadence and stride as a low-impact knee check.

## To decide
- Daily step target (10k?) and the hour it should be done by.
- Which first: 1 + 2 (on-walk alerts), or 4 + 5 (time management through the day).
