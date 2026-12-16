#!/usr/bin/env bash
set -euo pipefail

echo "== Checking runtimes (zero external package dependencies required) =="
python3 --version
node --version

echo "== Running offline self-tests =="
python3 coop_mailer.py self-test
node pm_bot.mjs test --offline
echo "== Setup verification passed =="
