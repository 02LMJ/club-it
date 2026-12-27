"""운영 기반 테스트: 요청 ID·오류 처리, /health, 운영 모드 검사, 로그인 제한, 이메일 도메인, 회원 탈퇴."""
import json
import logging

import pytest

from conftest import auth
from app.config import Settings, settings
from app.main import app
from app.models import Favorite, Membership, Notification, Post, User


# ---------- 요청 ID, 예상 못한 오류 ----------
@app.get("/__test/boom", include_in_schema=False)
def _boom():
    raise RuntimeError("테스트용 오류")


def test_request_id_header(client, world):
    r = client.get("/clubs")
    assert len(r.headers["X-Request-ID"]) == 12
    r = client.get("/clubs", headers={"X-Request-ID": "my-trace-1"})
    assert r.headers["X-Request-ID"] == "my-trace-1"


def test_unhandled_error_returns_safe_500(client, world, caplog):
    r = client.get("/__test/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["request_id"] == r.headers["X-Request-ID"]
    assert "RuntimeError" not in body["detail"]  # 내부 정보는 응답에 안 나감


def test_access_log_has_no_personal_info(client, world, caplog):
    logger = logging.getLogger("clubit")
    logger.addHandler(caplog.handler)
    try:
        client.post("/auth/login", json={"email": "officer@cbnu.ac.kr", "password": "test1234"})
        client.get("/clubs?q=비밀검색어", headers=auth(world["member"]))
    finally:
        logger.removeHandler(caplog.handler)
    lines = [json.loads(r.getMessage()) for r in caplog.records]
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "test1234" not in text and "officer@cbnu.ac.kr" not in text and "비밀검색어" not in text
    login = [l for l in lines if l["path"] == "/auth/login"][0]
    assert login["status"] == 200 and login["user_id"] == world["officer"] and "ms" in login
    assert [l for l in lines if l["path"] == "/clubs"][0]["user_id"] == world["member"]


# ---------- /health ----------
def test_health_ok(client, world):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["db"] == "ok"


def test_health_db_down(client, world, monkeypatch):
    from sqlalchemy.orm import Session

    def broken(self, *a, **k):
        raise ConnectionError("db down")

    monkeypatch.setattr(Session, "execute", broken)
    r = client.get("/health")
    assert r.status_code == 503 and r.json()["db"] == "error"


def test_health_answers_fast_when_db_hangs(client, world, monkeypatch):
    """DB가 응답하지 않고 멈춰 있어도 /health 는 HEALTH_DB_TIMEOUT 안에 503 (장애 실험에서 4~8초 걸리던 문제)"""
    import time

    from sqlalchemy.orm import Session

    def hang(self, *a, **k):
        time.sleep(1.5)

    monkeypatch.setattr(Session, "execute", hang)
    monkeypatch.setattr(settings, "HEALTH_DB_TIMEOUT", 0.3)
    start = time.perf_counter()
    r = client.get("/health")
    elapsed = time.perf_counter() - start
    assert r.status_code == 503 and r.json()["db"] == "error"
    assert elapsed < 1.0


# ---------- 운영 모드 검사 ----------
def test_production_rejects_weak_settings():
    s = Settings(_env_file=None, APP_ENV="production", JWT_SECRET="change-me", DB_PASSWORD="", DATABASE_URL=None,
                 ALLOWED_EMAIL_DOMAINS="")
    with pytest.raises(RuntimeError) as e:
        s.check_production()
    assert "JWT_SECRET" in str(e.value) and "DB_PASSWORD" in str(e.value) and "ALLOWED_EMAIL_DOMAINS" in str(e.value)


def test_production_ok_and_docs_off():
    s = Settings(_env_file=None, APP_ENV="production", JWT_SECRET="x" * 40, DB_PASSWORD="pw",
                 ALLOWED_EMAIL_DOMAINS="cbnu.ac.kr", MAIL_BACKEND="smtp", SMTP_USER="a@gmail.com",
                 SMTP_PASSWORD="app-password", CORS_ORIGINS="https://clubit.kr")
    s.check_production()
    assert s.signup_verify is True  # 운영에서는 가입 메일 인증이 기본으로 켜짐
    assert s.docs_enabled is False
    assert Settings(_env_file=None).docs_enabled is True


# ---------- 이메일 도메인 ----------
def test_signup_domain_restriction(client, world, monkeypatch):
    monkeypatch.setattr(settings, "ALLOWED_EMAIL_DOMAINS", "cbnu.ac.kr")
    r = client.post("/auth/signup", json={"email": "a@gmail.com", "password": "password1", "name": "외부인",
                                           "student_no": "2025040011"})
    assert r.status_code == 400 and "@cbnu.ac.kr" in r.json()["detail"]
    r = client.post("/auth/signup", json={"email": "a@CBNU.ac.kr", "password": "password1", "name": "학생",
                                           "student_no": "2025040012"})
    assert r.status_code == 201


# ---------- 로그인 시도 제한 ----------
def test_login_lockout(client, world, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 3)
    bad = {"email": "member@cbnu.ac.kr", "password": "wrong-pass"}
    for _ in range(3):
        assert client.post("/auth/login", json=bad).status_code == 401
    r = client.post("/auth/login", json=bad)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    # 맞는 비밀번호도 잠금 동안은 막힘
    assert client.post("/auth/login", json={**bad, "password": "test1234"}).status_code == 429
    # 다른 계정은 영향 없음
    assert client.post("/auth/login", json={"email": "s1@cbnu.ac.kr", "password": "test1234"}).status_code == 200


def test_login_success_resets_fail_count(client, world, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 3)
    bad = {"email": "member@cbnu.ac.kr", "password": "wrong-pass"}
    for _ in range(2):
        client.post("/auth/login", json=bad)
    assert client.post("/auth/login", json={**bad, "password": "test1234"}).status_code == 200
    for _ in range(2):
        assert client.post("/auth/login", json=bad).status_code == 401


# ---------- 회원 탈퇴 ----------
def test_delete_account(client, world, db):
    # 부원이 댓글을 남기고, 즐겨찾기·알림이 있는 상태에서 탈퇴
    pid = client.post(f"/clubs/{world['club']}/posts", headers=auth(world["officer"]),
                      json={"title": "공지", "content": "내용"}).json()["post_id"]
    client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "확인"})
    client.post(f"/clubs/{world['club']}/favorite", headers=auth(world["member"]))
    db.add(Notification(user_id=world["member"], message="알림"))
    db.commit()

    h = auth(world["member"])
    assert client.request("DELETE", "/auth/me", headers=h, json={"password": "wrong"}).status_code == 401
    assert client.request("DELETE", "/auth/me", headers=h, json={"password": "test1234"}).status_code == 204

    db.expire_all()
    u = db.get(User, world["member"])
    assert u.name == "(탈퇴한 사용자)" and "member@cbnu.ac.kr" not in u.email
    assert db.query(Favorite).filter_by(user_id=world["member"]).count() == 0
    assert db.query(Notification).filter_by(user_id=world["member"]).count() == 0
    assert db.query(Membership).filter_by(user_id=world["member"]).one().status == "LEFT"
    # 댓글은 남고 작성자는 탈퇴한 사용자로 표시
    comments = client.get(f"/posts/{pid}/comments").json()
    assert comments[0]["author_name"] == "(탈퇴한 사용자)"
    assert client.get(f"/clubs/{world['club']}").json()["member_count"] == 1
    # 기존 토큰·로그인 모두 불가, 같은 이메일로 재가입 가능
    assert client.get("/auth/me", headers=h).status_code == 401
    assert client.post("/auth/login", json={"email": "member@cbnu.ac.kr", "password": "test1234"}).status_code == 401
    r = client.post("/auth/signup", json={"email": "member@cbnu.ac.kr", "password": "password1", "name": "다시",
                                           "student_no": "2023040099"})
    assert r.status_code == 201


