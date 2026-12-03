"""회원가입 / 로그인 / 내 정보 / 회원 탈퇴.

- 가입 이메일 도메인 제한: .env ALLOWED_EMAIL_DOMAINS (예: cbnu.ac.kr). 비워두면 제한 없음(개발용)
- 로그인 시도 제한: 같은 IP + 이메일로 LOGIN_MAX_FAILS번 틀리면 LOGIN_LOCK_MINUTES분 동안 429
  (서버 메모리에 기록 → 서버 재시작 시 초기화, 서버 프로세스 1개 기준)
- 비밀번호 변경: PATCH /auth/me/password (현재 비밀번호 확인). 잊어버린 경우는 관리자가 임시 비밀번호 발급
  (POST /admin/users/{id}/temp-password) → 다음 로그인 때 must_change_password=true → 앱이 변경 화면으로 보냄
  ※ 메일로 재설정 코드를 보내는 방식은 가입 메일 인증과 함께 추가 예정
- 회원 탈퇴: 개인정보(이름·이메일·비밀번호·신청서 내용·즐겨찾기·알림)는 지우고,
  작성한 게시물·댓글은 "(탈퇴한 사용자)"로 남김 (다른 사람 댓글이 달린 글이 통째로 사라지지 않게)
"""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import database
from app.config import settings
from app.database import get_db
from app.models import AiRequestLog, Club, ClubRequest, Favorite, LoginFail, Membership, Notification, User
from app.schemas import AccountDelete, LoginRequest, PasswordChange, Token, UserCreate, UserOut
from app.security import DELETED_EMAIL_SUFFIX, create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["회원"])

DELETED_NAME = "(탈퇴한 사용자)"


# ---------- 로그인 시도 제한 ----------
class LoginLimiter:
    """실패 기록을 DB(login_fail 테이블)에 저장해서 셈.
    서버 프로세스(워커)가 여러 개여도, 서버를 다시 켜도 같은 기준으로 제한됨.
    (예전엔 프로세스 메모리에 저장 → 워커 2개면 제한이 워커마다 따로 계산되는 문제)
    요청 처리용 세션과 별도의 세션을 써서, 요청이 실패해도 실패 기록은 남음."""

    KEEP_DAYS = 1  # 이보다 오래된 기록은 지움 (가장 긴 잠금 시간보다 길게)

    def retry_after(self, key: str, max_fails: int | None = None, minutes: int | None = None) -> int:
        """최근 minutes분 동안 max_fails번 이상 틀렸으면 남은 초, 아니면 0 (기본값: LOGIN_* 설정)"""
        max_fails = settings.LOGIN_MAX_FAILS if max_fails is None else max_fails
        window = (settings.LOGIN_LOCK_MINUTES if minutes is None else minutes) * 60
        now = datetime.now()
        with database.SessionLocal() as db:
            recent = db.scalars(
                select(LoginFail.failed_at)
                .where(LoginFail.fail_key == key, LoginFail.failed_at > now - timedelta(seconds=window))
                .order_by(LoginFail.failed_at.desc()).limit(max_fails)
            ).all()
        if len(recent) < max_fails:
            return 0
        return max(1, int(window - (now - recent[-1]).total_seconds()) + 1)

    def fail(self, key: str) -> None:
        now = datetime.now()
        with database.SessionLocal() as db:
            db.add(LoginFail(fail_key=key, failed_at=now))
            if secrets.randbelow(100) == 0:  # 가끔 오래된 기록 정리
                db.execute(delete(LoginFail).where(LoginFail.failed_at < now - timedelta(days=self.KEEP_DAYS)))
            db.commit()

    def reset(self, key: str) -> None:
        with database.SessionLocal() as db:
            db.execute(delete(LoginFail).where(LoginFail.fail_key == key))
            db.commit()


login_limiter = LoginLimiter()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ---------- API ----------
@router.post("/signup", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def signup(data: UserCreate, db: Session = Depends(get_db)):
    email = data.email.lower()
    domains = settings.allowed_domains
    if domains and email.rsplit("@", 1)[-1] not in domains:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"학교 이메일({', '.join('@' + d for d in domains)})로만 가입할 수 있습니다.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 가입된 이메일입니다.")
    if db.scalar(select(User).where(User.student_no == data.student_no)):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 가입된 학번입니다.")
    user = User(email=email, password=hash_password(data.password), name=data.name, role="STUDENT",
                student_no=data.student_no)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # 같은 이메일·학번으로 동시에 가입한 경우 UNIQUE 에 걸림
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 가입된 이메일 또는 학번입니다.")
    db.refresh(user)
    return user


def _login_wait(ip_key: str, account_key: str) -> int:
    """IP+이메일 단위(짧게)와 계정 단위(길게) 중 더 오래 막힌 쪽의 남은 초"""
    return max(
        login_limiter.retry_after(ip_key),
        login_limiter.retry_after(account_key, settings.ACCOUNT_MAX_FAILS, settings.ACCOUNT_LOCK_MINUTES),
    )


