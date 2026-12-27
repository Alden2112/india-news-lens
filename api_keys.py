"""Issue, list and withdraw keys for the data API (/api.html).

    python api_keys.py add "Name or organisation" "how to reach them" [--per-hour 100]
    python api_keys.py list
    python api_keys.py revoke ID

Needs ADMIN_TOKEN (the same value as the secret in the Cloudflare Pages project), in .env or the environment.
Without one it uses REVIEW_TOKEN, as the site does. A new key is printed once: send it to the person privately.
Only a hash of it is stored.
"""
import argparse
import sys

import requests

from review_votes import SITE, token


def admin_token():
    """ADMIN_TOKEN, or REVIEW_TOKEN when it isn't set, from the environment or .env."""
    return token("ADMIN_TOKEN") or token("REVIEW_TOKEN")


def call(method, body=None):
    secret = admin_token()
    if not secret:
        sys.exit("Set ADMIN_TOKEN (or REVIEW_TOKEN) in .env first.")
    r = requests.request(method, f"{SITE}/api/admin/keys", json=body, timeout=30, headers={"Authorization": f"Bearer {secret}"})
    if not r.ok:
        sys.exit(f"{r.status_code}: {r.text[:200]}")
    return r.json()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("contact")
    add.add_argument("--per-hour", type=int, default=100)
    sub.add_parser("list")
    rev = sub.add_parser("revoke")
    rev.add_argument("id", type=int)
    a = ap.parse_args()
    if a.cmd == "add":
        r = call("POST", {"action": "create", "name": a.name, "contact": a.contact, "per_hour": a.per_hour})
        print(f"Key {r['id']} for {a.name}, {r['per_hour']} requests an hour:\n\n    {r['key']}\n\n{r['note']}")
    elif a.cmd == "list":
        for k in call("GET"):
            state = f"withdrawn {k['revoked'][:10]}" if k["revoked"] else f"last used {(k['last_used'] or 'never')[:16]}"
            print(f"{k['id']:>3}  {k['name'][:40]:40}  {k['per_hour']:>4}/h  {k['requests_24h']:>5} in 24h  {state}")
    else:
        print("Withdrawn." if call("POST", {"action": "revoke", "id": a.id})["revoked"] else "No active key with that id.")
