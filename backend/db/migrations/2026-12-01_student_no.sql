-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   user.student_no : 학번 (회원가입 시 필수, 같은 학번 중복 가입 불가)
--                     관리자·탈퇴 계정은 NULL (NULL 끼리는 UNIQUE 에 걸리지 않음)
--   기존 계정은 학번이 NULL 로 남습니다. (지금은 테스트 데이터뿐이라 문제 없음)
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

ALTER TABLE user ADD COLUMN student_no VARCHAR(20) NULL AFTER password;
ALTER TABLE user ADD UNIQUE KEY uq_user_student_no (student_no);
