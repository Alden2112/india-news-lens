// GET /api/summary: vote totals per headline label, for the manual review (review_votes.py).
// Needs the secret REVIEW_TOKEN; send it as "Authorization: Bearer <token>". Returns no visitor codes.
import { ensureSchema, reply, sameSecret } from "../../lib/votes.js";

export async function onRequestGet({ request, env }) {
  const missing = ["DB", "REVIEW_TOKEN"].filter((name) => !env[name]);   // names only, never values
  if (missing.length) return reply({ error: "Not set up.", missing }, 503);
  if (!(await sameSecret(request.headers.get("Authorization") || "", `Bearer ${env.REVIEW_TOKEN}`))) {
    return reply({ error: "Not allowed." }, 401);
  }
  await ensureSchema(env.DB);
  const { results } = await env.DB.prepare(
    `SELECT h, label, voice, model, codebook, COUNT(*) AS votes, SUM(vote = 'agree') AS agree, SUM(vote = 'disagree') AS disagree,
            SUM(should = 'favourable') AS to_favourable, SUM(should = 'critical') AS to_critical, SUM(should = 'neutral') AS to_neutral,
            MIN(day) AS first_day, MAX(day) AS last_day
     FROM votes GROUP BY h, label, voice, model, codebook ORDER BY disagree DESC, votes DESC LIMIT 5000`,
  ).all();
  const page = await env.ASSETS.fetch(new URL("/private/lean.json", request.url));
  const shown = page.ok ? await page.json() : {};
  return reply(results.map((r) => ({ ...r, title: shown[r.h]?.title ?? null, outlet: shown[r.h]?.outlet ?? null })));
}
