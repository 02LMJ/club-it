"""전 임원(부원으로 변경·탈퇴)은 예전 글을 수정할 수 없음. 본인 글 삭제는 가능."""
from conftest import auth
from app.models import Membership


def _members_only_post(client, world):
    r = client.post(f"/clubs/{world['club']}/posts", headers=auth(world["officer"]),
                    json={"post_type": "NOTICE", "visibility": "MEMBERS", "title": "회비 안내", "content": "부원만"})
    assert r.status_code == 201
    return r.json()["post_id"]


def _demote(db, world):
    m = db.query(Membership).filter_by(user_id=world["officer"], club_id=world["club"]).one()
    m.member_role = "MEMBER"
    db.commit()


def test_officer_can_edit_own_post(client, world):
    pid = _members_only_post(client, world)
    r = client.patch(f"/posts/{pid}", headers=auth(world["officer"]), json={"title": "회비 안내(수정)"})
    assert r.status_code == 200 and r.json()["title"] == "회비 안내(수정)"


def test_former_officer_cannot_make_members_post_public(client, world, db):
    pid = _members_only_post(client, world)
    _demote(db, world)
    r = client.patch(f"/posts/{pid}", headers=auth(world["officer"]), json={"visibility": "PUBLIC"})
    assert r.status_code == 403
    # 공개 범위가 그대로인지: 비회원에게는 여전히 잠겨 있음
    assert client.get(f"/posts/{pid}", headers=auth(world["s1"])).status_code == 403


def test_left_officer_cannot_edit(client, world, db):
    pid = _members_only_post(client, world)
    m = db.query(Membership).filter_by(user_id=world["officer"], club_id=world["club"]).one()
    m.status, m.member_role = "LEFT", "MEMBER"
    db.commit()
    assert client.patch(f"/posts/{pid}", headers=auth(world["officer"]), json={"title": "x"}).status_code == 403


def test_former_officer_can_still_delete_own_post(client, world, db):
    pid = _members_only_post(client, world)
    _demote(db, world)
    assert client.delete(f"/posts/{pid}", headers=auth(world["officer"])).status_code == 204
