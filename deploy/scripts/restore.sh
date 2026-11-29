#!/usr/bin/env bash
# 백업 파일로 DB 복구 (현재 DB 내용이 백업 시점으로 바뀜)
# 사용: bash scripts/restore.sh backups/clubit_2026-12-01_0400.sql.gz
source "$(dirname "$0")/_common.sh"

FILE="${1:?복구할 백업 파일을 지정하세요. 예: bash scripts/restore.sh backups/clubit_2026-12-01_0400.sql.gz}"
[ -f "$FILE" ] || { echo "파일이 없습니다: $FILE"; exit 1; }
read -r -p "현재 DB를 $FILE 시점으로 되돌립니다. 계속하려면 yes 입력: " ok
[ "$ok" = "yes" ] || { echo "취소했습니다."; exit 1; }

bash scripts/backup.sh   # 복구 직전 상태도 백업해 둠
gunzip -c "$FILE" | $C exec -T db sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"'
$C restart api
alert "DB 복구 실행: $FILE"
echo "복구 완료: $FILE"
