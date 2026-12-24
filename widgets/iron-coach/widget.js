// Iron Coach: this plan week's training points against the target, as a level that fills, with a tick where the
// person should be by today. Numbers come from their own PC over their private Tailscale network; a tap opens the full dashboard.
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

const PACE = { done: "Target hit", ahead: "Ahead", "on track": "On track", behind: "Behind", rest: "Rest week" };
const weekOf = ctx => (ok(ctx.state.d) && ok(ctx.state.d.week) ? ctx.state.d.week : null);
const verdict = w => (w ? PACE[w.pts_pace] ?? "" : "");

// The level: the week's points fill the track; a light tick marks where the week should be by today.
function level(ctx, w, high) {
  const share = w && w.pts_target ? Math.min(1, w.pts / w.pts_target) : 0, exp = w && w.pts_target ? Math.min(1, w.expect_pts / w.pts_target) : 0;
  return Canvas(M.fillMaxWidth().height(high).semantics({ contentDescription: w ? `${w.pts} of ${w.pts_target} points, ${verdict(w)}` : "Week points" }), { viewport: [100, 20], contentScale: ContentScale.FillBounds }, d => {
    d.drawRoundRect({ color: K.track, topLeft: Offset(0, 2), size: Size(100, 16), cornerRadius: CornerRadius(8) });
    d.drawRoundRect({ color: K.accent, topLeft: Offset(0, 2), size: Size(Math.max(share > 0 ? 4 : 2, share * 100), 16), cornerRadius: CornerRadius(8) });
    if (w && w.pts_target && share < 1) d.drawRect({ color: K.ink, topLeft: Offset(Math.min(99, exp * 100) - 0.4, 0), size: Size(0.8, 20) });
  });
}

