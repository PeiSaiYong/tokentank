// Token Tank 1.1.3: plan usage of Antigravity, ChatGPT, Claude and Grok, read every minute by the person's own server
// and served by their Cloudflare Worker. All four are shown equally, in a fixed alphabetical order.
// Each bar is filled in its brand's colours, and shows the weekly limit with its reset day and time.
// CHANGE THIS to your own Worker's address (see docs/SETUP.md, Part 4). Also put its host name in widget.json.
// To hide an AI you don't use, delete its line from SV below.
const USAGE_URL = "https://tokentank.YOUR-SUBDOMAIN.workers.dev/usage.json";

// YOUR LOOK: change these two lines to choose.
const PIXEL = true;    // true: each AI shows its state with its own little pixel Tank. false: plain icons (a bell, a lightning bolt, a tick).
const COLOUR = true;   // true: each AI in its brand colours. false: black and white only.

const P = (light, dark) => ({ light, dark });
const GROUND = P("#FFFFFF", "#141518"), INK = P("#16171A", "#F2F2F3"), RED = COLOUR ? P("#B3261E", "#FF8A80") : INK;
const TRACK = { color: INK, opacity: 0.15 }, TRACK_ON = { color: GROUND, opacity: 0.3 };
// eye: the colour of each Tank's face, chosen to stand out on that AI's own colours in light and dark mode.
// flip: a fill in the ink's colour turns light on the dark Needs you band, so it does not vanish there.
const SV = [
  { k: "antigravity", name: "Antigravity", T: o => Text("Antigravity", o), eye: "#16171A", fill: { linear: ["#4285F4", "#EA4335", "#FBBC05", "#34A853"], from: "leading", to: "trailing" } },
  { k: "chatgpt", name: "ChatGPT", T: o => Text("ChatGPT", o), eye: "#FFFFFF", fill: { linear: ["#5B2EFF", "#A855F7"], from: "leading", to: "trailing" }, glitter: true },
  { k: "claude", name: "Claude", T: o => Text("Claude", o), eye: "#16171A", fill: P("#D97757", "#E3876A") },
  { k: "grok", name: "Grok", T: o => Text("Grok", o), eye: GROUND, fill: INK, flip: true },
].map(d => COLOUR ? d : { ...d, fill: INK, eye: GROUND, flip: true });
// What each AI's sessions are doing. Needs you outranks Working; Done can show beside either.
const MIN = 60000, LIFE = { needs: 60 * MIN, working: 10 * MIN, done: 10 * MIN };
const MARK = { needs: ["bell-ringing", "needs you"], working: ["lightning", "working"], done: ["check-circle", "done"] };
function activityOf(ctx, s) {
  const a = { needs: 0, working: 0, done: 0, ends: [] };
  for (const x of Array.isArray(s?.sessions) ? s.sessions : []) {
    const at = Date.parse(x?.at), life = LIFE[x?.state];
    if (!life || !isFinite(at) || ctx.now - at >= life || at > ctx.now + MIN) continue;
    a[x.state]++; a.ends.push(at + life);
  }
  // Usage that went up (from a phone, the web or a desktop app) shows as Working, with no session count.
  const used = Date.parse(s?.activeAt);
  if (!a.working && isFinite(used) && ctx.now - used < LIFE.working) { a.working = 1; a.anyCount = true; a.ends.push(used + LIFE.working); }
  a.top = a.needs ? "needs" : a.working ? "working" : null;
  a.mood = a.top ?? (a.done ? "done" : "idle");
  return a;
}

