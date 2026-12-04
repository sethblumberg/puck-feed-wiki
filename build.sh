#!/usr/bin/env bash
# Rebuild the wiki: fetch the feed from Nostr relays, then generate static HTML into site/.
set -euo pipefail
cd "$(dirname "$0")"
[ -d node_modules ] || npm install --silent
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q markdown; }
npm run -s fetch
.venv/bin/python scripts/build.py data/enriched.json site
