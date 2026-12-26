// GET /api/v1/outlets — the outlets we read, their type, and which couldn't be read this time. Needs an API key.
import { ABOUT, answer, authorise, snapshot } from "../../../lib/api.js";

export async function onRequestGet({ request, env }) {
  const auth = await authorise(request, env);
  if (auth.error) return auth.error;
  const data = await snapshot(request, env);
  if (!data) return answer({ error: "No data yet." }, 503);
  return answer({ ...ABOUT, updated: data.updated, outlets: data.outlets }, 200, auth.limits);
}
