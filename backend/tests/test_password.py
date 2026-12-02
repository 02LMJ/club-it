"""비밀번호 변경, 관리자 임시 비밀번호 발급 테스트."""
import pytest

from conftest import auth
from app.routers.auth import login_limiter


@pytest.fixture(autouse=True)
def _reset_limiter():
    login_limiter._fails.clear()
    yield
    login_limiter._fails.clear()


def _login(client, email, pw):
    return client.post("/auth/login", json={"email": email, "password": pw})


def _change(client, uid, cur, new):
    return client.patch("/auth/me/password", headers=auth(uid), json={"current_password": cur, "new_password": new})


def test_change_password(client, world):
    assert _change(client, world["member"], "test1234", "newpass1234").status_code == 204
    assert _login(client, "member@cbnu.ac.kr", "test1234").status_code == 401
    assert _login(client, "member@cbnu.ac.kr", "newpass1234").status_code == 200


def test_change_password_rules(client, world):
    assert _change(client, world["member"], "wrong-pass", "newpass1234").status_code == 401
    assert _change(client, world["member"], "test1234", "test1234").status_code == 400
    assert _change(client, world["member"], "test1234", "short").status_code == 422
    assert client.patch("/auth/me/password", json={"current_password": "test1234", "new_password": "newpass1234"}).status_code == 401


def test_change_password_lockout(client, world, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 3)
    for _ in range(3):
        assert _change(client, world["member"], "wrong-pass", "newpass1234").status_code == 401
    assert _change(client, world["member"], "test1234", "newpass1234").status_code == 429


def test_admin_temp_password_flow(client, world):
    r = client.post(f"/admin/users/{world['member']}/temp-password", headers=auth(world["admin"]))
    assert r.status_code == 200
    temp = r.json()["temp_password"]
    assert len(temp) == 10 and not set(temp) & set("0O1lI")
    # 예전 비밀번호는 더 이상 안 됨, 임시 비밀번호로 로그인 → 변경 요구 표시
    assert _login(client, "member@cbnu.ac.kr", "test1234").status_code == 401
    assert _login(client, "member@cbnu.ac.kr", temp).status_code == 200
    me = client.get("/auth/me", headers=auth(world["member"])).json()
    assert me["must_change_password"] is True
    # 새 비밀번호로 바꾸면 표시가 사라짐
    assert _change(client, world["member"], temp, "mynewpass99").status_code == 204
    assert client.get("/auth/me", headers=auth(world["member"])).json()["must_change_password"] is False


def test_temp_password_permissions(client, world):
    url = f"/admin/users/{world['member']}/temp-password"
    assert client.post(url, headers=auth(world["officer"])).status_code == 403
    assert client.post(url).status_code == 401
    assert client.post(f"/admin/users/{world['admin']}/temp-password", headers=auth(world["admin"])).status_code == 400
    assert client.post("/admin/users/9999/temp-password", headers=auth(world["admin"])).status_code == 404
    client.request("DELETE", "/auth/me", headers=auth(world["s1"]), json={"password": "test1234"})
    assert client.post(f"/admin/users/{world['s1']}/temp-password", headers=auth(world["admin"])).status_code == 404


def test_new_user_not_forced_to_change(client, world):
    me = client.get("/auth/me", headers=auth(world["member"])).json()
    assert me["must_change_password"] is False
