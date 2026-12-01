"""부원 전용 게시물, AI 작성보조 제한 테스트."""
import pytest

from conftest import auth
from app.config import settings
from app.models import Favorite, Notification


def _post(client, w, visibility="MEMBERS", who="officer", **kw):
    body = {"post_type": "NOTICE", "visibility": visibility, "title": "회비 안내", "content": "이번 달 회비는 1만원", **kw}
    return client.post(f"/clubs/{w['club']}/posts", headers=auth(w[who]), json=body)


# ---------- 부원 전용 게시물 ----------
def test_members_post_hidden_in_list_for_outsiders(client, world):
    _post(client, world, "PUBLIC", title="공개 모집글", content="누구나")
    _post(client, world)
    url = f"/clubs/{world['club']}/posts"
    for headers in ({}, auth(world["s1"])):  # 비로그인, 비부원
        rows = {p["visibility"]: p for p in client.get(url, headers=headers).json()}
        assert rows["PUBLIC"]["locked"] is False and rows["PUBLIC"]["title"] == "공개 모집글"
        assert rows["MEMBERS"]["locked"] is True
        assert rows["MEMBERS"]["title"] == "부원 전용 게시물입니다" and rows["MEMBERS"]["content"] == ""
    for who in ("member", "officer", "admin"):
        rows = {p["visibility"]: p for p in client.get(url, headers=auth(world[who])).json()}
        assert rows["MEMBERS"]["locked"] is False and rows["MEMBERS"]["title"] == "회비 안내"


def test_members_post_detail_and_comments(client, world):
    pid = _post(client, world).json()["post_id"]
    assert client.get(f"/posts/{pid}").status_code == 401
    assert client.get(f"/posts/{pid}", headers=auth(world["s1"])).status_code == 403
    assert client.get(f"/posts/{pid}", headers=auth(world["member"])).status_code == 200
    assert client.get(f"/posts/{pid}", headers=auth(world["admin"])).status_code == 200
    assert client.get(f"/posts/{pid}/comments", headers=auth(world["s1"])).status_code == 403
    assert client.post(f"/posts/{pid}/comments", headers=auth(world["s1"]), json={"content": "저도요"}).status_code == 403
    r = client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "확인했습니다"})
    assert r.status_code == 201
    assert len(client.get(f"/posts/{pid}/comments", headers=auth(world["member"])).json()) == 1


def test_left_member_loses_access_but_can_delete_own_comment(client, world):
    pid = _post(client, world).json()["post_id"]
    cid = client.post(f"/posts/{pid}/comments", headers=auth(world["member"]), json={"content": "a"}).json()["comment_id"]
    client.post(f"/clubs/{world['club']}/leave", headers=auth(world["member"]))
    assert client.get(f"/posts/{pid}", headers=auth(world["member"])).status_code == 403
    assert client.patch(f"/comments/{cid}", headers=auth(world["member"]), json={"content": "b"}).status_code == 403
    assert client.delete(f"/comments/{cid}", headers=auth(world["member"])).status_code == 204


def test_members_post_notifies_members_not_favorites(client, world, db):
    db.add(Favorite(user_id=world["s1"], club_id=world["club"], notify_enabled=True))
    db.commit()
    _post(client, world)
    db.expire_all()
    receivers = {n.user_id for n in db.query(Notification).all()}
    assert receivers == {world["member"]}  # 부원에게만 (작성자·외부 즐겨찾기 제외)
    _post(client, world, "PUBLIC", title="공개 글")
    db.expire_all()
    public = {n.user_id for n in db.query(Notification).filter(Notification.message.like("%공개 글%")).all()}
    assert public == {world["s1"]}  # 공개 글은 기존대로 즐겨찾기 알림 대상에게


def test_visibility_can_be_changed(client, world):
    pid = _post(client, world, "PUBLIC").json()["post_id"]
    assert client.get(f"/posts/{pid}", headers=auth(world["s1"])).status_code == 200
    r = client.patch(f"/posts/{pid}", headers=auth(world["officer"]), json={"visibility": "MEMBERS"})
    assert r.status_code == 200 and r.json()["visibility"] == "MEMBERS"
    assert client.get(f"/posts/{pid}", headers=auth(world["s1"])).status_code == 403


def test_invalid_visibility(client, world):
    assert _post(client, world, "SECRET").status_code == 422


