// Month: a month of days, each marked for personal (green) and work (teal) events from every calendar of the account.
// Workout events of the personal calendar outline their day ahead (planned training). Tap a day to see what is on it.
const M = Modifier, { Normal, SemiBold, Bold } = FontWeight, middle = Alignment.CenterVertically;
const K = { ground: ColorProvider("#030803", "#030803"), ink: ColorProvider("#D2FFDC", "#D2FFDC"), soft: ColorProvider("#86D997", "#86D997"), muted: ColorProvider("#6CBF7C", "#6CBF7C"), box: ColorProvider("#0C1F10", "#0C1F10"), line: ColorProvider("#2F7A40", "#2F7A40"), accent: ColorProvider("#00FF41", "#00FF41"), onAccent: ColorProvider("#001A06", "#001A06"), track: ColorProvider("#17401F", "#17401F"), mate: ColorProvider("#14B8A6", "#14B8A6"), done: ColorProvider("#1E5C2C", "#1E5C2C") };   // Matrix green; work in teal
const EVERY = 30, LATE = 2 * EVERY * 60000;
const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const dayOf = (when, zone) => {
  if (typeof when === "string" && /^\d{4}-\d{2}-\d{2}([T ][\d:.]+)?$/.test(when)) return dayAt(+when.slice(0, 4), +when.slice(5, 7), +when.slice(8, 10));
  if (typeof when === "number" && Math.abs(when) < 1e7) return when;
  const date = new Date(typeof when === "number" && when >= 1e9 && when < 4e9 ? when * 1000 : when ?? NaN), p = {};
  if (isNaN(date)) return NaN;
  for (const { type, value } of formatOf("en-US", { timeZone: zone, year: "numeric", month: "numeric", day: "numeric" }).formatToParts(date)) p[type] = +value;
  return dayAt(p.year, p.month, p.day);
};
const partsOf = day => { const d = new Date(day * DAY); return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, n: d.getUTCDate(), weekday: d.getUTCDay() }; };
const sayDay = (day, locale, options = { weekday: "short", month: "short", day: "numeric" }) => formatOf(locale, { ...options, timeZone: "UTC" }).format(new Date(day * DAY));
const daysFrom = (first, n) => Array.from({ length: n }, (_, i) => first + i);
const midnights = (now, n = 3) => Array.from({ length: n }, (_, i) => { const d = new Date(now); return { at: new Date(d.getFullYear(), d.getMonth(), d.getDate() + i + 1).getTime() + 1000, state: {} }; });
const weekOf = (day, firstWeekday = 0) => daysFrom(day - (partsOf(day).weekday - firstWeekday + 7) % 7, 7);
const monthGrid = (year, month) => { const first = weekOf(dayAt(year, month, 1))[0], weeks = Math.ceil((dayAt(year, month + 1, 1) - first) / 7); return Array.from({ length: weeks }, (_, w) => daysFrom(first + w * 7, 7).map(day => ({ day, inMonth: partsOf(day).month === month }))); };
// The days a load covers, the same in every size: the month's weeks, and this month also the 2 weeks from this Sunday.
const spanOf = (mon, today) => { const y = Math.floor(mon / 12), m = mon % 12 + 1, grid = monthGrid(y, m), first = dayAt(y, m, 1), end = grid[grid.length - 1][6].day + 1, wk = weekOf(today)[0];
  const here = partsOf(today).year * 12 + partsOf(today).month - 1 === mon; return here ? [Math.min(first, wk), Math.max(end, wk + 14)] : [first, end]; };
