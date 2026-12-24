// Iron Coach: TODAY's score (training points + step points, user 12-24) against the day's target, as a level that fills
// in two greens (training, then steps); the week's days as bars filled against each day's own target. Numbers come from their own PC over their private Tailscale network; a tap opens the full dashboard.
// Matrix green on black, like the person's other widgets. Tiles (user 12-23): Streak, Steps, Race, Grip; under them today's steps with minutes to 10k/15k (12-24).
const M = Modifier, P = ColorProvider, { Normal, Medium, SemiBold, Bold } = FontWeight, middle = Alignment.CenterVertically;
const K = { ground: P("#000000", "#000000"), ink: P("#E6FFEC", "#E6FFEC"), soft: P("#8FDDA6", "#8FDDA6"), muted: P("#7FC995", "#7FC995"),
  box: P("#0C2414", "#0C2414"), line: P("#1F7A3A", "#1F7A3A"), accent: P("#39FF6A", "#39FF6A"), onAccent: P("#00140A", "#00140A"),
  track: P("#1A3D24", "#1A3D24"), warn: P("#FFB36B", "#FFB36B") };
const PC = "https://YOUR-PC.YOUR-TAILNET.ts.net/ironman";
const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const dayOfIso = s => (typeof s === "string" && /^\d{4}-\d{2}-\d{2}/.test(s) ? dayAt(+s.slice(0, 4), +s.slice(5, 7), +s.slice(8, 10)) : NaN);
const weekdayOf = day => new Date(day * DAY).getUTCDay();

// SYSTEM
const edge = ctx => (ctx.width < 150 || ctx.height < 130 ? 16 : 20);
const say = (text, size, weight, color, m = M, more) => Text(String(text), m, { fontSize: size, fontWeight: weight, color, letterSpacing: 0, maxLines: 1, overflow: TextOverflow.Ellipsis, ...(more?.maxLines > 1 && size < 20 ? { lineHeight: size * 1.3 } : {}), ...more });
const heroSize = (value, room, most = 34) => [48, 34, 28].find(s => s <= most && [...String(value)].reduce((w, c) => w + (/[a-z .,:]/.test(c) ? 0.52 : c > '⹿' ? 1 : 0.6), 0) * s <= room * 0.92) ?? 20;
const ok = o => o && typeof o === "object";

const PACE = { stretch: "stretch hit", done: "target hit", ahead: "ahead", "on track": "on track", behind: "behind", rest: "rest week" };
const weekOf = ctx => (ok(ctx.state.d) && ok(ctx.state.d.week) ? ctx.state.d.week : null);
const dayOf = ctx => (ok(ctx.state.d) && ok(ctx.state.d.day) && ctx.state.d.day.target != null ? ctx.state.d.day : null);
const weekLine = w => (w && w.score_target ? `Week ${w.score} of ${w.score_target} · ${PACE[w.score_pace] ?? ""}` : "");
// today's verdict: what filled it, then what is left
const verdict = t => (!t ? "" : t.score >= t.target ? `${t.tp} training + ${t.sp} steps · day hit` : `${t.tp} training + ${t.sp} steps · ${t.target - t.score} to go`);
const verdictShort = t => (!t ? "" : t.score >= t.target ? "Day hit" : `${t.target - t.score} to go`);

// The level: today's score fills the track, training (neon) then steps (pale); past the target a light tick marks it.
function level(ctx, t, high) {
  const tgt = t && t.target ? t.target : 0, full = tgt ? Math.max(tgt, t.score) : 1;
  const tr = tgt ? (t.tp / full) * 100 : 0, all = tgt ? Math.min(100, (t.score / full) * 100) : 0;
  return Canvas(M.fillMaxWidth().height(high).semantics({ contentDescription: t ? `Today ${t.score} of ${t.target}: ${t.tp} training, ${t.sp} steps` : "Today's score" }), { viewport: [100, 20], contentScale: ContentScale.FillBounds }, d => {
    d.drawRoundRect({ color: K.track, topLeft: Offset(0, 2), size: Size(100, 16), cornerRadius: CornerRadius(8) });
    if (all > 0) d.drawRoundRect({ color: K.soft, topLeft: Offset(0, 2), size: Size(Math.max(4, all), 16), cornerRadius: CornerRadius(8) });   // steps (pale)
    if (tr > 0) d.drawRoundRect({ color: K.accent, topLeft: Offset(0, 2), size: Size(Math.max(4, tr), 16), cornerRadius: CornerRadius(8) });   // training (neon) on top
    if (tgt && t.score > tgt) d.drawRect({ color: K.ink, topLeft: Offset((tgt / full) * 100 - 0.4, 0), size: Size(0.8, 20) });   // past the target: mark it
  });
}

