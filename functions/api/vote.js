// POST /api/vote: a reader agrees or disagrees with a headline's experimental lean label.
// Needs the D1 binding DB and the secret VOTE_SALT, set in the Cloudflare Pages project's settings.
import { LABELS, VOICES, ensureSchema, hmacHex, network, reply } from "../../lib/votes.js";

const SITES = ["newslens.aldenv.online", "india-news-lens.pages.dev", "localhost", "127.0.0.1"];
const PER_HOUR = 60;


export async function onRequestPost({ request, env }) {
  const missing = ["DB", "VOTE_SALT"].filter((name) => !env[name]);   // names only, never values
  if (missing.length) return reply({ error: "Voting isn't set up yet.", missing }, 503);

  // Only the page itself may send votes (stops other websites from voting through their readers' browsers).
  let host = "";
  try { host = new URL(request.headers.get("Origin") || "").hostname; } catch {}
  if (!SITES.includes(host) && !host.endsWith(".india-news-lens.pages.dev")) return reply({ error: "Wrong origin." }, 403);

  let b;
  try { b = await request.json(); } catch { return reply({ error: "Bad request." }, 400); }
  const ok = b && typeof b.h === "string" && /^[0-9a-f]{16}$/.test(b.h) && LABELS.includes(b.label) && VOICES.includes(b.voice)
    && (b.vote === "agree" ? b.should == null : b.vote === "disagree" && (b.should == null || LABELS.includes(b.should)))
    && b.should !== b.label;
  if (!ok) return reply({ error: "Bad request." }, 400);

  // The vote must be about the label the page shows right now.
  const page = await env.ASSETS.fetch(new URL("/private/lean.json", request.url));
  const shown = page.ok ? (await page.json())[b.h] : null;
  if (!shown || shown.label !== b.label || shown.voice !== b.voice) return reply({ error: "This label has changed." }, 409);

  const now = new Date();
  const day = now.toISOString().slice(0, 10);
  const visitor = await hmacHex(env.VOTE_SALT, `${day}|${network(request.headers.get("CF-Connecting-IP") || "")}`);
  await ensureSchema(env.DB);
  const recent = await env.DB.prepare("SELECT COUNT(*) AS n FROM votes WHERE visitor = ? AND at > ?")
    .bind(visitor, new Date(now.getTime() - 3600e3).toISOString()).first("n");
  if (recent >= PER_HOUR) return reply({ error: "Too many votes." }, 429);

  await env.DB.prepare(
    "INSERT OR IGNORE INTO votes (day, at, visitor, h, label, voice, model, codebook, vote, should) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
  ).bind(day, now.toISOString(), visitor, b.h, b.label, b.voice, shown.model, shown.codebook, b.vote, b.should ?? null).run();
  if (Math.random() < 0.05) {   // codes are only needed to stop repeat votes: erase them after two days
    await env.DB.prepare("UPDATE votes SET visitor = '' WHERE visitor <> '' AND day < ?").bind(new Date(now.getTime() - 2 * 864e5).toISOString().slice(0, 10)).run();
  }
  return reply({ ok: true });
}
