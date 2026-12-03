"""회장: 등록자가 회장, 임원 지정·해제는 회장만, 회장은 강등·내보내기·탈퇴 불가, 위임하면 기존 회장은 부원"""
from conftest import auth
from app.models import Club, Membership


def _mid(db, world, who):
    return db.query(Membership).filter_by(user_id=world[who], club_id=world["club"]).one().membership_id


def _role_url(world, mid):
    return f"/clubs/{world['club']}/members/{mid}/role"


def test_creator_becomes_president(client, world):
    r = client.post("/clubs", headers=auth(world["officer"]), json={"club_name": "새동아리", "category": "학술"})
    assert r.status_code == 201
    body = r.json()
    assert body["president_id"] == world["officer"] and body["is_president"] is True
    other = client.get(f"/clubs/{body['club_id']}", headers=auth(world["s1"])).json()
    assert other["president_id"] == world["officer"] and other["is_president"] is False


def test_only_president_appoints_officers(client, world, db):
    member_mid = _mid(db, world, "member")
    # 회장이 부원을 임원으로 지정
    assert client.patch(_role_url(world, member_mid), headers=auth(world["officer"]),
                        json={"member_role": "OFFICER"}).status_code == 200
    # 지정된 임원은 다른 사람을 임원으로 지정할 수 없음
    client.post(f"/clubs/{world['club']}/join", headers=auth(world["s1"]))
    s1_mid = _mid(db, world, "s1")
    client.patch(f"/clubs/{world['club']}/applications/{s1_mid}", headers=auth(world["member"]),
                 json={"status": "APPROVED"})
    r = client.patch(_role_url(world, s1_mid), headers=auth(world["member"]), json={"member_role": "OFFICER"})
    assert r.status_code == 403 and "회장" in r.json()["detail"]


def test_officer_cannot_demote_or_remove_president(client, world, db):
    member_mid, pres_mid = _mid(db, world, "member"), _mid(db, world, "officer")
    client.patch(_role_url(world, member_mid), headers=auth(world["officer"]), json={"member_role": "OFFICER"})
    # 지정된 임원이 회장을 강등하려 하면 403 (회장만 역할 변경 가능)
    assert client.patch(_role_url(world, pres_mid), headers=auth(world["member"]),
                        json={"member_role": "MEMBER"}).status_code == 403
    # 회장을 내보내려 하면 409 (임원은 먼저 강등해야 하는데 회장은 강등 불가)
    assert client.post(f"/clubs/{world['club']}/members/{pres_mid}/remove",
                       headers=auth(world["member"])).status_code == 409


def test_president_role_cannot_be_changed(client, world, db):
    pres_mid = _mid(db, world, "officer")
    r = client.patch(_role_url(world, pres_mid), headers=auth(world["officer"]), json={"member_role": "MEMBER"})
    assert r.status_code == 409
    r = client.patch(_role_url(world, pres_mid), headers=auth(world["admin"]), json={"member_role": "MEMBER"})
    assert r.status_code == 409


def test_president_cannot_leave_until_transfer(client, world, db):
    r = client.post(f"/clubs/{world['club']}/leave", headers=auth(world["officer"]))
    assert r.status_code == 409 and "위임" in r.json()["detail"]


def test_transfer_president(client, world, db):
    member_mid = _mid(db, world, "member")
    r = client.post(f"/clubs/{world['club']}/president", headers=auth(world["officer"]),
                    json={"membership_id": member_mid})
    assert r.status_code == 200
    assert r.json()["is_president"] is True and r.json()["member_role"] == "OFFICER"
    db.expire_all()
    assert db.get(Club, world["club"]).president_id == world["member"]
    old = db.query(Membership).filter_by(user_id=world["officer"], club_id=world["club"]).one()
    assert old.member_role == "MEMBER" and old.status == "APPROVED"  # 기존 회장은 부원으로 남음
    # 기존 회장은 이제 탈퇴 가능, 새 회장은 임원 지정 가능
    assert client.post(f"/clubs/{world['club']}/leave", headers=auth(world["officer"])).status_code == 200
    # 부원 목록에서 회장이 맨 위
    members = client.get(f"/clubs/{world['club']}/members", headers=auth(world["member"])).json()
    assert members[0]["user_id"] == world["member"] and members[0]["is_president"] is True


def test_transfer_rules(client, world, db):
    url = f"/clubs/{world['club']}/president"
    member_mid, pres_mid = _mid(db, world, "member"), _mid(db, world, "officer")
    # 회장이 아니면 위임 불가
    assert client.post(url, headers=auth(world["member"]), json={"membership_id": member_mid}).status_code == 403
    # 가입 안 된 사람(대기 중)에게는 위임 불가
    client.post(f"/clubs/{world['club']}/join", headers=auth(world["s1"]))
    s1_mid = _mid(db, world, "s1")
    assert client.post(url, headers=auth(world["officer"]), json={"membership_id": s1_mid}).status_code == 400
    # 자기 자신에게는 위임 불가
    assert client.post(url, headers=auth(world["officer"]), json={"membership_id": pres_mid}).status_code == 400
    # 다른 동아리 membership 이면 404
    assert client.post(url, headers=auth(world["officer"]), json={"membership_id": 9999}).status_code == 404


def test_admin_can_set_president_for_orphan_club(client, world, db):
    club = db.get(Club, world["club"])
    club.president_id = None  # 회장이 없는 예전 동아리
    db.commit()
    member_mid = _mid(db, world, "member")
    r = client.post(f"/clubs/{world['club']}/president", headers=auth(world["admin"]),
                    json={"membership_id": member_mid})
    assert r.status_code == 200 and r.json()["is_president"] is True


def test_president_cannot_delete_account(client, world):
    r = client.request("DELETE", "/auth/me", headers=auth(world["officer"]), json={"password": "test1234"})
    assert r.status_code == 409 and "CATS" in r.json()["detail"] and "위임" in r.json()["detail"]
