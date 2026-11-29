#!/usr/bin/env bash
# DB 변경 SQL 적용 (backend/db/migrations/ 의 파일을 한 번씩, 날짜 순서대로)
# 사용: bash scripts/migrate.sh ../backend/db/migrations/2026-11-29_member_manage.sql
source "$(dirname "$0")/_common.sh"

FILE="${1:?적용할 SQL 파일을 지정하세요}"
[ -f "$FILE" ] || { echo "파일이 없습니다: $FILE"; exit 1; }
bash scripts/backup.sh
$C exec -T db sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"' < "$FILE"
echo "$(date +%F_%T) $(basename "$FILE")" >> backups/migrations.log
echo "적용 완료: $FILE"
