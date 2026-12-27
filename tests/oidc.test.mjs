// Run with: node --test tests/oidc.test.mjs   (pytest does not collect this file)
import assert from "node:assert/strict";
import { test } from "node:test";
import { ISSUER, fromWorkflow, githubClaims } from "../lib/oidc.js";

const SOURCE = { audience: "india-news-lens-labels", repo: "Alden2112/india-news-lens", repoId: "1501006687", workflow: "site.yml" };
const NOW = 1_800_000_000;
const b64 = (data) => Buffer.from(data).toString("base64url");
const pair = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["sign", "verify"]);
const KEYS = [{ ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1", use: "sig", x5t: "ignored" }];
const GOOD = {
  iss: ISSUER, aud: SOURCE.audience, repository: SOURCE.repo, repository_id: SOURCE.repoId, ref: "refs/heads/main",
  workflow_ref: "Alden2112/india-news-lens/.github/workflows/site.yml@refs/heads/main", exp: NOW + 300, nbf: NOW - 10,
};

async function sign(claims, head = { alg: "RS256", kid: "k1", typ: "JWT" }) {
  const body = b64(JSON.stringify(head)) + "." + b64(JSON.stringify(claims));
  return body + "." + b64(new Uint8Array(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", pair.privateKey, new TextEncoder().encode(body))));
}

test("a token GitHub signed for the site workflow on main is accepted", async () => {
  const claims = await githubClaims(await sign(GOOD), KEYS, NOW);
  assert.equal(claims.repository, SOURCE.repo);
  assert.ok(fromWorkflow(claims, SOURCE));
});

test("tampered, unsigned, expired or foreign tokens are refused", async () => {
  const good = await sign(GOOD);
  const [h, , s] = good.split(".");
  assert.equal(await githubClaims(h + "." + b64(JSON.stringify({ ...GOOD, repository: "evil/repo" })) + "." + s, KEYS, NOW), null);
  assert.equal(await githubClaims(good, KEYS, NOW + 301), null);
  assert.equal(await githubClaims(await sign({ ...GOOD, iss: "https://example.com" }), KEYS, NOW), null);
  assert.equal(await githubClaims(await sign(GOOD, { alg: "none", kid: "k1" }), KEYS, NOW), null);
  assert.equal(await githubClaims(await sign(GOOD, { alg: "RS256", kid: "other" }), KEYS, NOW), null);
  assert.equal(await githubClaims(good.split(".").slice(0, 2).join(".") + ".", KEYS, NOW), null);
  assert.equal(await githubClaims("not a token", KEYS, NOW), null);
});

test("only this repository's site workflow on main may write", () => {
  assert.ok(fromWorkflow({ ...GOOD, aud: [SOURCE.audience] }, SOURCE));
  for (const change of [{ aud: "other" }, { repository: "someone/india-news-lens" }, { repository_id: "1" }, { ref: "refs/heads/feature" },
    { workflow_ref: "Alden2112/india-news-lens/.github/workflows/other.yml@refs/heads/main" }]) {
    assert.equal(fromWorkflow({ ...GOOD, ...change }, SOURCE), false, JSON.stringify(change));
  }
});
