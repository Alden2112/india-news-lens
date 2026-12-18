// A timer for the news page. GitHub's own schedule skips runs when it is busy, so Cloudflare
// starts the "Update the page" workflow instead. This Worker has no web address: it only runs on its schedule.
//
// It needs one secret, GITHUB_TOKEN: a fine-grained GitHub token for this repository only,
// with Actions: Read and write and nothing else. See README.md in this folder.

const REPO = "Alden2112/india-news-lens";
const WORKFLOW = "site.yml";

export default {
  async scheduled(event, env) {
    const resp = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "india-news-lens-timer",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    if (resp.status !== 204) {
      // Failing here marks the run as an error in Cloudflare's dashboard (Workers > india-news-lens-timer > Logs).
      throw new Error(`GitHub refused to start the update: ${resp.status} ${(await resp.text()).slice(0, 200)}`);
    }
  },
};
