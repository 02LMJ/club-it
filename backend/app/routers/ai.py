"""LLM 기능: 콘텐츠 작성 보조(제목추천 / 본문초안 / 문장개선 / 요약) + AI 동아리 추천(RAG, 아래쪽).

사용 조건
- 서버 설정 AI_ENABLED=true 일 때만 동작 (false면 503, 앱은 /ai/status 를 보고 버튼을 숨김)
- 동아리 임원과 관리자만 사용 가능. club_id를 보내면 그 동아리의 임원이어야 함
- 사용자당 하루 AI_DAILY_LIMIT 회 (성공한 호출만 셈, 날짜는 서버 시간 기준 자정에 초기화)
- 호출 기록은 ai_request_log 에 남김 (본문은 저장하지 않음): 하루 제한 + 베타 기간 사용량 집계용
"""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
import logging

from app import recommend as rag
from app.monitoring import log_event
from app.llm import LLMError, generate
from app.models import AiRequestLog, Membership, User
from app.schemas import (POST_TYPE_LABELS, AiStatus, AssistRequest, AssistResponse, RecommendItem,
                         RecommendRequest, RecommendResponse, RecommendStatus)
from app.security import get_club_or_404, get_current_user, is_officer

router = APIRouter(prefix="/ai", tags=["LLM 작성보조"])

SYSTEM = (
    "너는 대학교 동아리 앱 'Club-it'의 글쓰기 도우미다. "
    "대학생이 읽기 편한 친근하고 명확한 한국어로 쓴다. "
    "사실을 지어내지 말고, 정보가 없으면 '(입력 필요)'처럼 빈칸으로 남긴다. "
    "요청한 결과만 출력하고 인사말이나 설명은 붙이지 않는다. "
    "앱 화면에 글자 그대로 보이므로 마크다운 기호(#, **, - 목록 기호, 표)는 쓰지 않는다."
)

# 글 종류별로 꼭 들어가야 하는 정보 (초안에 빠지면 '(입력 필요)'로 표시하게 함)
REQUIRED_ITEMS = {
    "RECRUIT": "활동 소개, 모집 대상, 모집 기간, 지원 방법, 회비, 활동 일정·장소",
    "NOTICE": "무엇을 알리는지, 날짜·시간, 장소, 준비물이나 해야 할 일",
    "PROMO": "활동 내용, 일시, 참여 방법",
}


def _build_prompt(req: AssistRequest, club_info: str) -> str:
    kind = POST_TYPE_LABELS[req.post_type]
    base = f"글 종류: {kind}\n{club_info}"
    if req.task == "title":
        return f"{base}\n아래 본문에 어울리는 제목 후보 5개를 한 줄에 하나씩, 번호 없이 30자 이내로 써줘.\n\n본문:\n{req.text}"
    if req.task == "draft":
        items = REQUIRED_ITEMS[req.post_type].split(", ")
        guide = "\n".join(f"{i}: " for i in items)
        return (f"{base}\n아래 메모로 {kind} 본문 초안을 써줘.\n\n"
                f"[쓰는 방법]\n"
                f"- 앞부분: 짧은 소개 문단 1~2개. 메모와 동아리 소개에 적힌 사실만 사용하고, "
                f"메모에 없는 활동·성과·사건·분위기 묘사·숫자·요일은 절대 덧붙이지 마.\n"
                f"- 뒷부분: 빈 줄 하나 뒤에 아래 항목을 순서대로 한 줄씩. 메모에 있는 내용은 그대로 옮기고, "
                f"없는 내용은 '(입력 필요)'라고만 적어.\n"
                f"- 이 [쓰는 방법] 문장은 결과에 쓰지 마.\n\n"
                f"[항목]\n{guide}\n\n[메모]\n{req.text}")
    if req.task == "improve":
        return f"{base}\n아래 글의 의미는 유지하고 맞춤법과 문장을 자연스럽게 다듬어줘.\n\n원문:\n{req.text}"
    return f"{base}\n아래 글을 앱 목록 미리보기용으로 2~3문장 요약해줘.\n\n원문:\n{req.text}"


_META_LINE = re.compile(r"(소개 문단|쓰는 방법|마크다운|빈 줄|항목을 (순서대로|채)|\[항목\]|\[메모\])")


def _clean(text: str) -> str:
    """모델이 지시문을 그대로 따라 쓴 앞부분 줄을 지움 (예: '소개 문단 2~3개를 쓰고, …')"""
    lines = text.strip().splitlines()
    while lines and (not lines[0].strip() or _META_LINE.search(lines[0])):
        lines.pop(0)
    return "\n".join(lines).strip()


def _is_any_officer(db: Session, user: User) -> bool:
    if user.role == "ADMIN":
        return True
    return db.scalar(
        select(Membership.membership_id).where(
            Membership.user_id == user.user_id, Membership.member_role == "OFFICER", Membership.status == "APPROVED"
        ).limit(1)
    ) is not None


RECOMMEND_TASK = "recommend"


def _used_today(db: Session, user_id: int, recommend: bool = False) -> int:
    """오늘 성공한 호출 수. 작성보조와 동아리 추천은 횟수를 따로 셈"""
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    task_filter = AiRequestLog.task == RECOMMEND_TASK if recommend else AiRequestLog.task != RECOMMEND_TASK
    return db.scalar(
        select(func.count()).select_from(AiRequestLog).where(
            AiRequestLog.user_id == user_id, AiRequestLog.success.is_(True), AiRequestLog.created_at >= start,
            task_filter,
        )
    ) or 0


