-- ============================================================
-- 기존 clubit DB를 지우지 않고 이번 변경만 적용하는 스크립트 (MySQL 8.x)
-- 새로 만드는 경우에는 clubit_schema.sql 만 실행하면 됩니다. (이 파일 필요 없음)
--
-- 변경 내용
--   club_request : 동아리 등록 신청 (새 동아리 등록 NEW_CLUB / 기존 동아리 회장 인수 TAKEOVER)
--                  관리자가 승인하면 NEW_CLUB 은 동아리가 바로 생성, TAKEOVER 는 신청자가 회장
--
-- 실행: MySQL Workbench에서 열고 전체 실행 (한 번만)
-- ============================================================
USE clubit;

CREATE TABLE club_request (
    request_id     INT           NOT NULL AUTO_INCREMENT,
    user_id        INT           NOT NULL,                     -- 신청자
    request_type   VARCHAR(20)   NOT NULL,                     -- NEW_CLUB / TAKEOVER
    club_id        INT           NULL,                         -- TAKEOVER: 대상 동아리, NEW_CLUB: 승인 후 만들어진 동아리
    club_name      VARCHAR(100)  NULL,                         -- NEW_CLUB: 등록할 동아리 이름
    category       VARCHAR(50)   NULL,                         -- NEW_CLUB: 분야
    description    TEXT          NULL,                         -- NEW_CLUB: 소개
    position       VARCHAR(30)   NOT NULL,                     -- 신청자 직책 (예: 회장)
    message        VARCHAR(1000) NULL,                         -- 확인용 내용 (지도교수, 설립 정보 등)
    status         VARCHAR(20)   NOT NULL DEFAULT 'PENDING',   -- PENDING / APPROVED / REJECTED / CANCELED
    reject_reason  VARCHAR(500)  NULL,
    created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at   DATETIME      NULL,
    processed_by   INT           NULL,                         -- 처리한 관리자
    PRIMARY KEY (request_id),
    KEY idx_club_request_status (status, created_at),
    KEY idx_club_request_user (user_id),
    CONSTRAINT fk_club_request_user  FOREIGN KEY (user_id)      REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_club_request_club  FOREIGN KEY (club_id)      REFERENCES club(club_id) ON DELETE SET NULL,
    CONSTRAINT fk_club_request_admin FOREIGN KEY (processed_by) REFERENCES user(user_id) ON DELETE SET NULL,
    CONSTRAINT ck_club_request_type   CHECK (request_type IN ('NEW_CLUB', 'TAKEOVER')),
    CONSTRAINT ck_club_request_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELED'))
) ENGINE=InnoDB;
