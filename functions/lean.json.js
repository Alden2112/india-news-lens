// The old public label file. Cloudflare can keep serving a removed file from earlier deploys for days,
// so this answers 404 at its address straight away. The labels now live under /private/ for the site's own functions.
export function onRequest() {
  return new Response("Not found", { status: 404, headers: { "x-robots-tag": "noindex", "cache-control": "no-store" } });
}
