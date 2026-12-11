#!/bin/bash
# Publish local changes to GitHub; Streamlit Community Cloud redeploys automatically.
# Usage: ./publish.sh "what changed"
cd "$(dirname "$0")" || exit 1
MSG="${1:-Update terminal}"
git add -A
if git diff --cached --quiet; then
  # nothing new locally: still push any unpushed commit (after syncing the daily reports)
  git pull --rebase && git push && echo "Up to date."
  exit 0
fi
git status --short
git commit -m "$MSG" && git pull --rebase && git push && echo "Published. Streamlit Cloud will update in 1-2 minutes."
