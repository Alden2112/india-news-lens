// Files under /private/ (the label and API data) are read by the site's own functions through env.ASSETS.
// The public gets 404, so there is no single file to download everything from.
export function onRequest() {
  return new Response("Not found", { status: 404, headers: { "x-robots-tag": "noindex", "cache-control": "no-store" } });
}
