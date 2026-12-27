// /api/admin/keys — the site owner issues, lists and withdraws API keys (see api_keys.py).
// Needs the ADMIN_TOKEN secret (REVIEW_TOKEN when ADMIN_TOKEN isn't set) as "Authorization: Bearer <token>".
// A new key is shown once; only its hash is stored.
import { reply, sameSecret } from "../../../lib/votes.js";
import { ensureApiSchema, newKey, sha256hex } from "../../../lib/api.js";

async function refuse(request, env) {
  const admin = env.ADMIN_TOKEN || env.REVIEW_TOKEN;
  if (!env.DB || !admin) return reply({ error: "Not set up." }, 503);
  if (!(await sameSecret(request.headers.get("Authorization") || "", `Bearer ${admin}`))) return reply({ error: "Not allowed." }, 401);
  await ensureApiSchema(env.DB);
  return null;
}

export async function onRequestGet({ request, env }) {
  const no = await refuse(request, env);
  if (no) return no;
  const since = new Date(Date.now() - 864e5).toISOString().slice(0, 13);
  const { results } = await env.DB.prepare(
    `SELECT k.id, k.name, k.contact, k.per_hour, k.created, k.revoked, k.last_used, COALESCE(SUM(u.n), 0) AS requests_24h
     FROM api_keys k LEFT JOIN api_use u ON u.key_id = k.id AND u.hour >= ? GROUP BY k.id ORDER BY k.id`,
  ).bind(since).all();
  return reply(results);
}

export async function onRequestPost({ request, env }) {
  const no = await refuse(request, env);
  if (no) return no;
  let b;
  try { b = await request.json(); } catch { return reply({ error: "Bad request." }, 400); }
  if (b?.action === "revoke") {
    const r = await env.DB.prepare("UPDATE api_keys SET revoked = ? WHERE id = ? AND revoked IS NULL").bind(new Date().toISOString(), Number(b.id)).run();
    return reply({ revoked: r.meta.changes === 1 });
  }
  if (b?.action === "create") {
    const name = typeof b.name === "string" ? b.name.trim() : "";
    if (!name || name.length > 100) return reply({ error: "Give a name of up to 100 characters." }, 400);
    const perHour = Math.min(1000, Math.max(1, Number(b.per_hour) || 100));
    const key = newKey();
    const id = await env.DB.prepare("INSERT INTO api_keys (name, contact, hash, per_hour, created) VALUES (?, ?, ?, ?, ?) RETURNING id")
      .bind(name, String(b.contact || "").slice(0, 200), await sha256hex(key), perHour, new Date().toISOString()).first("id");
    return reply({ id, key, per_hour: perHour, note: "Shown once. Only a hash of the key is stored." });
  }
  return reply({ error: "Unknown action." }, 400);
}
