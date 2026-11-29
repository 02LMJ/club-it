#!/usr/bin/env bash
# 새 버전 배포: 최신 코드 받기 → DB 백업 → 새 이미지 빌드·실행 → /health 확인 → 실패하면 이전 버전으로 자동 롤백
# 사용: bash scripts/deploy.sh
source "$(dirname "$0")/_common.sh"

git pull --ff-only
NEW="$(git rev-parse --short HEAD)"
PREV="$(tail -1 .deploy_tags 2>/dev/null || true)"
echo "배포 버전: $NEW (이전: ${PREV:-없음})"

bash scripts/backup.sh

TAG="$NEW" $C build api
TAG="$NEW" $C up -d

echo "상태 확인 중 (최대 2분)..."
status="starting"
for _ in $(seq 1 40); do
  sleep 3
  status="$(docker inspect --format '{{.State.Health.Status}}' "$($C ps -q api)" 2>/dev/null || echo unknown)"
  [ "$status" = "healthy" ] && break
done

if [ "$status" != "healthy" ]; then
  echo "새 버전이 정상 동작하지 않습니다 (상태: $status). 최근 로그:"
  $C logs --tail 50 api || true
  if [ -n "$PREV" ]; then
    echo "이전 버전 $PREV 로 되돌립니다."
    TAG="$PREV" $C up -d api
    alert "배포 실패 → 자동 롤백 ($NEW → $PREV)"
  else
    alert "배포 실패 ($NEW), 되돌릴 이전 버전 없음"
  fi
  exit 1
fi

echo "$NEW" >> .deploy_tags
alert "배포 완료: $NEW"
echo "배포 완료: $NEW"