// from start.js, as they are
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o }), pill = (label, color, { icon, font = 15, ...o }) => HStack({ spacing: 6, clip: "capsule", ...o }, icon ? Icon(icon, { font: 17, weight: "semibold", color }) : null, t(label, font, "semibold", { color, padding: { trailing: icon ? 4 : 0 } }));
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    main: (label, action, args, o = {}) => Button({ action, args }, pill(label, ground, { height: 40, padding: { horizontal: 16 }, background: ink, ...o })),
    quiet: (label, action, args, o = {}) => Button({ action, args }, pill(label, ink, { height: 32, padding: { horizontal: 12 }, border: { color: { color: ink, opacity: 0.2 }, width: 1 }, ...o })),
    round: (icon, label, action, args, o = {}) => Button({ action, args }, Icon(icon, { label, font: 17, color: gray, width: 32, height: 32, ...o })),
    tile: (name, o = {}) => Icon(name, { font: 20, color: accent, width: 36, height: 36, background: well, cornerRadius: 12, ...o }),
    hero: (label, value, font = 34, o = {}) => VStack({ align: "leading", spacing: 2 }, t(label, 15, "regular", { color: gray }), t(value, font, "bold", { contentTransition: "numericText", accentable: true, ...o })),
    pair: (title, line, font = 15, o = {}) => VStack({ align: "leading", spacing: font > 13 ? 6 : 4, maxWidth: "infinity", frameAlign: "leading" }, t(title, font, "semibold", o), line ? t(line, font, "regular", { color: gray, ...o }) : null),
    chip: (value, font = 15, o = {}) => t(value, font, "bold", { color: ground, background: accent, cornerRadius: 10, height: 36, padding: { horizontal: 8 }, ...o }),
    box: (o, ...kids) => VStack({ align: "leading", spacing: 6, padding: 12, background: well, cornerRadius: 16, ...o }, kids),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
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

const S = system({ ground: GROUND, ink: INK, gray: P("#16171AB3", "#F2F2F3B3"), muted: P("#16171A9E", "#F2F2F38C"), accent: INK });
const { t, second, root } = S;

// The windows a service reports. A window whose reset time has passed counts as empty again.
function windowsOf(ctx, s) {
  return (Array.isArray(s?.windows) ? s.windows : []).filter(w => w && isFinite(+w.used)).slice(0, 4).map(w => {
    const at = Date.parse(w.resetsAt), over = isFinite(at) && at <= ctx.now;
    return { kind: w.kind, label: String(w.label || (w.kind === "weekly" ? "Weekly" : "5-hour")).slice(0, 22), used: over ? 0 : Math.max(0, Math.min(100, +w.used)), at: over || !isFinite(at) ? null : at };
  });
}
// Each AI in the same order every time. Its main window is the weekly one, or the only one it has.
function rowsOf(ctx) {
  const all = ctx.state.data?.services ?? {};
  return SV.map(d => {
    const s = all[d.k], list = windowsOf(ctx, s);
    const week = list.find(w => w.kind === "weekly") ?? list.find(w => /week/i.test(w.label)) ?? list[0] ?? null;
    // The weekly limit comes first wherever all limits are listed, as on the live page.
    return { ...d, s, a: activityOf(ctx, s), list: week ? [week, ...list.filter(w => w !== week)] : list, week, five: list.find(w => w !== week && w.kind === "session") ?? null };
  });
}
// Shown as what is LEFT, like a fuel gauge: a bar starts full and drains as the limit is used.
const pct = w => (w ? Math.round(100 - w.used) + "%" : "No data");
const hot = w => !!w && w.used >= 90;
// "Fri 5 PM", "Fri 5:30 PM", or "5 PM" when it is today. The live page writes times the same way.
function dayTime(ctx, ms) {
  const d = new Date(ms), today = dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone);
  const min = +(formatOf("en-US", { hour: "numeric", minute: "numeric", hourCycle: "h23", timeZone: ctx.timeZone }).formatToParts(d).find(p => p.type === "minute")?.value ?? 0);
  return formatOf(ctx.locale, { ...(today ? {} : { weekday: "short" }), hour: "numeric", ...(min ? { minute: "2-digit" } : {}), hour12: ctx.units.hours === 12, timeZone: ctx.timeZone }).format(d);
}
function resets(ctx, w) {
  if (!w) return "Can't read usage";
  if (!w.at) return w.used > 0 ? "No reset time given" : "Ready";
  return (w.used >= 100 ? "Back " : "Resets ") + dayTime(ctx, w.at);
}
// The short form, where room is tight: a clock icon and the time ("Fri 12:30 AM"), or a word when there is no time ("Ready").
const resetAt = (ctx, w, color) => w?.at
  ? HStack({ spacing: 3 }, Icon("clock-counter-clockwise", { font: 13, width: 13, height: 13, color, label: w.used >= 100 ? "back" : "resets" }), second(dayTime(ctx, w.at), 13, { color }))
  : second(resets(ctx, w), 13, { color });