const weekdayLabels =locale => daysFrom(3, 7).map(day => sayDay(day, locale, { weekday: "narrow" }));
const edge = ctx => (ctx.width < 150 || ctx.height < 130 ? 16 : 20);
const say = (text, size, weight, color, m = M, more) => Text(String(text), m, { fontSize: size, fontWeight: weight, color, letterSpacing: 0, maxLines: 1, overflow: TextOverflow.Ellipsis, ...(more?.maxLines > 1 && size < 20 ? { lineHeight: size * 1.3 } : {}), ...more });
const well = (m, ...kids) => Column(m.background(K.box, RoundedCornerShape(16)).padding({ horizontal: 14, vertical: 12 }), ...kids);
const disc = (icon, says, onClick, m = M, size = 40) => FilledIconButton(m.size(size), { onClick, colors: IconButtonDefaults.filledIconButtonColors({ containerColor: K.track, contentColor: K.ink }) }, Icon(icon, M.size(20), { bold: true, contentDescription: says }));
// Refresh: reads the calendars again now (the widget also does it by itself every 30 min).
const refresher = () => IconButton(M.size(20).requiredSize(32), { onClick: action("refresh") }, Icon("arrowClockwise", M.size(20), { tint: K.soft, contentDescription: "Refresh" }));
const fits = (room, pitch, ctx) => Math.max(1, Math.floor(room / (pitch * Math.min(ctx.fontScale, 1.2)) + (ctx.fontScale > 1 ? 0.15 : 0)));
const str = v => (typeof v === "string" ? v : "");
// DATA
const isWork = cal => !/@gmail\.com$/i.test(cal);   // a personal Google account's own calendar is personal; one shared from work is work
const WORKOUT = /🏋|🦵|💪|🟠|🚴|🏊|🏃|🧘|knee night|\bbands\b|\bgrip\b|\bswim|\bbike\b|\brun\b|run\/walk|\byoga\b|\bsquat|\bbench\b|deadlift|\bpress\b|max test/i;
const seen = r => { if (!r.text) return r.data; try { return JSON.parse(r.text); } catch (e) { return r.data; } };
const calendarsOf = r => { const d = seen(r), list = d?.calendars ?? (d && !Object.keys(d).length ? [] : null); if (!Array.isArray(list)) throw new Error("list_calendars gave another shape");
  return list.filter(c => c && typeof c.id === "string" && !/#holiday@|#contacts@|#weeknum@/.test(c.id)).slice(0, 5).map(c => c.id); };
const isoDay = day => { const p = partsOf(day); return p.year + "-" + String(p.month).padStart(2, "0") + "-" + String(p.n).padStart(2, "0") + "T00:00:00"; };
const eventsOf = (r, cal, zone) => { const d = seen(r); if (!d || typeof d !== "object") throw new Error("list_events gave another shape");
  const list = d.events ?? []; if (!Array.isArray(list)) throw new Error("list_events gave another shape");
  return list.filter(e => e && e.id && e.status !== "cancelled" && !(e.attendees ?? []).some(a => a?.self && a.responseStatus === "declined")).flatMap(e => {
    const all = !e.start?.dateTime, w = isWork(cal), link = str(e.htmlLink).startsWith("https://www.google.com/") ? e.htmlLink : null, t = str(e.summary) || "Busy";
    const fit = !w && WORKOUT.test(t), name = fit ? t.replace(/^[^\p{L}\p{N}(]+/u, "") || t : t;
    if (all) { const a = dayOf(str(e.start?.date), zone), b = dayOf(str(e.end?.date), zone); if (isNaN(a)) return [];
      return daysFrom(a, Math.min(Math.max(1, (b || a + 1) - a), 14)).map(day => ({ id: cal + ":" + e.id + ":" + day, d: day, s: null, t: name, w, f: fit, link })); }
    const s = Date.parse(e.start.dateTime); if (isNaN(s)) return [];
    return [{ id: cal + ":" + e.id, d: dayOf(s, zone), s, t: name, w, f: fit, link }]; }); };

widget = {
  initialState: { mon: null, sel: null, evts: [], shown: null, hasWork: false, more: false, at: 0 },
  refreshMinutes: EVERY,
  leftOut: { small: ["prev", "next"], tall: ["prev", "next"], wide: ["prev", "next"] },
  async load(ctx) {
    const s = ctx.state, zone = ctx.timeZone, p = partsOf(dayOf(ctx.now, zone)), mon = s.mon ?? p.year * 12 + p.month - 1;
    const y = Math.floor(mon / 12), m = mon % 12 + 1, first = dayAt(y, m, 1), next = dayAt(y, m + 1, 1);
    const [from, to] = spanOf(mon, dayOf(ctx.now, zone));
    const cals = calendarsOf(await connector.call("list_calendars", { pageSize: 20 }));
    // As My Day does it (which shows work fine): one call at a time, pages of 10, work from today on.
    // Work calendars go first, so the busy personal calendar never uses up the calls before work.
    const today = dayOf(ctx.now, zone), rows = [], t0 = Date.now(), todo = cals.map(cal => ({ cal, w: isWork(cal), token: null, done: false, failed: false })).sort((a, b) => b.w - a.w); let calls = 1;
    for (const q of todo) {
      const start = q.w ? Math.max(from, Math.min(today, to - 1)) : from;
      while (!q.done && calls < 12 && Date.now() - t0 < 15000) {
        try {
          const r = await connector.call("list_events", { calendarId: q.cal, startTime: isoDay(start), endTime: isoDay(to), orderBy: "startTime", pageSize: q.w ? 10 : 60, ...(q.token ? { pageToken: q.token } : {}) }); calls++;
          rows.push(...eventsOf(r, q.cal, zone).filter(e => e.d >= from && e.d < to)); q.token = seen(r)?.nextPageToken ?? null; q.done = !q.token;
        } catch (e) { calls++; q.done = q.failed = true; console.log("calendar " + (q.w ? "work" : "personal") + ": " + e.message); }
      }
    }
    if (todo.length && todo.every(q => q.failed)) throw new Error("Calendar did not answer");
    s.more = todo.some(q => !q.done || q.failed); s.workFailed = todo.some(q => q.w && q.failed);
    s.evts = rows.sort((a, b) => b.w - a.w).filter((e, i, all) => all.findIndex(x => x.id === e.id || (x.t === e.t && x.d === e.d && x.s === e.s)) === i).sort((a, b) => a.d - b.d || (a.s ?? 0) - (b.s ?? 0)).slice(0, 160); s.shown = mon; s.hasWork = cals.some(isWork); s.at = ctx.now;
  },
  timeline(ctx) { return midnights(ctx.now, 2); },
  actions: {
    pick(ctx, a) { ctx.state.sel = a.day; },
    close(ctx) { ctx.state.sel = null; },
    async refresh(ctx) { await widget.load(ctx); },
    async prev(ctx) { const s = ctx.state, p = partsOf(dayOf(ctx.now, ctx.timeZone)); s.mon = (s.mon ?? p.year * 12 + p.month - 1) - 1; s.sel = null; await widget.load(ctx); },
    async next(ctx) { const s = ctx.state, p = partsOf(dayOf(ctx.now, ctx.timeZone)); s.mon = (s.mon ?? p.year * 12 + p.month - 1) + 1; s.sel = null; await widget.load(ctx); },
  },
  render(ctx) {
    const W = ctx.width, H = ctx.height, s = ctx.state, zone = ctx.timeZone, today = dayOf(ctx.now, zone), tp = partsOf(today);
    const narrow = W < 250, big = !narrow && H >= 280, tight = big && H < 340, flat = H < 160, E = edge(ctx), X = narrow || tight ? 32 : 40;
    const mon = s.mon ?? tp.year * 12 + tp.month - 1, y = Math.floor(mon / 12), m = mon % 12 + 1;
    const of = day => s.evts.filter(e => e.d === day), failed = !!ctx.loadError && ctx.now - s.at > LATE, loaded = s.at > 0;
    const planned = day => day >= today && of(day).some(e => e.f);
    const clock = ms => formatOf(ctx.locale, { timeZone: zone, hour: "numeric", minute: "2-digit", hour12: ctx.units.hours === 12 }).format(new Date(ms));
    const head = (title, ...ctl) => Row(M.fillMaxWidth().padding({ horizontal: E - 12 }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(8) },
      say(title, 20, Bold, K.ink, M.weight(1), { autoSize: TextAutoSize.StepBased({ minFontSize: 13, maxFontSize: 20 }) }), ...ctl);
    // What the next 7 days hold, in one line: workouts planned and work events.
    const week = daysFrom(today, 7).flatMap(of), nFit = new Set(week.filter(e => e.f).map(e => e.d)).size, nWork = week.filter(e => e.w).length;
    const ahead = room => !loaded || mon !== tp.year * 12 + tp.month - 1 ? null : Row(M.fillMaxWidth().heightIn({ min: 24 }).semantics({ contentDescription: `Next 7 days: ${nFit} training days, ${nWork} work events` }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(6) },
      say(room >= 300 ? "Next 7 days" : "7 days", 13, Normal, K.soft), say("·", 13, Normal, K.muted),
      say(nFit + " training", 15, Bold, K.accent, M, { fontFeatureSettings: "tnum" }), say("·", 13, Normal, K.muted),
      say(s.workFailed ? "work not loaded" : nWork + " work", 15, Bold, K.mate, M, { fontFeatureSettings: "tnum" }));
    // The 2 lanes of a day: personal on top, work under it; a lane with nothing stays, unseen.
    const lanes = (day, wide) => { const ev = of(day), p = ev.some(e => !e.w && !e.f), w = ev.some(e => e.w);
      return Row({ horizontalArrangement: Arrangement.spacedBy(2) },
        Box(M.size(wide / 2, 6).alpha(p ? 1 : 0).background(K.accent, CircleShape)), Box(M.size(wide / 2, 6).alpha(w ? 1 : 0).background(K.mate, CircleShape))); };
    const says = day => { const ev = of(day), p = ev.filter(e => !e.w && !e.f).length, w = ev.filter(e => e.w).length;
      return sayDay(day, ctx.locale, { weekday: "long", month: "long", day: "numeric" }) + (planned(day) ? ", workout planned" : "") + (p + w ? ", " + p + " personal, " + w + " work" : ""); };
    // A day key: outlined = a workout planned ahead, a bright rim = today, lanes for personal and work.
    const key = (day, w, h) => { const plan = planned(day), now = day === today, dim = day < today;
      const shape = RoundedCornerShape(10), base = M.size(w, h).clip(shape).background(now ? K.track : K.box);
      return Box((now ? base.border(2, K.accent, shape) : plan ? base.border(1.5, K.soft, shape) : base).clickable(of(day).length ? action("pick", { day }) : null).semantics({ contentDescription: says(day) }), { contentAlignment: Alignment.Center },
        Column({ horizontalAlignment: Alignment.CenterHorizontally, verticalArrangement: Arrangement.spacedBy(3) },
          say(partsOf(day).n, 13, now || of(day).length ? Bold : Normal, dim ? K.muted : K.ink, M, { fontFeatureSettings: "tnum" }), lanes(day, Math.min(22, w - 10)))); };
    const legend = Row({ verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(6) },
      Box(M.size(12, 12).border(1.5, K.soft, RoundedCornerShape(3))), say("Training", 13, Normal, K.soft), Spacer(M.width(4)),
      Box(M.size(12, 6).background(K.accent, CircleShape)), say("Personal", 13, Normal, K.soft), Spacer(M.width(4)),
      Box(M.size(12, 6).background(K.mate, CircleShape)), say("Work", 13, Normal, K.soft));
    let body, top, sub = null;
    if (s.sel != null) {
      // One day: its events, training and personal first, then work; each opens in Google Calendar.
      const ev = [...of(s.sel).filter(e => !e.w), ...of(s.sel).filter(e => e.w)], k = Math.max(1, Math.min(Math.max(1, ev.length), fits(H - 2 * E - X - 12, narrow ? 96 : 34, ctx)));
      top = head(sayDay(s.sel, ctx.locale, narrow ? { weekday: "short", day: "numeric" } : { weekday: "short", month: "short", day: "numeric" }), disc("x", "Back to the month", action("close"), M.requiredSize(X), X));
      const row = (i, e) => { const tone = e.w ? K.mate : K.accent, tag = e.s == null ? "All day" : clock(e.s);
        return Row(M.fillMaxWidth().fillParentMaxHeight(1 / k).clickable(openUrl(e.link)), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(12) },
          narrow ? null : Box(M.width(6).fillMaxHeight(0.6).background(tone, CircleShape)),
          // Compact: one line a row beside the time, so a whole day fits with no scrolling (user 12-24).
          narrow ? null : say(tag, 13, SemiBold, tone, M.width(64 * Math.min(ctx.fontScale, 1.3))),
          narrow ? Column(M.weight(1), { verticalArrangement: Arrangement.spacedBy(2) }, say(tag + (e.w ? " · Work" : e.f ? " · Training" : ""), 13, SemiBold, tone, M, { maxLines: 2 }), say(e.t, 15, SemiBold, K.ink, M, { maxLines: 2 }))
            : say(e.t, 15, SemiBold, K.ink, M.weight(1))); };
      body = ev.length ? LazyColumn(M.fillMaxWidth().weight(1).padding({ horizontal: E - 12 }), itemsIndexed(ev, { key: (i, e) => e.id }, row))
        : well(M.fillMaxWidth().weight(1), { verticalArrangement: Arrangement.Center, horizontalAlignment: Alignment.CenterHorizontally }, say(failed ? "Not loaded" : "Nothing planned", 15, SemiBold, K.ink, M, { maxLines: 2 }));
    } else if (big) {
      // The month: 7 columns of day keys; the line of the coming week only where the keys stay 32 high with it.
      const grid = monthGrid(y, m), extra = spanOf(mon, today)[1] - (grid[grid.length - 1][6].day + 1);
      if (extra > 0) grid.push(daysFrom(grid[grid.length - 1][6].day + 1, 7).map(day => ({ day, inMonth: false })));
      const labels = weekdayLabels(ctx.locale), roomy = H >= 340, cw = Math.floor((W - 24) / 7);
      const gridRoom = H - 16 - (tight ? 12 : E) - X - (tight ? 8 : 12) - (roomy ? 18 + 2 + 22 + 6 : 0), st = 24 * Math.min(ctx.fontScale, 1.3) + (tight ? 8 : 12);
      const showAhead = loaded && (gridRoom - st) / grid.length - 2 >= 32, ch = Math.max(32, Math.floor((gridRoom - (showAhead ? st : 0)) / grid.length) - 2);
      top = head(sayDay(dayAt(y, m, 1), ctx.locale, { month: W < 300 ? "short" : "long", year: "numeric" }), disc("caretLeft", "Previous month", action("prev"), M.requiredSize(X), X), disc("caretRight", "Next month", action("next"), M.requiredSize(X), X), refresher());
      sub = showAhead ? Row(M.fillMaxWidth().padding({ horizontal: E - 12 }), ahead(W)) : null;
      body = Column(M.fillMaxWidth().weight(1), { verticalArrangement: Arrangement.spacedBy(2) },
        roomy ? Row(M.fillMaxWidth().semantics({ contentDescription: "Weeks from Sunday to Saturday" }), labels.map(l => say(l, 13, SemiBold, K.soft, M.width(cw), { textAlign: TextAlign.Center }))) : null,
        grid.map(wk => Row(M.fillMaxWidth(), wk.map(c => c.inMonth || c.day > dayAt(y, m, 1) ? key(c.day, cw, ch) : Spacer(M.size(cw, ch))))),
        roomy ? Spacer(M.weight(1)) : null, roomy && W >= 300 ? Row(M.padding({ horizontal: E - 12 }), legend) : null);
    } else if (!narrow) {
      // Wide: the coming week's line with Refresh, and the next 2 weeks as 2 rows of day keys (flat: 1 row, Refresh at its end).
      const first = weekOf(today)[0], cw = Math.floor((W - 24 - (flat ? 40 : 0)) / 7), ch = flat ? Math.max(32, H - 32) : Math.max(32, Math.floor((H - 16 - E - 32 * Math.min(ctx.fontScale, 1.3) - 12) / 2) - 2);
      top = flat ? null : Row(M.fillMaxWidth().padding({ horizontal: E - 12 }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(8) },
        Box(M.weight(1), ahead(W - 40) ?? say("Next 2 weeks", 17, Bold, K.ink)), refresher());
      body = Column(M.fillMaxWidth().weight(1), { verticalArrangement: Arrangement.spacedBy(2, middle) },
        (flat ? [0] : [0, 7]).map(o => Row(M.fillMaxWidth(), { verticalAlignment: middle }, daysFrom(first + o, 7).map(day => key(day, cw, ch)), flat ? Spacer(M.width(4)) : null, flat ? refresher() : null)));
    } else {
      // Narrow: the coming days, one row each, with their lanes; a ring where a workout is planned.
      const wk0 = weekOf(today)[0], days = daysFrom(wk0, Math.min(14, spanOf(mon, today)[1] - wk0)), k = Math.max(1, Math.min(days.length, fits(H - 2 * E - X - 12, 44, ctx)));
      top = head(sayDay(today, ctx.locale, { month: "short" }) + " " + y, refresher());
      const row = (i, day) => { const plan = planned(day);
        return Row(M.fillMaxWidth().fillParentMaxHeight(1 / k).clickable(of(day).length ? action("pick", { day }) : null).semantics({ contentDescription: says(day) }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(W < 170 ? 4 : 8) },
          say(day === today ? "Today" : sayDay(day, ctx.locale, { weekday: "short", day: "numeric" }), 15, day === today ? Bold : SemiBold, day === today ? K.accent : K.ink, M.weight(1), { autoSize: TextAutoSize.StepBased({ minFontSize: 13, maxFontSize: 15 }) }),
          Icon("circle", M.size(W < 170 ? 12 : 16).alpha(plan ? 1 : 0), { tint: K.soft }), lanes(day, W < 170 ? 14 : 28)); };
      body = LazyColumn(M.fillMaxWidth().weight(1).padding({ horizontal: E - 12 }), itemsIndexed(days, { key: (i, d) => "d" + d }, row));
    }
    return Surface({ color: K.ground, contentColor: K.ink }, Column(M.fillMaxSize().padding({ horizontal: 12, top: flat ? 16 : tight ? 12 : E, bottom: tight ? 12 : 16 }), { verticalArrangement: Arrangement.spacedBy(tight || flat ? 8 : 12) }, top, sub, body));
  },
};
