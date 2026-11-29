#!/usr/bin/env bash
# One command: start self-hosted Flagsmith, fill it with demo flags, scan the demo app.
#   ./demo.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "▶ Starting self-hosted Flagsmith (docker compose)..."
docker compose up -d

echo "▶ Creating demo user, organisation, API key, project and flags..."
python3 scripts/bootstrap_demo.py --api-url http://localhost:8000 > .demo.env
set -a; source .demo.env; set +a
echo "  Dashboard: http://localhost:8000  (login admin@example.com / Demo-Passw0rd!)"

echo "▶ Scanning demo-app/ ..."
python3 -m flag_hygiene scan --path demo-app --fail-on never
