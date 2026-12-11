#!/usr/bin/env bash
# 같은 시안(또는 같은 트렌드 기획안)에 보낸 수정이 여러 개면 먼저 보낸 것부터 차례대로 (앞 작업이 끝날 때까지 기다린 뒤 최신을 받음).
# 사용: bash wait_turn.sh "날짜 슬롯/시안"   (GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID 필요)
T=" $1 "
for i in $(seq 1 150); do
  n=$(gh run list -R "$GITHUB_REPOSITORY" --limit 60 --json databaseId,displayTitle,status \
      -q "[.[] | select((.status==\"in_progress\" or .status==\"queued\" or .status==\"waiting\" or .status==\"pending\") and ((.displayTitle+\" \")|contains(\"$T\")) and .databaseId < $GITHUB_RUN_ID)] | length")
  [ "$n" = "0" ] && break
  echo "앞에 보낸 수정 ${n}개가 끝나길 기다리는 중…"; sleep 20
done
git fetch -q origin main && git reset -q --hard origin/main
