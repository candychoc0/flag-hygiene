# 🚩 flag-hygiene

**Stale-flag detection and flag-debt checks for _open-source, self-hosted_ Flagsmith — as a CLI and a GitHub Action.**

Feature flags are meant to be temporary. In practice they pile up: flags that are ON everywhere (the old code path is now dead), flags nobody uses any more, and — worst of all — flags used in code that don't exist in Flagsmith (a typo means the SDK silently returns *off*).

Flagsmith's own Stale Flag Detection is part of the paid Scale-up / Enterprise plans. **flag-hygiene** brings these checks to anyone running Flagsmith themselves, and adds what a tag in a dashboard can't do: it reads *your code*, compares it with *your Flagsmith project*, and blocks the pull request when something is wrong.

```
Flag hygiene report
  3 flags in Flagsmith, 3 flag names found in code
  Health score: 71/100   1 error(s), 2 warning(s), 0 info

🔴 Used in code but missing in Flagsmith
   → The SDK silently returns the default (off). Create the flag or fix the typo.
   • beta_search: No flag with this name exists.  [shop.py:20]

🟡 Fully rolled out (ON in every environment)
   → Remove the flag check and the old code path, then delete the flag.
   • new_checkout: ON in: Development, Production.  [shop.py:11]

🟡 In Flagsmith but not used in code
   → Dead configuration. Delete or archive the flag in Flagsmith.
   • legacy_banner: No reference found in the scanned code.
```

## What it checks

| Severity | Check | Why it matters |
|---|---|---|
| 🔴 error | **Missing**: used in code, absent (or archived) in Flagsmith | Typos and deleted flags fail silently — the feature is just *off* |
| 🟡 warning | **Fully rolled out**: ON in every environment, no segment overrides | The `else` branch is dead code — remove the flag |
| 🟡 warning | **Unused**: in Flagsmith, never referenced in code | Dead configuration that confuses everyone |
| 🔵 info | **Never on**: OFF everywhere for more than N days | Abandoned work, or a release that was forgotten |
| 🔵 info | **Stale**: no change in any environment for more than N days | Probably finished — check whether it's still needed |

Flags tagged **permanent** in Flagsmith (e.g. kill switches) are skipped. A 0–100 **health score** summarises the project.

## Quick start (one command)

Requirements: Docker and Python 3.9+. **No Python packages to install** — standard library only.

```bash
git clone https://github.com/candychoc0/flag-hygiene && cd flag-hygiene
./demo.sh
```

`demo.sh` starts self-hosted Flagsmith with Docker Compose, creates a demo user, organisation, API key, project and three flags **through the Flagsmith REST API** (`scripts/bootstrap_demo.py`), then scans the deliberately-broken app in `demo-app/`. Dashboard: http://localhost:8000 (`admin@example.com` / `Demo-Passw0rd!`).

## Use it on your own project

1. In Flagsmith: click your **organisation name → API Access → Create API Key**.
2. Find your **project id** in the dashboard URL (`/project/<id>/...`).
3. Run:

```bash
export FLAGSMITH_API_URL=http://localhost:8000     # your self-hosted instance
export FLAGSMITH_API_KEY=<organisation API key>
export FLAGSMITH_PROJECT_ID=<project id>

python3 -m flag_hygiene scan --path /path/to/your/code
# or: pip install .  then  flag-hygiene scan --path ...
```

Options: `--format text|markdown|json`, `--output FILE`, `--stale-days 30`, `--fail-on error|warning|info|never`, `--ignore FLAG`, `--permanent-tag LABEL`, `--pattern REGEX` (add your own wrapper function, e.g. `--pattern 'isOn\("([\w-]+)"'`).

Exit codes: `0` clean · `1` findings at or above `--fail-on` · `2` configuration / connection error.

## GitHub Action

Add `.github/workflows/flag-hygiene.yml` to any repository:

```yaml
name: Flag hygiene
on: [pull_request]
permissions:
  contents: read
  pull-requests: write
jobs:
  flags:
    runs-on: ubuntu-latest        # or a self-hosted runner inside your network
    steps:
      - uses: actions/checkout@v4
      - uses: candychoc0/flag-hygiene@main
        with:
          api-url: https://flagsmith.mycompany.com
          api-key: ${{ secrets.FLAGSMITH_API_KEY }}
          project-id: 1
          fail-on: error
```

The action posts the report as a **pull-request comment** (updated in place on every push, never duplicated), writes it to the job summary, and fails the check when problems reach `fail-on`.

> The runner must be able to reach your Flagsmith. For an instance on a private network, use a self-hosted runner.

This repository's own CI (`.github/workflows/ci.yml`) is a working example: it **boots self-hosted Flagsmith inside the GitHub runner**, seeds it, and runs the action against `demo-app/`.

## How it works

```
 your repo ──scan──▶  flag names + file:line   ┐
                                                ├──▶ compare ──▶ report (text / Markdown / JSON) + exit code
 self-hosted Flagsmith ──Admin API──▶ flags,    ┘
   per-environment state, last change, tags
```

- `flag_hygiene/scanner.py` finds SDK calls with a literal flag name: `is_feature_enabled("x")`, `get_feature_value`, `hasFeature`, `getValue`, `useFlags([...])` and the Java/.NET/Go/Ruby/PHP equivalents, across 20 file types (skipping `node_modules`, `.venv`, `dist`, …).
- `flag_hygiene/flagsmith.py` is a tiny **read-only** Admin API client (`Authorization: Api-Key …`): `/projects/{id}/features/`, `/environments/?project=`, `/features/featurestates/?environment=`, `/projects/{id}/tags/`, with pagination.
- `flag_hygiene/analyzer.py` classifies the findings; `report.py` renders them.

**Limitations.** Flag names built at runtime (variables, string concatenation) can't be detected — use `--ignore` for those. "Unused" only means "not found in the scanned folder"; scan every repo that uses the project before deleting a flag.

## Development

```bash
python3 -m unittest discover tests -v
```

Tested against self-hosted Flagsmith 2.295.2. Pin a version with `FLAGSMITH_VERSION=2.295.2 docker compose up -d`.

Built for the WeMakeDevs × Flagsmith hackathon "Toggle Wars", Track 3: Build on Open Source Flagsmith. MIT licence.
