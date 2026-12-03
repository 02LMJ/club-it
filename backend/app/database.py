"""DB 연결: 엔진과 세션을 만들고, 요청마다 세션을 빌려주는 함수(get_db)를 제공합니다."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# MySQL 기본 격리 수준(REPEATABLE READ)은 요청 중 처음 조회한 시점의 데이터를 계속 보여줌.
# 잠금(FOR UPDATE)을 기다린 뒤에도 옛날 데이터를 보고 판단하는 문제를 막기 위해 READ COMMITTED 사용
# (매 조회마다 그 순간까지 저장된 최신 데이터를 봄). SQLite(테스트)는 해당 없음.
_engine_kwargs = {"pool_pre_ping": True}
if settings.db_url.startswith("mysql"):
    _engine_kwargs["isolation_level"] = "READ COMMITTED"
    # 장애 실험: DB가 멈췄을 때 연결 시도가 길게 기다려 /health 가 4~8초 걸림 → 연결 대기 시간 제한
    _engine_kwargs["connect_args"] = {"connect_timeout": settings.DB_CONNECT_TIMEOUT}
engine = create_engine(settings.db_url, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
