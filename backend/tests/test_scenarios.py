"""통합 테스트 시나리오(docs/test-scenarios.md)의 서버 쪽 자동 검증.

시나리오 ID(S-01, O-03 …)마다 앱이 호출하는 API를 같은 순서로 불러 기대 결과를 확인합니다.
화면 표시(버튼 모양, 이동, 배지 등)는 앱에서 확인해야 하므로 여기서는 서버 응답·DB 상태만 봅니다.
실행: cd backend && python -m pytest tests/test_scenarios.py -v
"""
from app.config import settings
from conftest import auth


def signup(client, email="new@cbnu.ac.kr", student_no="2023000001", pw="password1"):
    return client.post("/auth/signup", json={"email": email, "password": pw, "name": "새학생", "student_no": student_no})


def login(client, email, pw="test1234"):
    return client.post("/auth/login", json={"email": email, "password": pw})


def token_of(client, email, pw="test1234"):
    return {"Authorization": f"Bearer {login(client, email, pw).json()['access_token']}"}


def new_post(client, w, visibility="PUBLIC", post_type="NOTICE"):
    r = client.post(f"/clubs/{w['club']}/posts", headers=auth(w["officer"]),
                    json={"post_type": post_type, "visibility": visibility, "title": "제목", "content": "내용"})
    assert r.status_code == 201, r.text
    return r.json()["post_id"]


def apply(client, w, who):
    return client.post(f"/clubs/{w['club']}/join", headers=auth(w[who]), json={"message": "가입하고 싶어요"})


def membership_id(client, w, who):
    apps = client.get(f"/clubs/{w['club']}/applications", headers=auth(w["officer"])).json()
    return next(a["membership_id"] for a in apps if a["user_id"] == w[who])


def member_mid(client, w, who):
    members = client.get(f"/clubs/{w['club']}/members", headers=auth(w["officer"])).json()
    return next(m["membership_id"] for m in members if m["user_id"] == w[who])


# ---------- 1. 재학생 ----------
def test_S01_signup_and_login(client, world):
    assert signup(client).status_code == 201
    assert login(client, "new@cbnu.ac.kr", "password1").status_code == 200


def test_S02_duplicate_email(client, world):
    signup(client)
    r = signup(client, student_no="2023000002")
    assert r.status_code == 409 and "이미 가입된 이메일" in r.json()["detail"]


def test_S03_login_lock_after_5_fails(client, world):
    for _ in range(settings.LOGIN_MAX_FAILS):
        assert login(client, "member@cbnu.ac.kr", "wrong-pass").status_code == 401
    r = login(client, "member@cbnu.ac.kr", "wrong-pass")
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_S04_search_and_filter(client, world):
    client.post("/clubs", headers=auth(world["officer"]),
                json={"club_name": "밴드부", "category": "공연", "description": "음악", "recruit_status": False})
    by_q = client.get("/clubs", params={"q": "CATS"}).json()
    assert [c["club_name"] for c in by_q] == ["CATS"]
    by_cat = client.get("/clubs", params={"category": "공연"}).json()
    assert [c["club_name"] for c in by_cat] == ["밴드부"]
    recruiting = client.get("/clubs", params={"recruiting": True}).json()
    assert [c["club_name"] for c in recruiting] == ["CATS"]


def test_S05_club_detail(client, world):
    c = client.get(f"/clubs/{world['club']}", headers=auth(world["member"])).json()
    assert c["description"] and c["member_count"] == 2 and c["recruit_status"] is True
    assert c["my_status"] == "APPROVED"


def test_S06_apply_with_message(client, world):
    r = apply(client, world, "s1")
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    mine = client.get("/me/memberships", headers=auth(world["s1"])).json()
    assert mine[0]["status"] == "PENDING" and mine[0]["message"] == "가입하고 싶어요"


def test_S07_cancel_and_reapply(client, world):
    apply(client, world, "s1")
    assert client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s1"])).status_code == 200
    assert apply(client, world, "s1").status_code == 201


def test_S08_closed_club_rejects_apply(client, world):
    client.patch(f"/clubs/{world['club']}", headers=auth(world["officer"]), json={"recruit_status": False})
    r = apply(client, world, "s1")
    assert r.status_code == 400 and "모집 중이 아닌" in r.json()["detail"]


