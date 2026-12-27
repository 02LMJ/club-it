-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용 (베타 전 보완)
--   1) user.token_version : 비밀번호를 바꾸면 다른 기기의 예전 로그인 토큰을 무효로
--   2) email_code         : 가입 이메일 인증 코드
--   3) report             : 게시물·댓글 신고
--   4) admin_log          : 관리자 작업 기록
--
-- 실행: python tools/apply_sql.py db/migrations/2026-12-27_beta_hardening.sql
--       또는 서버에서 bash scripts/migrate.sh ../backend/db/migrations/2026-12-27_beta_hardening.sql
-- ============================================================
USE clubit;

ALTER TABLE user ADD COLUMN token_version INT NOT NULL DEFAULT 0 AFTER must_change_password;

-- 10. EMAIL_CODE [추가] -----------------------------------------
-- 가입 이메일 인증 코드 (해시만 저장, 10분 유효, 5번 틀리면 새 코드 필요). 가입하면 지워짐
CREATE TABLE email_code (
    code_id     INT          NOT NULL AUTO_INCREMENT,
    email       VARCHAR(100) NOT NULL,
    code_hash   VARCHAR(64)  NOT NULL,                       -- HMAC-SHA256 (코드 원문은 저장하지 않음)
    attempts    INT          NOT NULL DEFAULT 0,
    expires_at  DATETIME     NOT NULL,
    created_at  DATETIME     NOT NULL,
    PRIMARY KEY (code_id),
    KEY idx_email_code_email (email, created_at)
) ENGINE=InnoDB;

-- 11. REPORT [추가] ---------------------------------------------
-- 게시물·댓글 신고. 같은 사람이 같은 대상을 두 번 신고할 수 없음. 관리자가 삭제(DELETED) 또는 문제없음(DISMISSED)으로 처리
CREATE TABLE report (
    report_id    INT          NOT NULL AUTO_INCREMENT,
    reporter_id  INT          NOT NULL,
    target_type  VARCHAR(20)  NOT NULL,                      -- POST / COMMENT
    target_id    INT          NOT NULL,                      -- post_id 또는 comment_id (대상이 지워져도 신고 기록은 남김 → FK 없음)
    reason       VARCHAR(500) NOT NULL,
    status       VARCHAR(20)  NOT NULL DEFAULT 'OPEN',
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_by INT          NULL,
    processed_at DATETIME     NULL,
    PRIMARY KEY (report_id),
    UNIQUE KEY uq_report_once (reporter_id, target_type, target_id),
    KEY idx_report_status (status, created_at),
    KEY idx_report_target (target_type, target_id),
    CONSTRAINT fk_report_user  FOREIGN KEY (reporter_id)  REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_report_admin FOREIGN KEY (processed_by) REFERENCES user(user_id) ON DELETE SET NULL,
    CONSTRAINT ck_report_target CHECK (target_type IN ('POST', 'COMMENT')),
    CONSTRAINT ck_report_status CHECK (status IN ('OPEN', 'DELETED', 'DISMISSED'))
) ENGINE=InnoDB;

-- 12. ADMIN_LOG [추가] ------------------------------------------
-- 관리자 작업 기록 (임시 비밀번호 발급, 권한 변경, 동아리 삭제, 등록 신청 처리, 신고 처리). 비밀값은 남기지 않음
CREATE TABLE admin_log (
    log_id      INT          NOT NULL AUTO_INCREMENT,
    admin_id    INT          NULL,
    action      VARCHAR(50)  NOT NULL,
    target      VARCHAR(100) NOT NULL,                       -- 예: user:12, club:3, post:40
    detail      VARCHAR(500) NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    KEY idx_admin_log_created (created_at),
    CONSTRAINT fk_admin_log_admin FOREIGN KEY (admin_id) REFERENCES user(user_id) ON DELETE SET NULL
) ENGINE=InnoDB;
