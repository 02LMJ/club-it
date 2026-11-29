#!/usr/bin/env bash
# 바로 이전 버전으로 되돌리기 (DB는 그대로. DB까지 되돌려야 하면 restore.sh)
# 사용: bash scripts/rollback.sh            → 직전 버전
#       bash scripts/rollback.sh a1b2c3d    → 지정한 버전
source "$(dirname "$0")/_common.sh"

if [ $# -ge 1 ]; then
  TARGET="$1"
else
  TARGET="$(tail -2 .deploy_tags 2>/dev/null | head -1 || true)"
fi
CURRENT="$(tail -1 .deploy_tags 2>/dev/null || true)"
if [ -z "$TARGET" ] || [ "$TARGET" = "$CURRENT" ]; then
  echo "되돌릴 이전 버전이 없습니다. 배포 기록: $(cat .deploy_tags 2>/dev/null | tr '\n' ' ')"
  exit 1
fi
docker image inspect "clubit-api:$TARGET" >/dev/null 2>&1 || { echo "clubit-api:$TARGET 이미지가 없습니다."; exit 1; }

TAG="$TARGET" $C up -d api
echo "$TARGET" >> .deploy_tags
alert "수동 롤백: $CURRENT → $TARGET"
echo "롤백 완료: $CURRENT → $TARGET (상태 확인: curl https://$(env_value DOMAIN)/health)"
