"""시스템관리자: 사용자 목록 / OFFICER(동아리 등록 권한) 지정·회수 / 임원 목록 (FR11) / 임시 비밀번호 발급."""
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.mailer import MailError, send_mail
from app.models import Club, Membership, User
from app.schemas import MailTest, OfficerClub, OfficerOut, RoleUpdate, TempPasswordOut, UserOut, UserRole
from app.admin_log import record_admin
from app.security import DELETED_EMAIL_SUFFIX, hash_password, like_pattern, require_admin

router = APIRouter(prefix="/admin", tags=["관리자"], dependencies=[Depends(require_admin)])


@router.get("/users", response_model=list[UserOut])
def list_users(
    role: UserRole | None = None,
    q: str | None = Query(default=None, max_length=100, description="이름·이메일·학번 검색"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.email.not_like(f"%{DELETED_EMAIL_SUFFIX}"))  # 탈퇴한 계정 제외
    if role:
        stmt = stmt.where(User.role == role)
    if q:
        like = like_pattern(q)
        stmt = stmt.where(or_(User.name.like(like, escape="\\"), User.email.like(like, escape="\\"),
                              User.student_no.like(like, escape="\\")))
    return db.scalars(stmt.order_by(User.user_id).offset(skip).limit(limit)).all()


@router.patch("/users/{user_id}/role", response_model=UserOut)
def change_role(user_id: int, data: RoleUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """OFFICER(동아리 등록 권한) 지정 또는 STUDENT로 회수.
    회수해도 이미 임원인 동아리의 임원 권한은 그대로 유지 (새 동아리 등록만 막음)."""
    user = db.get(User, user_id)
    if user is None or user.email.endswith(DELETED_EMAIL_SUFFIX):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "사용자를 찾을 수 없어요.")
    if user.role == "ADMIN":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "관리자 계정의 권한은 변경할 수 없어요.")
    before = user.role
    user.role = data.role
    record_admin(db, admin, "ROLE_CHANGE", f"user:{user.user_id}", f"{user.name}: {before} → {data.role}")
    db.commit()
    db.refresh(user)
    return user


@router.get("/officers", response_model=list[OfficerOut])
def list_officers(db: Session = Depends(get_db)):
    """user.role='OFFICER'인 사용자 + 임원으로 소속된 동아리 (FR11-03)"""
    officers = db.scalars(select(User).where(User.role == "OFFICER").order_by(User.name)).all()
    result = []
    for u in officers:
        clubs = db.execute(
            select(Club.club_id, Club.club_name)
            .join(Membership, Membership.club_id == Club.club_id)
            .where(
                Membership.user_id == u.user_id,
                Membership.member_role == "OFFICER",
                Membership.status == "APPROVED",
                Club.is_deleted.is_(False),
            )
            .order_by(Club.club_name)
        ).all()
        result.append(OfficerOut(user_id=u.user_id, name=u.name, email=u.email,
                                 clubs=[OfficerClub(club_id=c.club_id, club_name=c.club_name) for c in clubs]))
    return result


# 헷갈리기 쉬운 글자(0/O, 1/l/I) 제외
_TEMP_CHARS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@router.post("/users/{user_id}/temp-password", response_model=TempPasswordOut)
def issue_temp_password(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """비밀번호를 잊은 사용자에게 임시 비밀번호 발급 (본인 확인은 관리자가 직접).
    응답에서 한 번만 보여주고, 사용자는 다음 로그인 때 반드시 새 비밀번호로 바꿔야 함."""
    user = db.get(User, user_id)
    if user is None or user.email.endswith(DELETED_EMAIL_SUFFIX):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "사용자를 찾을 수 없어요.")
    if user.role == "ADMIN":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "관리자 계정은 임시 비밀번호를 발급할 수 없어요.")
    temp = "".join(secrets.choice(_TEMP_CHARS) for _ in range(10))
    user.password = hash_password(temp)
    user.must_change_password = True
    user.token_version = (user.token_version or 0) + 1  # 이미 로그인된 기기(분실 폰 등)는 모두 로그아웃
    record_admin(db, admin, "TEMP_PASSWORD", f"user:{user.user_id}", user.name)  # 임시 비밀번호 자체는 남기지 않음
    db.commit()
    return TempPasswordOut(temp_password=temp)
@router.post("/mail-test")
def mail_test(data: MailTest):
    """메일 발송 설정 확인용: 관리자가 입력한 주소로 테스트 메일 1통 (서버 배포 후 SMTP 확인, 학교 메일 스팸 여부 확인)"""
    try:
        send_mail(data.to, "[Club-it] 메일 발송 테스트",
                  "Club-it 서버의 메일 발송 설정이 정상이에요.\n이 메일이 스팸함에 있었다면 '스팸 아님'으로 표시해 주세요.")
    except MailError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "메일 발송에 실패했어요. 서버 로그와 SMTP 설정을 확인하세요.")
    return {"sent": True, "backend": settings.MAIL_BACKEND}
