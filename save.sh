#!/usr/bin/env bash
# 결과 저장: 다른 작업이 먼저 올렸어도 겹치지 않게 (목록 파일은 합친 뒤 다시 만듦)
set -u
MSG="$1"; shift
git config user.name "steady365-bot"
git config user.email "github-actions[bot]@users.noreply.github.com"
git add "$@"
git diff --cached --quiet && { echo "바뀐 것 없음"; exit 0; }
git commit -qm "$MSG"
for i in 1 2 3 4 5 6; do
  git fetch -q origin main
  if ! git rebase -q -X theirs origin/main; then git rebase --abort; sleep 3; continue; fi
  python bot.py index && git add posts/index.json posts/index.csv && { git diff --cached --quiet || git commit -qm "index"; }
  git push -q origin HEAD:main && { echo "저장 완료"; exit 0; }
  sleep $((i * 3))
done
echo "저장 실패"; exit 1
