"""DB 테이블 정의 (태수 스키마 backend/db/clubit_schema.sql 기준).

테이블은 태수의 SQL로 만듭니다. 이 파일은 그 테이블 구조를 코드에서 쓰기 위한 '지도'입니다.
※ 컬럼을 바꿀 때는 SQL과 이 파일을 반드시 같이 바꿔야 합니다.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# ---- 값 목록 (DB에는 VARCHAR 문자열로 저장) ----
USER_ROLES = ("STUDENT", "OFFICER", "ADMIN")
MEMBER_ROLES = ("MEMBER", "OFFICER")
# PENDING(대기) → APPROVED(승인) / REJECTED(거절) / CANCELED(신청 취소)
# APPROVED → LEFT(본인 탈퇴) / REMOVED(임원이 내보냄)
# REJECTED·CANCELED·LEFT·REMOVED 에서는 다시 신청 가능 (같은 행을 PENDING 으로 재사용)
MEMBER_STATUSES = ("PENDING", "APPROVED", "REJECTED", "CANCELED", "LEFT", "REMOVED")
REAPPLY_STATUSES = ("REJECTED", "CANCELED", "LEFT", "REMOVED")
POST_TYPES = ("RECRUIT", "NOTICE", "PROMO")  # 모집글 / 공지사항 / 활동 홍보글
POST_VISIBILITIES = ("PUBLIC", "MEMBERS")  # 전체 공개 / 동아리 부원 전용


class User(Base):
    """role: STUDENT(재학생) / OFFICER(동아리 등록 가능한 전역 권한, 관리자가 지정) / ADMIN"""

    __tablename__ = "user"

    user_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(100), unique=True)
    role: Mapped[str] = mapped_column(String(20), default="STUDENT", server_default="STUDENT")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    password: Mapped[str] = mapped_column(String(255))  # [추가] bcrypt 해시
    # [추가] 학번: 회원가입 시 필수(API 검사), 관리자·탈퇴 계정은 NULL. UNIQUE 이지만 NULL 끼리는 중복 아님
    student_no: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    # [추가] 관리자가 임시 비밀번호를 발급하면 TRUE → 앱이 로그인 직후 비밀번호 변경 화면으로 보냄
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # [추가] 로그인 토큰 버전: 비밀번호 변경·임시 비밀번호 발급 때 +1 → 그 전에 발급된 토큰(다른 기기)은 모두 무효
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")


class Club(Base):
    __tablename__ = "club"

    club_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    club_name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)  # [추가]
    recruit_status: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # [추가]
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # [추가]
    # [추가] 회장(user_id): 등록한 사람이 처음 회장. 회장만 임원 지정·해제, 위임 전에는 탈퇴 불가
    president_id: Mapped[int | None] = mapped_column(ForeignKey("user.user_id", ondelete="SET NULL"), nullable=True)
    # [추가] 초대 링크 코드: 임원이 발급, 링크로 들어오면 모집 중이 아니어도 가입 신청 가능(승인은 임원). 동아리당 하나, 끄기 전까지 유지
    invite_code: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Membership(Base):
    __tablename__ = "membership"
    __table_args__ = (UniqueConstraint("user_id", "club_id"),)

    membership_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    club_id: Mapped[int] = mapped_column(ForeignKey("club.club_id", ondelete="CASCADE"))
    member_role: Mapped[str] = mapped_column(String(20), default="MEMBER", server_default="MEMBER")
    join_date: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())  # = 가입 신청일
    status: Mapped[str] = mapped_column(String(20), default="PENDING", server_default="PENDING")  # [추가]
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)  # [추가]
    message: Mapped[str | None] = mapped_column(Text, nullable=True)  # [추가] 신청서 내용
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # [추가] 가입 승인일


class Post(Base):
    __tablename__ = "post"
    __table_args__ = (Index("idx_post_club_created", "club_id", "created_at"),)

    post_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    club_id: Mapped[int] = mapped_column(ForeignKey("club.club_id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    post_type: Mapped[str] = mapped_column(String(20), default="NOTICE", server_default="NOTICE")  # [추가]
    visibility: Mapped[str] = mapped_column(String(20), default="PUBLIC", server_default="PUBLIC")  # [추가]


class Comment(Base):
    __tablename__ = "comment"

    comment_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    post_id: Mapped[int] = mapped_column(ForeignKey("post.post_id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Favorite(Base):
    __tablename__ = "favorite"
    __table_args__ = (UniqueConstraint("user_id", "club_id"),)

    favorite_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    club_id: Mapped[int] = mapped_column(ForeignKey("club.club_id", ondelete="CASCADE"))
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # [추가]
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (
        Index("idx_notification_user_created", "user_id", "created_at", "notification_id"),  # 내 알림 최신순
        Index("idx_notification_user_unread", "user_id", "is_read", "created_at"),  # 안 읽은 알림 수·목록
    )

    notification_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(String(255))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    post_id: Mapped[int | None] = mapped_column(  # [추가] 알림 눌렀을 때 이동할 게시물
        ForeignKey("post.post_id", ondelete="CASCADE"), nullable=True
    )


class ClubRequest(Base):
    """[추가] 동아리 등록 신청: NEW_CLUB(새 동아리 등록) / TAKEOVER(기존 동아리 회장 인수).
    관리자가 승인하면 NEW_CLUB 은 동아리가 바로 만들어지고 신청자가 회장, TAKEOVER 는 신청자가 회장이 됨."""

    __tablename__ = "club_request"
    __table_args__ = (Index("idx_club_request_status", "status", "created_at"),
                      Index("idx_club_request_user", "user_id"))

    request_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    request_type: Mapped[str] = mapped_column(String(20))
    club_id: Mapped[int | None] = mapped_column(ForeignKey("club.club_id", ondelete="SET NULL"), nullable=True)
    club_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[str] = mapped_column(String(30))
    message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", server_default="PENDING")
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    processed_by: Mapped[int | None] = mapped_column(ForeignKey("user.user_id", ondelete="SET NULL"), nullable=True)


class AiRequestLog(Base):
    """[추가] AI 작성보조 호출 기록: 하루 호출 제한 + 베타 사용량 집계용 (본문은 저장하지 않음)"""

    __tablename__ = "ai_request_log"
    __table_args__ = (Index("idx_ai_log_user_created", "user_id", "created_at"),)

    log_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    club_id: Mapped[int | None] = mapped_column(ForeignKey("club.club_id", ondelete="SET NULL"), nullable=True)
    task: Mapped[str] = mapped_column(String(20))
    success: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class LoginFail(Base):
    """로그인·비밀번호 확인·초대 코드 실패 기록 (시도 횟수 제한용). 성공하면 해당 key의 기록을 지움.
    fail_key 예: "login|IP|이메일", "account|이메일", "invite|사용자번호" """
    __tablename__ = "login_fail"
    __table_args__ = (Index("idx_login_fail_key_time", "fail_key", "failed_at"),)

    fail_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    fail_key: Mapped[str] = mapped_column(String(255))
    failed_at: Mapped[datetime] = mapped_column(DateTime)


class EmailCode(Base):
    """[추가] 가입 이메일 인증 코드. 코드는 해시만 저장, 10분 뒤 만료, 5번 틀리면 그 코드는 못 씀.
    가입에 성공하면 그 이메일의 코드를 모두 지움."""
    __tablename__ = "email_code"
    __table_args__ = (Index("idx_email_code_email", "email", "created_at"),)

    code_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(100))
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)


REPORT_TARGETS = ("POST", "COMMENT")
REPORT_STATUSES = ("OPEN", "DELETED", "DISMISSED")  # 접수 / 신고된 글 삭제함 / 문제없음으로 닫음


class Report(Base):
    """[추가] 게시물·댓글 신고. 같은 사람이 같은 대상을 두 번 신고할 수 없음.
    관리자가 처리하면 같은 대상의 OPEN 신고가 한꺼번에 닫힘."""
    __tablename__ = "report"
    __table_args__ = (UniqueConstraint("reporter_id", "target_type", "target_id"),
                      Index("idx_report_status", "status", "created_at"),
                      Index("idx_report_target", "target_type", "target_id"))

    report_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"))
    target_type: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="OPEN", server_default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    processed_by: Mapped[int | None] = mapped_column(ForeignKey("user.user_id", ondelete="SET NULL"), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AdminLog(Base):
    """[추가] 관리자 작업 기록: 누가 언제 무엇을 했는지 (임시 비밀번호 발급, 권한 변경, 동아리 삭제, 신고 처리 등).
    비밀번호 같은 비밀값은 남기지 않음."""
    __tablename__ = "admin_log"
    __table_args__ = (Index("idx_admin_log_created", "created_at"),)

    log_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("user.user_id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(100))
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
