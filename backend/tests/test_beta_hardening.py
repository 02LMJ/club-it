"""베타 전 보완 테스트: 가입 메일 인증, 가입 요청 제한, 토큰 무효화, 신고, 관리자 기록, 입력 길이, 검색 escape."""
import re

import pytest

from conftest import auth
from app import mailer
from app.config import settings
from app.models import Comment, Post

SIGNUP = {"email": "new@cbnu.ac.kr", "password": "password1", "name": "새학생", "student_no": "2025040099"}


@pytest.fixture()
def outbox(monkeypatch):
    """보낸 메일을 모아 둠 (실제 발송 없음)"""
    sent = []
    monkeypatch.setattr(mailer, "send_mail", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


@pytest.fixture()
def verify_on(monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_EMAIL_VERIFY", True)
    monkeypatch.setattr(settings, "SIGNUP_CODE_COOLDOWN_SEC", 0)


def _code_from(outbox) -> str:
    return re.search(r"인증 코드: (\d{6})", outbox[-1][2]).group(1)


# ---------- 가입 메일 인증 ----------
def test_signup_requires_code_when_verify_on(client, world, verify_on, outbox):
    assert client.post("/auth/signup", json=SIGNUP).status_code == 400  # 코드 없음
    assert client.post("/auth/signup", json={**SIGNUP, "code": "123456"}).status_code == 400  # 받지도 않은 코드

    assert client.post("/auth/signup/code", json={"email": "NEW@cbnu.ac.kr"}).status_code == 204
    assert outbox[-1][0] == "new@cbnu.ac.kr"
    code = _code_from(outbox)
    wrong = "000000" if code != "000000" else "111111"
    r = client.post("/auth/signup", json={**SIGNUP, "code": wrong})
    assert r.status_code == 400 and "4번" in r.json()["detail"]
    assert client.post("/auth/signup", json={**SIGNUP, "code": code}).status_code == 201
    # 같은 코드는 다시 못 씀 (가입하면 지워짐)
    assert client.post("/auth/signup", json={**SIGNUP, "email": "x@cbnu.ac.kr", "code": code}).status_code == 400


def test_signup_code_locks_after_max_tries(client, world, verify_on, outbox, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_CODE_MAX_TRIES", 2)
    client.post("/auth/signup/code", json={"email": SIGNUP["email"]})
    code = _code_from(outbox)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(2):
        assert client.post("/auth/signup", json={**SIGNUP, "code": wrong}).status_code == 400
    r = client.post("/auth/signup", json={**SIGNUP, "code": code})  # 맞는 코드여도 이미 잠김
    assert r.status_code == 400 and "다시 받아" in r.json()["detail"]


def test_signup_code_expired(client, world, verify_on, outbox, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_CODE_MINUTES", -1)
    client.post("/auth/signup/code", json={"email": SIGNUP["email"]})
    r = client.post("/auth/signup", json={**SIGNUP, "code": _code_from(outbox)})
    assert r.status_code == 400 and "만료" in r.json()["detail"]


def test_signup_code_for_existing_email_does_not_reveal(client, world, verify_on, outbox):
    r = client.post("/auth/signup/code", json={"email": "member@cbnu.ac.kr"})
    assert r.status_code == 204  # 없는 이메일과 같은 응답
    assert "이미 가입된" in outbox[-1][1] and "인증 코드:" not in outbox[-1][2]


def test_signup_code_cooldown(client, world, outbox, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_CODE_COOLDOWN_SEC", 60)
    assert client.post("/auth/signup/code", json={"email": SIGNUP["email"]}).status_code == 204
    r = client.post("/auth/signup/code", json={"email": SIGNUP["email"]})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_signup_code_domain(client, world, outbox, monkeypatch):
    monkeypatch.setattr(settings, "ALLOWED_EMAIL_DOMAINS", "cbnu.ac.kr")
    assert client.post("/auth/signup/code", json={"email": "a@gmail.com"}).status_code == 400
    assert outbox == []


def test_signup_ip_limit(client, world, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUP_IP_PER_HOUR", 3)
    for i in range(3):
        client.post("/auth/signup", json={**SIGNUP, "email": f"n{i}@cbnu.ac.kr", "student_no": f"20250400{i:02d}"})
    r = client.post("/auth/signup", json={**SIGNUP, "email": "n9@cbnu.ac.kr", "student_no": "2025040009"})
    assert r.status_code == 429


def test_signup_without_verify_still_works_in_dev(client, world):
    assert settings.signup_verify is False  # 개발·테스트 기본값
    assert client.post("/auth/signup", json=SIGNUP).status_code == 201


# ---------- 토큰 무효화 ----------
def test_password_change_invalidates_other_tokens(client, world):
    old = client.post("/auth/login", json={"email": "member@cbnu.ac.kr", "password": "test1234"}).json()["access_token"]
    other = {"Authorization": f"Bearer {old}"}  # 다른 기기
    r = client.patch("/auth/me/password", headers=other, json={"current_password": "test1234", "new_password": "newpass99"})
    assert r.status_code == 200
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/auth/me", headers=other).status_code == 401
    assert client.get("/auth/me", headers=new).status_code == 200


def test_temp_password_logs_out_existing_devices(client, world):
    tok = client.post("/auth/login", json={"email": "member@cbnu.ac.kr", "password": "test1234"}).json()["access_token"]
    client.post(f"/admin/users/{world['member']}/temp-password", headers=auth(world["admin"]))
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


# ---------- 신고 ----------
def _post(client, world, visibility="PUBLIC"):
    r = client.post(f"/clubs/{world['club']}/posts", headers=auth(world["officer"]),
                    json={"title": "모집", "content": "본문", "visibility": visibility})
    return r.json()["post_id"]


def test_report_flow(client, world, db):
    pid = _post(client, world)
    rep = lambda uid, **kw: client.post("/reports", headers=auth(world[uid]),
                                        json={"target_type": "POST", "target_id": pid, "reason": "광고", **kw})
    assert rep("s1").status_code == 201
    assert rep("s1").status_code == 409  # 중복
    assert rep("s2").status_code == 201
    assert rep("officer").status_code == 400  # 자기 글
    assert client.post("/reports", json={"target_type": "POST", "target_id": pid, "reason": "x"}).status_code == 401

    assert client.get("/admin/reports", headers=auth(world["s1"])).status_code == 403
    items = client.get("/admin/reports", headers=auth(world["admin"])).json()
    assert len(items) == 2 and items[0]["report_count"] == 2 and items[0]["preview"].startswith("모집")

    rid = items[0]["report_id"]
    assert client.post(f"/admin/reports/{rid}/resolve", headers=auth(world["admin"]),
                       json={"action": "delete"}).status_code == 200
    assert client.get(f"/posts/{pid}").status_code == 404
    assert client.get("/admin/reports", headers=auth(world["admin"])).json() == []  # 같은 대상 신고 모두 닫힘
    assert len(client.get("/admin/reports?status=DELETED", headers=auth(world["admin"])).json()) == 2
    assert client.post(f"/admin/reports/{rid}/resolve", headers=auth(world["admin"]),
                       json={"action": "dismiss"}).status_code == 400  # 이미 처리
    logs = client.get("/admin/logs", headers=auth(world["admin"])).json()
    assert logs[0]["action"] == "REPORT_DELETE" and logs[0]["admin_name"]


def test_report_comment_and_dismiss(client, world):
    pid = _post(client, world)
    cid = client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "욕설"}).json()["comment_id"]
    r = client.post("/reports", headers=auth(world["s1"]), json={"target_type": "COMMENT", "target_id": cid, "reason": "욕설"})
    assert r.status_code == 201
    rid = r.json()["report_id"]
    item = client.get("/admin/reports", headers=auth(world["admin"])).json()[0]
    assert item["post_id"] == pid and item["preview"] == "욕설"
    client.post(f"/admin/reports/{rid}/resolve", headers=auth(world["admin"]), json={"action": "dismiss"})
    assert len(client.get(f"/posts/{pid}/comments").json()) == 1  # 지우지 않음


def test_report_members_only_post_needs_access(client, world):
    pid = _post(client, world, visibility="MEMBERS")
    body = {"target_type": "POST", "target_id": pid, "reason": "x"}
    assert client.post("/reports", headers=auth(world["s1"]), json=body).status_code == 404  # 못 보는 글
    assert client.post("/reports", headers=auth(world["member"]), json=body).status_code == 201
    assert client.post("/reports", headers=auth(world["s1"]),
                       json={"target_type": "POST", "target_id": 9999, "reason": "x"}).status_code == 404


# ---------- 관리자 기록 ----------
def test_admin_actions_are_logged(client, world):
    client.post(f"/admin/users/{world['member']}/temp-password", headers=auth(world["admin"]))
    client.patch(f"/admin/users/{world['s1']}/role", headers=auth(world["admin"]), json={"role": "OFFICER"})
    client.delete(f"/clubs/{world['club']}", headers=auth(world["admin"]))
    actions = [l["action"] for l in client.get("/admin/logs", headers=auth(world["admin"])).json()]
    assert actions == ["CLUB_DELETE", "ROLE_CHANGE", "TEMP_PASSWORD"]
    assert client.get("/admin/logs", headers=auth(world["officer"])).status_code == 403


# ---------- 입력 길이 · 검색 ----------
def test_post_content_length_limit(client, world):
    url = f"/clubs/{world['club']}/posts"
    h = auth(world["officer"])
    assert client.post(url, headers=h, json={"title": "t", "content": "가" * 20001}).status_code == 422
    assert client.post(url, headers=h, json={"title": "t", "content": "가" * 20000}).status_code == 201
    r = client.patch(f"/clubs/{world['club']}", headers=h, json={"description": "a" * 5001})
    assert r.status_code == 422


def test_search_percent_is_literal(client, world):
    assert client.get("/clubs", params={"q": "%"}).json() == []  # 예전엔 전부 나왔음
    assert len(client.get("/clubs", params={"q": "CATS"}).json()) == 1
    assert client.get("/clubs", params={"q": "a" * 101}).status_code == 422