def test_S09_double_apply_makes_one(client, world):
    assert apply(client, world, "s1").status_code == 201
    assert apply(client, world, "s1").status_code == 409
    apps = client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json()
    assert sum(a["user_id"] == world["s1"] for a in apps) == 1


def test_S10_comment_crud_only_own(client, world):
    pid = new_post(client, world)
    r = client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "좋아요"})
    cid = r.json()["comment_id"]
    assert client.get(f"/posts/{pid}", headers=auth(world["member"])).json()["comment_count"] == 1
    assert client.patch(f"/comments/{cid}", headers=auth(world["s1"]), json={"content": "x"}).status_code == 403
    assert client.patch(f"/comments/{cid}", headers=auth(world["member"]), json={"content": "수정"}).status_code == 200
    assert client.delete(f"/comments/{cid}", headers=auth(world["member"])).status_code == 204


def test_S11_S12_members_only_post(client, world):
    pid = new_post(client, world, visibility="MEMBERS")
    listed = client.get(f"/clubs/{world['club']}/posts", headers=auth(world["s1"])).json()
    assert listed[0]["locked"] is True and listed[0]["content"] == ""
    assert client.get(f"/posts/{pid}", headers=auth(world["s1"])).status_code == 403
    assert client.get(f"/posts/{pid}").status_code == 401
    ok = client.get(f"/posts/{pid}", headers=auth(world["member"]))
    assert ok.status_code == 200 and ok.json()["content"] == "내용"


def test_S13_favorite_add_list_remove(client, world):
    h = auth(world["member"])
    assert client.post(f"/clubs/{world['club']}/favorite", headers=h).status_code == 201
    assert len(client.get("/me/favorites", headers=h).json()) == 1
    assert client.delete(f"/clubs/{world['club']}/favorite", headers=h).status_code == 204
    assert client.get("/me/favorites", headers=h).json() == []


def test_S14_favorite_notify_off(client, world):
    h = auth(world["s1"])
    client.post(f"/clubs/{world['club']}/favorite", headers=h)
    client.patch(f"/clubs/{world['club']}/favorite", headers=h, json={"notify_enabled": False})
    new_post(client, world)
    assert client.get("/notifications/unread-count", headers=h).json()["unread"] == 0
    client.patch(f"/clubs/{world['club']}/favorite", headers=h, json={"notify_enabled": True})
    new_post(client, world)
    assert client.get("/notifications/unread-count", headers=h).json()["unread"] == 1


def test_S15_S16_notification_read(client, world):
    h = auth(world["s1"])
    client.post(f"/clubs/{world['club']}/favorite", headers=h)
    pid = new_post(client, world)
    new_post(client, world)
    notes = client.get("/notifications", headers=h).json()
    assert len(notes) == 2 and pid in [n["post_id"] for n in notes]
    client.patch(f"/notifications/{notes[0]['notification_id']}/read", headers=h)
    assert client.get("/notifications/unread-count", headers=h).json()["unread"] == 1
    client.post("/notifications/read-all", headers=h)
    assert client.get("/notifications/unread-count", headers=h).json()["unread"] == 0


def test_S17_leave_club(client, world):
    pid = new_post(client, world, visibility="MEMBERS")
    assert client.post(f"/clubs/{world['club']}/leave", headers=auth(world["member"])).status_code == 200
    assert client.get(f"/posts/{pid}", headers=auth(world["member"])).status_code == 403
    assert apply(client, world, "member").status_code == 201


def test_S18_S19_delete_account_and_rejoin(client, world):
    signup(client)
    h = token_of(client, "new@cbnu.ac.kr", "password1")
    assert client.request("DELETE", "/auth/me", headers=h, json={"password": "password1"}).status_code == 204
    assert login(client, "new@cbnu.ac.kr", "password1").status_code == 401
    assert signup(client).status_code == 201


def test_S20_change_password(client, world):
    h = auth(world["member"])
    bad = client.patch("/auth/me/password", headers=h, json={"current_password": "nope1234", "new_password": "newpass99"})
    assert bad.status_code in (400, 401)
    ok = client.patch("/auth/me/password", headers=h, json={"current_password": "test1234", "new_password": "newpass99"})
    assert ok.status_code in (200, 204)
    assert login(client, "member@cbnu.ac.kr", "test1234").status_code == 401
    assert login(client, "member@cbnu.ac.kr", "newpass99").status_code == 200


