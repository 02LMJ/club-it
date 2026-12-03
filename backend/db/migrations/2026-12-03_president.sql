-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   club.president_id : 회장(user_id). 회장만 임원 지정·해제, 회장 위임 전에는 탈퇴 불가
--   기존 동아리는 가장 먼저 승인된 임원을 회장으로 채움 (임원이 없으면 NULL → 관리자가 위임 API로 지정)
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

ALTER TABLE club ADD COLUMN president_id INT NULL AFTER is_deleted;
ALTER TABLE club ADD CONSTRAINT fk_club_president
    FOREIGN KEY (president_id) REFERENCES user (user_id) ON DELETE SET NULL;

SET SQL_SAFE_UPDATES = 0;  -- Workbench Safe Updates(1175) 때문에 UPDATE가 막히지 않도록
UPDATE club c
SET c.president_id = (
    SELECT m.user_id FROM membership m
    WHERE m.club_id = c.club_id AND m.member_role = 'OFFICER' AND m.status = 'APPROVED'
    ORDER BY m.approved_at IS NULL, m.approved_at, m.membership_id
    LIMIT 1
)
WHERE c.president_id IS NULL;
SET SQL_SAFE_UPDATES = 1;
