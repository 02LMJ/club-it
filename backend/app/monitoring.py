"""운영 모니터링: 요청 로그, 요청 ID, 예상 못한 오류 처리, 디스코드 알림.

요청 1건마다 로그 1줄 (JSON). 예:
  {"ts": "2026-12-02T14:03:11", "rid": "a1b2c3d4e5f6", "method": "POST", "path": "/clubs/1/join",
   "status": 409, "ms": 12.4, "user_id": 7}

- rid(요청 ID): 응답 헤더 X-Request-ID 로도 내려감. 사용자가 오류 화면의 ID를 알려주면 로그에서 바로 찾을 수 있음
- 로그에 남기지 않는 것: 비밀번호, 토큰, 이메일, 요청 본문, 검색어(query string)
- 예상 못한 오류(500): 사용자에게는 짧은 안내 + 요청 ID만, 자세한 원인(traceback)은 로그에만
- 500 오류, 느린 요청은 디스코드로 알림 (같은 종류는 5분에 한 번만)
"""
import json
import logging
import threading
import time
import traceback
import uuid
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings

ALERT_COOLDOWN_SEC = 300
_last_alert: dict[str, float] = {}
_alert_lock = threading.Lock()


def _make_logger() -> logging.Logger:
    log = logging.getLogger("clubit")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    log.propagate = False
    fmt = logging.Formatter("%(message)s")
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    log.addHandler(stream)
    if settings.LOG_FILE:
        Path(settings.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
        file = RotatingFileHandler(settings.LOG_FILE, maxBytes=10_000_000, backupCount=5, encoding="utf-8")
        file.setFormatter(fmt)
        log.addHandler(file)
    return log


logger = _make_logger()


def log_event(level: int, **fields) -> None:
    fields = {"ts": datetime.now().isoformat(timespec="seconds"), **fields}
    logger.log(level, json.dumps(fields, ensure_ascii=False, default=str))


def send_alert(key: str, title: str, detail: str) -> None:
    """디스코드 웹훅으로 알림. 같은 key는 ALERT_COOLDOWN_SEC 동안 한 번만. 요청 처리를 막지 않게 별도 스레드."""
    if not settings.DISCORD_WEBHOOK_URL:
        return
    now = time.monotonic()
    with _alert_lock:
        if now - _last_alert.get(key, -ALERT_COOLDOWN_SEC) < ALERT_COOLDOWN_SEC:
            return
        _last_alert[key] = now
    content = f"**[Club-it {settings.APP_ENV}] {title}**\n```{detail[:1500]}```"

    def _post():
        try:
            httpx.post(settings.DISCORD_WEBHOOK_URL, json={"content": content}, timeout=5)
        except httpx.HTTPError as e:
            log_event(logging.WARNING, event="alert_failed", error=str(e))

    threading.Thread(target=_post, daemon=True).start()


def setup_monitoring(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_log(request: Request, call_next):
        rid = (request.headers.get("x-request-id") or uuid.uuid4().hex[:12])[:64]
        request.state.request_id = rid
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as e:  # 처리하지 못한 오류 → 500 (원인은 로그에만)
            ms = round((time.perf_counter() - start) * 1000, 1)
            tb = traceback.format_exc()
            log_event(logging.ERROR, rid=rid, method=request.method, path=request.url.path, status=500, ms=ms,
                      user_id=getattr(request.state, "user_id", None), error=f"{type(e).__name__}: {e}", traceback=tb)
            send_alert(f"500:{request.url.path}:{type(e).__name__}", "서버 오류 (500)",
                       f"{request.method} {request.url.path}\nrid={rid}\n{type(e).__name__}: {e}\n\n{tb[-800:]}")
            response = JSONResponse(
                status_code=500,
                content={"detail": "서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.", "request_id": rid},
            )
            response.headers["X-Request-ID"] = rid
            return response

        ms = round((time.perf_counter() - start) * 1000, 1)
        slow = ms >= settings.SLOW_REQUEST_MS
        log_event(logging.WARNING if slow or response.status_code >= 500 else logging.INFO,
                  rid=rid, method=request.method, path=request.url.path, status=response.status_code, ms=ms,
                  user_id=getattr(request.state, "user_id", None))
        if slow:
            send_alert(f"slow:{request.url.path}", "느린 요청",
                       f"{request.method} {request.url.path} {ms}ms (기준 {settings.SLOW_REQUEST_MS}ms)\nrid={rid}")
        response.headers["X-Request-ID"] = rid
        return response
