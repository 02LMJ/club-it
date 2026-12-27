-- ============================================================
-- Club-it DB schema (MySQL 8.x)
-- 기준 문서: 소프트웨어공학 요구사항 정의서/상세설계서 (6. 테이블 정의서, 48~50쪽)
-- 문서의 컬럼/타입은 그대로 두고, 이수신청서(2026-2학기)와 요구사항에서
-- 필요한 것만 "[추가]" 로 표시해서 덧붙였습니다.
--
-- 실행 주의: 맨 위의 DROP DATABASE 는 기존 clubit DB 를 통째로 지웁니다.
-- ============================================================

DROP DATABASE IF EXISTS clubit;
CREATE DATABASE clubit DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE clubit;

-- 1. USER ------------------------------------------------------
CREATE TABLE user (
    user_id     INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)  NOT NULL,
    email       VARCHAR(100) NOT NULL,
    role        VARCHAR(20)  NOT NULL DEFAULT 'STUDENT',     -- STUDENT / OFFICER / ADMIN
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    password    VARCHAR(255) NOT NULL,                       -- [추가] 비밀번호 해시(BCrypt) 저장 (요구사항: 해시 저장)
    student_no  VARCHAR(20)  NULL,                           -- [추가] 학번 (회원가입 시 필수, 관리자·탈퇴 계정은 NULL)
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,     -- [추가] 관리자가 임시 비밀번호 발급 시 TRUE → 다음 로그인 때 변경 요구
    token_version INT NOT NULL DEFAULT 0,                    -- [추가] 비밀번호 변경·임시 비밀번호 발급 때 +1 → 예전 로그인 토큰 무효
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_user_email (email),                        -- FR01-02 이메일 중복 가입 불가
    UNIQUE KEY uq_user_student_no (student_no),              -- [추가] 같은 학번 중복 가입 불가 (NULL 끼리는 중복 아님)
    CONSTRAINT ck_user_role CHECK (role IN ('STUDENT','OFFICER','ADMIN'))
) ENGINE=InnoDB;

