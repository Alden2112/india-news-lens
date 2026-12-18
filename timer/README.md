# Timer

GitHub's scheduled runs are often late or skipped when GitHub is busy. This Cloudflare Worker starts the
"Update the page" workflow every three hours instead. It has no web address and does nothing else.
GitHub's own schedule stays on once a day as a fallback.

To set it up for your own copy:

1. Change `REPO` in `worker.js` if your repository has another name.
2. Create a fine-grained GitHub token: **Settings > Developer settings > Fine-grained tokens**, repository access
   **Only select repositories** (this one), permission **Actions: Read and write**, nothing else.
3. Deploy it with a Cloudflare token that can edit Workers, then store the GitHub token as its secret:

       cd timer
       npx wrangler@4 deploy
       npx wrangler@4 secret put GITHUB_TOKEN

To check it, look for runs started by "workflow_dispatch" in the repository's **Actions** tab every three hours.
When the GitHub token expires, the runs stop and the page says how old it is; make a new token and repeat the last command.
