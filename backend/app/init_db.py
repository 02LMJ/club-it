"""DB 초기화: backend/db/clubit_schema.sql을 실행합니다.

  python -m app.init_db                 # 로컬: 테이블 + 더미 데이터 (기존 clubit DB 삭제!)
  python -m app.init_db --no-sample     # 서버 첫 배포: 테이블만 (더미 계정·동아리 없이)

※ SQL 맨 위의 DROP DATABASE 때문에 기존 clubit DB의 데이터가 전부 지워집니다.
   APP_ENV=production 에서는 실수 방지를 위해 --yes-drop-all-data 를 함께 적어야 실행됩니다.
접속 정보는 .env(DB_USER, DB_PASSWORD, DB_HOST, DB_PORT)를 사용합니다.
"""
import argparse
import sys
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

from app.config import settings

SQL_PATH = Path(__file__).resolve().parents[1] / "db" / "clubit_schema.sql"
SAMPLE_MARKER = "-- ===================== 더미 데이터"


def load_sql(with_sample: bool) -> str:
    sql = SQL_PATH.read_text(encoding="utf-8")
    if not with_sample:
        sql = sql.split(SAMPLE_MARKER, 1)[0]
    return sql


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="clubit DB 초기화 (기존 데이터 삭제)")
    parser.add_argument("--no-sample", action="store_true", help="더미 데이터 없이 테이블만 생성")
    parser.add_argument("--yes-drop-all-data", action="store_true", help="운영 서버에서 실행할 때 필수")
    args = parser.parse_args(argv)
    if settings.is_production and not args.yes_drop_all_data:
        sys.exit("운영 서버입니다. 기존 데이터가 모두 지워집니다. 정말 실행하려면 --yes-drop-all-data 를 붙이세요.")

    conn = pymysql.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        charset="utf8mb4",
        client_flag=CLIENT.MULTI_STATEMENTS,
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(load_sql(with_sample=not args.no_sample))
            while cur.nextset():  # 여러 SQL 문의 결과를 끝까지 소비
                pass
            cur.execute("SELECT COUNT(*) FROM clubit.user")
            users = cur.fetchone()[0]
        print(f"DB 초기화 완료: {SQL_PATH.name} 실행 (사용자 {users}명{', 더미 데이터 제외' if args.no_sample else ''})")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
