#!/usr/bin/env bash
# Builds group-28_lab2.zip in the structure of the lab sheet: group-28/{README.md, CONTRIBUTIONS.md,
# task1_short_term/, task2_long_term/, task3_economics/} plus the provided material needed to run it.
# Left out: .env, API keys, virtual environments, caches, the agent's workspace copies, the video.
set -euo pipefail
cd "$(dirname "$0")"

GROUP=group-28
STAGE=dist/$GROUP
rm -rf dist "$GROUP"_lab2.zip
mkdir -p "$STAGE"

rsync -a \
  --exclude '.env' --exclude '.venv/' --exclude '.git/' --exclude '.llm_cache/' --exclude 'runs/' \
  --exclude '__pycache__/' --exclude '.pytest_cache/' --exclude '.DS_Store' --exclude 'dist/' \
  --exclude 'workspace*/' --exclude '*.zip' --exclude '*.mp4' --exclude '/results/' \
  --exclude 'Lab2_*.pdf' \
  ./ "$STAGE/"

if grep -rIl --exclude='.env.example' 'sk-[A-Za-z0-9_-]\{20,\}' "$STAGE" >/dev/null 2>&1; then
  echo "Something that looks like an API key is in the archive, aborting:" >&2
  grep -rIl --exclude='.env.example' 'sk-[A-Za-z0-9_-]\{20,\}' "$STAGE" >&2
  exit 1
fi

(cd dist && zip -qr "../${GROUP}_lab2.zip" "$GROUP")
rm -rf dist
du -h "${GROUP}_lab2.zip"
