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
# 컨테이너 안에서 /health 를 3초마다 직접 확인
#  - 성공하면 바로 배포 완료 (Docker healthcheck 주기 30초를 기다리지 않음)
#  - 시작 후 20초가 지나도 계속 실패하면 바로 롤백
#    (장애 실험: 시작하자마자 죽는 버전도 unhealthy 판정까지 약 2분 기다려 그동안 서비스가 끊겼음)
probe() { $C exec -T api python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=3).status == 200 else 1)" >/dev/null 2>&1; }
status="starting"
START=$(date +%s)
fails=0
for _ in $(seq 1 40); do
  sleep 3
  if probe; then status="healthy"; break; fi
  fails=$((fails + 1))
  if [ $(( $(date +%s) - START )) -ge 20 ] && [ "$fails" -ge 3 ]; then
    status="응답 없음 (${fails}회 연속 실패)"
    break
  fi
done
echo "판정까지 $(( $(date +%s) - START ))초"

if [ "$status" != "healthy" ]; then
  echo "새 버전이 정상 동작하지 않습니다 (상태: $status). 최근 로그:"
  $C logs --tail 50 api || true
  if [ -n "$PREV" ]; then
    echo "이전 버전 $PREV 로 되돌립니다."
    TAG="$PREV" $C up -d api
    for _ in $(seq 1 20); do sleep 2; probe && break; done
    echo "롤백 완료: 새 버전 실행부터 $(( $(date +%s) - START ))초"
    alert "배포 실패 → 자동 롤백 ($NEW → $PREV, $(( $(date +%s) - START ))초)"
  else
    alert "배포 실패 ($NEW), 되돌릴 이전 버전 없음"
  fi
  exit 1
fi

echo "$NEW" >> .deploy_tags
alert "배포 완료: $NEW"
echo "배포 완료: $NEW"