-- 2. CLUB ------------------------------------------------------
CREATE TABLE club (
    club_id         INT          NOT NULL AUTO_INCREMENT,
    club_name       VARCHAR(100) NOT NULL,
    description     TEXT         NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    category        VARCHAR(50)  NULL,                       -- [추가] 이수신청서: 동아리 카테고리
    recruit_status  BOOLEAN      NOT NULL DEFAULT FALSE,     -- [추가] 이수신청서: 모집 여부
    is_deleted      BOOLEAN      NOT NULL DEFAULT FALSE,     -- [추가] 클래스 문서 Club.delete(): "삭제 상태로 변경"
    president_id    INT          NULL,                       -- [추가] 회장(user_id). 등록한 사람이 처음 회장, 위임으로 변경
    invite_code     VARCHAR(16)  NULL,                       -- [추가] 초대 링크 코드 (링크로 들어오면 모집 중이 아니어도 가입 신청 가능)
    invite_expires_at DATETIME   NULL,                       -- [추가] 초대 링크 만료 시각 (NULL = 만료 없음)
    PRIMARY KEY (club_id),
    UNIQUE KEY uq_club_name (club_name),                     -- [추가] 같은 이름 동아리 중복 방지
    UNIQUE KEY uq_club_invite_code (invite_code),            -- [추가] 초대 코드 중복 방지
    CONSTRAINT fk_club_president FOREIGN KEY (president_id) REFERENCES user (user_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 3. MEMBERSHIP ------------------------------------------------
CREATE TABLE membership (
    membership_id  INT          NOT NULL AUTO_INCREMENT,
    user_id        INT          NOT NULL,
    club_id        INT          NOT NULL,
    member_role    VARCHAR(20)  NOT NULL DEFAULT 'MEMBER',  -- MEMBER / OFFICER (동아리 임원 표시)
    join_date      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- 클래스 문서: 가입 신청이 이루어진 날짜
    status         VARCHAR(20)  NOT NULL DEFAULT 'PENDING', -- [추가] FR05: 신청 대기/승인/거부/취소
    reject_reason  VARCHAR(500) NULL,                        -- [추가] FR05-05: 거부 사유
    message        TEXT         NULL,                        -- [추가] 화면정의서 그림27: 신청서 내용(가입 사유)
    approved_at    DATETIME     NULL,                        -- [추가] 가입 승인일 (join_date 는 신청일)
    PRIMARY KEY (membership_id),
    UNIQUE KEY uq_membership_user_club (user_id, club_id),   -- [추가] 중복 신청 방지 (취소 후 재신청은 같은 행을 PENDING 으로 갱신)
    CONSTRAINT fk_membership_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_membership_club FOREIGN KEY (club_id) REFERENCES club(club_id) ON DELETE CASCADE,
    CONSTRAINT ck_membership_role   CHECK (member_role IN ('MEMBER','OFFICER')),
    CONSTRAINT ck_membership_status CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELED','LEFT','REMOVED'))  -- [추가] LEFT 본인 탈퇴, REMOVED 임원이 내보냄
) ENGINE=InnoDB;

-- 4. POST ------------------------------------------------------
CREATE TABLE post (
    post_id     INT          NOT NULL AUTO_INCREMENT,
    user_id     INT          NOT NULL,
    club_id     INT          NOT NULL,
    title       VARCHAR(200) NOT NULL,
    content     TEXT         NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    post_type   VARCHAR(20)  NOT NULL DEFAULT 'NOTICE',      -- [추가] RECRUIT(모집글) / NOTICE(공지사항) / PROMO(활동 홍보글)
    visibility  VARCHAR(20)  NOT NULL DEFAULT 'PUBLIC',      -- [추가] PUBLIC(전체 공개) / MEMBERS(동아리 부원 전용)
    PRIMARY KEY (post_id),
    KEY idx_post_club_created (club_id, created_at),         -- [추가] FR10-04: 동아리별 최신순 조회용
    CONSTRAINT fk_post_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_post_club FOREIGN KEY (club_id) REFERENCES club(club_id) ON DELETE CASCADE,
    CONSTRAINT ck_post_type CHECK (post_type IN ('RECRUIT','NOTICE','PROMO')),
    CONSTRAINT ck_post_visibility CHECK (visibility IN ('PUBLIC','MEMBERS'))
) ENGINE=InnoDB;

-- 5. COMMENT ---------------------------------------------------
CREATE TABLE comment (
    comment_id  INT      NOT NULL AUTO_INCREMENT,
    user_id     INT      NOT NULL,
    post_id     INT      NOT NULL,
    content     TEXT     NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (comment_id),
    CONSTRAINT fk_comment_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_comment_post FOREIGN KEY (post_id) REFERENCES post(post_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. FAVORITE --------------------------------------------------
CREATE TABLE favorite (
    favorite_id     INT      NOT NULL AUTO_INCREMENT,
    user_id         INT      NOT NULL,
    club_id         INT      NOT NULL,
    notify_enabled  BOOLEAN  NOT NULL DEFAULT TRUE,          -- [추가] FR10-02/03: 동아리별 게시물 알림 해제/재활성화
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- [추가] 클래스 문서 dateFavorited
    PRIMARY KEY (favorite_id),
    UNIQUE KEY uq_favorite_user_club (user_id, club_id),     -- [추가] 중복 즐겨찾기 방지
    CONSTRAINT fk_favorite_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_favorite_club FOREIGN KEY (club_id) REFERENCES club(club_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 7. NOTIFICATION ----------------------------------------------
CREATE TABLE notification (
    notification_id  INT          NOT NULL AUTO_INCREMENT,
    user_id          INT          NOT NULL,
    message          VARCHAR(255) NOT NULL,
    is_read          BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    post_id          INT          NULL,                      -- [추가] 알림을 눌렀을 때 이동할 게시물
    PRIMARY KEY (notification_id),
    KEY idx_notification_user_created (user_id, created_at, notification_id),  -- [추가] 내 알림 최신순 (정렬 없이 앞에서 30개)
    KEY idx_notification_user_unread (user_id, is_read, created_at),           -- [추가] 안 읽은 알림 수·목록
    CONSTRAINT fk_notification_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_notification_post FOREIGN KEY (post_id) REFERENCES post(post_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 7-1. LOGIN_FAIL --------------------------------------------- [추가]
-- 로그인·비밀번호 확인·초대 코드 실패 기록 (시도 횟수 제한). 서버 프로세스가 여러 개여도 같은 기준으로 셈
CREATE TABLE login_fail (
    fail_id    INT          NOT NULL AUTO_INCREMENT,
    fail_key   VARCHAR(255) NOT NULL,                        -- 예: login|IP|이메일, account|이메일, invite|사용자번호
    failed_at  DATETIME     NOT NULL,
    PRIMARY KEY (fail_id),
    KEY idx_login_fail_key_time (fail_key, failed_at)
) ENGINE=InnoDB;

-- 8. AI_REQUEST_LOG -------------------------------------------- [추가]
-- AI 작성보조 호출 기록: 사용자별 하루 호출 제한 + 베타 기간 사용량 집계 (본문은 저장하지 않음)
CREATE TABLE ai_request_log (
    log_id      INT          NOT NULL AUTO_INCREMENT,
    user_id     INT          NOT NULL,
    club_id     INT          NULL,
    task        VARCHAR(20)  NOT NULL,                       -- title / draft / improve / summary
    success     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    KEY idx_ai_log_user_created (user_id, created_at),
    CONSTRAINT fk_ai_log_user FOREIGN KEY (user_id) REFERENCES user(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_ai_log_club FOREIGN KEY (club_id) REFERENCES club(club_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 9. CLUB_REQUEST [추가] ----------------------------------------
-- 동아리 등록 신청: 새 동아리 등록(NEW_CLUB) / 기존 동아리 회장 인수(TAKEOVER)
-- 관리자가 동아리 명단과 학번·이름을 대조해 승인하면
--   NEW_CLUB  → 동아리가 바로 만들어지고 신청자가 회장
--   TAKEOVER  → 신청자가 그 동아리 회장 (기존 회장은 부원)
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

-- ===================== 더미 데이터 =====================
-- password 는 자리표시 문자열입니다. 이 계정들로는 로그인되지 않으니,
-- 로그인 테스트는 회원가입 API 로 계정을 새로 만들어서 하세요.

INSERT INTO user (name, email, role, password, student_no) VALUES
('관리자', 'admin@cbnu.ac.kr',    'ADMIN',   'CHANGE_ME_BCRYPT_HASH', NULL),
('김임원', 'officer1@cbnu.ac.kr', 'OFFICER', 'CHANGE_ME_BCRYPT_HASH', '2022040001'),
('이임원', 'officer2@cbnu.ac.kr', 'OFFICER', 'CHANGE_ME_BCRYPT_HASH', '2022040002'),
('박학생', 'student1@cbnu.ac.kr', 'STUDENT', 'CHANGE_ME_BCRYPT_HASH', '2024040001'),
('최학생', 'student2@cbnu.ac.kr', 'STUDENT', 'CHANGE_ME_BCRYPT_HASH', '2024040002'),
('정학생', 'student3@cbnu.ac.kr', 'STUDENT', 'CHANGE_ME_BCRYPT_HASH', '2025040003');

INSERT INTO club (club_name, description, category, recruit_status) VALUES
('CATS',   '컴퓨터공학 기반 학술 동아리', '학술', TRUE),
('COSMIC', '천문/우주 탐구 동아리',        '학술', FALSE),
('IPSE',   '지역 사회 봉사 동아리',        '봉사', TRUE),
('CERT',   '정보보안 스터디 동아리',       '학술', TRUE);

-- 임원: 동아리를 등록한 사람은 member_role='OFFICER', status='APPROVED' 로 membership 에 들어갑니다.
INSERT INTO membership (user_id, club_id, member_role, status, message, reject_reason, approved_at) VALUES
(2, 1, 'OFFICER', 'APPROVED', NULL, NULL, NOW()),
(2, 2, 'OFFICER', 'APPROVED', NULL, NULL, NOW()),
(3, 3, 'OFFICER', 'APPROVED', NULL, NULL, NOW()),
(3, 4, 'OFFICER', 'APPROVED', NULL, NULL, NOW()),
(4, 1, 'MEMBER',  'PENDING',  '프로그래밍을 배우고 싶습니다.', NULL, NULL),
(5, 1, 'MEMBER',  'APPROVED', '스터디에 참여하고 싶습니다.',   NULL, NOW()),
(6, 1, 'MEMBER',  'REJECTED', '관심이 있어 지원합니다.',       '이번 학기 모집 정원 마감', NULL),
(4, 3, 'MEMBER',  'PENDING',  '봉사 활동에 관심이 많습니다.',  NULL, NULL);

-- 회장: 동아리를 등록한 임원
UPDATE club SET president_id = 2 WHERE club_id IN (1, 2);
UPDATE club SET president_id = 3 WHERE club_id IN (3, 4);

INSERT INTO post (user_id, club_id, title, content, post_type, visibility) VALUES
(2, 1, 'CATS 신입 부원 모집', '컴퓨터공학 관심 있는 누구나 지원 가능합니다.', 'RECRUIT', 'PUBLIC'),
(2, 1, '이번 주 스터디 공지', '목요일 저녁 7시 공학관에서 진행합니다.',       'NOTICE',  'PUBLIC'),
(3, 3, 'IPSE 봉사활동 안내',  '11월 첫째 주 토요일 봉사 활동이 있습니다.',      'NOTICE',  'PUBLIC'),
(2, 1, '12월 회비 안내',      '12월 회비는 1만원입니다. 부원 전용 공지입니다.', 'NOTICE',  'MEMBERS');

INSERT INTO comment (user_id, post_id, content) VALUES
(4, 1, '지원하고 싶습니다!'),
(5, 1, '모집 기간이 언제까지인가요?'),
(5, 2, '참석하겠습니다.');

INSERT INTO favorite (user_id, club_id, notify_enabled) VALUES
(4, 1, TRUE),
(4, 3, FALSE),
(5, 1, TRUE);

INSERT INTO notification (user_id, message, is_read, post_id) VALUES
(4, 'CATS 에 새 게시물이 등록되었습니다: 이번 주 스터디 공지', FALSE, 2),
(5, 'CATS 에 새 게시물이 등록되었습니다: 이번 주 스터디 공지', TRUE,  2);