// The week as bars: each day as tall as its points, today lit, days to come a dot on the base line.
function bars(ctx, w, m) {
  const start = dayOfIso(w?.start), n = w?.days ?? 7, got = {};
  (w?.daily ?? []).forEach(x => got[x.d] = x.pts);
  const mx = Math.max(6, ...Object.values(got));
  const iso = day => (isNaN(day) ? "" : new Date(day * DAY).toISOString().slice(0, 10)), today = isNaN(start) ? -1 : start + (w.day - 1);
  return Row(m, { horizontalArrangement: Arrangement.spacedBy(ctx.width < 170 ? 2 : 6) }, ...Array.from({ length: n }, (_, i) => {
    const day = start + i, v = got[iso(day)] ?? 0, now = day === today, past = day < today;
    const name = isNaN(day) ? "" : "SMTWTFS"[weekdayOf(day)];
    return Column(M.weight(1).fillMaxHeight().semantics({ contentDescription: (now ? "Today, " : "") + v + " points" }), { horizontalAlignment: Alignment.CenterHorizontally },
      Box(M.weight(1).fillMaxWidth(), { contentAlignment: Alignment.BottomCenter },
        Box(M.fillMaxWidth().fillMaxHeight(Math.max(0.08, Math.min(1, v / mx))).background(v > 0 ? (now ? K.accent : K.soft) : (past || now ? K.line : K.track), RoundedCornerShape(6)))),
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
  return [["Streak", `${d.streak} day${d.streak === 1 ? "" : "s"}`], ["Steps", d.steps7 == null ? "–" : Math.round(d.steps7).toLocaleString("en-US")], ["Race", `${d.race_days} d`], ["Grip R/L", g]];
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
    circular: ctx => { const w = weekOf(ctx); return Box(M.fillMaxSize().padding(4).semantics({ contentDescription: w ? `Week points, ${w.pts} of ${w.pts_target}` : "Week points" }), { contentAlignment: Alignment.Center },
      CircularProgressIndicator(M.fillMaxSize(), { progress: w && w.pts_target ? Math.min(1, w.pts / w.pts_target) : 0, color: Color.White, trackColor: Color(0x40FFFFFF) }),
      Column(M.padding(10), { horizontalAlignment: Alignment.CenterHorizontally }, Text(w ? String(w.pts) : "–", { fontSize: 18, fontWeight: 700, lineHeight: 20 }), Text("pts", { fontSize: 11 }))); },
    rectangular: ctx => { const w = weekOf(ctx); return Column(M.fillMaxSize().padding({ start: 18, end: 10, vertical: 8 }), { verticalArrangement: Arrangement.Center },
      Text("Week points", { fontSize: 12, maxLines: 1 }), Text(w ? (ctx.width < 150 ? `${w.pts} of ${w.pts_target}` : `${w.pts} of ${w.pts_target} · ${verdict(w)}`) : "Loading", { fontSize: ctx.width < 150 ? 14 : 16, fontWeight: 700, maxLines: 1, overflow: TextOverflow.Ellipsis })); },
  },
  render(ctx) {
    const W = ctx.width, H = ctx.height, E = edge(ctx), inner = W - 2 * E, f = ctx.size, w = weekOf(ctx), gap = 8, fs = Math.min(ctx.fontScale, 1.3);
    const old = ctx.state.at && ctx.now - ctx.state.at > 60 * 60000;
    const ago = old ? Math.round((ctx.now - ctx.state.at) / 3600000) + "h ago" : "";
    const v = verdict(w), behind = w && w.pts_pace === "behind";
    const colW = f === "wide" ? (inner - 12) / 2 : inner;
    const heroText = w ? (colW < 170 ? `${w.pts}/${w.pts_target}` : `${w.pts} of ${w.pts_target} pts`) : "Iron Coach";
    // the label leaves room for Refresh at the top end; the plan week's name only where it fits whole
    const labelText = (room, r) => (w && room - r >= 150 * fs ? w.label : room - r >= 100 * fs ? "Week points" : "Week");
    const head = (room, withRefresh) => Column(M.fillMaxWidth(), { verticalArrangement: Arrangement.spacedBy(4) },
      withRefresh ? Row(M.fillMaxWidth(), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(8) }, say(labelText(room, 36), 15, Normal, K.soft, M.weight(1)), refresh)
        : say(labelText(room, 0), 15, Normal, K.soft),
      say(heroText, heroSize(heroText, room), Bold, K.ink, M.semantics({ contentDescription: w ? `${w.pts} of ${w.pts_target} points this week` : "Loading" })),
      say(w ? v + (ago && room >= 150 ? " · " + ago : !ago && room >= 200 ? ` · day ${w.day} of ${w.days}` : "") : ctx.loadError ? "PC offline" : "Loading", 15, SemiBold, behind ? K.warn : K.accent));
    const open = m => m.clickable(openUrl(PC)).semantics({ contentDescription: "Open the training dashboard" });
    let body;
    if (f === "wide" && H < 160) {   // a low cell: one row, the count and the level, refresh at the end
      body = Row(M.fillMaxSize().padding({ horizontal: E, vertical: 8 }), { verticalAlignment: middle, horizontalArrangement: Arrangement.spacedBy(12) },
        Column(open(M.weight(1)), { verticalArrangement: Arrangement.spacedBy(6) },
          Row({ verticalAlignment: Alignment.Bottom, horizontalArrangement: Arrangement.spacedBy(8) }, say(heroText, 28, Bold, K.ink), say(v, 15, SemiBold, behind ? K.warn : K.accent, M.weight(1).padding({ bottom: 4 }))),
          level(ctx, w, 14)), refresh);
    } else if (f === "small") {   // the count, the verdict, the level
      body = Column(open(M.fillMaxSize()).padding(E), head(inner, false), Spacer(M.weight(1)), level(ctx, w, 18));
    } else if (f === "wide") {   // the head and the level at the start, 2 tiles at the end
      body = Row(M.fillMaxSize().padding(E), { horizontalArrangement: Arrangement.spacedBy(12) },
        Column(open(M.weight(1).fillMaxHeight()), head(colW, false), Spacer(M.weight(1)), level(ctx, w, 18)),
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
        head(inner, true), Column(open(M.fillMaxWidth()), { verticalArrangement: Arrangement.spacedBy(gap) }, level(ctx, w, 18), bars(ctx, w, M.fillMaxWidth().height(64).padding({ top: 4 }))),
        show.length ? grid(show, cols, M.fillMaxWidth().height(rows * tileH + (rows - 1) * gap)) : null, stepLine, Spacer(M.weight(1)));
    }
    return Surface({ color: K.ground, contentColor: K.ink }, body);
  },
};
