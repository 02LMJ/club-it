#!/usr/bin/env bash
# 외부에서 /health 확인 → 상태가 바뀔 때만 디스코드 알림 (장애 발생 / 복구)
# 크론으로 5분마다 실행 (README 참고)
source "$(dirname "$0")/_common.sh"

# HEALTH_URL 을 .env.production 에 적으면 그 주소로 확인 (내 PC 실험용: http://localhost/health)
URL="$(env_value HEALTH_URL)"
[ -n "$URL" ] || URL="https://$(env_value DOMAIN)/health"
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
