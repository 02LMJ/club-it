"""초대 링크: 임원이 만든 링크(clubit.kr/join/{code})를 열면 그 동아리 가입 신청 화면으로 연결.

- 초대 링크로 신청하면 모집 중이 아니어도 신청 가능. 승인은 일반 신청과 똑같이 임원이 함 (구분 표시 없음)
  → 링크가 밖으로 퍼져도 생기는 건 '가입 신청'뿐이라 임원이 걸러낼 수 있음
- 만들기·조회·만료일 변경·끄기: 그 동아리 임원. 동아리당 링크 하나
  - 기본은 만료 없음. 원하면 만료일(날짜)을 정하거나 바꿀 수 있음 → 그날 23:59:59까지 유효, 바꿔도 링크 주소는 그대로
  - 유효한 링크가 있으면 '만들기'는 기존 링크를 그대로 돌려줌. 막으려면 '끄기'(끈 뒤 다시 만들면 새 주소)
- 코드는 헷갈리는 글자(0/O, 1/I/L)를 뺀 8자리. 대소문자·공백·하이픈은 무시하고 비교
- 잘못된 코드로 열면 사용자당 10분에 10번까지 (추측 방지)
"""
import secrets
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Club, Membership, User
from app.routers.auth import login_limiter
from app.schemas import InviteCodeCreate, InviteCodeOut, InvitePreview
from app.security import get_club_or_404, get_current_user, require_officer

router = APIRouter(tags=["초대 코드"])

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 0 O 1 I L 제외
CODE_LENGTH = 8
MAX_FAILS, LOCK_MINUTES = 10, 10


def _new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalize(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def _alive(club: Club) -> bool:
    """링크가 있고, 만료가 없거나 아직 만료 전"""
    return bool(club.invite_code) and (club.invite_expires_at is None or club.invite_expires_at > datetime.now())


def _expiry(expires_on: date | None) -> datetime | None:
    """만료일 → 그날 23:59:59 (서버 시간 = 한국 시간). 오늘~1년 뒤까지만"""
    if expires_on is None:
        return None
    today = date.today()
    if expires_on < today or expires_on > today + timedelta(days=365):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "만료일은 오늘부터 1년 이내로 정해 주세요.")
    return datetime.combine(expires_on, time(23, 59, 59))


def _current(club: Club) -> InviteCodeOut:
    if _alive(club):
        return InviteCodeOut(code=club.invite_code, expires_at=club.invite_expires_at)
    return InviteCodeOut(code=None, expires_at=None)


@router.post("/clubs/{club_id}/invite-code", response_model=InviteCodeOut)
def issue_code(club_id: int, data: InviteCodeCreate | None = None, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    """초대 링크 만들기. 동아리당 링크는 하나: 아직 유효한 링크가 있으면 새로 만들지 않고 그대로 돌려줌
    (이미 공유한 링크가 막히지 않도록). 링크가 없거나 만료됐을 때만 새로 만듦."""
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    current = _current(club)
    if current.code is not None:
        return current
    expires_at = _expiry(data.expires_on if data else None)
    for _ in range(5):  # 다른 동아리 코드와 겹치면(극히 드묾) 다시 만듦
        code = _new_code()
        if db.scalar(select(Club.club_id).where(Club.invite_code == code)) is None:
            break
    club.invite_code = code
    club.invite_expires_at = expires_at
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "잠시 후 다시 시도해 주세요.")
    db.refresh(club)
    return _current(club)


@router.get("/clubs/{club_id}/invite-code", response_model=InviteCodeOut)
def get_code(club_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    return _current(club)


@router.patch("/clubs/{club_id}/invite-code", response_model=InviteCodeOut)
def change_expiry(club_id: int, data: InviteCodeCreate, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """지금 링크의 만료일만 바꿈 (링크 주소는 그대로라 이미 공유한 링크도 계속 유효). expires_on 비우면 만료 없음"""
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    if not _alive(club):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "사용 중인 초대 링크가 없습니다. 먼저 링크를 만들어 주세요.")
    club.invite_expires_at = _expiry(data.expires_on)
    db.commit()
    db.refresh(club)
    return _current(club)


@router.delete("/clubs/{club_id}/invite-code", status_code=status.HTTP_204_NO_CONTENT)
def disable_code(club_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    club.invite_code = None
    club.invite_expires_at = None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def invite_valid(club: Club, code: str | None) -> bool:
    """이 동아리의 유효한 초대 코드인지 (가입 신청에서 모집 여부 검사를 건너뛸 때 사용)"""
    return bool(code) and _alive(club) and normalize(code) == club.invite_code


def check_guess_limit(user: User) -> str:
    key = f"invite|{user.user_id}"
    wait = login_limiter.retry_after(key, MAX_FAILS, LOCK_MINUTES)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"초대 링크를 여러 번 잘못 열었습니다. {wait // 60 + 1}분 뒤에 다시 시도해 주세요.",
                            headers={"Retry-After": str(wait)})
    return key


@router.get("/invites/{code}", response_model=InvitePreview)
def preview_invite(code: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """초대 링크(clubit.kr/join/{code})를 열면 호출 → 동아리 정보를 보여주고 가입 신청 화면으로.
    가입은 하지 않음. 신청은 POST /clubs/{club_id}/join 에 invite_code 를 함께 보내면 모집 중이 아니어도 가능."""
    key = check_guess_limit(user)
    club = db.scalar(select(Club).where(Club.invite_code == normalize(code), Club.is_deleted.is_(False)))
    if club is None or not invite_valid(club, code):
        login_limiter.fail(key)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "초대 링크가 올바르지 않거나 만료되었습니다.")
    login_limiter.reset(key)
    count = db.scalar(select(func.count()).select_from(Membership).where(
        Membership.club_id == club.club_id, Membership.status == "APPROVED")) or 0
    return InvitePreview(club_id=club.club_id, club_name=club.club_name, category=club.category,
                         description=club.description, member_count=count)
