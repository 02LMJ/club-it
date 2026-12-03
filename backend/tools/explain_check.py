"""부하 테스트에서 느렸던 쿼리의 실행 계획(EXPLAIN ANALYZE)을 확인합니다. MySQL 8 전용, 로컬 DB에서만.

실행: python tools/explain_check.py                       (기본: student1@cbnu.ac.kr 기준)
      python tools/explain_check.py --email student2@cbnu.ac.kr

보는 법
  - "Table scan" / "Filter" 가 많은 행(rows=...)을 읽으면 인덱스를 제대로 못 쓰는 것
  - "Sort" 가 보이면 읽은 행을 메모리에서 다시 정렬하는 것 (인덱스 순서대로 읽으면 생략됨)
  - actual time=시작..끝 (ms) 의 끝 값이 그 단계까지 걸린 시간
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend 폴더를 import 경로에

from sqlalchemy import text  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import engine  # noqa: E402

QUERIES = {
    "알림 목록 (GET /notifications)":
        "SELECT * FROM notification WHERE user_id = :uid "
        "ORDER BY created_at DESC, notification_id DESC LIMIT 30",
    "안 읽은 알림 수 (GET /notifications/unread-count)":
        "SELECT COUNT(*) FROM notification WHERE user_id = :uid AND is_read = 0",
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--email", default="student1@cbnu.ac.kr")
    args = p.parse_args()
    if settings.is_production:
        sys.exit("운영 서버에서는 실행하지 마세요.")
    if engine.dialect.name != "mysql":
        sys.exit("MySQL에서만 실행할 수 있습니다.")

    with engine.connect() as conn:
        uid = conn.scalar(text("SELECT user_id FROM user WHERE email = :e"), {"e": args.email})
        if uid is None:
            sys.exit(f"{args.email} 계정이 없습니다. seed / seed_bulk 를 먼저 실행하세요.")
        total = conn.scalar(text("SELECT COUNT(*) FROM notification WHERE user_id = :uid"), {"uid": uid})
        all_n = conn.scalar(text("SELECT COUNT(*) FROM notification"))
        print(f"{args.email} (user_id={uid}) 알림 {total:,}개 / 전체 알림 {all_n:,}개\n")

        print("[notification 테이블 인덱스]")
        for row in conn.execute(text("SHOW INDEX FROM notification")).mappings():
            print(f"  {row['Key_name']}: {row['Column_name']} (순서 {row['Seq_in_index']})")
        print()

        for title, sql in QUERIES.items():
            print(f"=== {title} ===")
            plan = conn.scalar(text("EXPLAIN ANALYZE " + sql), {"uid": uid})
            print(plan)
            print()


if __name__ == "__main__":
    main()
