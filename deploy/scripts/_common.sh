# 공통 설정: 다른 스크립트가 source 해서 사용
set -euo pipefail
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEPLOY_DIR"
if [ ! -f .env.production ]; then
  echo ".env.production 이 없습니다. deploy/README.md 의 2단계를 먼저 하세요." >&2
  exit 1
fi
C="docker compose --env-file .env.production"
env_value() { { grep -E "^$1=" .env.production || true; } | tail -1 | cut -d= -f2- | tr -d '\r'; }  # 윈도우 메모장 줄바꿈(\r) 제거
alert() {
  # 메시지를 표준입력으로 넘김: 윈도우(Git Bash)에서 한글이 명령 인자로 가면 인코딩이 깨져 디스코드가 400을 줌
  local url msg; url="$(env_value DISCORD_WEBHOOK_URL)"
  [ -n "$url" ] || return 0
  msg="**[Club-it 서버]** $1"
  msg="${msg//\\/\\\\}"; msg="${msg//\"/\\\"}"
  printf '{"content": "%s"}' "$msg" | curl -fsS -H "Content-Type: application/json; charset=utf-8" \
    -X POST --data-binary @- "$url" >/dev/null || true
}