@router.post("/login", response_model=Token)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """로그인 시도 제한 두 겹
    - IP+이메일: LOGIN_MAX_FAILS번 틀리면 LOGIN_LOCK_MINUTES분 (한 사람이 계속 틀리는 경우)
    - 계정(이메일) 단위: IP와 상관없이 ACCOUNT_MAX_FAILS번 틀리면 ACCOUNT_LOCK_MINUTES분
      (여러 IP를 바꿔 가며 한 계정의 비밀번호를 맞히려는 경우)
    없는 이메일도 똑같이 세서, 응답만으로 가입 여부를 알 수 없게 함"""
    email = data.email.lower()
    key = f"{_client_ip(request)}|{email}"
    account_key = f"acct|{email}"
    wait = _login_wait(key, account_key)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"로그인 시도가 너무 많습니다. {wait // 60 + 1}분 뒤에 다시 시도해 주세요.",
                            headers={"Retry-After": str(wait)})
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(data.password, user.password):
        login_limiter.fail(key)
        login_limiter.fail(account_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "이메일 또는 비밀번호가 올바르지 않습니다.")
    login_limiter.reset(key)
    login_limiter.reset(account_key)
    request.state.user_id = user.user_id
    return Token(access_token=create_access_token(user.user_id))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: PasswordChange, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """비밀번호 변경 (로그인 상태, 현재 비밀번호 확인). 관리자가 발급한 임시 비밀번호도 이걸로 바꿈.
    현재 비밀번호를 여러 번 틀리면 로그인과 같은 방식으로 잠김(429)."""
    key = f"pw-change|{user.user_id}"
    wait = login_limiter.retry_after(key)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"비밀번호를 여러 번 틀렸습니다. {wait // 60 + 1}분 뒤에 다시 시도해 주세요.",
                            headers={"Retry-After": str(wait)})
    if not verify_password(data.current_password, user.password):
        login_limiter.fail(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "현재 비밀번호가 올바르지 않습니다.")
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "새 비밀번호가 현재 비밀번호와 같습니다.")
    login_limiter.reset(key)
    user.password = hash_password(data.new_password)
    user.must_change_password = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(data: AccountDelete, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """회원 탈퇴 (앱스토어 필수 기능). 비밀번호로 본인 확인.
    회장인 동아리가 있으면 409 (회장 위임 후 탈퇴).
    회장이 없는 예전 동아리에서 마지막 남은 임원이어도 409 (다른 부원을 임원으로 지정한 뒤 탈퇴)."""
    if not verify_password(data.password, user.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "비밀번호가 올바르지 않습니다.")
    if user.role == "ADMIN":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "관리자 계정은 탈퇴할 수 없습니다.")

    president_of = db.scalars(
        select(Club.club_name).where(Club.president_id == user.user_id, Club.is_deleted.is_(False))
    ).all()
    if president_of:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"회장인 동아리가 있습니다: {', '.join(president_of)}. 다른 부원에게 회장을 위임한 뒤 탈퇴해 주세요.")

    my_officer_clubs = db.execute(
        select(Club.club_id, Club.club_name)
        .join(Membership, Membership.club_id == Club.club_id)
        .where(Membership.user_id == user.user_id, Membership.member_role == "OFFICER",
               Membership.status == "APPROVED", Club.is_deleted.is_(False))
        .with_for_update()
    ).all()
    blocked = []
    for club_id, club_name in my_officer_clubs:
        others = db.scalar(
            select(Membership.membership_id).where(
                Membership.club_id == club_id, Membership.member_role == "OFFICER",
                Membership.status == "APPROVED", Membership.user_id != user.user_id,
            ).limit(1)
        )
        if others is None:
            blocked.append(club_name)
    if blocked:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"마지막 임원인 동아리가 있습니다: {', '.join(blocked)}. 다른 부원을 임원으로 지정한 뒤 탈퇴해 주세요.")

    uid = user.user_id
    # 가입 상태 정리 + 신청서 내용 삭제
    db.execute(update(Membership).where(Membership.user_id == uid, Membership.status == "APPROVED")
               .values(status="LEFT", member_role="MEMBER", message=None))
    db.execute(update(Membership).where(Membership.user_id == uid, Membership.status == "PENDING")
               .values(status="CANCELED", message=None))
    db.execute(update(Membership).where(Membership.user_id == uid).values(message=None))
    db.execute(update(ClubRequest).where(ClubRequest.user_id == uid, ClubRequest.status == "PENDING")
               .values(status="CANCELED"))  # 대기 중인 동아리 등록 신청 취소
    db.execute(delete(Favorite).where(Favorite.user_id == uid))
    db.execute(delete(Notification).where(Notification.user_id == uid))
    db.execute(delete(AiRequestLog).where(AiRequestLog.user_id == uid))
    # 계정은 남기되 개인정보를 지움 (게시물·댓글 작성자 표시용). 같은 이메일로 다시 가입 가능.
    user.name = DELETED_NAME
    user.email = f"deleted_{uid}_{secrets.token_hex(4)}{DELETED_EMAIL_SUFFIX}"
    user.password = hash_password(secrets.token_urlsafe(32))
    user.student_no = None  # 같은 학번으로 다시 가입할 수 있게 비움
    user.role = "STUDENT"
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
