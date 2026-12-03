"""부하 테스트용 대량 데이터: '1년쯤 운영한 Club-it'을 가정한 데이터를 한 번에 넣습니다.

준비: python -m app.init_db && python -m app.seed   (기존 더미 데이터 위에 추가)
실행: python tools/seed_bulk.py                       (기본 규모, 수 분 걸림)
      python tools/seed_bulk.py --scale 0.1           (10분의 1 규모로 빠르게 확인)

기본 규모 (scale=1)
  사용자 2,000명 / 동아리 200개 / 가입 약 1만 건 / 즐겨찾기 약 1만 건
  게시물 5만 개 / 댓글 15만 개 / 알림 30만 개

- 새로 만드는 계정 비밀번호는 모두 test1234 (bulk0001@cbnu.ac.kr ~)
- 날짜는 최근 1년 사이로 흩어 놓음 (최신순 정렬·기간 조회가 실제처럼 동작하도록)
- 기존 더미 계정(student1 등)에도 알림·즐겨찾기를 많이 붙여서, 그 계정으로 로그인하면 '헤비 유저'가 됨
※ 로컬 DB 전용입니다. 운영 서버에서 실행하지 마세요. 다 쓰면 init_db로 초기화하세요.
"""
import argparse
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend 폴더를 import 경로에

from sqlalchemy import func, insert, select, update  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Club, Comment, Favorite, Membership, Notification, Post, User  # noqa: E402
from app.security import hash_password  # noqa: E402

CATEGORIES = ["학술", "운동", "봉사", "문화", "종교", "예술", "취미", "창업"]
WORDS = ["알고리즘", "스터디", "프로젝트", "세미나", "정기모임", "해커톤", "MT", "공연", "대회", "봉사활동", "회식", "총회"]
POST_TYPES = ["NOTICE", "NOTICE", "RECRUIT", "PROMO"]
BATCH = 5000
NOW = datetime.now()


def rand_time(days: int = 365) -> datetime:
    return NOW - timedelta(seconds=random.randint(0, days * 86400))


