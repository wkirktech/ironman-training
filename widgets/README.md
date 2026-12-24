# Phone widgets (Claude app, Android)

Home-screen widgets for the Claude Android app. Each folder holds `widget.js` + `widget.json`, the files of a Claude "Android widget" artifact.

| Widget | What it shows | Data |
|---|---|---|
| `iron-coach/` | Plan-week points vs target (level + pace tick), the week's bars, Streak / Steps / Race / Grip tiles, and today's steps with minutes of walking to the next step tiers (10k, 15k, ... at 110 steps/min, the same math as the watch app's `Steps.mc`) | `GET /ironman/summary.json` from `scripts/dashboard.py`, served by the PC over Tailscale |
| `month/` | A month of day keys: a lane for personal and a lane for work events, planned workouts outlined, "Next 7 days" counts, tap a day for its events | The Google Calendar connector of the Claude account (`list_calendars`, `list_events`) |

## Setup

- **Iron Coach:** replace `YOUR-PC.YOUR-TAILNET.ts.net` in `iron-coach/widget.js` and `widget.json` with the Tailscale name of the PC that runs the phone server. The phone has to be on the same tailnet.
- **Month:** no setup. It asks for the Google Calendar connector when added. A calendar whose id ends in `@gmail.com` counts as personal, any other one as work. Work is read from today on, 10 events per call, because work events with long guest lists make large replies.

`steps_now` in the summary comes from Garmin Connect (`get_user_summary`, cached 10 min in `data/live_steps.json`) with the tokens `garmin_sync.py login` saves outside the repo.
