// Shared by the vote and summary endpoints (functions/api/). Votes live in a Cloudflare D1 database bound as DB.
// No account, no cookie and no IP address is stored: only a daily code made from the connection, to stop repeat votes.

export const LABELS = ["favourable", "critical", "neutral"];
export const VOICES = ["outlet", "quoted", "none"];

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS votes (id INTEGER PRIMARY KEY, day TEXT NOT NULL, at TEXT NOT NULL, visitor TEXT NOT NULL,
     h TEXT NOT NULL, label TEXT NOT NULL, voice TEXT NOT NULL, model TEXT, codebook TEXT, vote TEXT NOT NULL, should TEXT,
     UNIQUE (visitor, h, day))`,
  "CREATE INDEX IF NOT EXISTS votes_h ON votes (h)",
  "CREATE INDEX IF NOT EXISTS votes_visitor ON votes (visitor, at)",
];
let ready = false;

export async function ensureSchema(db) {
  if (!ready) {
    await db.batch(SCHEMA.map((sql) => db.prepare(sql)));
    ready = true;
  }
}

export function reply(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store", "x-content-type-options": "nosniff" },
  });
}

const enc = new TextEncoder();

export async function hmacHex(secret, text) {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(text)));
  return [...sig].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

// Compare two strings without leaking how much of them matched.
export async function sameSecret(a, b) {
  const [x, y] = await Promise.all([a, b].map((s) => crypto.subtle.digest("SHA-256", enc.encode(s))));
  return crypto.subtle.timingSafeEqual(x, y);
}