def bulk(db, model, rows: list[dict], label: str) -> None:
    start = time.perf_counter()
    for i in range(0, len(rows), BATCH):
        db.execute(insert(model), rows[i:i + BATCH])
        db.commit()
    print(f"  {label}: {len(rows):,}건 ({time.perf_counter() - start:.1f}초)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=42, help="같은 값이면 같은 데이터 (전후 비교용)")
    args = p.parse_args()
    if settings.is_production:
        sys.exit("운영 서버에서는 실행할 수 없습니다.")
    random.seed(args.seed)
    n = lambda base: max(1, int(base * args.scale))  # noqa: E731

    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(User).where(User.email.like("bulk%@cbnu.ac.kr"))):
            sys.exit("이미 대량 데이터가 들어 있습니다. python -m app.init_db 로 초기화한 뒤 다시 실행하세요.")
        print(f"대량 데이터 생성 (scale={args.scale})")
        pw = hash_password("test1234")  # bcrypt는 느려서 한 번만 계산해 재사용

        # 사용자 (학번은 2019~2026학번 10자리)
        bulk(db, User, [
            {"email": f"bulk{i:05d}@cbnu.ac.kr", "name": f"학생{i}", "role": "STUDENT", "password": pw,
             "student_no": f"{random.randint(2019, 2026)}{i:06d}", "created_at": rand_time()}
            for i in range(1, n(2000) + 1)
        ], "사용자")
        user_ids = db.scalars(select(User.user_id)).all()
        heavy = db.scalars(select(User.user_id).where(User.email.like("student%@cbnu.ac.kr"))).all()

        # 동아리
        existing = set(db.scalars(select(Club.club_name)).all())
        bulk(db, Club, [
            {"club_name": f"{random.choice(WORDS)}동아리{i}", "category": random.choice(CATEGORIES),
             "description": f"{random.choice(WORDS)}와 {random.choice(WORDS)}를 함께하는 동아리입니다.",
             "recruit_status": random.random() < 0.4}
            for i in range(1, n(200) + 1)
        ], "동아리")
        bulk_club_ids = set(db.scalars(select(Club.club_id).where(Club.club_name.not_in(existing))).all())
        club_ids = db.scalars(select(Club.club_id).where(Club.is_deleted.is_(False))).all()

        # 가입 (동아리마다 임원 1~2 + 부원 10~80, 일부 대기·거절), 사용자·동아리 쌍은 한 번만
        taken = set(db.execute(select(Membership.user_id, Membership.club_id)).all())
        rows, members_of = [], {}
        for cid in club_ids:
            size = random.randint(10, 80) if args.scale >= 1 else random.randint(3, 10)
            chosen = random.sample(user_ids, min(size, len(user_ids)))
            for k, uid in enumerate(chosen):
                if (uid, cid) in taken:
                    continue
                taken.add((uid, cid))
                status = "APPROVED" if random.random() < 0.85 else random.choice(["PENDING", "REJECTED", "CANCELED"])
                joined = rand_time()
                rows.append({"user_id": uid, "club_id": cid, "member_role": "OFFICER" if k < 2 else "MEMBER",
                             "status": status if k >= 2 else "APPROVED", "join_date": joined,
                             "approved_at": joined if (status == "APPROVED" or k < 2) else None,
                             "message": "열심히 하겠습니다"})
                if rows[-1]["status"] == "APPROVED":
                    members_of.setdefault(cid, []).append((uid, rows[-1]["member_role"]))
        bulk(db, Membership, rows, "가입")

        # 새로 만든 동아리의 회장 = 첫 번째 임원
        for cid in bulk_club_ids:
            first = next((u for u, r in members_of.get(cid, []) if r == "OFFICER"), None)
            if first:
                db.execute(update(Club).where(Club.club_id == cid).values(president_id=first))
        db.commit()

        # 즐겨찾기 (헤비 유저는 동아리 30개)
        fav = set()
        for uid in random.sample(user_ids, min(n(2000), len(user_ids))):
            for cid in random.sample(club_ids, min(random.randint(1, 8), len(club_ids))):
                fav.add((uid, cid))
        for uid in heavy:
            for cid in random.sample(club_ids, min(30, len(club_ids))):
                fav.add((uid, cid))
        fav -= set(db.execute(select(Favorite.user_id, Favorite.club_id)).all())
        bulk(db, Favorite, [{"user_id": u, "club_id": c, "notify_enabled": random.random() < 0.8,
                             "created_at": rand_time()} for u, c in fav], "즐겨찾기")

        # 게시물 (임원이 작성, 일부는 부원 전용)
        officers = {cid: [u for u, r in ms if r == "OFFICER"] or [ms[0][0]] for cid, ms in members_of.items() if ms}
        post_rows = []
        for _ in range(n(50000)):
            cid = random.choice(list(officers))
            post_rows.append({"user_id": random.choice(officers[cid]), "club_id": cid,
                              "post_type": random.choice(POST_TYPES),
                              "visibility": "MEMBERS" if random.random() < 0.2 else "PUBLIC",
                              "title": f"{random.choice(WORDS)} 안내 {random.randint(1, 999)}",
                              "content": f"{random.choice(WORDS)} 관련 공지입니다. " * random.randint(3, 20),
                              "created_at": rand_time()})
        bulk(db, Post, post_rows, "게시물")
        posts = db.execute(select(Post.post_id, Post.club_id)).all()

        # 댓글 (그 동아리 부원이 작성)
        comment_rows = []
        for _ in range(n(150000)):
            pid, cid = random.choice(posts)
            ms = members_of.get(cid)
            if not ms:
                continue
            comment_rows.append({"user_id": random.choice(ms)[0], "post_id": pid,
                                 "content": random.choice(["확인했습니다", "참석합니다", "감사합니다", "질문 있어요"]),
                                 "created_at": rand_time()})
        bulk(db, Comment, comment_rows, "댓글")

        # 알림 (헤비 유저에게 몰리게: 30%는 student1~3)
        notif_rows = []
        for _ in range(n(300000)):
            pid, _cid = random.choice(posts)
            uid = random.choice(heavy) if heavy and random.random() < 0.3 else random.choice(user_ids)
            notif_rows.append({"user_id": uid, "post_id": pid, "message": "[동아리] 새 게시물이 올라왔습니다.",
                               "is_read": random.random() < 0.7, "created_at": rand_time()})
        bulk(db, Notification, notif_rows, "알림")
        print("완료. 헤비 유저 계정: student1~3@cbnu.ac.kr (알림·즐겨찾기 많음), 일반: bulk00001@cbnu.ac.kr ~ / 비밀번호 test1234")
    finally:
        db.close()


if __name__ == "__main__":
    main()
