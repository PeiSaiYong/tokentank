// Token Tank Worker
// POST /push        the collector on your computer or server sends the latest usage here (header X-Push-Key)
// POST /event       a hook in an AI tool says a session is working, needs you, done or ended (same key)
// GET  /usage.json  the widget and the live page read the latest usage and session states here
// GET  /            a live page that refreshes every few seconds
//
// The first key that pushes is remembered (only its SHA-256 hash is stored).
// After that, only that key can push or send events. See docs/SETUP.md to reset it.

import PAGE from "./page.html";

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-allow-headers": "content-type, x-push-key",
};
const AIS = ["antigravity", "chatgpt", "claude", "grok"];
const MIN = 60000;
// How long each state counts after its last event. Needs you waits longest, because you may be away.
const LIFE = { needs: 60 * MIN, working: 10 * MIN, done: 10 * MIN };

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store", ...CORS },
  });
}

async function sha256(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, "0")).join("");
}

async function get(env, key) {
  const row = await env.DB.prepare("SELECT v FROM kv WHERE k = ?").bind(key).first();
  return row ? row.v : null;
}

async function put(env, key, value) {
  await env.DB.prepare("INSERT INTO kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(key, value).run();
}

// true when the key matches the stored hash. The first push (never an event) stores it.
async function allowed(env, request, mayRegister) {
  const key = request.headers.get("x-push-key") || "";
  if (key.length < 32) return false;
  const hash = await sha256(key);
  if (mayRegister && !(await get(env, "keyhash"))) {
    await env.DB.prepare("INSERT OR IGNORE INTO kv (k, v) VALUES (?, ?)").bind("keyhash", hash).run();
  }
  return (await get(env, "keyhash")) === hash;
}

// An AI counts as in use when any of its limits went up since the last reading.
// This catches use on a phone, a website or a desktop app, where no hook can report.
function markActivity(body, previous, now) {
  for (const [name, service] of Object.entries(body.services)) {
    if (!service || typeof service !== "object") continue;
    const before = previous?.services?.[name];
    const used = {};
    for (const w of Array.isArray(before?.windows) ? before.windows : []) {
      if (w && w.label != null && isFinite(+w.used)) used[w.label] = +w.used;
    }
    const rose = (Array.isArray(service.windows) ? service.windows : [])
      .some(w => w && w.label in used && isFinite(+w.used) && +w.used > used[w.label] + 0.001);
    service.activeAt = rose ? now : before?.activeAt ?? null;
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS });

    if (url.pathname === "/push" && request.method === "POST") {
      if (!(await allowed(env, request, true))) return json({ error: "wrong key" }, 403);
      const text = await request.text();
      if (text.length > 20000) return json({ error: "too big" }, 413);
      let body;
      try { body = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
      if (!body || typeof body !== "object" || !body.services || typeof body.services !== "object") {
        return json({ error: "bad shape" }, 400);
      }
      body.receivedAt = new Date().toISOString();
      if (!body.at) body.at = body.receivedAt;
      const previous = await get(env, "latest");
      markActivity(body, previous ? JSON.parse(previous) : null, body.receivedAt);
      await put(env, "latest", JSON.stringify(body));
      return json({ ok: true });
    }

    // One row per session, so events from many sessions at once never overwrite each other.
    // The hook sends only the AI's name, a scrambled session number and the state: never chat text.
    if (url.pathname === "/event" && request.method === "POST") {
      if (!(await allowed(env, request, false))) return json({ error: "wrong key" }, 403);
      const text = await request.text();
      if (text.length > 2000) return json({ error: "too big" }, 413);
      let e;
      try { e = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
      const ok = e && AIS.includes(e.ai) && /^[a-f0-9]{8,64}$/.test(String(e.session)) && ["working", "needs", "done", "end"].includes(e.state);
      if (!ok) return json({ error: "bad shape" }, 400);
      const key = "s:" + e.ai + ":" + e.session;
      if (e.state === "end") await env.DB.prepare("DELETE FROM kv WHERE k = ?").bind(key).run();
      else await put(env, key, JSON.stringify({ state: e.state, at: new Date().toISOString() }));
      return json({ ok: true });
    }

    if (url.pathname === "/usage.json") {
      const latest = await get(env, "latest");
      const data = latest ? JSON.parse(latest) : { at: null, services: {} };
      const now = Date.now();
      // Sessions not heard from in 2 hours are gone for good.
      await env.DB.prepare("DELETE FROM kv WHERE k LIKE 's:%' AND json_extract(v, '$.at') < ?")
        .bind(new Date(now - 120 * MIN).toISOString()).run();
      const { results } = await env.DB.prepare("SELECT k, v FROM kv WHERE k LIKE 's:%'").all();
      for (const row of results || []) {
        const ai = row.k.split(":")[1];
        let s;
        try { s = JSON.parse(row.v); } catch { continue; }
        if (!AIS.includes(ai) || !LIFE[s.state] || now - Date.parse(s.at) >= LIFE[s.state]) continue;
        const service = (data.services[ai] ||= { ok: true, windows: [] });
        (service.sessions ||= []).push({ state: s.state, at: s.at });
      }
      data.serverNow = new Date(now).toISOString();
      return json(data);
    }

    if (url.pathname === "/" || url.pathname === "/index.html") {
      return new Response(PAGE, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
    }

    return json({ error: "not found" }, 404);
  },
};