def test_S21_A07_temp_password_forces_change(client, world):
    r = client.post(f"/admin/users/{world['member']}/temp-password", headers=auth(world["admin"]))
    temp = r.json()["temp_password"]
    assert len(temp) == 10
    h = token_of(client, "member@cbnu.ac.kr", temp)
    assert client.get("/auth/me", headers=h).json()["must_change_password"] is True
    r = client.patch("/auth/me/password", headers=h, json={"current_password": temp, "new_password": "newpass99"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}  # 비밀번호를 바꾸면 새 토큰을 받음
    assert client.get("/auth/me", headers=h).json()["must_change_password"] is False


# ---------- 2. 동아리 임원 ----------
def test_O01_O02_officer_menu_flag(client, world):
    assert client.get(f"/clubs/{world['club']}", headers=auth(world["officer"])).json()["my_role"] == "OFFICER"
    assert client.get(f"/clubs/{world['club']}", headers=auth(world["member"])).json()["my_role"] == "MEMBER"


def test_O03_approve_sets_date_and_notifies(client, world):
    apply(client, world, "s1")
    mid = membership_id(client, world, "s1")
    r = client.patch(f"/clubs/{world['club']}/applications/{mid}", headers=auth(world["officer"]), json={"status": "APPROVED"})
    assert r.status_code == 200 and r.json()["approved_at"] is not None
    assert any(m["user_id"] == world["s1"] for m in client.get(f"/clubs/{world['club']}/members", headers=auth(world["officer"])).json())
    assert client.get("/notifications/unread-count", headers=auth(world["s1"])).json()["unread"] == 1


def test_O04_reject_with_reason(client, world):
    apply(client, world, "s1")
    mid = membership_id(client, world, "s1")
    client.patch(f"/clubs/{world['club']}/applications/{mid}", headers=auth(world["officer"]),
                 json={"status": "REJECTED", "reject_reason": "정원 마감"})
    mine = client.get("/me/memberships", headers=auth(world["s1"])).json()
    assert mine[0]["status"] == "REJECTED" and mine[0]["reject_reason"] == "정원 마감"
    assert client.get("/notifications/unread-count", headers=auth(world["s1"])).json()["unread"] == 1


def test_O05_cancelled_application_cannot_be_approved(client, world):
    apply(client, world, "s1")
    mid = membership_id(client, world, "s1")
    client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s1"]))
    r = client.patch(f"/clubs/{world['club']}/applications/{mid}", headers=auth(world["officer"]), json={"status": "APPROVED"})
    assert r.status_code == 400 and "대기 중인 신청만" in r.json()["detail"]


def test_O06_O07_post_notifications(client, world):
    client.post(f"/clubs/{world['club']}/favorite", headers=auth(world["s1"]))
    new_post(client, world, post_type="RECRUIT")
    assert client.get("/notifications/unread-count", headers=auth(world["s1"])).json()["unread"] == 1
    new_post(client, world, visibility="MEMBERS")
    assert client.get("/notifications/unread-count", headers=auth(world["member"])).json()["unread"] >= 1
    first = client.get(f"/clubs/{world['club']}/posts", headers=auth(world["s1"])).json()[0]
    assert first["locked"] is True


def test_O08_edit_visibility_and_delete(client, world):
    pid = new_post(client, world)
    h = auth(world["officer"])
    assert client.patch(f"/posts/{pid}", headers=h, json={"visibility": "MEMBERS", "title": "새 제목"}).json()["visibility"] == "MEMBERS"
    assert client.delete(f"/posts/{pid}", headers=h).status_code == 204


def test_O09_officer_deletes_others_comment(client, world):
    pid = new_post(client, world)
    cid = client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "댓글"}).json()["comment_id"]
    assert client.delete(f"/comments/{cid}", headers=auth(world["officer"])).status_code == 204


def test_O10_O11_role_change_and_remove(client, world):
    h = auth(world["officer"])
    mid = member_mid(client, world, "member")
    r = client.patch(f"/clubs/{world['club']}/members/{mid}/role", headers=h, json={"member_role": "OFFICER"})
    assert r.status_code == 200
    assert client.get(f"/clubs/{world['club']}", headers=auth(world["member"])).json()["my_role"] == "OFFICER"
    client.patch(f"/clubs/{world['club']}/members/{mid}/role", headers=h, json={"member_role": "MEMBER"})
    r = client.post(f"/clubs/{world['club']}/members/{mid}/remove", headers=h, json={"reason": "활동 부족"})
    assert r.status_code == 200 and r.json()["status"] == "REMOVED"
    notes = client.get("/notifications", headers=auth(world["member"])).json()
    assert any("활동 부족" in n["message"] for n in notes)


