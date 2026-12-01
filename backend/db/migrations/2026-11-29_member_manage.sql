-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   1) membership.approved_at  : 가입 승인일
--   2) membership.status       : LEFT(본인 탈퇴), REMOVED(임원이 내보냄) 추가
--   3) post.visibility         : PUBLIC(전체 공개) / MEMBERS(부원 전용)
--   4) ai_request_log 테이블   : AI 작성보조 하루 호출 제한·사용량 집계
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

-- 1) 승인일
ALTER TABLE membership ADD COLUMN approved_at DATETIME NULL AFTER message;
SET SQL_SAFE_UPDATES = 0;  -- Workbench Safe Updates(1175) 때문에 UPDATE가 막히지 않도록
UPDATE membership SET approved_at = join_date WHERE status = 'APPROVED' AND approved_at IS NULL;
SET SQL_SAFE_UPDATES = 1;

-- 2) 가입 상태 값 추가
ALTER TABLE membership DROP CHECK ck_membership_status;
ALTER TABLE membership ADD CONSTRAINT ck_membership_status
    CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELED','LEFT','REMOVED'));

-- 3) 게시물 공개 범위
ALTER TABLE post ADD COLUMN visibility VARCHAR(20) NOT NULL DEFAULT 'PUBLIC' AFTER post_type;
ALTER TABLE post ADD CONSTRAINT ck_post_visibility CHECK (visibility IN ('PUBLIC','MEMBERS'));

-- 4) AI 호출 기록
CREATE TABLE IF NOT EXISTS ai_request_log (
    log_id      INT          NOT NULL AUTO_INCREMENT,
    user_id     INT          NOT NULL,
    club_id     INT          NULL,
    task        VARCHAR(20)  NOT NULL,
    success     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    KEY idx_ai_log_user_created (user_id, created_at),
    CONSTRAINT fk_ai_log_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_ai_log_club FOREIGN KEY (club_id) REFERENCES club(club_id) ON DELETE SET NULL
) ENGINE=InnoDB;
