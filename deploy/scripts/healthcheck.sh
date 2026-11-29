#!/usr/bin/env bash
# 외부에서 /health 확인 → 상태가 바뀔 때만 디스코드 알림 (장애 발생 / 복구)
# 크론으로 5분마다 실행 (README 참고)
source "$(dirname "$0")/_common.sh"

URL="https://$(env_value DOMAIN)/health"
STATE_FILE=".health_state"
prev="$(cat "$STATE_FILE" 2>/dev/null || echo up)"
if curl -fsS --max-time 10 "$URL" >/dev/null 2>&1; then
  now="up"
else
  now="down"
fi
if [ "$now" != "$prev" ]; then
  if [ "$now" = "down" ]; then alert "서버 응답 없음: $URL"; else alert "서버 복구됨: $URL"; fi
fi
echo "$now" > "$STATE_FILE"
