"""마이그레이션 SQL 파일 하나를 내 PC의 MySQL에 적용합니다 (Workbench 없이). 기존 데이터는 그대로 둡니다.

실행: python tools/apply_sql.py db/migrations/2026-12-03_notification_index.sql
※ 같은 파일을 두 번 실행하면 "이미 있음" 오류가 납니다. 한 번만 실행하세요.
※ 운영 서버에서는 이 스크립트 대신 deploy/scripts/migrate.sh 를 쓰세요 (적용 전 자동 백업).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend 폴더를 import 경로에

import pymysql  # noqa: E402
from pymysql.constants import CLIENT  # noqa: E402

from app.config import settings  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit("사용: python tools/apply_sql.py <SQL 파일 경로>")
    if settings.is_production:
        sys.exit("운영 서버에서는 deploy/scripts/migrate.sh 를 쓰세요.")
    path = Path(sys.argv[1])
    if not path.is_file():
        sys.exit(f"파일이 없습니다: {path}")

    conn = pymysql.connect(host=settings.DB_HOST, port=settings.DB_PORT, user=settings.DB_USER,
                           password=settings.DB_PASSWORD, charset="utf8mb4",
                           client_flag=CLIENT.MULTI_STATEMENTS, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(path.read_text(encoding="utf-8"))
            while cur.nextset():
                pass
        print(f"적용 완료: {path.name}")
    except pymysql.err.OperationalError as e:
        if e.args and e.args[0] == 1061:  # Duplicate key name
            sys.exit(f"이미 적용된 파일입니다 ({e.args[1]}). 다시 실행할 필요 없습니다.")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
