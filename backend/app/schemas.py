"""요청/응답 JSON 형식. Flutter 앱과 주고받는 데이터 모양입니다."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

UserRole = Literal["STUDENT", "OFFICER", "ADMIN"]
MemberRole = Literal["MEMBER", "OFFICER"]
MemberStatus = Literal["PENDING", "APPROVED", "REJECTED", "CANCELED", "LEFT", "REMOVED"]
PostType = Literal["RECRUIT", "NOTICE", "PROMO"]  # 모집글 / 공지사항 / 활동 홍보글
Visibility = Literal["PUBLIC", "MEMBERS"]  # 전체 공개 / 동아리 부원 전용
POST_TYPE_LABELS = {"RECRUIT": "모집글", "NOTICE": "공지사항", "PROMO": "활동 홍보글"}


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    detail: str


# ---------- 회원 ----------
class UserCreate(BaseModel):
    email: EmailStr = Field(max_length=100)
    password: str = Field(min_length=8, max_length=64)
    name: str = Field(min_length=1, max_length=50)
    student_no: str = Field(pattern=r"^\d{10}$", description="학번 10자리 숫자")
    code: str | None = Field(default=None, pattern=r"^\d{6}$",
                             description="메일로 받은 6자리 인증 코드 (운영 서버에서는 필수, POST /auth/signup/code 로 받음)")


class SignupCodeRequest(BaseModel):
    email: EmailStr = Field(max_length=100)


class UserOut(ORM):
    user_id: int
    email: str
    name: str
    role: UserRole
    created_at: datetime
    student_no: str | None = None  # 관리자·탈퇴 계정은 null
    must_change_password: bool = False  # true면 앱이 로그인 직후 비밀번호 변경 화면으로 이동


class PasswordChange(BaseModel):
    current_password: str  # 임시 비밀번호를 받은 경우 그 임시 비밀번호
    new_password: str = Field(min_length=8, max_length=64)


class TempPasswordOut(BaseModel):
    temp_password: str  # 이 응답에서 한 번만 보여줌 (서버에는 해시만 저장)


class MailTest(BaseModel):
    to: EmailStr  # 테스트 메일 받을 주소


class AccountDelete(BaseModel):
    password: str  # 본인 확인용


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- 동아리 ----------
class ClubCreate(BaseModel):
    club_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=50)
    recruit_status: bool = False


class ClubUpdate(BaseModel):
    """동아리 수정: 보낸 필드만 바뀜 (PATCH)"""
    club_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=50)
    recruit_status: bool | None = None


class ClubOut(ORM):
    club_id: int
    club_name: str
    description: str | None
    category: str | None
    recruit_status: bool
    created_at: datetime
    member_count: int = 0  # 승인된 멤버 수 (임원 포함)
    # 아래 3개는 로그인 토큰을 보냈을 때만 채워짐 (안 보내면 false / null)
    is_favorite: bool = False
    my_status: MemberStatus | None = None  # 내 가입 상태: 상세 화면 하단 버튼 결정용
    my_role: MemberRole | None = None  # OFFICER면 임원 메뉴(신청 관리, 글쓰기) 표시
    president_id: int | None = None  # 회장 user_id
    is_president: bool = False  # 로그인한 내가 회장이면 true (임원 지정·회장 위임 버튼 표시)


# ---------- 가입신청 / 멤버 ----------
class JoinRequest(BaseModel):
    message: str | None = Field(default=None, max_length=2000)  # 신청서 내용
    invite_code: str | None = Field(default=None, max_length=32)  # 초대 링크로 들어온 경우: 모집 중이 아니어도 신청 가능


class MembershipOut(ORM):
    membership_id: int
    user_id: int
    club_id: int
    member_role: MemberRole
    status: MemberStatus
    join_date: datetime  # 가입 신청일
    approved_at: datetime | None = None  # 가입 승인일 (승인 전이면 null)
    message: str | None
    reject_reason: str | None


class ApplicationOut(MembershipOut):
    """임원이 보는 신청 목록: 신청자 이름·이메일 포함"""
    user_name: str
    user_email: str
    user_student_no: str | None = None
    is_president: bool = False  # 부원 목록에서 회장 표시


class MyMembershipOut(MembershipOut):
    """내 신청/가입 현황: 동아리 이름 포함"""
    club_name: str


class MembershipDecision(BaseModel):
    status: Literal["APPROVED", "REJECTED"]
    reject_reason: str | None = Field(default=None, max_length=500)


class BulkDecision(BaseModel):
    """신청 관리 화면에서 체크한 신청들을 한 번에 승인/거절"""
    membership_ids: list[int] = Field(min_length=1, max_length=200)
    status: Literal["APPROVED", "REJECTED"]
    reject_reason: str | None = Field(default=None, max_length=500)  # 거절할 때 (선택, 모두에게 같은 사유)


class BulkDecisionOut(BaseModel):
    processed: list[int]  # 처리된 membership_id
    skipped: list[int]  # 이미 처리됐거나 취소됐거나 이 동아리 신청이 아닌 것


class MemberRoleUpdate(BaseModel):
    member_role: MemberRole  # MEMBER(부원) / OFFICER(임원)


class PresidentTransfer(BaseModel):
    membership_id: int  # 새 회장이 될 부원의 membership_id (그 동아리에 가입된 사람)


# ---------- 초대 코드 ----------
class InviteCodeCreate(BaseModel):
    # 이 날짜 23:59:59(한국 시간)까지 유효. 비우면 만료 없음. 오늘~1년 뒤까지
    expires_on: date | None = Field(default=None, description="만료일 (YYYY-MM-DD), 그날 밤까지 유효")


class InviteCodeOut(BaseModel):
    code: str | None  # 링크가 없거나(꺼짐) 만료됐으면 null
    expires_at: datetime | None  # null 이면 만료 없음


class InvitePreview(BaseModel):
    """초대 링크를 열었을 때 가입 신청 화면에 보여줄 동아리 정보"""
    club_id: int
    club_name: str
    category: str | None
    description: str | None
    member_count: int


# ---------- 동아리 등록 신청 ----------
ClubRequestType = Literal["NEW_CLUB", "TAKEOVER"]  # 새 동아리 등록 / 기존 동아리 회장 인수
ClubRequestStatus = Literal["PENDING", "APPROVED", "REJECTED", "CANCELED"]


class ClubRequestCreate(BaseModel):
    request_type: ClubRequestType
    club_name: str | None = Field(default=None, min_length=1, max_length=100)  # NEW_CLUB 필수
    category: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=5000)
    club_id: int | None = None  # TAKEOVER 필수
    position: str = Field(min_length=1, max_length=30, description="신청자 직책 (예: 회장)")
    message: str | None = Field(default=None, max_length=1000, description="관리자 확인용 (지도교수, 설립 정보 등)")

    @model_validator(mode="after")
    def _check_type(self):
        if self.request_type == "NEW_CLUB" and not (self.club_name and self.club_name.strip()):
            raise ValueError("새 동아리 등록은 club_name이 필요해요.")
        if self.request_type == "TAKEOVER" and self.club_id is None:
            raise ValueError("회장 인수는 club_id가 필요해요.")
        return self


class ClubRequestOut(ORM):
    request_id: int
    user_id: int
    request_type: ClubRequestType
    club_id: int | None
    club_name: str | None  # NEW_CLUB: 신청한 이름 / TAKEOVER: 대상 동아리 이름
    category: str | None
    description: str | None
    position: str
    message: str | None
    status: ClubRequestStatus
    reject_reason: str | None
    created_at: datetime
    processed_at: datetime | None


class ClubRequestAdminOut(ClubRequestOut):
    user_name: str
    user_email: str
    user_student_no: str | None = None
    current_president_name: str | None = None  # TAKEOVER: 지금 회장 이름 (없으면 null)


class ClubRequestReject(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class MemberRemove(BaseModel):
    reason: str | None = Field(default=None, max_length=500)  # 내보낸 사유 (본인에게 알림으로 전달)


# ---------- 게시물 / 댓글 ----------
class PostCreate(BaseModel):
    post_type: PostType = "NOTICE"
    visibility: Visibility = "PUBLIC"
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)


class PostUpdate(BaseModel):
    post_type: PostType | None = None
    visibility: Visibility | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=20000)


class PostOut(ORM):
    post_id: int
    club_id: int
    user_id: int
    author_name: str
    post_type: PostType
    visibility: Visibility = "PUBLIC"
    locked: bool = False  # true면 부원 전용 글이라 제목·내용을 숨김 (목록에서 자물쇠 표시용)
    title: str
    content: str
    created_at: datetime
    comment_count: int = 0


class CommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class CommentOut(ORM):
    comment_id: int
    post_id: int
    user_id: int
    author_name: str
    content: str
    created_at: datetime


# ---------- 즐겨찾기 ----------
class FavoriteUpdate(BaseModel):
    notify_enabled: bool


class FavoriteOut(ORM):
    favorite_id: int
    club_id: int
    club_name: str
    notify_enabled: bool
    created_at: datetime


# ---------- 알림 ----------
class NotificationOut(ORM):
    notification_id: int
    message: str
    post_id: int | None  # 있으면 앱에서 해당 게시물로 이동
    is_read: bool
    created_at: datetime


class UnreadCount(BaseModel):
    unread: int


# ---------- LLM 작성 보조 ----------
AssistTask = Literal["title", "draft", "improve", "summary"]


class AssistRequest(BaseModel):
    task: AssistTask = Field(description="title=제목추천, draft=본문초안, improve=문장개선, summary=요약")
    post_type: PostType = "RECRUIT"
    club_id: int | None = Field(default=None, description="동아리 정보를 프롬프트에 넣고 싶을 때")
    text: str = Field(
        default="",
        max_length=5000,
        description="draft: 핵심 키워드/메모, title·improve·summary: 대상 본문",
    )


class AssistResponse(BaseModel):
    task: AssistTask
    result: str
    suggestions: list[str] = []  # title 작업일 때 제목 후보 목록
    provider: str
    remaining_today: int | None = None  # 오늘 남은 호출 횟수


class AiStatus(BaseModel):
    """앱이 AI 버튼을 보여줄지 결정할 때 사용"""
    enabled: bool  # 서버에서 AI 기능을 켰는지 (AI_ENABLED)
    allowed: bool  # 이 사용자가 쓸 수 있는지 (동아리 임원·관리자만)
    daily_limit: int
    remaining_today: int


# ---------- AI 동아리 추천 (RAG) ----------
class RecommendRequest(BaseModel):
    query: str = Field("", max_length=300)  # 하고 싶은 활동 (자유 입력)
    categories: list[str] = Field(default_factory=list, max_length=10)  # 관심 분야 (선택)
    mood: str | None = None  # 앱 예전 버전 호환용 (현재 쓰지 않음)
    recruiting_only: bool = False


class RecommendEvidence(BaseModel):
    type: Literal["club", "post"]  # club = 동아리 소개, post = 공개 게시물
    title: str
    snippet: str  # 원문에서 그대로 가져온 근거 문장
    post_id: int | None = None


class RecommendItem(BaseModel):
    club_id: int
    reason: str
    evidence: list[RecommendEvidence] = []


class RecommendResponse(BaseModel):
    items: list[RecommendItem]  # 최대 3개, 비어 있으면 맞는 동아리 없음
    remaining_today: int
    is_mock: bool = False  # LLM 없이 검색 결과만으로 만든 결과인지


class RecommendStatus(BaseModel):
    enabled: bool
    daily_limit: int
    remaining_today: int


# ---------- 관리자: OFFICER(동아리 등록 권한) 관리 ----------
class RoleUpdate(BaseModel):
    role: Literal["STUDENT", "OFFICER"]  # OFFICER 지정 / STUDENT로 회수


class OfficerClub(BaseModel):
    club_id: int
    club_name: str


class OfficerOut(BaseModel):
    user_id: int
    name: str
    email: str
    clubs: list[OfficerClub]


# ---------- 신고 ----------
ReportTarget = Literal["POST", "COMMENT"]
ReportStatus = Literal["OPEN", "DELETED", "DISMISSED"]


class ReportCreate(BaseModel):
    target_type: ReportTarget
    target_id: int
    reason: str = Field(min_length=1, max_length=500, description="신고 사유 (예: 욕설, 광고, 개인정보 노출)")


class ReportOut(ORM):
    report_id: int
    target_type: str
    target_id: int
    reason: str
    status: str
    created_at: datetime


class ReportAdminOut(ReportOut):
    reporter_name: str
    report_count: int  # 같은 대상에 들어온 OPEN 신고 수
    club_id: int | None
    club_name: str | None
    post_id: int | None  # 댓글 신고면 그 댓글이 달린 글
    author_name: str | None
    preview: str | None  # 신고된 글 제목·본문 앞부분 또는 댓글 내용 (대상이 이미 지워졌으면 null)


class ReportResolve(BaseModel):
    action: Literal["delete", "dismiss"] = Field(description="delete=신고된 글·댓글 삭제, dismiss=문제없음으로 닫기")


class AdminLogOut(ORM):
    log_id: int
    admin_name: str | None
    action: str
    target: str
    detail: str | None
    created_at: datetime
