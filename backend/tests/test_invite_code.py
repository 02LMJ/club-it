"""초대 링크: 임원이 발급 → 링크를 열면 동아리 정보(미리보기) → 가입 신청 (모집 중이 아니어도 가능, 승인은 임원)
+ 신청 일괄 승인/거절"""
from datetime import date, datetime, timedelta

from conftest import auth
from app.models import Club, Membership, Notification
from app.routers.auth import login_limiter


def _issue(client, world, who="officer", days=None):
    body = {"expires_on": (date.today() + timedelta(days=days)).isoformat()} if days else None
    return client.post(f"/clubs/{world['club']}/invite-code", headers=auth(world[who]), json=body)


def _close_recruiting(db, world):
    db.get(Club, world["club"]).recruit_status = False
    db.commit()


def _apply(client, world, who="s1", code=None):
    body = {"message": "가입하고 싶어요"}
    if code is not None:
        body["invite_code"] = code
    return client.post(f"/clubs/{world['club']}/join", headers=auth(world[who]), json=body)


def test_invite_link_flow_when_not_recruiting(client, world, db):
    _close_recruiting(db, world)
    r = _issue(client, world).json()
    code = r["code"]
    assert len(code) == 8 and r["expires_at"] is None  # 기본은 만료 없음
    # 링크를 열면 동아리 정보 (소문자·하이픈 섞여도 됨)
    p = client.get(f"/invites/{code[:4].lower()}-{code[4:]}", headers=auth(world["s1"]))
    assert p.status_code == 200 and p.json()["club_id"] == world["club"] and p.json()["club_name"] == "CATS"
    # 초대 코드 없이 신청하면 모집 중이 아니라 막힘, 코드와 함께면 신청됨 (대기)
    assert _apply(client, world).status_code == 400
    r = _apply(client, world, code=code)
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    # 일반 신청과 똑같이 신청자 목록에 보임
    apps = client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json()
    assert [a["user_id"] for a in apps] == [world["s1"]]


def test_wrong_or_expired_invite(client, world, db):
    _close_recruiting(db, world)
    code = _issue(client, world, days=3).json()["code"]
    assert _apply(client, world, code="ZZZZZZZZ").status_code == 400
    db.get(Club, world["club"]).invite_expires_at = datetime.now() - timedelta(minutes=1)
    db.commit()
    assert client.get(f"/invites/{code}", headers=auth(world["s1"])).status_code == 404
    assert _apply(client, world, code=code).status_code == 400


def test_only_officer_manages_code(client, world):
    assert _issue(client, world, who="member").status_code == 403
    assert client.get(f"/clubs/{world['club']}/invite-code", headers=auth(world["s1"])).status_code == 403
    assert "invite_code" not in client.get(f"/clubs/{world['club']}").json()  # 동아리 정보에 노출 안 됨


def test_make_again_keeps_same_link_until_disabled(client, world, db):
    first = _issue(client, world).json()
    again = _issue(client, world, days=30).json()
    assert again == first  # 유효한 링크가 있으면 그대로 (이미 공유한 링크가 막히지 않음)
    assert client.get(f"/invites/{first['code']}", headers=auth(world["s1"])).status_code == 200
    # 끄면 막히고, 다시 만들면 새 주소
    assert client.delete(f"/clubs/{world['club']}/invite-code", headers=auth(world["officer"])).status_code == 204
    assert client.get(f"/clubs/{world['club']}/invite-code", headers=auth(world["officer"])).json()["code"] is None
    assert client.get(f"/invites/{first['code']}", headers=auth(world["s1"])).status_code == 404
    new = _issue(client, world).json()["code"]
    assert new != first["code"]


