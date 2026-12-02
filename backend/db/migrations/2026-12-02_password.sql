-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   user.must_change_password : 관리자가 임시 비밀번호를 발급하면 TRUE
--                               → 사용자가 다음 로그인 때 새 비밀번호로 바꾸면 FALSE
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

ALTER TABLE user ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE AFTER student_no;