// The week as bars: each day filled against its own target (full = day hit, neon), days to come a line on the base.
function bars(ctx, w, m) {
  const start = dayOfIso(w?.start), n = w?.days ?? 7, got = {}, hit = {};
  (w?.scores ?? []).forEach(x => { got[x.d] = x.target ? x.score / x.target : 0; hit[x.d] = x.target && x.score >= x.target; });
  const iso = day => (isNaN(day) ? "" : new Date(day * DAY).toISOString().slice(0, 10)), today = isNaN(start) ? -1 : start + (w.day - 1);
  return Row(m, { horizontalArrangement: Arrangement.spacedBy(ctx.width < 170 ? 2 : 6) }, ...Array.from({ length: n }, (_, i) => {
    const day = start + i, v = got[iso(day)] ?? 0, done = hit[iso(day)], now = day === today, past = day < today;
    const name = isNaN(day) ? "" : "SMTWTFS"[weekdayOf(day)];
    return Column(M.weight(1).fillMaxHeight().semantics({ contentDescription: (now ? "Today, " : "") + (done ? "day hit" : Math.round(v * 100) + " percent of the day's target") }), { horizontalAlignment: Alignment.CenterHorizontally },
      Box(M.weight(1).fillMaxWidth(), { contentAlignment: Alignment.BottomCenter },
        Box(M.fillMaxWidth().fillMaxHeight(Math.max(0.08, Math.min(1, v))).background(v > 0 ? (done ? K.accent : K.soft) : (past || now ? K.line : K.track), RoundedCornerShape(6)))),
      say(name, 13, now ? Bold : Medium, now ? K.ink : K.muted, M.padding({ top: 4 })));
  }));
}

// A metric tile on the box tone; the whole tile opens the dashboard.
const tile = (k, v, m) => Column(m.clip(RoundedCornerShape(12)).background(K.box).clickable(openUrl(PC)).padding({ horizontal: 8, vertical: 6 }), { verticalArrangement: Arrangement.spacedBy(4, Alignment.CenterVertically) },
  say(k, 13, Normal, K.soft), say(v, 15, SemiBold, K.ink, M, { fontFeatureSettings: "tnum" }));
function metrics(ctx) {
  const d = ctx.state.d, w = weekOf(ctx);
  if (!w) return [];
  const g = ok(d.grip) && d.grip.right != null ? `${d.grip.right}/${d.grip.left}` : "–";   // latest grip test, right/left lb
  return [["Streak", `${d.streak} day${d.streak === 1 ? "" : "s"}`], [ctx.width - 2 * edge(ctx) >= 330 * Math.min(ctx.fontScale, 1.3) ? "Avg 7d" : "Avg steps 7d", d.steps7 == null ? "–" : Math.round(d.steps7).toLocaleString("en-US")], ["Race", `${d.race_days} d`], ["Grip R/L", g]];
}
const grid = (items, cols, m, gap = 8) => Column(m, { verticalArrangement: Arrangement.spacedBy(gap) },
  ...Array.from({ length: Math.ceil(items.length / cols) }, (_, r) => Row(M.fillMaxWidth().weight(1), { horizontalArrangement: Arrangement.spacedBy(gap) },
    ...items.slice(r * cols, r * cols + cols).map(([k, v]) => tile(k, v, M.weight(1).fillMaxHeight())),
    ...Array.from({ length: cols - items.slice(r * cols, r * cols + cols).length }, () => Spacer(M.weight(1))))));

