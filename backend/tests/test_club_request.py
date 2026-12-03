"""동아리 등록 신청: 새 동아리 등록(승인 시 바로 생성, 신청자 회장) / 회장 인수(승인 시 신청자 회장, 기존 회장 부원)"""
from conftest import auth
from app.models import Club, Membership, Notification


def _new_club(client, who, name="밴드부", **extra):
    body = {"request_type": "NEW_CLUB", "club_name": name, "category": "문화", "description": "교내 밴드",
            "position": "회장", "message": "총동연 등록 동아리"}
    body.update(extra)
    return client.post("/club-requests", headers=auth(who), json=body)


def _takeover(client, world, who="s1"):
    return client.post("/club-requests", headers=auth(world[who]),
                       json={"request_type": "TAKEOVER", "club_id": world["club"], "position": "신임 회장"})


def _notes(db, user_id):
    return [n.message for n in db.query(Notification).filter_by(user_id=user_id).all()]


def test_new_club_request_and_approve(client, world, db):
    r = _new_club(client, world["s1"])
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    rid = r.json()["request_id"]
    # 관리자 목록에 학번·이름과 함께 보임
    lst = client.get("/admin/club-requests", headers=auth(world["admin"])).json()
    assert [x["request_id"] for x in lst] == [rid] and lst[0]["user_name"] == "학생1"
    r = client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["admin"]))
    assert r.status_code == 200 and r.json()["status"] == "APPROVED" and r.json()["club_id"]
    club_id = r.json()["club_id"]
    club = client.get(f"/clubs/{club_id}", headers=auth(world["s1"])).json()
    assert club["club_name"] == "밴드부" and club["is_president"] is True and club["my_role"] == "OFFICER"
    assert any("승인" in n for n in _notes(db, world["s1"]))
    # 회장이라 바로 글쓰기 가능
    assert client.post(f"/clubs/{club_id}/posts", headers=auth(world["s1"]),
                       json={"title": "첫 공지", "content": "안녕하세요"}).status_code == 201


def test_new_club_validation(client, world):
    assert client.post("/club-requests", headers=auth(world["s1"]),
                       json={"request_type": "NEW_CLUB", "position": "회장"}).status_code == 422  # 이름 없음
    assert _new_club(client, world["s1"], name="CATS").status_code == 409  # 이미 있는 이름


def test_only_one_pending_request(client, world):
    assert _new_club(client, world["s1"]).status_code == 201
    assert _new_club(client, world["s1"], name="다른동아리").status_code == 409


def test_name_taken_before_approval(client, world, db):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    db.add(Club(club_name="밴드부"))  # 그 사이 같은 이름 동아리가 생김
    db.commit()
    assert client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["admin"])).status_code == 409


def test_reject_and_reapply(client, world, db):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    r = client.post(f"/admin/club-requests/{rid}/reject", headers=auth(world["admin"]), json={"reason": "명단에 없음"})
    assert r.status_code == 200 and r.json()["status"] == "REJECTED" and r.json()["reject_reason"] == "명단에 없음"
    assert any("거절" in n and "명단에 없음" in n for n in _notes(db, world["s1"]))
    assert client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["admin"])).status_code == 400
    assert _new_club(client, world["s1"]).status_code == 201  # 거절 후에는 다시 신청 가능


def test_reject_without_reason(client, world):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    r = client.post(f"/admin/club-requests/{rid}/reject", headers=auth(world["admin"]))
    assert r.status_code == 200 and r.json()["reject_reason"] is None


def test_cancel_and_my_requests(client, world):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    assert client.post(f"/club-requests/{rid}/cancel", headers=auth(world["s2"])).status_code == 404  # 남의 신청
    assert client.post(f"/club-requests/{rid}/cancel", headers=auth(world["s1"])).json()["status"] == "CANCELED"
    assert client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["admin"])).status_code == 400
    mine = client.get("/club-requests/me", headers=auth(world["s1"])).json()
    assert [x["status"] for x in mine] == ["CANCELED"]


def test_admin_only(client, world):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    assert client.get("/admin/club-requests", headers=auth(world["officer"])).status_code == 403
    assert client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["s1"])).status_code == 403


def test_takeover_by_non_member(client, world, db):
    r = _takeover(client, world)
    assert r.status_code == 201 and r.json()["club_name"] == "CATS"
    lst = client.get("/admin/club-requests", headers=auth(world["admin"])).json()
    assert lst[0]["current_president_name"] == "김임원"
    assert client.post(f"/admin/club-requests/{r.json()['request_id']}/approve",
                       headers=auth(world["admin"])).status_code == 200
    db.expire_all()
    assert db.get(Club, world["club"]).president_id == world["s1"]
    new = db.query(Membership).filter_by(user_id=world["s1"], club_id=world["club"]).one()
    old = db.query(Membership).filter_by(user_id=world["officer"], club_id=world["club"]).one()
    assert (new.status, new.member_role) == ("APPROVED", "OFFICER")  # 부원이 아니었어도 자동 가입
    assert (old.status, old.member_role) == ("APPROVED", "MEMBER")  # 기존 회장은 부원
    assert any("회장이 변경" in n for n in _notes(db, world["officer"]))


def test_takeover_by_existing_member(client, world, db):
    r = _takeover(client, world, who="member")
    client.post(f"/admin/club-requests/{r.json()['request_id']}/approve", headers=auth(world["admin"]))
    db.expire_all()
    assert db.get(Club, world["club"]).president_id == world["member"]
    m = db.query(Membership).filter_by(user_id=world["member"], club_id=world["club"]).one()
    assert m.member_role == "OFFICER"


def test_takeover_rules(client, world):
    # 이미 회장이면 신청 불가
    r = client.post("/club-requests", headers=auth(world["officer"]),
                    json={"request_type": "TAKEOVER", "club_id": world["club"], "position": "회장"})
    assert r.status_code == 400
    # 없는 동아리
    r = client.post("/club-requests", headers=auth(world["s1"]),
                    json={"request_type": "TAKEOVER", "club_id": 9999, "position": "회장"})
    assert r.status_code == 404
    # club_id 없음
    r = client.post("/club-requests", headers=auth(world["s1"]), json={"request_type": "TAKEOVER", "position": "회장"})
    assert r.status_code == 422


def test_pending_request_canceled_on_account_delete(client, world, db):
    rid = _new_club(client, world["s1"]).json()["request_id"]
    assert client.request("DELETE", "/auth/me", headers=auth(world["s1"]),
                          json={"password": "test1234"}).status_code == 204
    assert client.post(f"/admin/club-requests/{rid}/approve", headers=auth(world["admin"])).status_code == 400
