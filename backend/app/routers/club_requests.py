"""동아리 등록 신청: 새 동아리 등록(NEW_CLUB) / 기존 동아리 회장 인수(TAKEOVER).

흐름
- 재학생이 앱에서 신청 (한 번에 대기 중인 신청은 1건만)
- 관리자가 동아리 명단(총동연·학생지원과)과 학번·이름을 대조해 승인/거절
- 승인
  - NEW_CLUB : 동아리가 바로 만들어지고 신청자가 회장(임원)
  - TAKEOVER : 신청자가 그 동아리 회장(임원). 부원이 아니면 자동으로 가입 처리, 기존 회장은 부원
- 결과는 신청자에게 알림으로 전달
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.admin_log import record_admin
from app.database import get_db
from app.models import Club, ClubRequest, Membership, Notification, User
from app.schemas import ClubRequestAdminOut, ClubRequestCreate, ClubRequestOut, ClubRequestReject, ClubRequestStatus
from app.security import get_club_or_404, get_current_user, get_membership, lock_club, require_admin

router = APIRouter(tags=["동아리 등록 신청"])
admin_router = APIRouter(prefix="/admin", tags=["관리자"], dependencies=[Depends(require_admin)])

TYPE_LABELS = {"NEW_CLUB": "동아리 등록", "TAKEOVER": "회장 인수"}


def _name_taken(db: Session, name: str) -> bool:
    return db.scalar(select(Club.club_id).where(Club.club_name == name)) is not None


def _out(db: Session, r: ClubRequest) -> ClubRequestOut:
    out = ClubRequestOut.model_validate(r)
    if r.request_type == "TAKEOVER" and r.club_id is not None:
        club = db.get(Club, r.club_id)
        if club is not None:
            out = out.model_copy(update={"club_name": club.club_name})
    return out


def _notify(db: Session, user_id: int, text: str) -> None:
    db.add(Notification(user_id=user_id, message=text[:255]))


def _get_or_404(db: Session, request_id: int) -> ClubRequest:
    r = db.get(ClubRequest, request_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "신청을 찾을 수 없어요.")
    return r


def _close(db: Session, r: ClubRequest, new_status: str, **values) -> bool:
    """대기 중일 때만 상태를 바꿈 (관리자 두 명이 동시에 처리하거나, 처리 중에 신청자가 취소한 경우 대비)"""
    result = db.execute(
        update(ClubRequest)
        .where(ClubRequest.request_id == r.request_id, ClubRequest.status == "PENDING")
        .values(status=new_status, **values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


# ---------- 재학생 ----------
@router.post("/club-requests", response_model=ClubRequestOut, status_code=status.HTTP_201_CREATED)
def create_request(data: ClubRequestCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == "ADMIN":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "관리자는 동아리를 직접 등록할 수 있어요.")
    pending = db.scalar(select(ClubRequest.request_id).where(
        ClubRequest.user_id == user.user_id, ClubRequest.status == "PENDING"))
    if pending is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "처리 대기 중인 신청이 있어요. 결과가 나온 뒤 다시 신청해 주세요.")

    if data.request_type == "NEW_CLUB":
        name = data.club_name.strip()
        if _name_taken(db, name):
            raise HTTPException(status.HTTP_409_CONFLICT, "같은 이름의 동아리가 이미 있어요.")
        r = ClubRequest(user_id=user.user_id, request_type="NEW_CLUB", club_name=name, category=data.category,
                        description=data.description, position=data.position, message=data.message)
    else:
        club = get_club_or_404(db, data.club_id)
        if club.president_id == user.user_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "이미 이 동아리의 회장이에요.")
        r = ClubRequest(user_id=user.user_id, request_type="TAKEOVER", club_id=club.club_id,
                        position=data.position, message=data.message)
    db.add(r)
    db.commit()
    db.refresh(r)
    return _out(db, r)


@router.get("/club-requests/me", response_model=list[ClubRequestOut])
def my_requests(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(ClubRequest).where(ClubRequest.user_id == user.user_id)
                      .order_by(ClubRequest.created_at.desc(), ClubRequest.request_id.desc())).all()
    return [_out(db, r) for r in rows]


@router.post("/club-requests/{request_id}/cancel", response_model=ClubRequestOut)
def cancel_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _get_or_404(db, request_id)
    if r.user_id != user.user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "신청을 찾을 수 없어요.")
    if not _close(db, r, "CANCELED"):
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "대기 중인 신청만 취소할 수 있어요.")
    db.commit()
    db.refresh(r)
    return _out(db, r)


# ---------- 관리자 ----------
@admin_router.get("/club-requests", response_model=list[ClubRequestAdminOut])
def list_requests(status_: ClubRequestStatus = Query(default="PENDING", alias="status"), db: Session = Depends(get_db)):
    rows = db.execute(
        select(ClubRequest, User).join(User, User.user_id == ClubRequest.user_id)
        .where(ClubRequest.status == status_)
        .order_by(ClubRequest.created_at, ClubRequest.request_id)
    ).all()
    out = []
    for r, u in rows:
        president_name = None
        if r.request_type == "TAKEOVER" and r.club_id is not None:
            club = db.get(Club, r.club_id)
            if club is not None and club.president_id is not None:
                p = db.get(User, club.president_id)
                president_name = p.name if p else None
        base = _out(db, r).model_dump()
        out.append(ClubRequestAdminOut(**base, user_name=u.name, user_email=u.email,
                                       user_student_no=u.student_no, current_president_name=president_name))
    return out


@admin_router.post("/club-requests/{request_id}/approve", response_model=ClubRequestOut)
def approve_request(request_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    r = _get_or_404(db, request_id)
    if r.status != "PENDING":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "대기 중인 신청만 처리할 수 있어요.")
    now = datetime.now()

    if r.request_type == "NEW_CLUB":
        if _name_taken(db, r.club_name):
            raise HTTPException(status.HTTP_409_CONFLICT, "같은 이름의 동아리가 이미 있어요. 거절 후 다른 이름으로 다시 신청하게 해 주세요.")
        club = Club(club_name=r.club_name, category=r.category, description=r.description, president_id=r.user_id)
        db.add(club)
        db.flush()
        db.add(Membership(user_id=r.user_id, club_id=club.club_id, member_role="OFFICER", status="APPROVED",
                          approved_at=now))
        club_id, club_name = club.club_id, club.club_name
    else:
        club = lock_club(db, r.club_id) if r.club_id is not None else None
        if club is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "동아리를 찾을 수 없어요.")
        old_president_id = club.president_id
        m = get_membership(db, r.user_id, club.club_id)
        if m is None:
            db.add(Membership(user_id=r.user_id, club_id=club.club_id, member_role="OFFICER", status="APPROVED",
                              approved_at=now))
        else:
            values = {"member_role": "OFFICER", "status": "APPROVED", "reject_reason": None}
            if m.status != "APPROVED":
                values["approved_at"] = now
            db.execute(update(Membership).where(Membership.membership_id == m.membership_id).values(**values)
                       .execution_options(synchronize_session=False))
        if old_president_id is not None and old_president_id != r.user_id:
            db.execute(update(Membership)
                       .where(Membership.user_id == old_president_id, Membership.club_id == club.club_id,
                              Membership.status == "APPROVED")
                       .values(member_role="MEMBER").execution_options(synchronize_session=False))
            _notify(db, old_president_id, f"[{club.club_name}] 관리자 승인으로 회장이 변경되어 부원으로 변경됐어요.")
        club.president_id = r.user_id
        club_id, club_name = club.club_id, club.club_name

    if not _close(db, r, "APPROVED", club_id=club_id, processed_at=now, processed_by=admin.user_id):
        db.rollback()  # 그 사이 취소·처리된 경우: 만든 동아리·변경도 모두 되돌림
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "대기 중인 신청만 처리할 수 있어요.")
    _notify(db, r.user_id, f"[{club_name}] {TYPE_LABELS[r.request_type]} 신청이 승인됐어요. 이제 회장이에요.")
    record_admin(db, admin, "CLUB_REQUEST_APPROVE", f"club_request:{r.request_id}", f"{r.request_type} {club_name}")
    db.commit()
    db.refresh(r)
    return _out(db, r)


@admin_router.post("/club-requests/{request_id}/reject", response_model=ClubRequestOut)
def reject_request(request_id: int, data: ClubRequestReject | None = None, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    r = _get_or_404(db, request_id)
    reason = data.reason if data else None
    if not _close(db, r, "REJECTED", reject_reason=reason, processed_at=datetime.now(), processed_by=admin.user_id):
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "대기 중인 신청만 처리할 수 있어요.")
    _notify(db, r.user_id, f"{TYPE_LABELS[r.request_type]} 신청이 거절됐어요." + (f" 사유: {reason}" if reason else ""))
    record_admin(db, admin, "CLUB_REQUEST_REJECT", f"club_request:{r.request_id}", reason)
    db.commit()
    db.refresh(r)
    return _out(db, r)
