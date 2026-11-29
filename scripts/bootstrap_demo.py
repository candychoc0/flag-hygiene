#!/usr/bin/env python3
"""Fill a fresh self-hosted Flagsmith with demo data, using only its REST API.

Creates: an admin user (or logs in), an organisation, an Organisation API key,
a project "hygiene-demo" with Development + Production, and three flags:
    new_checkout   ON in both environments   (-> "fully rolled out")
    dark_mode      OFF                       (used in code, fine)
    legacy_banner  OFF                       (-> "not used in code")

Prints FLAGSMITH_API_KEY and FLAGSMITH_PROJECT_ID (also written to $GITHUB_ENV in CI).

    python3 scripts/bootstrap_demo.py --api-url http://localhost:8000
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request


def call(base, method, path, body=None, auth=None):
    req = urllib.request.Request(
        f"{base}/api/v1/{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": auth} if auth else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {e.read().decode()[:300]}") from e


def wait_until_up(base, seconds=180):
    for _ in range(seconds // 3):
        try:
            urllib.request.urlopen(f"{base}/api/v1/", timeout=5)
            return
        except urllib.error.HTTPError:
            return  # it answers, even if with 4xx
        except Exception:
            time.sleep(3)
    sys.exit(f"Flagsmith did not start at {base}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--api-url", default="http://localhost:8000")
    p.add_argument("--email", default="admin@example.com")
    p.add_argument("--password", default="Demo-Passw0rd!")
    a = p.parse_args()
    base = a.api_url.rstrip("/").removesuffix("/api/v1")

    wait_until_up(base)
    try:
        token = call(base, "POST", "auth/users/", {
            "email": a.email, "password": a.password, "re_password": a.password,
            "first_name": "Demo", "last_name": "Admin"})["key"]
    except RuntimeError:
        token = call(base, "POST", "auth/login/", {"email": a.email, "password": a.password})["key"]
    user = f"Token {token}"

    org = call(base, "POST", "organisations/", {"name": "flag-hygiene demo"}, user)
    key = call(base, "POST", f"organisations/{org['id']}/master-api-keys/",
               {"name": "flag-hygiene", "is_admin": True}, user)["key"]
    auth = f"Api-Key {key}"

    project = call(base, "POST", "projects/", {"name": "hygiene-demo", "organisation": org["id"]}, auth)
    envs = [call(base, "POST", "environments/", {"name": n, "project": project["id"]}, auth)
            for n in ("Development", "Production")]
    features = {n: call(base, "POST", f"projects/{project['id']}/features/", {"name": n}, auth)
                for n in ("new_checkout", "dark_mode", "legacy_banner")}

    # Turn new_checkout ON in every environment
    for env in envs:
        states = call(base, "GET", f"features/featurestates/?environment={env['id']}", auth=auth)["results"]
        for fs in states:
            if fs["feature"] == features["new_checkout"]["id"] and not fs["identity"] and not fs["feature_segment"]:
                call(base, "PATCH", f"features/featurestates/{fs['id']}/",
                     {"enabled": True, "feature": fs["feature"], "environment": env["id"]}, auth)

    lines = [f"FLAGSMITH_API_URL={base}", f"FLAGSMITH_API_KEY={key}", f"FLAGSMITH_PROJECT_ID={project['id']}"]
    if os.environ.get("GITHUB_ENV"):
        print(f"::add-mask::{key}")  # hide the key in CI logs
        with open(os.environ["GITHUB_ENV"], "a") as fh:
            fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