// Steps to go, as the Iron Coach watch app says it (Steps.mc): tiers 10k C .. 30k A+++, minutes at a brisk 110 steps/min.
const TIERS = [10000, 15000, 20000, 25000, 30000], SPM = 110;
const eta = left => { const m = Math.ceil(left / SPM); return m < 60 ? m + "m" : Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0"); };
const stepsToGo = (d, n = 2) => { const s = ok(d?.steps_now) ? d.steps_now.steps : null; if (s == null) return null;
  const next = TIERS.filter(t => t > s).slice(0, n);
  return { s, text: next.length ? next.map(t => `${t / 1000}k in ${eta(t - s)}`).join("  ·  ") : "30k done" }; };

const refresh = IconButton(M.size(20).requiredSize(32), { onClick: action("refresh") }, Icon("arrowClockwise", M.size(20), { tint: K.soft, contentDescription: "Refresh" }));

widget = {
  initialState: { d: null, at: 0 },
  refreshMinutes: 30,
  leftOut: { small: ["refresh"] },
  async load(ctx) {
    const r = await fetch(PC + "/summary.json");
    if (!r.ok) throw new Error("PC answered " + r.status);
    const d = await r.json();
    if (!ok(d) || !ok(d.week)) throw new Error("unexpected reply");
    ctx.state.d = d; ctx.state.at = ctx.now;
  },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  lockScreen: {
    circular: ctx => { const t = dayOf(ctx); return Box(M.fillMaxSize().padding(4).semantics({ contentDescription: t ? `Today, ${t.score} of ${t.target}` : "Today's score" }), { contentAlignment: Alignment.Center },
      CircularProgressIndicator(M.fillMaxSize(), { progress: t && t.target ? Math.min(1, t.score / t.target) : 0, color: Color.White, trackColor: Color(0x40FFFFFF) }),
      Column(M.padding(ctx.width >= 64 ? 12 : 10), { horizontalAlignment: Alignment.CenterHorizontally }, Text(t ? String(t.score) : "–", { fontSize: 18, fontWeight: 700, lineHeight: 20 }), t && ctx.width >= 64 ? Text("of " + t.target, { fontSize: 11 }) : null)); },
    rectangular: ctx => { const t = dayOf(ctx), w = weekOf(ctx); return Column(M.fillMaxSize().padding({ start: 18, end: 10, vertical: 8 }), { verticalArrangement: Arrangement.Center },
      Text(w && w.score_target && ctx.width >= 150 ? `Today · week ${w.score}/${w.score_target}` : "Today", { fontSize: 12, maxLines: 1 }), Text(t ? (ctx.width < 150 ? `${t.score} of ${t.target}` : `${t.score} of ${t.target} · ${verdictShort(t)}`) : "Loading", { fontSize: ctx.width < 150 ? 14 : 16, fontWeight: 700, maxLines: 1, overflow: TextOverflow.Ellipsis })); },
  },
  render(ctx) {
    const W = ctx.width, H = ctx.height, E = edge(ctx), inner = W - 2 * E, f = ctx.size, w = weekOf(ctx), gap = 8, fs = Math.min(ctx.fontScale, 1.3);
    const old = ctx.state.at && ctx.now - ctx.state.at > 60 * 60000;
    const ago = old ? Math.round((ctx.now - ctx.state.at) / 3600000) + "h ago" : "";
    const t = dayOf(ctx), behind = w && w.score_pace === "behind";
    const colW = f === "wide" ? (inner - 12) / 2 : inner;
    const v = t ? (colW >= 280 * fs ? verdict(t) : verdictShort(t)) : "";
    const heroText = t ? (colW < 170 ? `${t.score}/${t.target}` : `${t.score} of ${t.target} today`) : "Iron Coach";
    // the label leaves room for Refresh at the top end: the week's score and pace where it fits whole
    // where the hero is the short "4/10", the label says whose number it is: today's
    const labelText = (room, r) => (w && w.score_target && room >= 170 && room - r >= 200 * fs ? weekLine(w) : w && w.score_target && room >= 170 && room - r >= 110 * fs ? `Week ${w.score}/${w.score_target}` : "Today");
    const head = (room, withRefresh) => Column(M.fillMaxWidth(), { verticalArrangement: Arrangement.spacedBy(4) },
      withRefresh ? Row(M.fillMaxWidth(), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(8) }, say(labelText(room, 36), 15, Normal, behind ? K.warn : K.soft, M.weight(1)), refresh)
        : say(labelText(room, 0), 15, Normal, behind ? K.warn : K.soft),
      say(heroText, heroSize(heroText, room), Bold, K.ink, M.semantics({ contentDescription: t ? `Today ${t.score} of ${t.target} points` : "Loading" })),
      say(t ? v + (ago && room >= 150 ? " · " + ago : "") : ctx.loadError ? "PC offline" : "Loading", 15, SemiBold, t && t.score >= t.target ? K.accent : K.soft));
    const open = m => m.clickable(openUrl(PC)).semantics({ contentDescription: "Open the training dashboard" });
    let body;
    if (f === "wide" && H < 160) {   // a low cell: one row, the count and the level, refresh at the end
      body = Row(M.fillMaxSize().padding({ horizontal: E, vertical: 8 }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(12) },
        Column(open(M.weight(1)), { verticalArrangement: Arrangement.spacedBy(6) },
          Row({ verticalAlignment: Alignment.Bottom, horizontalArrangement: Arrangement.spacedBy(8) }, say(heroText, 28, Bold, K.ink), say(v, 15, SemiBold, t && t.score >= t.target ? K.accent : K.soft, M.weight(1).padding({ bottom: 4 }))),
          level(ctx, t, 14)), refresh);
    } else if (f === "small") {   // the count, the verdict, the level
      body = Column(open(M.fillMaxSize()).padding(E), head(inner, false), Spacer(M.weight(1)), level(ctx, t, 18));
    } else if (f === "wide") {   // the head and the level at the start, 2 tiles at the end
      body = Row(M.fillMaxSize().padding(E), { horizontalArrangement: Arrangement.spacedBy(12) },
        Column(open(M.weight(1).fillMaxHeight()), head(colW, false), Spacer(M.weight(1)), level(ctx, t, 18)),
        Column(M.weight(1).fillMaxHeight(), { verticalArrangement: Arrangement.spacedBy(gap) },
          Row(M.fillMaxWidth(), { horizontalArrangement: Arrangement.End }, refresh),
          w ? grid(metrics(ctx).slice(0, H >= 190 * fs ? 2 : 1), 1, M.fillMaxWidth().weight(1), 6) : Spacer(M.weight(1))));
    } else {   // tall and large: the head, the level, the week's bars (they take the slack), then tiles of a fixed height
      const cols = inner >= 330 * fs ? 4 : inner >= 150 ? 2 : 1, list = metrics(ctx), tileH = 54 * fs;
      const headH = 18 + 4 + heroSize(heroText, inner) * 1.2 + 4 + 18 * fs + gap + 18;
      const room = H - 2 * E - headH - 64 - 2 * gap, rows = Math.min(Math.ceil(list.length / cols), Math.floor((room + gap) / (tileH + gap)));
      const show = rows > 0 ? list.slice(0, rows * cols) : [];
      // the slack under the tiles (user 12-24): today's steps and the minutes of walking to the next tiers
      const togo = stepsToGo(ctx.state.d, inner >= 300 * fs ? 2 : 1), slack = room - (rows > 0 ? rows * tileH + (rows - 1) * gap : 0) - gap;
      const roomy = inner >= 230 * fs, stepLine = !togo || slack < (roomy ? 32 : 52) * fs ? null : roomy
        ? Row(open(M.fillMaxWidth().heightIn({ min: 32 })), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(8) },
          say(togo.s.toLocaleString("en-US") + " today", 15, SemiBold, K.ink), say(togo.text, 15, Normal, K.accent, M.weight(1), { textAlign: TextAlign.End, fontFeatureSettings: "tnum" }))
        : Column(open(M.fillMaxWidth().heightIn({ min: 32 })), { verticalArrangement: Arrangement.spacedBy(2) },
          say(togo.s.toLocaleString("en-US") + " steps", 15, SemiBold, K.ink), say(togo.text, 13, Normal, K.accent, M, { fontFeatureSettings: "tnum" }));
      // short bars (user 12-23: tall bars waste the room the Month widget needs below); any slack goes to the bottom
      body = Column(M.fillMaxSize().padding(E), { verticalArrangement: Arrangement.spacedBy(gap) },
        head(inner, true), Column(open(M.fillMaxWidth()), { verticalArrangement: Arrangement.spacedBy(gap) }, level(ctx, t, 18), bars(ctx, w, M.fillMaxWidth().height(64).padding({ top: 4 }))),
        show.length ? grid(show, cols, M.fillMaxWidth().height(rows * tileH + (rows - 1) * gap)) : null, stepLine, Spacer(M.weight(1)));
    }
    return Surface({ color: K.ground, contentColor: K.ink }, body);
  },
};
