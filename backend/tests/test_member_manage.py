"""가입 상태 확장(승인일·탈퇴·내보내기·역할 변경), 동시 요청, 동아리 삭제 권한 테스트."""
from sqlalchemy.orm import Session

from conftest import auth
from app.models import Membership, Notification
from app.routers import memberships as mr


def _apply(client, w, who="s1", **kw):
    return client.post(f"/clubs/{w['club']}/join", headers=auth(w[who]), json=kw or None)


def _decide(client, w, mid, status="APPROVED", who="officer", **kw):
    return client.patch(f"/clubs/{w['club']}/applications/{mid}", headers=auth(w[who]),
                        json={"status": status, **kw})


def _mid(db, w, who):
    return db.query(Membership).filter_by(user_id=w[who], club_id=w["club"]).one().membership_id


def _notes(db, user_id):
    db.expire_all()
    return [n.message for n in db.query(Notification).filter_by(user_id=user_id).all()]


# ---------- 기본 흐름 + 승인일 ----------
def test_signup_login_and_list(client, world):
    r = client.post("/auth/signup", json={"email": "new@cbnu.ac.kr", "password": "password1", "name": "새학생",
                                           "student_no": "2025040001"})
    assert r.status_code == 201
    tok = client.post("/auth/login", json={"email": "new@cbnu.ac.kr", "password": "password1"}).json()["access_token"]
    clubs = client.get("/clubs", headers={"Authorization": f"Bearer {tok}"}).json()
    assert clubs[0]["club_name"] == "CATS" and clubs[0]["member_count"] == 2


def test_approved_at_set_on_approve_and_cleared_on_reapply(client, world):
    r = _apply(client, world, message="지원합니다")
    assert r.status_code == 201 and r.json()["approved_at"] is None
    mid = r.json()["membership_id"]
    r = _decide(client, world, mid)
    assert r.status_code == 200 and r.json()["approved_at"] is not None
    # 탈퇴 후 재신청하면 승인일은 다시 비워짐
    assert client.post(f"/clubs/{world['club']}/leave", headers=auth(world["s1"])).json()["status"] == "LEFT"
    r = _apply(client, world)
    assert r.status_code == 201 and r.json()["status"] == "PENDING" and r.json()["approved_at"] is None


def test_reject_has_no_approved_at(client, world):
    mid = _apply(client, world).json()["membership_id"]
    r = _decide(client, world, mid, "REJECTED", reject_reason="정원 마감")
    assert r.json()["approved_at"] is None and r.json()["reject_reason"] == "정원 마감"


def test_creator_gets_approved_at(client, world):
    r = client.post("/clubs", headers=auth(world["officer"]), json={"club_name": "NEW", "recruit_status": True})
    assert r.status_code == 201
    me = client.get("/me/memberships", headers=auth(world["officer"])).json()
    new = [m for m in me if m["club_name"] == "NEW"][0]
    assert new["member_role"] == "OFFICER" and new["approved_at"] is not None


# ---------- 동시 요청 ----------
def test_double_apply_race_returns_409_not_500(client, world, monkeypatch):
    """두 요청이 동시에 '기존 신청 없음'을 읽고 둘 다 저장을 시도한 상황 → 두 번째는 409"""
    assert _apply(client, world).status_code == 201
    monkeypatch.setattr(mr, "get_membership", lambda *a, **k: None)  # 늦게 온 요청도 '없음'을 본 것처럼
    r = _apply(client, world)
    assert r.status_code == 409


def test_double_reapply_race_only_one_succeeds(client, world, db):
    mid = _apply(client, world).json()["membership_id"]
    client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s1"]))
    # 첫 재신청이 이미 저장된 뒤, 두 번째 요청이 옛 상태(CANCELED)를 기준으로 갱신을 시도
    assert mr._set_if(db, mid, ("CANCELED",), status="PENDING") is True
    db.commit()
    assert mr._set_if(db, mid, ("CANCELED",), status="PENDING") is False


def test_approve_after_cancel_is_rejected(client, world, db, monkeypatch):
    """임원이 신청을 읽은 직후 신청자가 취소를 저장한 상황 → 승인은 실패, 상태는 CANCELED 유지, 승인 알림 없음"""
    mid = _apply(client, world).json()["membership_id"]
    orig = Session.get

    def get_then_cancel(self, cls, ident, *a, **k):
        obj = orig(self, cls, ident, *a, **k)
        if cls is Membership and obj is not None and obj.status == "PENDING":
            monkeypatch.setattr(Session, "get", orig)
            assert client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s1"])).status_code == 200
        return obj

    monkeypatch.setattr(Session, "get", get_then_cancel)
    r = _decide(client, world, mid)
    assert r.status_code == 400
    db.expire_all()
    assert db.get(Membership, mid).status == "CANCELED"
    assert not any("승인" in n for n in _notes(db, world["s1"]))


def test_cancel_after_approve_fails(client, world):
    mid = _apply(client, world).json()["membership_id"]
    assert _decide(client, world, mid).status_code == 200
    assert client.post(f"/clubs/{world['club']}/join/cancel", headers=auth(world["s1"])).status_code == 400


def test_double_decide_only_first_wins(client, world, db):
    mid = _apply(client, world).json()["membership_id"]
    assert _decide(client, world, mid, "APPROVED").status_code == 200
    assert _decide(client, world, mid, "REJECTED").status_code == 400
    assert [n for n in _notes(db, world["s1"]) if "가입 신청" in n] == ["[CATS] 가입 신청이 승인되었습니다."]


