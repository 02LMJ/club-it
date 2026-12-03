-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용: 알림 조회용 인덱스 2개 (부하 테스트 결과 반영)
--   측정: 알림 3만 개인 사용자 기준 EXPLAIN ANALYZE
--     알림 목록(최신 30개)  : user_id 인덱스로 30,132행을 읽고 전부 정렬 → 121ms
--     안 읽은 알림 수       : 30,132행을 읽고 is_read로 거름 → 125ms
--   idx_notification_user_created (user_id, created_at, notification_id)
--     → 최신순으로 저장된 인덱스를 앞에서 30개만 읽음 (정렬 생략)
--   idx_notification_user_unread (user_id, is_read, created_at)
--     → 안 읽은 알림만 인덱스에서 바로 셈 / 안 읽은 알림 목록·모두 읽음 처리도 사용
--
-- 실행: python tools/apply_sql.py db/migrations/2026-12-03_notification_index.sql
--       또는 서버에서 bash scripts/migrate.sh ../backend/db/migrations/2026-12-03_notification_index.sql
-- ============================================================
USE clubit;

CREATE INDEX idx_notification_user_created ON notification (user_id, created_at, notification_id);
CREATE INDEX idx_notification_user_unread  ON notification (user_id, is_read, created_at);
