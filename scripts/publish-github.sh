#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO_NAME="${1:-cursor-cli-dashboard}"
OWNER="${GITHUB_OWNER:-FUTUREEEEEE}"
GH="${GH:-gh}"

cd "$DIR"

if [ ! -f docs/dashboard.png ]; then
  echo "提示: 请将前端截图放到 docs/dashboard.png 后再 push（README 会引用该图）"
fi

if ! "$GH" auth status &>/dev/null; then
  echo "请先登录 GitHub CLI:"
  echo "  $GH auth login -h github.com -p ssh -w"
  exit 1
fi

if git remote get-url origin &>/dev/null; then
  git remote set-url origin "git@github.com:${OWNER}/${REPO_NAME}.git"
else
  git remote add origin "git@github.com:${OWNER}/${REPO_NAME}.git"
fi

if "$GH" repo view "${OWNER}/${REPO_NAME}" &>/dev/null; then
  echo "仓库已存在，直接 push..."
  git push -u origin main
else
  "$GH" repo create "${REPO_NAME}" \
    --public \
    --description "Local web dashboard for monitoring Cursor CLI agents" \
    --source=. \
    --remote=origin \
    --push
fi

echo "完成: https://github.com/${OWNER}/${REPO_NAME}"