# ---------- AI 작성보조 ----------
@pytest.fixture()
def ai_settings(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_DAILY_LIMIT", 3)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    return settings


def _assist(client, w, who="officer", **kw):
    body = {"task": "draft", "post_type": "RECRUIT", "club_id": w["club"], "text": "신입 모집", **kw}
    return client.post("/ai/assist", headers=auth(w[who]), json=body)


def test_ai_officer_only(client, world, ai_settings):
    assert _assist(client, world, "s1").status_code == 403
    assert _assist(client, world, "member").status_code == 403
    assert _assist(client, world, "s1", club_id=None).status_code == 403
    r = _assist(client, world)
    assert r.status_code == 200 and r.json()["remaining_today"] == 2
    assert _assist(client, world, "admin").status_code == 200


def test_ai_other_club_forbidden(client, world, ai_settings):
    r = client.post("/clubs", headers=auth(world["officer"]), json={"club_name": "OTHER"})
    other = r.json()["club_id"]
    # OTHER를 만든 임원은 사용 가능, CATS 부원은 OTHER 정보로 사용 불가
    assert _assist(client, world, club_id=other).status_code == 200
    assert _assist(client, world, "member", club_id=other).status_code == 403


def test_ai_daily_limit(client, world, ai_settings):
    for _ in range(3):
        assert _assist(client, world).status_code == 200
    r = _assist(client, world)
    assert r.status_code == 429
    s = client.get("/ai/status", headers=auth(world["officer"])).json()
    assert s == {"enabled": True, "allowed": True, "daily_limit": 3, "remaining_today": 0}


def test_ai_failure_not_counted(client, world, ai_settings, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(settings, "LLM_API_KEY", "")
    assert _assist(client, world).status_code == 502
    assert client.get("/ai/status", headers=auth(world["officer"])).json()["remaining_today"] == 3


def test_ai_switch_off(client, world, ai_settings, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    assert _assist(client, world).status_code == 503
    s = client.get("/ai/status", headers=auth(world["officer"])).json()
    assert s["enabled"] is False


def test_ai_status_for_student(client, world, ai_settings):
    s = client.get("/ai/status", headers=auth(world["s1"])).json()
    assert s["allowed"] is False
    assert client.get("/ai/status").status_code == 401


# ---------- LLM 재시도 ----------
def test_llm_retries_once_on_timeout(monkeypatch):
    import httpx
    from app import llm

    calls = []

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, **k):
            calls.append(url)
            if len(calls) == 1:
                raise httpx.ReadTimeout("slow")
            req = httpx.Request("POST", url)
            return httpx.Response(200, request=req, json={"content": [{"type": "text", "text": "초안"}]})

    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(llm.httpx, "Client", FakeClient)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.generate("s", "p") == "초안" and len(calls) == 2


def test_llm_no_retry_on_auth_error(monkeypatch):
    import httpx
    from app import llm

    calls = []

    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, **k):
            calls.append(url)
            return httpx.Response(401, request=httpx.Request("POST", url), text="bad key")

    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(settings, "LLM_API_KEY", "k")
    monkeypatch.setattr(llm.httpx, "Client", FakeClient)
    with pytest.raises(llm.LLMError):
        llm.generate("s", "p")
    assert len(calls) == 1


def test_draft_prompt_lists_required_items():
    from app.routers.ai import _build_prompt
    from app.schemas import AssistRequest

    p = _build_prompt(AssistRequest(task="draft", post_type="RECRUIT", text="신입 모집"), "")
    assert "모집 기간: " in p and "지원 방법: " in p and "회비: " in p and "(입력 필요)" in p


def test_clean_removes_echoed_instructions():
    from app.routers.ai import _clean

    raw = "소개 문단 2~3개를 쓰고, 빈 줄 후 항목을 채운다. 마크다운 기호 없이.\n\nCATS는 학술 동아리입니다.\n\n모집 기간: (입력 필요)"
    assert _clean(raw) == "CATS는 학술 동아리입니다.\n\n모집 기간: (입력 필요)"
    normal = "CATS는 학술 동아리입니다.\n\n회비: 1만원"
    assert _clean(normal) == normal


def test_draft_prompt_forbids_invented_facts():
    from app.routers.ai import _build_prompt
    from app.schemas import AssistRequest

    p = _build_prompt(AssistRequest(task="draft", post_type="PROMO", text="해커톤 장려상"), "")
    assert "요일" in p and "덧붙이지 마" in p and "활동 내용: " in p
