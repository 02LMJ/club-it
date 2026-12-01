"""학번(student_no): 가입 시 필수·형식·중복 불가, 탈퇴하면 비워져서 재가입 가능, 임원·관리자 화면에 표시"""
from conftest import auth
from app.models import User


def _signup(client, email="new@cbnu.ac.kr", student_no="2025040001", name="새학생"):
    body = {"email": email, "password": "password1", "name": name}
    if student_no is not None:
        body["student_no"] = student_no
    return client.post("/auth/signup", json=body)


def test_signup_requires_student_no(client, world):
    assert _signup(client, student_no=None).status_code == 422


def test_signup_student_no_format(client, world):
    for bad in ["12345", "20250400011", "2025-04001", "abcdefghij"]:
        assert _signup(client, student_no=bad).status_code == 422, bad


def test_signup_duplicate_student_no(client, world):
    assert _signup(client).status_code == 201
    r = _signup(client, email="other@cbnu.ac.kr")
    assert r.status_code == 409 and "학번" in r.json()["detail"]


def test_student_no_in_me(client, world):
    _signup(client)
    tok = client.post("/auth/login", json={"email": "new@cbnu.ac.kr", "password": "password1"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["student_no"] == "2025040001"


def test_delete_account_frees_student_no(client, world, db):
    u = db.get(User, world["s1"])
    u.student_no = "2024040001"
    db.commit()
    r = client.request("DELETE", "/auth/me", headers=auth(world["s1"]), json={"password": "test1234"})
    assert r.status_code == 204
    db.expire_all()
    assert db.get(User, world["s1"]).student_no is None
    assert _signup(client, email="s1-again@cbnu.ac.kr", student_no="2024040001").status_code == 201


def test_officer_sees_applicant_student_no(client, world, db):
    u = db.get(User, world["s1"])
    u.student_no = "2024040001"
    db.commit()
    client.post(f"/clubs/{world['club']}/join", headers=auth(world["s1"]), json={"message": "지원합니다"})
    apps = client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json()
    assert apps[0]["user_student_no"] == "2024040001"


def test_admin_search_by_student_no(client, world, db):
    u = db.get(User, world["s2"])
    u.student_no = "2024049999"
    db.commit()
    users = client.get("/admin/users", params={"q": "2024049999"}, headers=auth(world["admin"])).json()
    assert [x["user_id"] for x in users] == [world["s2"]]
