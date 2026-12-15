"""AI 동아리 추천 (RAG): 검색 → 생성 → 검증

LLM_PROVIDER=mock 이면 검색 결과만으로 추천 (is_mock=true).
실제 LLM 응답 검증은 generate를 가짜로 바꿔서 확인.
"""
import pytest

from app import seed_demo
from app.config import settings
from app.models import Club, Post
from app.routers import ai as ai_router
from conftest import auth


@pytest.fixture()
def demo(db, world):
    seed_demo.add(db)
    names = {c.club_name: c.club_id for c in db.query(Club).all()}
    return names


def _rec(client, uid, **body):
    return client.post("/ai/recommend", json=body, headers=auth(uid))


def test_status_for_every_student(client, world):
    r = client.get("/ai/recommend/status", headers=auth(world["s1"]))
    assert r.status_code == 200
    assert r.json() == {"enabled": True, "daily_limit": settings.RECOMMEND_DAILY_LIMIT,
                        "remaining_today": settings.RECOMMEND_DAILY_LIMIT}


def test_band_beginner_prefers_acoustic(client, world, demo):
    r = _rec(client, world["s1"], query="밴드는 처음인데 괜찮은 곳")
    assert r.status_code == 200
    data = r.json()
    assert data["is_mock"] is True
    ids = [it["club_id"] for it in data["items"]]
    assert ids[0] == demo["어쿠스틱문"]  # '악기 처음이어도 OK'가 '오디션'보다 위
    assert all(it["evidence"] for it in data["items"])
    assert data["remaining_today"] == settings.RECOMMEND_DAILY_LIMIT - 1


def test_weekend_running(client, world, demo):
    data = _rec(client, world["s1"], query="주말에 가볍게 운동하고 싶어요").json()
    assert data["items"][0]["club_id"] == demo["개신러닝크루"]


def test_members_only_post_never_used_as_evidence(client, world, demo, db):
    secret = db.query(Post).filter(Post.visibility == "MEMBERS").first()
    data = _rec(client, world["s1"], query="초보 합주 코드 연습").json()
    for it in data["items"]:
        for ev in it["evidence"]:
            assert ev.get("post_id") != secret.post_id
            assert "부원 전용" not in ev["title"]


def test_recruiting_only_and_category(client, world, demo):
    data = _rec(client, world["s1"], query="록 밴드 공연", recruiting_only=True).json()
    assert demo["비트온"] not in [it["club_id"] for it in data["items"]]  # 비트온은 모집 마감
    data = _rec(client, world["s1"], query="", categories=["봉사"]).json()
    assert {it["club_id"] for it in data["items"]} <= {demo["손길나눔"], demo["초록발자국"]}


def test_no_match_returns_empty_without_counting(client, world, demo):
    data = _rec(client, world["s1"], query="요리 베이킹").json()
    assert data["items"] == []
    assert data["remaining_today"] == settings.RECOMMEND_DAILY_LIMIT


def test_empty_request_is_400(client, world):
    assert _rec(client, world["s1"], query="  ").status_code == 400


def test_daily_limit_separate_from_assist(client, world, demo):
    for _ in range(settings.RECOMMEND_DAILY_LIMIT):
        assert _rec(client, world["s1"], query="개발 대회").status_code == 200
    r = _rec(client, world["s1"], query="개발 대회")
    assert r.status_code == 429
    # 작성보조 남은 횟수는 그대로 (임원 계정으로 확인)
    for _ in range(2):
        _rec(client, world["officer"], query="개발 대회")
    st = client.get("/ai/status", headers=auth(world["officer"])).json()
    assert st["remaining_today"] == settings.AI_DAILY_LIMIT


def test_llm_answer_is_validated(client, world, demo, monkeypatch):
    """LLM이 후보 밖 동아리·원문에 없는 근거를 만들어도 걸러냄"""
    code = demo["코드랩"]

    def fake_generate(system, prompt, max_tokens=800):
        assert "부원 전용" not in prompt  # 비공개 글은 LLM에도 안 넘어감
        return ('결과입니다 {"items":['
                f'{{"club_id":999999,"reason":"없는 동아리","evidence":[]}},'
                f'{{"club_id":{code},"reason":"공모전 수상 경험이 있어요.","evidence":['
                '{"type":"club","quote":"작년에는 대학생 앱 개발 공모전에서 우수상을 받았습니다."},'
                '{"type":"club","quote":"전국 대회 대상을 세 번 받았습니다."}]}]}')

    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(ai_router, "generate", fake_generate)
    data = _rec(client, world["s1"], query="개발 대회에 나가 보고 싶어요").json()
    assert data["is_mock"] is False
    assert [it["club_id"] for it in data["items"]] == [code]
    ev = data["items"][0]["evidence"]
    assert len(ev) == 1 and "우수상" in ev[0]["snippet"]


def test_broken_llm_json_falls_back(client, world, demo, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(ai_router, "generate", lambda *a, **k: "죄송하지만 추천할 수 없어요")
    data = _rec(client, world["s1"], query="개발 대회").json()
    assert data["is_mock"] is True and data["items"]


def test_seed_demo_remove(db, demo):
    from sqlalchemy import select
    assert db.scalar(select(Club).where(Club.club_name == "코드랩")) is not None
