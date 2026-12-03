-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   club.invite_code, club.invite_expires_at : 초대 링크 코드 (임원 발급, 링크로 들어오면 모집 중이 아니어도 가입 신청 가능, 기본 만료 없음)
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

ALTER TABLE club ADD COLUMN invite_code VARCHAR(16) NULL AFTER president_id;
ALTER TABLE club ADD COLUMN invite_expires_at DATETIME NULL AFTER invite_code;
ALTER TABLE club ADD UNIQUE KEY uq_club_invite_code (invite_code);