def test_O12_president_cannot_leave(client, world):
    r = client.post(f"/clubs/{world['club']}/leave", headers=auth(world["officer"]))
    assert r.status_code == 409


def test_O13_edit_club_close_recruit(client, world):
    r = client.patch(f"/clubs/{world['club']}", headers=auth(world["officer"]), json={"description": "새 소개", "recruit_status": False})
    assert r.status_code == 200 and r.json()["recruit_status"] is False


def test_O14_create_club_creator_is_president(client, world):
    r = client.post("/clubs", headers=auth(world["officer"]), json={"club_name": "새동아리", "category": "학술"})
    assert r.status_code == 201
    c = client.get(f"/clubs/{r.json()['club_id']}", headers=auth(world["officer"])).json()
    assert c["my_role"] == "OFFICER" and c["is_president"] is True


def test_O15_A05_only_admin_deletes_club(client, world):
    assert client.delete(f"/clubs/{world['club']}", headers=auth(world["officer"])).status_code == 403
    assert client.delete(f"/clubs/{world['club']}", headers=auth(world["admin"])).status_code in (200, 204)
    assert client.get("/clubs").json() == []


def test_O16_ai_assist_for_officer(client, world):
    for task in ("draft", "improve", "title"):
        r = client.post("/ai/assist", headers=auth(world["officer"]),
                        json={"task": task, "post_type": "RECRUIT", "club_id": world["club"], "text": "신입 모집 메모"})
        assert r.status_code == 200 and r.json()["result"]
    assert r.json()["remaining_today"] == settings.AI_DAILY_LIMIT - 3


def test_O18_ai_not_for_student(client, world):
    assert client.get("/ai/status", headers=auth(world["member"])).json()["allowed"] is False
    r = client.post("/ai/assist", headers=auth(world["member"]), json={"task": "draft", "text": "메모"})
    assert r.status_code == 403


# ---------- 3. 시스템 관리자 ----------
def test_A01_user_list_hides_deleted(client, world):
    signup(client)
    h = token_of(client, "new@cbnu.ac.kr", "password1")
    client.request("DELETE", "/auth/me", headers=h, json={"password": "password1"})
    users = client.get("/admin/users", headers=auth(world["admin"])).json()
    assert all("deleted.invalid" not in u["email"] for u in users) and len(users) == 5


def test_A02_A03_grant_and_revoke_officer(client, world):
    h = auth(world["admin"])
    assert client.patch(f"/admin/users/{world['s1']}/role", headers=h, json={"role": "OFFICER"}).status_code == 200
    assert client.post("/clubs", headers=auth(world["s1"]), json={"club_name": "새동아리"}).status_code == 201
    client.patch(f"/admin/users/{world['s1']}/role", headers=h, json={"role": "STUDENT"})
    assert client.post("/clubs", headers=auth(world["s1"]), json={"club_name": "또동아리"}).status_code == 403


def test_A04_officer_list(client, world):
    officers = client.get("/admin/officers", headers=auth(world["admin"])).json()
    assert any(o["user_id"] == world["officer"] for o in officers)


def test_A06_admin_reads_members_only_post(client, world):
    pid = new_post(client, world, visibility="MEMBERS")
    assert client.get(f"/posts/{pid}", headers=auth(world["admin"])).status_code == 200


# ---------- 4. 예외·안정성 ----------
def test_E04_E05_long_and_empty_input(client, world):
    h = auth(world["officer"])
    long = client.post(f"/clubs/{world['club']}/posts", headers=h, json={"title": "긴 글", "content": "가" * 10000})
    assert long.status_code in (201, 422)
    empty = client.post(f"/clubs/{world['club']}/posts", headers=h, json={"title": "", "content": "내용"})
    assert empty.status_code == 422
    pid = new_post(client, world)
    assert client.post(f"/posts/{pid}/comments", headers=h, json={"content": ""}).status_code == 422


def test_E07_ai_disabled(client, world, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    assert client.get("/ai/status", headers=auth(world["officer"])).json()["enabled"] is False


def test_E08_health(client, world):
    assert client.get("/health").json() == {"status": "ok", "db": "ok", "version": client.get("/health").json()["version"]}