// When the server last read the usage: a cloud with a tick and the time ("5:02 PM"), with the day when it was not today.
// After 30 minutes it turns into a red cloud with a warning, because the numbers may then be stuck.
// It is quieter than the tiles (muted grey), so it reads as a footnote, not as part of an AI.
const OLD = 30 * MIN;
function clockOf(ctx, ms) {
  const today = dayOf(ms, ctx.timeZone) === dayOf(ctx.now, ctx.timeZone);
  return formatOf(ctx.locale, { ...(today ? {} : { weekday: "short" }), hour: "numeric", minute: "2-digit", hour12: ctx.units.hours === 12, timeZone: ctx.timeZone }).format(new Date(ms));
}
const updated = (ctx, at, font) => { if (!at) return null;
  const old = ctx.now - at > OLD, color = old ? RED : S.muted;
  return HStack({ spacing: 4 }, Icon(old ? "cloud-warning" : "cloud-check", { font: font + 2, width: font + 2, height: font + 2, color, label: old ? "updated, may be stuck," : "updated" }),
    t(clockOf(ctx, at), font, "regular", { color, monospacedDigit: true })); };

// The motif: a thick bar per service, filled in its brand's colours on a faint track.
// ChatGPT's bar carries a few small 4-point stars, as glitter on its filled part.
const STAR = [["M", 0.5, 0], ["Q", 0.58, 0.42, 1, 0.5], ["Q", 0.58, 0.58, 0.5, 1], ["Q", 0.42, 0.58, 0, 0.5], ["Q", 0.42, 0.42, 0.5, 0], ["Z"]];
const glitter = (fw, h, fill) => { const n = Math.min(4, Math.max(fw >= 2.2 * h ? 1 : 0, Math.floor(fw / (3.5 * h))));   // fewer stars on a short bar, at least 1 when it fits
  return Array.from({ length: n }, (_, i) => { const s = Math.round(h * (i % 2 ? 0.6 : 0.8));
    return Path({ d: STAR, fill, width: s, height: s, id: "star" + i + stamp, transition: "scale", animation: { ...BOUNCY, value: stamp }, offset: { x: Math.round((fw * (i + 0.5)) / n - s / 2), y: i % 2 ? -1 : 1 } }); }); };
const bar = (r, w, width, height, on, quiet) => { const fw = w && w.used < 100 ? Math.max(height, Math.round((width * (100 - w.used)) / 100)) : 0;
  const fill = on && r.flip ? GROUND : r.fill, star = COLOUR ? "#FFFFFFD9" : { color: on ? INK : GROUND, opacity: 0.85 };
  return ZStack({ align: "leading", width, height, clip: "capsule", ...(quiet ? {} : { label: w ? Math.round(100 - w.used) + "% left" : "no data" }) },
    Rectangle({ fill: on ? TRACK_ON : TRACK }), fw ? Rectangle({ fill, width: fw, accentable: true, animation: { ...BOUNCY, value: fw } }) : null, r.glitter && fw ? glitter(fw, height, star) : null); };
// Needs you turns the whole row or tile into a dark band with light text, in every size.
// Every row keeps the band's padding, so rows line up whether or not they are lit.
const band = (on, h, v) => ({ padding: { horizontal: h, vertical: v }, animation: { ...BOUNCY, value: on }, ...(on ? { background: INK, cornerRadius: "concentric" } : {}) });
const inkOf = on => on ? GROUND : INK, grayOf = on => on ? P("#FFFFFFBF", "#16171ABF") : S.gray;
const mark = (r, kind, font, on) => Icon(MARK[kind][0], { font, width: font, height: font, style: "fill", color: kind === "done" ? grayOf(on) : inkOf(on), label: MARK[kind][1], effect: { value: stamp } });
let stamp = "0", step = 0;   // stamp: the time of the last load, a new value makes the springy parts pop in again. step: taps so far.
const BOUNCY = { curve: "bouncy", duration: 0.7 };

