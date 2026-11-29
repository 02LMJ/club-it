# 공통 설정: 다른 스크립트가 source 해서 사용
set -euo pipefail
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEPLOY_DIR"
if [ ! -f .env.production ]; then
  echo ".env.production 이 없습니다. deploy/README.md 의 2단계를 먼저 하세요." >&2
  exit 1
fi
C="docker compose --env-file .env.production"
env_value() { { grep -E "^$1=" .env.production || true; } | tail -1 | cut -d= -f2-; }
alert() {
  local url; url="$(env_value DISCORD_WEBHOOK_URL)"
  [ -n "$url" ] || return 0
  curl -fsS -H "Content-Type: application/json" -X POST "$url" \
    -d "{\"content\": \"**[Club-it 서버]** $1\"}" >/dev/null || true
}
