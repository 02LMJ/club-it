"""서버 시작점. 실행: uvicorn app.main:app --reload --port 8001

테이블은 태수의 SQL(db/clubit_schema.sql)로 만듭니다. 이 서버는 테이블을 만들지 않습니다.
APP_ENV=production 이면 위험한 설정(기본 비밀키 등)일 때 서버가 켜지지 않고, /docs 가 꺼집니다.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import database
from app.config import settings
from app.monitoring import log_event, send_alert, setup_monitoring
from app.routers import admin, ai, auth, club_requests, clubs, favorites, invites, memberships, notifications, posts, reports

settings.check_production()

VERSION = "0.4.0"
docs = settings.docs_enabled
app = FastAPI(
    title="Club-it API",
    version=VERSION,
    docs_url="/docs" if docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if docs else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
setup_monitoring(app)

for r in (auth, invites, clubs, memberships, posts, favorites, notifications, ai, admin, club_requests, reports):
    app.include_router(r.router)
app.include_router(club_requests.admin_router)
app.include_router(reports.admin_router)


@app.get("/", tags=["상태확인"])
def root():
    return {"status": "ok"}


# /health 의 DB 확인은 별도 스레드에서 하고 HEALTH_DB_TIMEOUT 초만 기다림.
# DB가 응답하지 않아도 /health 는 항상 빨리 503 을 돌려줘서 Docker·외부 감시가 바로 장애를 알 수 있게 함
_health_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="health")


def _db_ping() -> None:
    with database.SessionLocal() as s:
        s.execute(text("SELECT 1"))


@app.get("/health", tags=["상태확인"])
def health():
    """서버 + DB 상태. 외부 모니터링(크론, Docker healthcheck)이 주기적으로 호출. DB가 안 되면 503."""
    try:
        _health_pool.submit(_db_ping).result(timeout=settings.HEALTH_DB_TIMEOUT)
    except FutureTimeout:
        error = f"DB 응답 없음 ({settings.HEALTH_DB_TIMEOUT:g}초 초과)"
    except Exception as e:  # noqa: BLE001 - 어떤 DB 오류든 '비정상'으로 응답
        error = f"{type(e).__name__}: {e}"
    else:
        return {"status": "ok", "db": "ok", "version": VERSION}
    log_event(logging.ERROR, event="health_db_error", error=error)
    send_alert("health:db", "DB 연결 실패", error)
    return JSONResponse(status_code=503, content={"status": "error", "db": "error", "version": VERSION})
