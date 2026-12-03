"""가입신청 / 신청취소 / 승인·거절 / 부원 목록 / 탈퇴·내보내기·역할 변경 / 내 동아리.

가입 상태 흐름 (models.MEMBER_STATUSES)
  PENDING ─승인→ APPROVED ─본인 탈퇴→ LEFT
     │                    └─임원이 내보냄→ REMOVED
     ├─거절→ REJECTED
     └─취소→ CANCELED
  REJECTED·CANCELED·LEFT·REMOVED 에서는 다시 신청 가능 (UNIQUE(user_id, club_id) 때문에 같은 행을 재사용)

동시 요청 대비
- 상태를 바꿀 때는 "읽고 → 확인하고 → 저장"이 아니라, "지금 상태가 X일 때만 바꿔라"는 조건부 UPDATE를 씁니다.
  그래서 승인과 취소가 동시에 와도 먼저 저장된 쪽만 적용되고, 늦은 쪽은 실패 응답을 받습니다.
- 같은 사람이 동시에 두 번 신청해 UNIQUE 제약에 걸리면 500이 아니라 409로 응답합니다.
- 임원 변경·탈퇴·내보내기는 동아리 행을 잠가서(lock_club) 하나씩 처리합니다. (마지막 임원 보호)
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import REAPPLY_STATUSES, Club, Membership, Notification, User
from app.schemas import (
    ApplicationOut,
    BulkDecision,
    BulkDecisionOut,
    JoinRequest,
    MemberRemove,
    MemberRoleUpdate,
    MembershipDecision,
    MembershipOut,
    PresidentTransfer,
    MemberStatus,
    MyMembershipOut,
)
from app.routers.auth import login_limiter
from app.routers.invites import check_guess_limit, invite_valid
from app.security import get_club_or_404, get_current_user, get_membership, lock_club, require_officer

router = APIRouter(tags=["가입신청"])


def _with_user(m: Membership, u: User, president_id: int | None = None) -> ApplicationOut:
    return ApplicationOut.model_validate(
        {**MembershipOut.model_validate(m).model_dump(), "user_name": u.name, "user_email": u.email,
         "user_student_no": u.student_no, "is_president": president_id is not None and u.user_id == president_id}
    )


def _set_if(db: Session, membership_id: int, allowed: tuple[str, ...], **values) -> bool:
    """membership 상태가 allowed 중 하나일 때만 values로 바꿈. 바뀌었으면 True (조건부 UPDATE)"""
    result = db.execute(
        update(Membership)
        .where(Membership.membership_id == membership_id, Membership.status.in_(allowed))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def _officer_count(db: Session, club_id: int, exclude_membership_id: int | None = None) -> int:
    """임원 수. 잠금 읽기(FOR UPDATE)로 최신 값을 읽어, 동시에 강등·탈퇴해도 임원이 0명이 되지 않게 함"""
    stmt = select(Membership.membership_id).where(
        Membership.club_id == club_id, Membership.member_role == "OFFICER", Membership.status == "APPROVED"
    )
    if exclude_membership_id is not None:
        stmt = stmt.where(Membership.membership_id != exclude_membership_id)
    return len(db.scalars(stmt.with_for_update()).all())


def _member_of_club_or_404(db: Session, club_id: int, membership_id: int) -> Membership:
    m = db.get(Membership, membership_id)
    if m is None or m.club_id != club_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "신청 내역을 찾을 수 없습니다.")
    return m


def _notify(db: Session, user_id: int, club: Club, text: str) -> None:
    db.add(Notification(user_id=user_id, message=f"[{club.club_name}] {text}"[:255]))


def _reload(db: Session, m: Membership) -> Membership:
    db.refresh(m)
    return m


# ----- 재학생 -----
@router.post("/clubs/{club_id}/join", response_model=MembershipOut, status_code=status.HTTP_201_CREATED)
def apply_join(
    club_id: int,
    data: JoinRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    club = get_club_or_404(db, club_id)
    code = data.invite_code if data else None
    if not club.recruit_status:
        # 임원이 준 초대 링크로 들어온 경우만 모집 기간이 아니어도 신청 가능 (승인은 똑같이 임원이)
        if code:
            key = check_guess_limit(user)
            if not invite_valid(club, code):
                login_limiter.fail(key)
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "초대 링크가 올바르지 않거나 만료되었습니다.")
        else:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "현재 모집 중이 아닌 동아리입니다.")
    message = data.message if data else None
    already = HTTPException(status.HTTP_409_CONFLICT, "이미 신청했거나 가입된 동아리입니다.")
    m = get_membership(db, user.user_id, club_id)
    if m:
        if m.status in ("PENDING", "APPROVED"):
            raise already
        # 거절·취소·탈퇴·내보냄 상태였던 행을 다시 대기 상태로 (동시에 두 번 와도 한 번만 성공)
        ok = _set_if(db, m.membership_id, REAPPLY_STATUSES, status="PENDING", member_role="MEMBER",
                     reject_reason=None, message=message, join_date=datetime.now(), approved_at=None)
        if not ok:
            db.rollback()
            raise already
        db.commit()
        return _reload(db, m)

    m = Membership(user_id=user.user_id, club_id=club_id, message=message)
    db.add(m)
    try:
        db.commit()
    except IntegrityError:  # 같은 사람이 동시에 신청해 UNIQUE(user_id, club_id)에 걸린 경우
        db.rollback()
        raise already
    return _reload(db, m)


@router.post("/clubs/{club_id}/join/cancel", response_model=MembershipOut)
def cancel_join(club_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = get_membership(db, user.user_id, club_id)
    if m is None or not _set_if(db, m.membership_id, ("PENDING",), status="CANCELED"):
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "취소할 수 있는 대기 중 신청이 없습니다.")
    db.commit()
    return _reload(db, m)


@router.post("/clubs/{club_id}/leave", response_model=MembershipOut)
def leave_club(club_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """동아리 탈퇴 (본인). 회장은 다른 부원에게 회장을 위임한 뒤에만 탈퇴할 수 있음.
    (회장이 없는 예전 동아리는 마지막 남은 임원이 다른 부원을 임원으로 지정한 뒤 탈퇴)"""
    club = lock_club(db, club_id)
    m = get_membership(db, user.user_id, club_id)
    if m is None or m.status != "APPROVED":
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "가입된 동아리가 아닙니다.")
    if club.president_id == user.user_id:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "회장은 탈퇴할 수 없습니다. 다른 부원에게 회장을 위임한 뒤 탈퇴해 주세요.")
    if m.member_role == "OFFICER" and _officer_count(db, club_id, exclude_membership_id=m.membership_id) == 0:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "마지막 임원은 탈퇴할 수 없습니다. 다른 부원을 임원으로 지정한 뒤 탈퇴해 주세요.")
    _set_if(db, m.membership_id, ("APPROVED",), status="LEFT", member_role="MEMBER")
    db.commit()
    return _reload(db, m)


@router.get("/me/memberships", response_model=list[MyMembershipOut])
def my_memberships(
    status_: MemberStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Membership, Club)
        .join(Club, Club.club_id == Membership.club_id)
        .where(Membership.user_id == user.user_id, Club.is_deleted.is_(False))
    )
    if status_:
        stmt = stmt.where(Membership.status == status_)
    rows = db.execute(stmt.order_by(Membership.join_date.desc())).all()
    return [
        MyMembershipOut.model_validate(
            {**MembershipOut.model_validate(m).model_dump(), "club_name": c.club_name}
        )
        for m, c in rows
    ]


# ----- 동아리 임원 -----
@router.get("/clubs/{club_id}/applications", response_model=list[ApplicationOut])
def list_applications(
    club_id: int,
    status_: MemberStatus = Query(default="PENDING", alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    rows = db.execute(
        select(Membership, User)
        .join(User, User.user_id == Membership.user_id)
        .where(Membership.club_id == club_id, Membership.status == status_)
        .order_by(Membership.join_date)
    ).all()
    return [_with_user(m, u) for m, u in rows]


@router.patch("/clubs/{club_id}/applications/{membership_id}", response_model=MembershipOut)
def decide_application(
    club_id: int,
    membership_id: int,
    data: MembershipDecision,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    m = _member_of_club_or_404(db, club_id, membership_id)
    approved = data.status == "APPROVED"
    ok = _set_if(
        db, membership_id, ("PENDING",),
        status=data.status,
        reject_reason=None if approved else data.reject_reason,
        approved_at=datetime.now() if approved else None,
    )
    if not ok:  # 이미 처리됐거나, 그 사이 신청자가 취소한 경우
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "대기 중인 신청만 처리할 수 있습니다.")
    _notify(db, m.user_id, club, f"가입 신청이 {'승인' if approved else '거절'}되었습니다.")
    db.commit()
    return _reload(db, m)


@router.post("/clubs/{club_id}/applications/bulk", response_model=BulkDecisionOut)
def decide_applications_bulk(
    club_id: int,
    data: BulkDecision,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """신청 관리 화면에서 체크한 신청들을 한 번에 승인/거절 (전체 선택 포함).
    대기 중인 신청만 처리하고, 그 사이 취소·처리된 것이나 다른 동아리 신청은 skipped 로 돌려줌."""
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    approved = data.status == "APPROVED"
    now = datetime.now()
    processed, skipped = [], []
    for mid in dict.fromkeys(data.membership_ids):  # 중복 제거 (순서 유지)
        m = db.get(Membership, mid)
        if m is None or m.club_id != club_id:
            skipped.append(mid)
            continue
        ok = _set_if(db, mid, ("PENDING",), status=data.status,
                     reject_reason=None if approved else data.reject_reason,
                     approved_at=now if approved else None)
        if not ok:
            skipped.append(mid)
            continue
        processed.append(mid)
        text = "가입 신청이 승인되었습니다." if approved else "가입 신청이 거절되었습니다." + (
            f" 사유: {data.reject_reason}" if data.reject_reason else "")
        _notify(db, m.user_id, club, text)
    db.commit()
    return BulkDecisionOut(processed=processed, skipped=skipped)


@router.get("/clubs/{club_id}/members", response_model=list[ApplicationOut])
def list_members(club_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """부원 목록 (회장, 임원, 부원 순, 같은 역할은 승인일 순)"""
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    rows = db.execute(
        select(Membership, User)
        .join(User, User.user_id == Membership.user_id)
        .where(Membership.club_id == club_id, Membership.status == "APPROVED")
        .order_by(Membership.member_role.desc(), Membership.approved_at, Membership.membership_id)
    ).all()
    out = [_with_user(m, u, club.president_id) for m, u in rows]
    return sorted(out, key=lambda a: not a.is_president)  # 회장을 맨 위로 (나머지 순서는 유지)


@router.post("/clubs/{club_id}/members/{membership_id}/remove", response_model=MembershipOut)
def remove_member(
    club_id: int,
    membership_id: int,
    data: MemberRemove | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """부원 내보내기 (임원). 임원은 먼저 부원으로 바꾼 뒤 내보낼 수 있음."""
    club = lock_club(db, club_id)
    require_officer(db, user, club_id)
    m = _member_of_club_or_404(db, club_id, membership_id)
    if m.user_id == user.user_id:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "본인은 내보낼 수 없습니다. 동아리 탈퇴를 이용해 주세요.")
    if m.status != "APPROVED":
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "가입된 부원만 내보낼 수 있습니다.")
    if m.member_role == "OFFICER":
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "임원은 먼저 부원으로 변경한 뒤 내보낼 수 있습니다.")
    reason = data.reason if data else None
    _set_if(db, membership_id, ("APPROVED",), status="REMOVED", reject_reason=reason)
    _notify(db, m.user_id, club, "동아리에서 내보내졌습니다." + (f" 사유: {reason}" if reason else ""))
    db.commit()
    return _reload(db, m)


@router.patch("/clubs/{club_id}/members/{membership_id}/role", response_model=MembershipOut)
def change_member_role(
    club_id: int,
    membership_id: int,
    data: MemberRoleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """부원 ↔ 임원 변경. 회장만 가능 (회장이 없는 동아리를 위해 관리자도 가능).
    회장 본인의 역할은 바꿀 수 없음 (회장 위임 이용). 마지막 남은 임원은 부원으로 바꿀 수 없음."""
    club = lock_club(db, club_id)
    if user.role != "ADMIN" and club.president_id != user.user_id:
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "임원 지정·해제는 회장만 할 수 있습니다.")
    m = _member_of_club_or_404(db, club_id, membership_id)
    if m.user_id == club.president_id:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "회장의 역할은 바꿀 수 없습니다. 회장 위임을 이용해 주세요.")
    if m.status != "APPROVED":
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "가입된 부원만 역할을 바꿀 수 있습니다.")
    if m.member_role == data.member_role:
        db.rollback()
        return m
    if data.member_role == "MEMBER" and _officer_count(db, club_id, exclude_membership_id=membership_id) == 0:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "마지막 임원은 부원으로 바꿀 수 없습니다. 다른 부원을 먼저 임원으로 지정해 주세요.")
    _set_if(db, membership_id, ("APPROVED",), member_role=data.member_role)
    _notify(db, m.user_id, club,
            "동아리 임원으로 지정되었습니다." if data.member_role == "OFFICER" else "동아리 부원으로 변경되었습니다.")
    db.commit()
    return _reload(db, m)


@router.post("/clubs/{club_id}/president", response_model=ApplicationOut)
def transfer_president(
    club_id: int,
    data: PresidentTransfer,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """회장 위임. 현재 회장만 가능 (회장이 없거나 연락이 안 되는 동아리를 위해 관리자도 가능).
    새 회장은 그 동아리에 가입된 부원이어야 하고 자동으로 임원이 됨. 기존 회장은 부원이 됨."""
    club = lock_club(db, club_id)
    if user.role != "ADMIN" and club.president_id != user.user_id:
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "회장만 위임할 수 있습니다.")
    target = _member_of_club_or_404(db, club_id, data.membership_id)
    if target.status != "APPROVED":
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "가입된 부원에게만 위임할 수 있습니다.")
    if target.user_id == club.president_id:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "이미 회장입니다.")

    old_president_id = club.president_id
    _set_if(db, target.membership_id, ("APPROVED",), member_role="OFFICER")
    if old_president_id is not None:
        old = get_membership(db, old_president_id, club_id)
        if old is not None:
            _set_if(db, old.membership_id, ("APPROVED",), member_role="MEMBER")
            _notify(db, old_president_id, club, "회장이 위임되어 부원으로 변경되었습니다.")
    club.president_id = target.user_id
    _notify(db, target.user_id, club, "동아리 회장으로 지정되었습니다.")
    db.commit()
    db.refresh(target)
    return _with_user(target, db.get(User, target.user_id), club.president_id)
