// /api/admin/labels — a private copy of the AI lean labels (data/lean.jsonl, gzipped), so a lost GitHub Actions cache
// doesn't mean paying to label the same headlines again. labels_backup.py saves it after a labelling run and restores it
// when the cache comes back without it. It is one row in the D1 database bound as DB and is never shown to the public.
//
// Allowed: the "Update the page" workflow on main, proven by a GitHub OIDC token (nothing to store), or the site owner
// with "Authorization: Bearer <ADMIN_TOKEN>" (REVIEW_TOKEN when ADMIN_TOKEN isn't set).
import { reply, sameSecret } from "../../../lib/votes.js";
import { fromWorkflow, githubClaims, githubKeys } from "../../../lib/oidc.js";

const SOURCE = { audience: "india-news-lens-labels", repo: "Alden2112/india-news-lens", repoId: "1501006687", workflow: "site.yml" };  // change for your own copy
const MAX_BYTES = 1900000;   // D1 keeps at most 2 MB in one row
const SCHEMA = "CREATE TABLE IF NOT EXISTS label_backup (id INTEGER PRIMARY KEY CHECK (id = 1), body BLOB NOT NULL, bytes INTEGER NOT NULL, saved TEXT NOT NULL)";

async function refuse(request, env) {
  if (!env.DB) return reply({ error: "Not set up." }, 503);
  const auth = request.headers.get("Authorization") || "", admin = env.ADMIN_TOKEN || env.REVIEW_TOKEN;
  let ok = !!admin && (await sameSecret(auth, `Bearer ${admin}`));
  if (!ok && auth.startsWith("Bearer ey")) {
    const claims = await githubClaims(auth.slice(7), await githubKeys());
    ok = !!claims && fromWorkflow(claims, SOURCE);
  }
  if (!ok) return reply({ error: "Not allowed." }, 401);
  await env.DB.prepare(SCHEMA).run();
  return null;
}

export async function onRequestGet({ request, env }) {
  const no = await refuse(request, env);
  if (no) return no;
  const row = await env.DB.prepare("SELECT body, saved FROM label_backup WHERE id = 1").first();
  if (!row) return reply({ error: "No labels saved yet." }, 404);
  return new Response(new Uint8Array(row.body), {
    headers: { "content-type": "application/gzip", "cache-control": "no-store", "x-content-type-options": "nosniff", "x-saved": row.saved },
  });
}

export async function onRequestPut({ request, env }) {
  const no = await refuse(request, env);
  if (no) return no;
  const body = new Uint8Array(await request.arrayBuffer());
  if (body.length < 18 || body[0] !== 0x1f || body[1] !== 0x8b) return reply({ error: "Send the labels gzipped." }, 400);
  if (body.length > MAX_BYTES) return reply({ error: "Too large." }, 413);
  const saved = new Date().toISOString();
  await env.DB.prepare(
    "INSERT INTO label_backup (id, body, bytes, saved) VALUES (1, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET body = excluded.body, bytes = excluded.bytes, saved = excluded.saved",
  ).bind(body.buffer, body.length, saved).run();
  return reply({ saved, bytes: body.length });
}