# ---------- 탈퇴 ----------
def test_member_leave_and_reapply(client, world):
    r = client.post(f"/clubs/{world['club']}/leave", headers=auth(world["member"]))
    assert r.status_code == 200 and r.json()["status"] == "LEFT"
    assert client.get(f"/clubs/{world['club']}").json()["member_count"] == 1
    assert _apply(client, world, who="member").status_code == 201


def test_leave_when_not_member(client, world):
    assert client.post(f"/clubs/{world['club']}/leave", headers=auth(world["s1"])).status_code == 400
    _apply(client, world)  # 대기 중인 신청은 탈퇴가 아니라 취소
    assert client.post(f"/clubs/{world['club']}/leave", headers=auth(world["s1"])).status_code == 400


def test_last_officer_cannot_leave(client, world):
    r = client.post(f"/clubs/{world['club']}/leave", headers=auth(world["officer"]))
    assert r.status_code == 409


def test_appointed_officer_can_leave(client, world, db):
    """회장이 아닌 임원은 자유롭게 탈퇴 가능 (회장 탈퇴 규칙은 test_president.py)"""
    mid = _mid(db, world, "member")
    assert client.patch(f"/clubs/{world['club']}/members/{mid}/role", headers=auth(world["officer"]),
                        json={"member_role": "OFFICER"}).status_code == 200
    r = client.post(f"/clubs/{world['club']}/leave", headers=auth(world["member"]))
    assert r.status_code == 200 and r.json()["status"] == "LEFT" and r.json()["member_role"] == "MEMBER"


# ---------- 내보내기 ----------
def test_officer_removes_member(client, world, db):
    mid = _mid(db, world, "member")
    r = client.post(f"/clubs/{world['club']}/members/{mid}/remove", headers=auth(world["officer"]),
                    json={"reason": "장기 미참여"})
    assert r.status_code == 200 and r.json()["status"] == "REMOVED"
    assert any("내보내졌습니다" in n and "장기 미참여" in n for n in _notes(db, world["member"]))
    members = client.get(f"/clubs/{world['club']}/members", headers=auth(world["officer"])).json()
    assert [m["user_name"] for m in members] == ["김임원"]
    assert _apply(client, world, who="member").status_code == 201  # 다시 신청 가능 (임원이 심사)


def test_remove_rules(client, world, db):
    member_mid, officer_mid = _mid(db, world, "member"), _mid(db, world, "officer")
    url = f"/clubs/{world['club']}/members/{{}}/remove"
    assert client.post(url.format(member_mid), headers=auth(world["s1"])).status_code == 403  # 임원 아님
    assert client.post(url.format(officer_mid), headers=auth(world["officer"])).status_code == 400  # 본인
    assert client.post(url.format(9999), headers=auth(world["officer"])).status_code == 404
    client.patch(f"/clubs/{world['club']}/members/{member_mid}/role", headers=auth(world["officer"]),
                 json={"member_role": "OFFICER"})
    assert client.post(url.format(member_mid), headers=auth(world["officer"])).status_code == 409  # 임원은 먼저 강등
    pending = _apply(client, world).json()["membership_id"]
    assert client.post(url.format(pending), headers=auth(world["officer"])).status_code == 400  # 대기 중


# ---------- 역할 변경 ----------
def test_promote_and_demote(client, world, db):
    mid = _mid(db, world, "member")
    url = f"/clubs/{world['club']}/members/{mid}/role"
    r = client.patch(url, headers=auth(world["officer"]), json={"member_role": "OFFICER"})
    assert r.status_code == 200 and r.json()["member_role"] == "OFFICER"
    assert any("임원으로 지정" in n for n in _notes(db, world["member"]))
    # 새 임원은 바로 임원 기능 사용 가능
    assert client.get(f"/clubs/{world['club']}/applications", headers=auth(world["member"])).status_code == 200
    r = client.patch(url, headers=auth(world["officer"]), json={"member_role": "MEMBER"})
    assert r.status_code == 200 and r.json()["member_role"] == "MEMBER"


def test_last_officer_cannot_demote_self(client, world, db):
    mid = _mid(db, world, "officer")
    r = client.patch(f"/clubs/{world['club']}/members/{mid}/role", headers=auth(world["officer"]),
                     json={"member_role": "MEMBER"})
    assert r.status_code == 409


def test_role_change_permissions(client, world, db):
    mid = _mid(db, world, "member")
    url = f"/clubs/{world['club']}/members/{mid}/role"
    assert client.patch(url, headers=auth(world["s1"]), json={"member_role": "OFFICER"}).status_code == 403
    assert client.patch(url, headers=auth(world["member"]), json={"member_role": "OFFICER"}).status_code == 403
    # 임원이 없어진 동아리를 위해 관리자는 가능
    assert client.patch(url, headers=auth(world["admin"]), json={"member_role": "OFFICER"}).status_code == 200


def test_same_role_is_noop(client, world, db):
    mid = _mid(db, world, "member")
    r = client.patch(f"/clubs/{world['club']}/members/{mid}/role", headers=auth(world["officer"]),
                     json={"member_role": "MEMBER"})
    assert r.status_code == 200 and r.json()["member_role"] == "MEMBER"


# ---------- 동아리 삭제 ----------
def test_only_admin_deletes_club(client, world):
    assert client.delete(f"/clubs/{world['club']}", headers=auth(world["officer"])).status_code == 403
    assert client.delete(f"/clubs/{world['club']}", headers=auth(world["admin"])).status_code == 204
    assert client.get(f"/clubs/{world['club']}").status_code == 404


def test_officer_can_still_update_club(client, world):
    r = client.patch(f"/clubs/{world['club']}", headers=auth(world["officer"]), json={"recruit_status": False})
    assert r.status_code == 200 and r.json()["recruit_status"] is False
