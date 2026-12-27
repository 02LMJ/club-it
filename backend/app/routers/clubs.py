"""동아리 조회 / 등록.

등록 권한: user.role이 OFFICER(관리자가 지정한 전역 권한) 또는 ADMIN (요구사항 UD-04, FR11)
등록하면 club 1행 + 등록자의 membership(OFFICER, APPROVED) 1행을 함께 생성.
수정: 해당 동아리 임원 또는 관리자 / 삭제: 관리자만 (소프트 삭제)
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Club, Favorite, Membership, User
from app.schemas import ClubCreate, ClubOut, ClubUpdate
from app.admin_log import record_admin
from app.security import get_club_or_404, get_current_user, get_optional_user, like_pattern, require_admin, require_officer

router = APIRouter(prefix="/clubs", tags=["동아리"])


def _enrich(db: Session, clubs: list[Club], user: User | None) -> list[ClubOut]:
    """멤버 수, (로그인 시) 즐겨찾기 여부·내 가입 상태를 붙여서 반환"""
    ids = [c.club_id for c in clubs]
    if not ids:
        return []
    counts = dict(db.execute(
        select(Membership.club_id, func.count())
        .where(Membership.club_id.in_(ids), Membership.status == "APPROVED")
        .group_by(Membership.club_id)
    ).all())
    favs: set[int] = set()
    mine: dict[int, Membership] = {}
    if user is not None:
        favs = set(db.scalars(select(Favorite.club_id).where(
            Favorite.user_id == user.user_id, Favorite.club_id.in_(ids))).all())
        mine = {m.club_id: m for m in db.scalars(select(Membership).where(
            Membership.user_id == user.user_id, Membership.club_id.in_(ids))).all()}
    out = []
    for c in clubs:
        m = mine.get(c.club_id)
        out.append(ClubOut.model_validate(c).model_copy(update={
            "member_count": counts.get(c.club_id, 0),
            "is_favorite": c.club_id in favs,
            "my_status": m.status if m else None,
            "my_role": m.member_role if m and m.status == "APPROVED" else None,
            "is_president": user is not None and c.president_id == user.user_id,
        }))
    return out


@router.get("", response_model=list[ClubOut])
def list_clubs(
    q: str | None = Query(default=None, max_length=100, description="이름·소개 검색어"),
    category: str | None = None,
    recruiting: bool | None = Query(default=None, description="true면 모집 중인 동아리만"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    stmt = select(Club).where(Club.is_deleted.is_(False))
    if q:
        like = like_pattern(q)
        stmt = stmt.where(or_(Club.club_name.like(like, escape="\\"), Club.description.like(like, escape="\\")))
    if category:
        stmt = stmt.where(Club.category == category)
    if recruiting is not None:
        stmt = stmt.where(Club.recruit_status.is_(recruiting))
    clubs = db.scalars(stmt.order_by(Club.club_id).offset(skip).limit(limit)).all()
    return _enrich(db, list(clubs), user)


@router.get("/{club_id}", response_model=ClubOut)
def get_club(club_id: int, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)):
    return _enrich(db, [get_club_or_404(db, club_id)], user)[0]


@router.post("", response_model=ClubOut, status_code=status.HTTP_201_CREATED)
def create_club(data: ClubCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in ("OFFICER", "ADMIN"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "동아리 등록 권한(OFFICER)이 있는 사용자만 가능해요.")
    if db.scalar(select(Club).where(Club.club_name == data.club_name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "같은 이름의 동아리가 이미 있어요.")
    club = Club(**data.model_dump(), president_id=user.user_id)  # 등록한 사람이 회장
    db.add(club)
    db.flush()  # club_id 받기
    db.add(Membership(user_id=user.user_id, club_id=club.club_id, member_role="OFFICER", status="APPROVED",
                      approved_at=datetime.now()))
    db.commit()
    db.refresh(club)
    return _enrich(db, [club], user)[0]

@router.patch("/{club_id}", response_model=ClubOut)
def update_club(
    club_id: int,
    data: ClubUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """동아리 정보·모집 여부 수정. 해당 동아리 임원(또는 관리자)만 가능."""
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id, allow_admin=True)
    changes = data.model_dump(exclude_unset=True)
    new_name = changes.get("club_name")
    if new_name and new_name != club.club_name:
        if db.scalar(select(Club).where(Club.club_name == new_name)):
            raise HTTPException(status.HTTP_409_CONFLICT, "같은 이름의 동아리가 이미 있어요.")
    for field, value in changes.items():
        if value is None and field in ("club_name", "recruit_status"):
            continue  # NOT NULL 컬럼은 null로 못 바꿈
        setattr(club, field, value)
    db.commit()
    db.refresh(club)
    return _enrich(db, [club], user)[0]


@router.delete("/{club_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_club(
    club_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """동아리 삭제 = is_deleted 를 TRUE 로 바꾸는 소프트 삭제 (클래스 문서 Club.delete()). 관리자만 가능."""
    club = get_club_or_404(db, club_id)
    club.is_deleted = True
    club.recruit_status = False
    record_admin(db, user, "CLUB_DELETE", f"club:{club.club_id}", club.club_name)
    db.commit()