def test_change_expiry_keeps_same_link(client, world, db):
    code = _issue(client, world, days=7).json()["code"]
    url = f"/clubs/{world['club']}/invite-code"
    later = (date.today() + timedelta(days=30)).isoformat()
    r = client.patch(url, headers=auth(world["officer"]), json={"expires_on": later})
    assert r.status_code == 200 and r.json()["code"] == code
    assert r.json()["expires_at"].startswith(later) and r.json()["expires_at"].endswith("23:59:59")  # 그날 밤까지
    r = client.patch(url, headers=auth(world["officer"]), json={})  # 만료 없음으로
    assert r.json()["code"] == code and r.json()["expires_at"] is None
    today = date.today().isoformat()
    assert client.patch(url, headers=auth(world["member"]), json={"expires_on": today}).status_code == 403
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert client.patch(url, headers=auth(world["officer"]), json={"expires_on": yesterday}).status_code == 400
    client.delete(url, headers=auth(world["officer"]))
    assert client.patch(url, headers=auth(world["officer"]), json={"expires_on": today}).status_code == 404  # 링크 없음


def test_new_link_after_expiry(client, world, db):
    old = _issue(client, world, days=1).json()["code"]
    db.get(Club, world["club"]).invite_expires_at = datetime.now() - timedelta(minutes=1)
    db.commit()
    new = _issue(client, world).json()
    assert new["code"] != old and new["expires_at"] is None


def test_guessing_is_limited(client, world):
    key = f"invite|{world['s2']}"
    login_limiter.reset(key)
    try:
        for _ in range(10):
            assert client.get("/invites/WRONG234", headers=auth(world["s2"])).status_code == 404
        code = _issue(client, world).json()["code"]
        assert client.get(f"/invites/{code}", headers=auth(world["s2"])).status_code == 429
    finally:
        login_limiter.reset(key)


# ---------- 일괄 승인/거절 ----------
def _pending_ids(client, world, who_list):
    for who in who_list:
        assert _apply(client, world, who=who).status_code == 201
    apps = client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json()
    return [a["membership_id"] for a in apps]


def test_bulk_approve(client, world, db):
    ids = _pending_ids(client, world, ["s1", "s2"])
    r = client.post(f"/clubs/{world['club']}/applications/bulk", headers=auth(world["officer"]),
                    json={"membership_ids": ids, "status": "APPROVED"})
    assert r.status_code == 200 and sorted(r.json()["processed"]) == sorted(ids) and r.json()["skipped"] == []
    for who in ("s1", "s2"):
        m = db.query(Membership).filter_by(user_id=world[who], club_id=world["club"]).one()
        assert m.status == "APPROVED" and m.approved_at is not None
        assert any("승인" in n.message for n in db.query(Notification).filter_by(user_id=world[who]))
    assert client.get(f"/clubs/{world['club']}/applications", headers=auth(world["officer"])).json() == []


def test_bulk_reject_with_reason_and_skips(client, world, db):
    ids = _pending_ids(client, world, ["s1", "s2"])
    # s2는 그 사이 신청 취소
    client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s2"]))
    member_mid = db.query(Membership).filter_by(user_id=world["member"], club_id=world["club"]).one().membership_id
    r = client.post(f"/clubs/{world['club']}/applications/bulk", headers=auth(world["officer"]),
                    json={"membership_ids": ids + [member_mid, 9999, ids[0]], "status": "REJECTED",
                          "reject_reason": "정원 마감"})
    body = r.json()
    s1_mid = db.query(Membership).filter_by(user_id=world["s1"], club_id=world["club"]).one().membership_id
    assert body["processed"] == [s1_mid]  # 대기 중이던 s1만 (중복 id 는 한 번만)
    assert set(body["skipped"]) == set(ids + [member_mid, 9999]) - {s1_mid}
    m = db.get(Membership, s1_mid)
    db.refresh(m)
    assert m.status == "REJECTED" and m.reject_reason == "정원 마감"


def test_bulk_only_officer(client, world):
    ids = _pending_ids(client, world, ["s1"])
    r = client.post(f"/clubs/{world['club']}/applications/bulk", headers=auth(world["member"]),
                    json={"membership_ids": ids, "status": "APPROVED"})
    assert r.status_code == 403
