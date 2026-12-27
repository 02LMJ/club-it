"""게시물·댓글 신고 (베타 운영용).

- 로그인한 사용자: POST /reports  (볼 수 있는 글·댓글만, 자기 글은 신고 불가, 같은 대상 중복 신고 불가)
- 관리자: GET /admin/reports?status=OPEN  → 대상별 신고 수, 글 미리보기와 함께 목록
          POST /admin/reports/{id}/resolve {"action": "delete" | "dismiss"}
            delete  = 신고된 글·댓글을 지우고 같은 대상의 OPEN 신고를 모두 DELETED 로
            dismiss = 문제없음으로 보고 같은 대상의 OPEN 신고를 모두 DISMISSED 로
          GET /admin/logs  → 관리자 작업 기록 (최근순)
- 신고가 들어오면 디스코드로 알림 (같은 대상은 쿨다운 동안 한 번만)
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.admin_log import record_admin
from app.database import get_db
from app.models import AdminLog, Club, Comment, Post, Report, User
from app.monitoring import send_alert
from app.routers.posts import _can_read
from app.schemas import AdminLogOut, ReportAdminOut, ReportCreate, ReportOut, ReportResolve, ReportStatus
from app.security import get_current_user, require_admin

router = APIRouter(tags=["신고"])
admin_router = APIRouter(prefix="/admin", tags=["관리자"], dependencies=[Depends(require_admin)])

PREVIEW_LEN = 200


def _target(db: Session, target_type: str, target_id: int) -> tuple[Post | None, Comment | None]:
    """(글, 댓글). 댓글이면 그 댓글이 달린 글도 같이. 없거나 삭제된 동아리면 (None, None)"""
    comment = None
    if target_type == "COMMENT":
        comment = db.get(Comment, target_id)
        if comment is None:
            return None, None
        post = db.get(Post, comment.post_id)
    else:
        post = db.get(Post, target_id)
    if post is None:
        return None, None
    club = db.get(Club, post.club_id)
    if club is None or club.is_deleted:
        return None, None
    return post, comment


@router.post("/reports", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(data: ReportCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    post, comment = _target(db, data.target_type, data.target_id)
    if post is None or not _can_read(db, post, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "신고할 글이나 댓글을 찾을 수 없어요.")
    author_id = comment.user_id if comment else post.user_id
    if author_id == user.user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "내가 쓴 글이나 댓글은 신고할 수 없어요.")

    r = Report(reporter_id=user.user_id, target_type=data.target_type, target_id=data.target_id,
               reason=data.reason.strip() or "사유 없음")
    db.add(r)
    try:
        db.commit()
    except IntegrityError:  # UNIQUE(reporter_id, target_type, target_id)
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 신고한 글이나 댓글이에요. 관리자가 확인 중이에요.")
    db.refresh(r)
    label = "댓글" if comment else "게시물"
    send_alert(f"report:{data.target_type}:{data.target_id}", f"{label} 신고 접수",
               f"{label} #{data.target_id} / 사유: {r.reason[:200]}\n관리자 화면에서 확인해 주세요.")
    return r


@admin_router.get("/reports", response_model=list[ReportAdminOut])
def list_reports(
    status_: ReportStatus = Query(default="OPEN", alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Report, User.name).join(User, User.user_id == Report.reporter_id)
        .where(Report.status == status_)
        .order_by(Report.created_at.desc(), Report.report_id.desc()).offset(skip).limit(limit)
    ).all()
    out = []
    for r, reporter_name in rows:
        count = db.scalar(select(func.count()).select_from(Report).where(
            Report.target_type == r.target_type, Report.target_id == r.target_id, Report.status == "OPEN"))
        post, comment = _target(db, r.target_type, r.target_id)
        club = db.get(Club, post.club_id) if post else None
        author = db.get(User, (comment or post).user_id) if post else None
        if comment:
            preview = comment.content[:PREVIEW_LEN]
        elif post:
            preview = f"{post.title} / {post.content[:PREVIEW_LEN]}"
        else:
            preview = None
        out.append(ReportAdminOut(
            report_id=r.report_id, target_type=r.target_type, target_id=r.target_id, reason=r.reason,
            status=r.status, created_at=r.created_at, reporter_name=reporter_name, report_count=count or 0,
            club_id=club.club_id if club else None, club_name=club.club_name if club else None,
            post_id=post.post_id if post else None, author_name=author.name if author else None, preview=preview,
        ))
    return out


@admin_router.post("/reports/{report_id}/resolve", response_model=ReportOut)
def resolve_report(report_id: int, data: ReportResolve, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    r = db.get(Report, report_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "신고를 찾을 수 없어요.")
    if r.status != "OPEN":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "이미 처리된 신고예요.")

    new_status = "DISMISSED"
    if data.action == "delete":
        new_status = "DELETED"
        post, comment = _target(db, r.target_type, r.target_id)
        if comment is not None:
            db.delete(comment)
        elif post is not None:
            for c in db.scalars(select(Comment).where(Comment.post_id == post.post_id)).all():
                db.delete(c)
            db.delete(post)
        # 이미 지워진 대상이면 신고만 닫음
    db.execute(
        update(Report)
        .where(Report.target_type == r.target_type, Report.target_id == r.target_id, Report.status == "OPEN")
        .values(status=new_status, processed_by=admin.user_id, processed_at=datetime.now())
    )
    record_admin(db, admin, f"REPORT_{data.action.upper()}", f"{r.target_type.lower()}:{r.target_id}", r.reason)
    db.commit()
    db.refresh(r)
    return r


@admin_router.get("/logs", response_model=list[AdminLogOut])
def list_admin_logs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(AdminLog, User.name).outerjoin(User, User.user_id == AdminLog.admin_id)
        .order_by(AdminLog.created_at.desc(), AdminLog.log_id.desc()).offset(skip).limit(limit)
    ).all()
    return [AdminLogOut(log_id=l.log_id, admin_name=name, action=l.action, target=l.target,
                        detail=l.detail, created_at=l.created_at) for l, name in rows]
