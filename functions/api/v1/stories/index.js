// GET /api/v1/stories?topic=India&limit=20&offset=0 — the current stories, most widely covered first. Needs an API key.
import { ABOUT, answer, authorise, snapshot } from "../../../../lib/api.js";

export async function onRequestGet({ request, env }) {
  const auth = await authorise(request, env);
  if (auth.error) return auth.error;
  const data = await snapshot(request, env);
  if (!data) return answer({ error: "No data yet." }, 503);
  const q = new URL(request.url).searchParams;
  const limit = Math.min(50, Math.max(1, parseInt(q.get("limit") || "20", 10) || 20));
  const offset = Math.max(0, parseInt(q.get("offset") || "0", 10) || 0);
  const topic = (q.get("topic") || "").toLowerCase();
  const stories = topic ? data.stories.filter((s) => s.topic.toLowerCase() === topic) : data.stories;
  return answer({ ...ABOUT, updated: data.updated, window_hours: data.window_hours, total: stories.length, offset, limit,
                  stories: stories.slice(offset, offset + limit) }, 200, auth.limits);
}