@router.get("/status", response_model=AiStatus)
def ai_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """앱이 AI 버튼을 보여줄지 결정: enabled && allowed 일 때만 표시"""
    limit = settings.AI_DAILY_LIMIT
    return AiStatus(
        enabled=settings.AI_ENABLED,
        allowed=_is_any_officer(db, user),
        daily_limit=limit,
        remaining_today=max(0, limit - _used_today(db, user.user_id)),
    )


@router.post("/assist", response_model=AssistResponse)
def assist(req: AssistRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.AI_ENABLED:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "AI 작성보조 기능이 꺼져 있습니다.")
    if req.club_id is not None:
        c = get_club_or_404(db, req.club_id)
        if not is_officer(db, user, req.club_id, allow_admin=True):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "이 동아리의 임원만 AI 작성보조를 쓸 수 있습니다.")
    elif not _is_any_officer(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "동아리 임원만 AI 작성보조를 쓸 수 있습니다.")
    if req.task != "draft" and not req.text.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "text에 대상 본문을 입력해주세요.")
    used = _used_today(db, user.user_id)
    if used >= settings.AI_DAILY_LIMIT:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"오늘 AI 사용 횟수({settings.AI_DAILY_LIMIT}회)를 모두 썼습니다. 내일 다시 이용해 주세요.")
    club_info = ""
    if req.club_id is not None:
        club_info = f"동아리: {c.club_name} (분야: {c.category or '미지정'})\n소개: {c.description or '없음'}\n"

    def log(success: bool) -> None:
        db.add(AiRequestLog(user_id=user.user_id, club_id=req.club_id, task=req.task,
                            success=success, created_at=datetime.now()))
        db.commit()

    try:
        # 한국어는 토큰을 많이 써서 초안은 길이 한도를 넉넉히
        text = generate(SYSTEM, _build_prompt(req, club_info), max_tokens=1500 if req.task == "draft" else 800)
    except LLMError as e:
        log(False)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))
    log(True)
    text = _clean(text)
    suggestions: list[str] = []
    if req.task == "title":
        # 앞에 붙은 번호·기호("1. ", "- ", "2) ")만 떼고, 제목 안·끝의 숫자와 괄호는 그대로 둠
        suggestions = [
            re.sub(r"^\s*(?:[-•*]|\d+[.)])\s*", "", s).strip().strip("\"'")
            for s in text.splitlines()
            if s.strip()
        ][:5]
    return AssistResponse(task=req.task, result=text, suggestions=suggestions, provider=settings.LLM_PROVIDER,
                          remaining_today=max(0, settings.AI_DAILY_LIMIT - used - 1))


# ---------- AI 동아리 추천 (RAG) ----------
# 모든 로그인 사용자가 쓸 수 있음. 하루 RECOMMEND_DAILY_LIMIT 회 (작성보조 횟수와 따로 셈)
# 검색·검증 로직은 app/recommend.py


@router.get("/recommend/status", response_model=RecommendStatus)
def recommend_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """앱 AI 추천 탭: enabled=false면 '준비 중' 표시"""
    limit = settings.RECOMMEND_DAILY_LIMIT
    return RecommendStatus(
        enabled=settings.AI_ENABLED,
        daily_limit=limit,
        remaining_today=max(0, limit - _used_today(db, user.user_id, recommend=True)),
    )


@router.post("/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.AI_ENABLED:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "AI 기능이 꺼져 있습니다.")
    categories = [c.strip() for c in req.categories if c.strip()]
    if not req.query.strip() and not categories:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "하고 싶은 활동이나 관심 분야를 입력해주세요.")
    limit = settings.RECOMMEND_DAILY_LIMIT
    used = _used_today(db, user.user_id, recommend=True)
    if used >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"오늘 추천 횟수({limit}회)를 모두 썼습니다. 내일 다시 이용해 주세요.")

    # 1) 검색: 맞는 후보가 없으면 LLM을 부르지 않음 (횟수도 안 셈)
    cands = rag.retrieve(db, req.query, categories, req.recruiting_only)
    if not cands:
        return RecommendResponse(items=[], remaining_today=limit - used, is_mock=settings.LLM_PROVIDER == "mock")

    def log(success: bool) -> None:
        db.add(AiRequestLog(user_id=user.user_id, club_id=None, task=RECOMMEND_TASK,
                            success=success, created_at=datetime.now()))
        db.commit()

    # 2) 생성 + 3) 검증. mock이거나 LLM이 실패·형식 오류면 검색 결과로 대체 (앱에는 '키워드 결과' 안내)
    items: list[dict] | None = None
    llm_failed = False
    if settings.LLM_PROVIDER != "mock":
        try:
            raw = generate(rag.SYSTEM, rag.build_prompt(req.query, categories, req.recruiting_only, cands),
                           max_tokens=2000)
            items = rag.parse_and_validate(raw, cands)
            if items is None:  # 응답 형식이 깨짐 → 서버 로그에 앞부분을 남겨 원인 확인
                log_event(logging.WARNING, event="recommend_parse_failed", raw=raw[:600])
        except LLMError as e:
            llm_failed = True
            log_event(logging.WARNING, event="recommend_llm_failed", error=str(e))
    is_mock = items is None
    if items is None:
        items = rag.fallback_items(cands)
    # LLM 호출이 실패한 경우만 횟수에서 빼 줌 (mock·대체 결과도 추천을 받은 것이므로 셈)
    log(not llm_failed)
    if not llm_failed:
        used += 1
    return RecommendResponse(items=[RecommendItem(**it) for it in items],
                             remaining_today=max(0, limit - used), is_mock=is_mock)

