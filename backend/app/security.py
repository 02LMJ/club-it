"""비밀번호 암호화, 로그인 토큰(JWT), 현재 사용자/권한 확인."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Club, Membership, User

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except ValueError:
        return False


def create_access_token(user_id: int, version: int = 0) -> str:
    """ver: User.token_version. 비밀번호를 바꾸면 버전이 올라가서 예전 토큰은 거절됨"""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "ver": version, "exp": expire}, settings.JWT_SECRET, algorithm=ALGORITHM)


def token_for(user: User) -> str:
    return create_access_token(user.user_id, user.token_version or 0)


def _user_from_token(db: Session, token: str) -> User | None:
    """토큰이 맞고, 탈퇴하지 않았고, 비밀번호 변경 전에 발급된 토큰이 아니면 사용자. 아니면 None"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        version = int(payload.get("ver", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None
    user = db.get(User, user_id)
    if user is None or user.email.endswith(DELETED_EMAIL_SUFFIX) or version != (user.token_version or 0):
        return None
    return user


def like_pattern(q: str) -> str:
    """검색어를 LIKE '%...%' 패턴으로. 사용자가 넣은 % _ 는 글자 그대로 찾도록 escape (escape 문자: \\)"""
    q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{q}%"


DELETED_EMAIL_SUFFIX = "@deleted.invalid"  # 탈퇴한 계정 표시 (auth.delete_me 참고)


def get_current_user(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 필요해요.")
    user = _user_from_token(db, cred.credentials)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 만료됐어요. 다시 로그인해 주세요.")
    request.state.user_id = user.user_id  # 요청 로그에 남김
    return user


def get_optional_user(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """로그인 안 해도 되는 API에서, 토큰이 있으면 사용자 정보를 함께 쓰기 위함 (잘못된 토큰은 무시)"""
    if cred is None:
        return None
    user = _user_from_token(db, cred.credentials)
    if user is None:
        return None
    request.state.user_id = user.user_id
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "ADMIN":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "시스템관리자만 가능해요.")
    return user


# ---------- 공통 조회/권한 도우미 ----------
def get_club_or_404(db: Session, club_id: int) -> Club:
    club = db.get(Club, club_id)
    if club is None or club.is_deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "동아리를 찾을 수 없어요.")
    return club


def get_membership(db: Session, user_id: int, club_id: int) -> Membership | None:
    return db.scalar(
        select(Membership).where(Membership.user_id == user_id, Membership.club_id == club_id)
    )


def is_officer(db: Session, user: User, club_id: int, *, allow_admin: bool = False) -> bool:
    """동아리 임원 판별: member_role='OFFICER' AND status='APPROVED'.
    allow_admin=True인 곳(게시물·댓글 삭제, 동아리 수정·삭제)에서만 관리자도 통과.
    가입 관리·글쓰기·부원 목록은 동아리 자율이라 관리자도 불가 (최소 권한)."""
    if allow_admin and user.role == "ADMIN":
        return True
    m = get_membership(db, user.user_id, club_id)
    return m is not None and m.member_role == "OFFICER" and m.status == "APPROVED"


def is_member(db: Session, user: User | None, club_id: int) -> bool:
    """동아리 부원(임원 포함, 승인된 사람) 여부. 부원 전용 글 열람 판단에 사용."""
    if user is None:
        return False
    m = get_membership(db, user.user_id, club_id)
    return m is not None and m.status == "APPROVED"


def lock_club(db: Session, club_id: int) -> Club:
    """동아리 행을 잠가서(SELECT ... FOR UPDATE) 같은 동아리의 임원 변경·탈퇴를 한 번에 하나씩 처리.
    '마지막 임원' 검사를 두 요청이 동시에 통과해 임원이 0명이 되는 상황을 막습니다.
    (MySQL에서 동작, 테스트용 SQLite에서는 잠금 없이 그냥 조회)"""
    club = db.scalar(select(Club).where(Club.club_id == club_id).with_for_update())
    if club is None or club.is_deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "동아리를 찾을 수 없어요.")
    return club


def require_officer(db: Session, user: User, club_id: int, *, allow_admin: bool = False) -> None:
    if not is_officer(db, user, club_id, allow_admin=allow_admin):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "동아리 임원만 가능해요.")