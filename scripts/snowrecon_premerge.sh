#!/usr/bin/env bash
# Run on the PR branch. Never publish, resolve conflicts or merge the PR.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$*" in
  --dry-run) echo "Dry run: checking current checkout without fetching, merging or writing" ;;
  "")
    branch=$(git symbolic-ref --short HEAD)
    if [[ "$branch" == main || -n "$(git status --porcelain)" ]]; then
      echo "Start on a clean PR branch" >&2
      exit 1
    fi
    git fetch origin main
    git merge --no-edit origin/main
    python3 scripts/shards.py rebuild-view
    ;;
  *) echo "Usage: $0 [--dry-run]" >&2; exit 2 ;;
esac
python3 scripts/snowrecon_stale.py
python3 scripts/snowrecon_merge.py --check
python3 scripts/snowrecon_guard.py consistent
if [[ $# == 0 ]]; then
  git add -A -- docs/shards
  if ! git diff --cached --quiet; then
    git commit -m "Reconcile SnowRecon view against latest main"
  fi
fi
