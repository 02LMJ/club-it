#!/usr/bin/env bash
# DB 백업: deploy/backups/clubit_날짜_시간.sql.gz (14일 지난 파일은 자동 삭제)
# 사용: bash scripts/backup.sh   (크론으로 매일 새벽 실행 권장, README 참고)
source "$(dirname "$0")/_common.sh"

mkdir -p backups
chmod 700 backups
FILE="backups/clubit_$(date +%F_%H%M%S).sql.gz"
if ! $C exec -T db sh -c 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --routines --triggers --databases clubit' | gzip > "$FILE"; then
  rm -f "$FILE"
  alert "DB 백업 실패"
  exit 1
fi
chmod 600 "$FILE"
find backups -name 'clubit_*.sql.gz' -mtime +14 -delete
echo "백업 완료: $FILE ($(du -h "$FILE" | cut -f1))"
