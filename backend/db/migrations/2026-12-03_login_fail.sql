-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용: login_fail 테이블 (로그인 시도 제한 기록을 서버 메모리 → DB로)
--   부하 테스트에서 서버 프로세스(워커)를 1개 → 2개로 늘리자 응답 중앙값이 약 5배 빨라짐.
--   그런데 실패 기록이 프로세스 메모리에 있으면 워커마다 따로 세서 제한이 느슨해짐 → DB에 저장
--
-- 실행: python tools/apply_sql.py db/migrations/2026-12-03_login_fail.sql
--       또는 서버에서 bash scripts/migrate.sh ../backend/db/migrations/2026-12-03_login_fail.sql
-- ============================================================
USE clubit;

CREATE TABLE login_fail (
    fail_id    INT          NOT NULL AUTO_INCREMENT,
    fail_key   VARCHAR(255) NOT NULL,
    failed_at  DATETIME     NOT NULL,
    PRIMARY KEY (fail_id),
    KEY idx_login_fail_key_time (fail_key, failed_at)
) ENGINE=InnoDB;
