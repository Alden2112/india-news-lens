// GET /api/v1/stories/{id} — one story from the current snapshot. Ids last until the next update. Needs an API key.
import { ABOUT, answer, authorise, snapshot } from "../../../../lib/api.js";

export async function onRequestGet({ request, env, params }) {
  const auth = await authorise(request, env);
  if (auth.error) return auth.error;
  const data = await snapshot(request, env);
  if (!data) return answer({ error: "No data yet." }, 503);
  const story = data.stories.find((s) => s.id === params.id);
  if (!story) return answer({ error: "No story with that id in the current snapshot." }, 404, auth.limits);
  return answer({ ...ABOUT, updated: data.updated, story }, 200, auth.limits);
}
