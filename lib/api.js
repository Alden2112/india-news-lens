// Shared by the data API (functions/api/v1/) and its key admin (functions/api/admin/keys.js).
// Keys are approved by hand, stored only as SHA-256 hashes, and limited per hour. The API serves just the current
// snapshot from /private/api.json, which the public can't fetch directly (functions/private/ answers 404).

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS api_keys (id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT, hash TEXT NOT NULL UNIQUE,
     per_hour INTEGER NOT NULL DEFAULT 100, created TEXT NOT NULL, revoked TEXT, last_used TEXT)`,
  "CREATE TABLE IF NOT EXISTS api_use (key_id INTEGER NOT NULL, hour TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (key_id, hour))",
];
let ready = false;
const KEY = /^inl_[0-9a-f]{48}$/;
const enc = new TextEncoder();
const SITE = "https://newslens.aldenv.online";

export const ABOUT = {
  source: "India News Lens, https://newslens.aldenv.online/",
  note: "Headlines belong to their publishers: link each one to its original article. Lean labels are experimental AI output and can be wrong.",
  terms: "https://newslens.aldenv.online/api#terms",
};

export async function ensureApiSchema(db) {
  if (!ready) {
    await db.batch(SCHEMA.map((sql) => db.prepare(sql)));
    ready = true;
  }
}

export async function sha256hex(text) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(text)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function newKey() {
  return "inl_" + [...crypto.getRandomValues(new Uint8Array(24))].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function answer(body, status = 200, extra = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8", "x-robots-tag": "noindex, nofollow", "x-content-type-options": "nosniff",
      "access-control-allow-origin": SITE,   // keys belong on servers: other websites' pages can't read answers
      "cache-control": status === 200 ? "private, max-age=300" : "no-store", ...extra,
    },
  });
}

// Returns {limits} for a good key, or {error: Response}.
export async function authorise(request, env) {
  if (!env.DB) return { error: answer({ error: "The API isn't set up yet." }, 503) };
  const auth = request.headers.get("Authorization") || "";
  const key = (auth.startsWith("Bearer ") ? auth.slice(7) : request.headers.get("X-API-Key") || "").trim();
  if (!KEY.test(key)) return { error: answer({ error: "Missing or malformed API key. See " + ABOUT.terms.replace("#terms", "") }, 401) };
  await ensureApiSchema(env.DB);
  const row = await env.DB.prepare("SELECT id, per_hour FROM api_keys WHERE hash = ? AND revoked IS NULL").bind(await sha256hex(key)).first();
  if (!row) return { error: answer({ error: "Unknown or withdrawn API key." }, 401) };

  const now = new Date();
  const used = await env.DB.prepare(
    "INSERT INTO api_use (key_id, hour, n) VALUES (?, ?, 1) ON CONFLICT (key_id, hour) DO UPDATE SET n = n + 1 RETURNING n",
  ).bind(row.id, now.toISOString().slice(0, 13)).first("n");
  const limits = { "x-ratelimit-limit": String(row.per_hour), "x-ratelimit-remaining": String(Math.max(0, row.per_hour - used)) };
  if (used > row.per_hour) {
    const wait = 3600 - (now.getUTCMinutes() * 60 + now.getUTCSeconds());
    return { error: answer({ error: "Over this key's hourly limit." }, 429, { ...limits, "retry-after": String(wait) }) };
  }
  const writes = [];
  if (used === 1) writes.push(env.DB.prepare("UPDATE api_keys SET last_used = ? WHERE id = ?").bind(now.toISOString(), row.id));   // once an hour, to spare D1's daily write allowance
  if (Math.random() < 0.02) {   // now and then, forget hourly counts older than a week
    writes.push(env.DB.prepare("DELETE FROM api_use WHERE hour < ?").bind(new Date(now.getTime() - 7 * 864e5).toISOString().slice(0, 13)));
  }
  if (writes.length) await env.DB.batch(writes);
  return { limits };
}

export async function snapshot(request, env) {
  const r = await env.ASSETS.fetch(new URL("/private/api.json", request.url));
  return r.ok ? r.json() : null;
}