def test_last_officer_cannot_delete_account(client, world):
    r = client.request("DELETE", "/auth/me", headers=auth(world["officer"]), json={"password": "test1234"})
    assert r.status_code == 409 and "CATS" in r.json()["detail"]


def test_pending_application_canceled_on_delete(client, world, db):
    client.post(f"/clubs/{world['club']}/join", headers=auth(world["s1"]), json={"message": "개인 사정 적음"})
    assert client.request("DELETE", "/auth/me", headers=auth(world["s1"]), json={"password": "test1234"}).status_code == 204
    db.expire_all()
    m = db.query(Membership).filter_by(user_id=world["s1"]).one()
    assert m.status == "CANCELED" and m.message is None
    apps = client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json()
    assert apps == []


def test_admin_cannot_delete_account(client, world):
    r = client.request("DELETE", "/auth/me", headers=auth(world["admin"]), json={"password": "test1234"})
    assert r.status_code == 400


def test_admin_user_list_hides_deleted_accounts(client, world):
    client.request("DELETE", "/auth/me", headers=auth(world["s1"]), json={"password": "test1234"})
    users = client.get("/admin/users", headers=auth(world["admin"])).json()
    assert world["s1"] not in [u["user_id"] for u in users]
    assert all("deleted" not in u["email"] for u in users)
    r = client.patch(f"/admin/users/{world['s1']}/role", headers=auth(world["admin"]), json={"role": "OFFICER"})
    assert r.status_code == 404