// Each AI has its own Tank: a little fuel can drawn in pixels on a 10 x 10 grid, in that AI's colours.
// Its face shows what that AI is doing right now, and its feet swap at each tap.
const sq = list => list.flatMap(([x, y, w = 1, h = 1]) => [["M", x / 10, y / 10], ["L", (x + w) / 10, y / 10], ["L", (x + w) / 10, (y + h) / 10], ["L", x / 10, (y + h) / 10], ["Z"]]);
const FACE = {
  needs: { eyes: [[3, 4, 1, 2], [6, 4, 1, 2]], extra: [[9, 0, 1, 2], [9, 3]], say: "needs you" },
  working: { eyes: [[3, 4], [6, 4], [4, 6, 2, 2]], extra: [], say: "working" },
  done: { eyes: [[1, 4], [2, 3], [3, 4], [6, 4], [7, 3], [8, 4], [3, 6, 4, 1]], extra: [], say: "done" },
  idle: { eyes: [[2, 5, 2, 1], [6, 5, 2, 1]], extra: [], say: "resting" },
};
const ALERT = COLOUR ? P("#FF7A70", "#C62828") : GROUND;   // the "!" of Needs you: it always sits on the band, dark in light mode and light in dark mode
function tank(r, mood, size, on) {
  const f = FACE[mood], feet = step % 2 ? [[2, 8, 1, 2], [6, 8, 1, 2]] : [[3, 8, 1, 2], [7, 8, 1, 2]], lit = on && r.flip;
  return ZStack({ width: size, height: size, label: f.say, id: "tank" + r.k + mood + step + stamp, transition: "scale", animation: { ...BOUNCY, value: stamp } },
    Path({ d: sq([[1, 2, 8, 6]]), fill: lit ? GROUND : r.fill }),
    Path({ d: sq([[2, 1, 2, 1], [5, 1, 3, 1], ...feet]), fill: inkOf(on) }),
    Path({ d: sq(f.eyes), fill: lit ? INK : r.eye }),
    f.extra.length ? Path({ d: sq(f.extra), fill: ALERT }) : null);
}
// The state of one AI, then its count of sessions. Pixel look: "Tank 1", "Tank 2  tick 1", or a resting Tank alone.
// Icon look: "bell 1  tick 2", "bolt 2", "tick 3", or nothing when it rests. A bolt alone when only the usage went up.
function status(r, font, on, size = font + 4) {
  const a = r.a, out = [], count = (n, color) => n ? t(String(n), font, "semibold", { color, monospacedDigit: true }) : null;
  const first = a.top ? (a.anyCount && a.top === "working" ? 0 : a[a.top]) : a.done;
  if (PIXEL) out.push(tank(r, a.mood, size, on), count(first, inkOf(on)));
  else if (a.top) out.push(mark(r, a.top, font, on), count(first, inkOf(on)));
  if (a.done && (a.top || !PIXEL)) out.push(mark(r, "done", font, on), count(a.done, grayOf(on)));
  return HStack({ spacing: 4 }, out.filter(Boolean));
}
const num = (w, font, o = {}) => t(pct(w), font, "bold", { color: hot(w) ? RED : INK, monospacedDigit: true, id: "n" + font + pct(w) + stamp, transition: "scale", animation: { ...BOUNCY, value: stamp }, ...o });
const refresh = side => Button({ action: "refresh" }, Icon("arrow-clockwise", { label: "Refresh", font: 17, color: S.gray, width: 32, height: 32, frameAlign: side }));

