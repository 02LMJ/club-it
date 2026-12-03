"""게시물 / 댓글 CRUD + 새 게시물 알림.

권한
- 게시물 조회·댓글 조회: 누구나 (부원 전용 글은 그 동아리 부원과 관리자만)
- 게시물 작성: 해당 동아리 임원 (모집글·공지·홍보글, 전체 공개/부원 전용 선택)
- 게시물 수정: 작성자이면서 현재 그 동아리 임원 / 삭제: 작성자, 동아리 임원, 관리자
- 댓글 작성: 로그인 사용자 (부원 전용 글은 부원만) / 수정: 작성자 / 삭제: 작성자, 동아리 임원, 관리자

부원 전용(MEMBERS) 글
- 목록: 부원이 아니면 locked=true, 제목·내용을 숨겨서 내려줌 (앱에서 자물쇠 표시)
- 상세·댓글: 로그인 안 했으면 401, 부원이 아니면 403
- 새 글 알림: 즐겨찾기 알림 대상이 아니라 그 동아리 부원 전체에게
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Comment, Favorite, Membership, Notification, Post, User
from app.schemas import POST_TYPE_LABELS, CommentCreate, CommentOut, PostCreate, PostOut, PostType, PostUpdate
from app.security import (
    get_club_or_404,
    get_current_user,
    get_optional_user,
    is_member,
    is_officer,
    require_officer,
)

LOCKED_TITLE = "부원 전용 게시물입니다"

router = APIRouter(tags=["게시물·댓글"])


# ---------- 도우미 ----------
def _can_read(db: Session, post: Post, user: User | None) -> bool:
    if post.visibility != "MEMBERS":
        return True
    if user is not None and user.role == "ADMIN":
        return True
    return is_member(db, user, post.club_id)


def _require_read(db: Session, post: Post, user: User | None) -> None:
    if _can_read(db, post, user):
        return
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 필요합니다.")
    raise HTTPException(status.HTTP_403_FORBIDDEN, "동아리 부원만 볼 수 있는 게시물입니다.")


def _to_out(post: Post, author_name: str, comment_count: int, readable: bool = True) -> PostOut:
    return PostOut(
        post_id=post.post_id, club_id=post.club_id, user_id=post.user_id, author_name=author_name,
        post_type=post.post_type, visibility=post.visibility, locked=not readable,
        title=post.title if readable else LOCKED_TITLE,
        content=post.content if readable else "",
        created_at=post.created_at, comment_count=comment_count if readable else 0,
    )


def _post_out(db: Session, post: Post) -> PostOut:
    author = db.get(User, post.user_id)
    count = db.scalar(select(func.count()).select_from(Comment).where(Comment.post_id == post.post_id))
    return _to_out(post, author.name if author else "(탈퇴)", count or 0)


def _comment_out(c: Comment, author_name: str) -> CommentOut:
    return CommentOut(comment_id=c.comment_id, post_id=c.post_id, user_id=c.user_id,
                      author_name=author_name, content=c.content, created_at=c.created_at)


def _get_post_or_404(db: Session, post_id: int) -> Post:
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "게시물을 찾을 수 없습니다.")
    get_club_or_404(db, post.club_id)  # 삭제된 동아리의 게시물은 숨김
    return post


# ---------- 게시물 ----------
@router.get("/clubs/{club_id}/posts", response_model=list[PostOut])
def list_posts(
    club_id: int,
    post_type: PostType | None = Query(default=None, description="RECRUIT/NOTICE/PROMO 중 하나만 보기"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    get_club_or_404(db, club_id)
    can_read_members = (user is not None and user.role == "ADMIN") or is_member(db, user, club_id)
    comment_count = (
        select(func.count()).select_from(Comment).where(Comment.post_id == Post.post_id).scalar_subquery()
    )
    stmt = (
        select(Post, User.name, comment_count)
        .join(User, User.user_id == Post.user_id)
        .where(Post.club_id == club_id)
    )
    if post_type:
        stmt = stmt.where(Post.post_type == post_type)
    rows = db.execute(
        stmt.order_by(Post.created_at.desc(), Post.post_id.desc()).offset(skip).limit(limit)
    ).all()
    return [
        _to_out(p, name, cnt or 0, readable=p.visibility != "MEMBERS" or can_read_members)
        for p, name, cnt in rows
    ]


@router.post("/clubs/{club_id}/posts", response_model=PostOut, status_code=status.HTTP_201_CREATED)
def create_post(club_id: int, data: PostCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    club = get_club_or_404(db, club_id)
    require_officer(db, user, club_id)
    post = Post(user_id=user.user_id, club_id=club_id, post_type=data.post_type, visibility=data.visibility,
                title=data.title, content=data.content)
    db.add(post)
    db.flush()  # post_id를 알림에 넣기 위해 먼저 번호 받기

    if data.visibility == "MEMBERS":
        # 부원 전용 글: 그 동아리 부원 전체에게 (작성자 제외)
        receivers = db.scalars(
            select(Membership.user_id).where(
                Membership.club_id == club_id, Membership.status == "APPROVED", Membership.user_id != user.user_id
            )
        ).all()
    else:
        # 전체 공개 글: 이 동아리를 즐겨찾기하고 알림을 켠 사용자에게 (작성자 제외)
        receivers = db.scalars(
            select(Favorite.user_id).where(
                Favorite.club_id == club_id, Favorite.notify_enabled.is_(True), Favorite.user_id != user.user_id
            )
        ).all()
    msg = f"[{club.club_name}] 새 {POST_TYPE_LABELS[data.post_type]}: {data.title}"[:255]
    db.add_all([Notification(user_id=uid, message=msg, post_id=post.post_id) for uid in receivers])

    db.commit()
    db.refresh(post)
    return _post_out(db, post)


@router.get("/posts/{post_id}", response_model=PostOut)
def get_post(post_id: int, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)):
    post = _get_post_or_404(db, post_id)
    _require_read(db, post, user)
    return _post_out(db, post)


@router.patch("/posts/{post_id}", response_model=PostOut)
def update_post(post_id: int, data: PostUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    post = _get_post_or_404(db, post_id)
    if post.user_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "작성자만 수정할 수 있습니다.")
    # 동아리를 나갔거나 부원으로 바뀐 전 임원은 예전 글을 수정할 수 없음
    # (부원 전용 글을 전체 공개로 바꿔 내용을 유출하는 것 방지). 본인 글 삭제는 그대로 가능.
    if not is_officer(db, user, post.club_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "현재 이 동아리의 임원만 게시물을 수정할 수 있습니다.")
    for k, v in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(post, k, v)
    db.commit()
    db.refresh(post)
    return _post_out(db, post)


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    post = _get_post_or_404(db, post_id)
    if post.user_id != user.user_id and not is_officer(db, user, post.club_id, allow_admin=True):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "삭제 권한이 없습니다.")
    # 댓글은 DB의 ON DELETE CASCADE로 함께 삭제됨. (CASCADE가 없는 DB에서도 안전하게 직접 삭제)
    for c in db.scalars(select(Comment).where(Comment.post_id == post_id)).all():
        db.delete(c)
    db.delete(post)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- 댓글 ----------
@router.get("/posts/{post_id}/comments", response_model=list[CommentOut])
def list_comments(post_id: int, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)):
    _require_read(db, _get_post_or_404(db, post_id), user)
    rows = db.execute(
        select(Comment, User.name)
        .join(User, User.user_id == Comment.user_id)
        .where(Comment.post_id == post_id)
        .order_by(Comment.created_at, Comment.comment_id)
    ).all()
    return [_comment_out(c, name) for c, name in rows]


@router.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def create_comment(post_id: int, data: CommentCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_read(db, _get_post_or_404(db, post_id), user)
    c = Comment(user_id=user.user_id, post_id=post_id, content=data.content)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _comment_out(c, user.name)


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def update_comment(comment_id: int, data: CommentCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Comment, comment_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "댓글을 찾을 수 없습니다.")
    if c.user_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "작성자만 수정할 수 있습니다.")
    _require_read(db, _get_post_or_404(db, c.post_id), user)  # 탈퇴 후에는 부원 전용 글의 댓글 수정 불가 (삭제는 가능)
    c.content = data.content
    db.commit()
    db.refresh(c)
    return _comment_out(c, user.name)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(comment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Comment, comment_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "댓글을 찾을 수 없습니다.")
    post = db.get(Post, c.post_id)
    if c.user_id != user.user_id and not (post and is_officer(db, user, post.club_id, allow_admin=True)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "삭제 권한이 없습니다.")
    db.delete(c)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
