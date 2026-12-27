// Checks a GitHub Actions OIDC token, so a workflow can prove which repository, branch and workflow it runs from
// without a stored secret. Used by functions/api/admin/labels.js; tested by node --test tests/oidc.test.mjs.

export const ISSUER = "https://token.actions.githubusercontent.com";

const bytes = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const json = (s) => JSON.parse(new TextDecoder().decode(bytes(s)));

// The token's claims if GitHub signed it (keys: GitHub's published JWKS) and it is in date; otherwise null.
export async function githubClaims(jwt, keys, now = Date.now() / 1000) {
  try {
    const [h, p, sig, extra] = jwt.split(".");
    if (!sig || extra !== undefined) return null;
    const head = json(h), claims = json(p);
    const jwk = head.alg === "RS256" && keys.find((k) => k.kid === head.kid && k.kty === "RSA");
    if (!jwk) return null;
    const key = await crypto.subtle.importKey("jwk", { kty: "RSA", n: jwk.n, e: jwk.e, alg: "RS256", ext: true },
      { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, bytes(sig), new TextEncoder().encode(h + "." + p)))) return null;
    if (claims.iss !== ISSUER || !(claims.exp > now) || (claims.nbf ?? 0) > now + 60) return null;
    return claims;
  } catch {
    return null;
  }
}

// True when the claims say: this audience, this repository (by id too, so a re-created namesake fails), this workflow on main.
export function fromWorkflow(claims, { audience, repo, repoId, workflow }) {
  return [].concat(claims.aud).includes(audience) && claims.repository === repo && String(claims.repository_id) === String(repoId)
    && claims.ref === "refs/heads/main" && claims.workflow_ref === `${repo}/.github/workflows/${workflow}@refs/heads/main`;
}

export async function githubKeys() {
  const r = await fetch(`${ISSUER}/.well-known/jwks`, { cf: { cacheTtl: 3600 } });
  return r.ok ? (await r.json()).keys || [] : [];
}