widget = {
  layout: 2,
  initialState: { data: null, taps: 0, loads: 0 },
  refreshMinutes: 5,
  async load(ctx) {
    const r = await fetch(USAGE_URL);
    if (!r.ok) throw new Error("server " + r.status);
    const j = await r.json();
    if (!j || typeof j.services !== "object") throw new Error("bad data");
    const services = {};
    for (const d of SV) { const s = j.services[d.k]; if (s) services[d.k] = { ok: s.ok !== false, windows: Array.isArray(s.windows) ? s.windows.slice(0, 4) : [],
      activeAt: s.activeAt ?? null, sessions: (Array.isArray(s.sessions) ? s.sessions : []).slice(0, 12).map(x => ({ state: String(x?.state), at: x?.at })) }; }
    ctx.state.data = { at: Date.parse(j.at) || null, services };
    ctx.state.loads = ((ctx.state.loads ?? 0) + 1) % 1000;
  },
  // A new picture at each reset in the next day, so an emptied limit shows as Ready.
  timeline(ctx) {
    const at = [];
    for (const r of rowsOf(ctx)) { for (const w of r.list) if (w.at && w.at - ctx.now < DAY) at.push(w.at + 1000); for (const e of r.a.ends) at.push(e + 1000); }
    const got = ctx.state.data?.at; if (got) at.push(got + OLD + 1000);   // the Updated time turns red when the numbers are old
    const kept = [];
    for (const x of [...new Set(at)].sort((a, b) => a - b)) if (x > ctx.now) { if (kept.length && x - kept[kept.length - 1] < 5 * MIN) kept[kept.length - 1] = x; else kept.push(x); }
    return kept.slice(0, 12).map(x => ({ at: x, state: {} }));
  },
  actions: { async refresh(ctx) { ctx.state.taps = (ctx.state.taps ?? 0) + 1; await widget.load(ctx); } },
  // small and medium: the whole widget is the refresh button. large and extra large have their own button.
  render(ctx) {
    stamp = String(ctx.state.loads ?? 0); step = ctx.state.taps ?? 0;
    const f = ctx.family, base = { ...root, design: "rounded", align: "leading", spacing: 0 }, cw = ctx.width - 40;
    const rows = rowsOf(ctx), at = ctx.state.data?.at;
    if (!rows.some(r => r.s)) return ZStack({ ...base, align: "topTrailing" },
      VStack({ align: "center", spacing: 8, ...FULL },
        Icon("gauge", { font: f === "small" ? 34 : 40, style: "duotone", color: INK, fill: COLOUR ? "#D97757" : { color: INK, opacity: 0.3 }, label: "Usage" }),
        t("Waiting for your server", f === "small" ? 13 : 17, "semibold", { lineLimit: 2, textAlign: "center" }),
        f === "small" ? null : second("AI usage appears within a minute", 13)),
      f === "small" ? null : HStack({ margin: { trailing: -4, top: -4 } }, refresh("topTrailing")));

    // small: the 4 names with their weekly percent at the right edge, as in every size, each over its bar and its state.
    // All bars in small keep one length: every bar leaves room for the most marks that any row shows.
    const signs = (r, on) => PIXEL ? [tank(r, r.a.mood, 12, on), r.a.top && r.a.done ? mark(r, "done", 11, on) : null]
      : [r.a.top ? mark(r, r.a.top, 11, on) : null, r.a.done ? mark(r, "done", 11, on) : null];
    const room = PIXEL ? 12 + (rows.some(r => r.a.top && r.a.done) ? 15 : 0) : Math.max(0, ...rows.map(r => (r.a.top ? 1 : 0) + (r.a.done ? 1 : 0))) * 15;
    const tapToRefresh = inner => Button({ action: "refresh", style: "plain", maxWidth: "infinity", maxHeight: "infinity" }, inner);
    if (f === "small") return VStack({ ...base, padding: 0 }, tapToRefresh(VStack({ spacing: 0, ...FULL }, rows.map((r, i) => [i ? Spacer({ minLength: 0 }) : null,
      ((on, w = cw + 8 - 10) => VStack({ align: "leading", spacing: 2, maxWidth: "infinity", ...band(on, 5, 1) },
        HStack({ spacing: 4, width: w }, r.T({ font: 13, weight: "semibold", color: inkOf(on), lineLimit: 1 }), Spacer({ minLength: 0 }), num(r.week, 13, on ? { color: GROUND } : {})),
        HStack({ spacing: 0, width: w }, bar(r, r.week, w - (room ? room + 4 : 0), 8, on, true), Spacer({ minLength: 0 }),
          room ? HStack({ spacing: 3, width: room, frameAlign: "trailing" }, signs(r, on).filter(Boolean)) : null)))(r.a.top === "needs")]))));

    // medium: a 2 x 2 grid of equal tiles. Under each bar: the AI's state with its sessions, or its weekly reset when it rests.
    // Every small line in medium is the same 13 pt text, never shrunk: the reset shows as a clock icon and its time ("Fri 12:30 AM").
    if (f === "medium") {
      const tw = Math.floor((cw - 12) / 2), iw = tw - 12;
      const resetLine = (r, on) => resetAt(ctx, r.week, r.week?.used >= 100 ? RED : S.gray);
      const tile = (r, on = r.a.top === "needs") => VStack({ align: "leading", spacing: 4, width: tw, ...band(on, 6, 1) },
        HStack({ spacing: 4, width: iw }, r.T({ font: 15, weight: "semibold", color: inkOf(on), lineLimit: 1 }), Spacer({ minLength: 0 }), num(r.week, 15, { minScale: 0.85, ...(on ? { color: GROUND } : {}) })),
        bar(r, r.week, iw, 8, on, true),
        r.a.mood !== "idle" ? status(r, 13, on, 15) : HStack({ spacing: 4, width: iw }, PIXEL ? tank(r, "idle", 15, on) : null, resetLine(r, on), Spacer({ minLength: 0 })));
      // Under the tiles, centred across both columns so it belongs to neither AI: when the server last read the usage.
      return VStack(base, tapToRefresh(VStack({ spacing: 0, ...FULL },
        HStack({ spacing: 12, align: "top" }, tile(rows[0]), tile(rows[1])), Spacer({ minLength: 2 }),
        HStack({ spacing: 12, align: "top" }, tile(rows[2]), tile(rows[3])), Spacer({ minLength: 1 }),
        HStack({ spacing: 0, maxWidth: "infinity", frameAlign: "center" }, updated(ctx, at, 13)))));
    }

    const head = HStack({ spacing: 8, height: 32, margin: { trailing: -4 } },
      Text("Token Tank", { font: 17, weight: "semibold", color: INK, lineLimit: 1 }),
      Spacer({ minLength: 0 }), updated(ctx, at, 13), refresh("trailing"));

    // large: 4 equal rows. The bar is the weekly limit, the line under it adds the 5-hour one.
    if (f === "large") return VStack(base, head, Spacer({ minLength: 6 }),
      rows.map((r, i, _, on = r.a.top === "needs") => [i ? Spacer({ minLength: 6 }) : null, VStack({ align: "leading", spacing: 5, maxWidth: "infinity", ...band(on, 8, 3) },
        HStack({ spacing: 8 }, r.T({ font: 15, weight: "semibold", color: inkOf(on), lineLimit: 1 }), status(r, 13, on), Spacer({ minLength: 0 }), num(r.week, 15, on ? { color: GROUND } : {})),
        bar(r, r.week, cw - 16, 10, on),
        second(resets(ctx, r.week) + (r.five ? "  ·  5-hour " + pct(r.five) : ""), 13, { color: on ? grayOf(on) : r.week?.used >= 100 ? RED : S.gray }))]),
      Spacer({ minLength: 0 }));

    // extraLarge: every limit of every plan, each with its own bar and reset.
    const block = (r, on = r.a.top === "needs") => VStack({ align: "leading", spacing: 6, maxWidth: "infinity", ...band(on, 8, 5) },
      HStack({ spacing: 8 }, r.T({ font: 15, weight: "semibold", color: inkOf(on), lineLimit: 1 }), status(r, 13, on), Spacer({ minLength: 0 })),
      r.list.length ? r.list.map(w => VStack({ align: "leading", spacing: 4, maxWidth: "infinity" },
        ((c = on ? grayOf(on) : hot(w) ? RED : S.gray) => HStack({ spacing: 8 }, second(w.label, 13, { color: grayOf(on) }), Spacer({ minLength: 0 }),
          t(pct(w), 13, "regular", { color: c, monospacedDigit: true }), resetAt(ctx, w, c)))(),
        bar(r, w, cw - 16, 8, on))) : second(r.s ? "Can't read usage right now" : "No data yet", 13));
    return VStack(base, head, Spacer({ minLength: 12 }),
      rows.map((r, i) => [i ? Spacer({ minLength: 18 }) : null, block(r)]), Spacer({ minLength: 0 }));
  },
};
