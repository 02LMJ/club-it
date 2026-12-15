"""AI 동아리 추천 (RAG: 검색 → 생성 → 검증)

1) 검색 (retrieve): 동아리 이름·분야·소개 + '전체 공개' 게시물에서 입력 문장의 단어를 찾아 점수를 매기고 후보를 고름
   - 부원 전용(MEMBERS) 게시물과 삭제된 동아리는 절대 검색하지 않음
   - 임베딩 없이 키워드 방식. 나중에 벡터 검색으로 바꿀 때는 retrieve() 하나만 바꾸면 됨
2) 생성 (generate): 후보 동아리의 원문을 LLM에 주고 "이 안에서만 골라 이유와 근거 문장을 JSON으로" 요청
3) 검증 (validate): LLM이 고른 club_id가 후보에 있는지, 근거 문장이 실제 원문에 있는지 확인.
   원문에 없는 근거는 버리고, JSON이 깨지면 검색 결과 상위 3개를 그대로 돌려줌
"""
import json
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Club, Post

MAX_ITEMS = 3  # 앱에 보여줄 추천 수
MAX_CANDIDATES = 8  # LLM에 넘길 후보 동아리 수
MAX_POSTS_PER_CLUB = 3
SNIPPET_LEN = 80

# 입력에 이 말이 있으면 같이 찾을 말 (동아리 소개·모집글에 자주 나오는 표현)
SYNONYMS: dict[str, list[str]] = {
    "초보": ["초보", "처음", "입문", "기초", "비전공", "누구나"],
    "처음": ["초보", "처음", "입문", "기초", "누구나"],
    "운동": ["운동", "체육", "러닝", "배드민턴", "풋살", "축구"],
    "가볍": ["가볍", "부담", "편하"],
    "개발": ["개발", "프로그래밍", "코딩", "해커톤", "프로젝트", "웹", "앱"],
    "코딩": ["코딩", "개발", "프로그래밍", "알고리즘"],
    "대회": ["대회", "공모전", "수상", "리그", "해커톤", "경진"],
    "밴드": ["밴드", "공연", "합주", "악기", "기타"],
    "음악": ["음악", "밴드", "공연", "악기"],
    "악기": ["악기", "기타", "합주"],
    "주말": ["주말", "토요일", "일요일"],
    "봉사": ["봉사", "멘토링", "플로깅", "환경"],
    "사진": ["사진", "영상", "촬영", "출사"],
    "영상": ["영상", "사진", "촬영"],
    "책": ["책", "독서", "토론"],
    "독서": ["독서", "책", "토론"],
    "읽": ["독서", "토론", "북카페"],
    "친목": ["친목", "MT", "뒤풀이", "분위기"],
    "데이터": ["데이터", "분석", "AI", "파이썬"],
    "AI": ["AI", "데이터", "인공지능", "파이썬"],
}

# 뜻 없는 말 (검색어에서 뺌)
STOPWORDS = {"동아리", "싶어요", "싶어", "싶다", "있는", "좋은", "그리고", "그냥", "저는", "나는", "해보고",
             "있으면", "좋겠어요", "괜찮은", "어디", "추천", "해주세요", "하는", "같은", "보고", "나가", "곳",
             "있음", "있어요", "있고", "있다", "없음", "없어요", "희망", "원해요", "원함", "가능", "정도", "관심",
             "하고", "해요", "할래요", "들어가고", "가입", "부원", "활동"}

# 1등 점수의 이 비율보다 낮은 후보는 버림 ('있음' 같은 흔한 말 하나만 걸린 동아리가 끼지 않게)
MIN_RELATIVE_SCORE = 0.35

_TOKEN = re.compile(r"[0-9A-Za-z가-힣]+")


@dataclass
class Source:
    """검색·근거에 쓰는 원문 한 덩어리 (동아리 소개 또는 공개 게시물)"""
    type: str  # "club" | "post"
    title: str
    text: str
    post_id: int | None = None


@dataclass
class Candidate:
    club: Club
    score: float
    sources: list[Source]
    matched: list[str] = field(default_factory=list)  # 찾은 검색어 (대체 결과 문구용)


# 단어 끝에서 떼어 낼 조사·어미 (긴 것부터)
_SUFFIXES = sorted(["에서는", "에서", "으로", "하고", "해서", "하는", "하게", "해요", "이랑", "인데", "는데", "에게",
                    "까지", "부터", "처럼", "이고", "은", "는", "이", "가", "을", "를", "에", "도", "의", "로", "와",
                    "과", "랑", "게", "고", "요"], key=len, reverse=True)


def _stem(tok: str) -> str:
    """'운동하고' → '운동', '밴드는' → '밴드', '처음인데' → '처음' (남는 글자가 2자 이상일 때만)"""
    for suf in _SUFFIXES:
        if tok.endswith(suf) and len(tok) - len(suf) >= 2:
            return tok[: -len(suf)]
    return tok


def keywords(query: str) -> list[str]:
    """입력 문장 → 검색어 목록 (조사·어미를 떼고, 비슷한 말을 함께 찾음)"""
    keys: list[str] = []
    for tok in _TOKEN.findall(query):
        if tok in STOPWORDS or len(tok) < 2 or _stem(tok) in STOPWORDS:
            continue
        forms = {tok}
        if re.fullmatch(r"[가-힣]+", tok):
            forms.add(_stem(tok))
        for f in forms:
            for base, words in SYNONYMS.items():
                if f.startswith(base):
                    forms = forms | set(words)
        for f in forms:
            if f not in STOPWORDS and len(f) >= 2 and f not in keys:
                keys.append(f)
    return keys


def _sources(db: Session, club: Club) -> list[Source]:
    out = [Source("club", "소개글", club.description or "")]
    posts = db.scalars(
        select(Post).where(Post.club_id == club.club_id, Post.visibility == "PUBLIC")  # 부원 전용 글 제외
        .order_by(Post.created_at.desc()).limit(MAX_POSTS_PER_CLUB)
    ).all()
    out += [Source("post", p.title, f"{p.title}\n{p.content}", p.post_id) for p in posts]
    return out


def retrieve(db: Session, query: str, categories: list[str], recruiting_only: bool) -> list[Candidate]:
    """키워드 점수로 후보 동아리를 고름 (점수 0은 제외)"""
    keys = keywords(query)
    stmt = select(Club).where(Club.is_deleted.is_(False))
    if recruiting_only:
        stmt = stmt.where(Club.recruit_status.is_(True))
    cands: list[Candidate] = []
    for club in db.scalars(stmt).all():
        sources = _sources(db, club)
        score = 0.0
        matched: list[str] = []
        if categories and club.category in categories:
            score += 3
        for k in keys:
            hit = 0.0
            if k in club.club_name or k == (club.category or ""):
                hit += 2
            for s in sources:
                n = min(s.text.count(k), 3)
                hit += n * (2 if s.type == "club" else 1)
            if hit:
                score += hit
                matched.append(k)
        if score > 0:
            cands.append(Candidate(club, score, sources, matched))
    cands.sort(key=lambda c: (-c.score, c.club.club_id))
    if cands:
        cut = cands[0].score * MIN_RELATIVE_SCORE
        cands = [c for c in cands if c.score >= cut]
    return cands[:MAX_CANDIDATES]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text)
    return [_norm(p) for p in parts if _norm(p)]


def _cut(text: str) -> str:
    text = _norm(text)
    return text if len(text) <= SNIPPET_LEN else text[:SNIPPET_LEN].rstrip() + "…"


def best_evidence(c: Candidate, limit: int = 2) -> list[dict]:
    """검색어가 가장 많이 들어간 문장을 근거로 고름 (LLM 없이 쓰는 기본 근거)"""
    scored = []
    for s in c.sources:
        for sent in _sentences(s.text):
            if sent == s.title:
                continue
            n = sum(sent.count(k) for k in c.matched)
            if n:
                scored.append((n, s, sent))
    scored.sort(key=lambda x: -x[0])
    out, used = [], set()
    for _, s, sent in scored:
        key = (s.type, s.post_id)
        if key in used:
            continue
        used.add(key)
        out.append({"type": s.type, "post_id": s.post_id, "title": s.title, "snippet": _cut(sent)})
        if len(out) >= limit:
            break
    if not out and c.sources and c.sources[0].text:
        s = c.sources[0]
        out.append({"type": s.type, "post_id": s.post_id, "title": s.title, "snippet": _cut(s.text)})
    return out


def fallback_items(cands: list[Candidate]) -> list[dict]:
    """LLM 없이 검색 결과만으로 만든 추천 (mock 모드, LLM 실패, 응답 형식 오류 시)"""
    items = []
    for c in cands[:MAX_ITEMS]:
        words = ", ".join(f"'{k}'" for k in c.matched[:3]) or "관심 분야"
        items.append({
            "club_id": c.club.club_id,
            "reason": f"{c.club.club_name}의 소개·게시물에 입력하신 {words} 관련 내용이 있어요.",
            "evidence": best_evidence(c),
        })
    return items


SYSTEM = (
    "너는 대학교 동아리 앱 'Club-it'의 동아리 추천 도우미다. "
    "반드시 제공된 [후보 동아리] 자료 안에서만 추천하고, 자료에 없는 사실(활동, 일정, 수상, 분위기)은 지어내지 않는다. "
    "결과는 JSON 하나만 출력하고 다른 말은 붙이지 않는다."
)


def build_prompt(query: str, categories: list[str], recruiting_only: bool, cands: list[Candidate]) -> str:
    want = [f"하고 싶은 활동: {query.strip() or '(없음)'}"]
    if categories:
        want.append(f"관심 분야: {', '.join(categories)}")
    if recruiting_only:
        want.append("지금 모집 중인 동아리만")
    blocks = []
    for c in cands:
        lines = [f"<club id=\"{c.club.club_id}\" name=\"{c.club.club_name}\" category=\"{c.club.category or ''}\" "
                 f"recruiting=\"{'예' if c.club.recruit_status else '아니오'}\">"]
        for s in c.sources:
            tag = "소개" if s.type == "club" else f"게시물 post_id={s.post_id}"
            lines.append(f"[{tag}] {_norm(s.text)[:300]}")
        lines.append("</club>")
        blocks.append("\n".join(lines))
    return (
        "[학생의 요청]\n" + "\n".join(want) + "\n\n"
        "[후보 동아리]\n" + "\n\n".join(blocks) + "\n\n"
        "[할 일]\n"
        f"- 요청에 가장 잘 맞는 동아리를 최대 {MAX_ITEMS}개 골라 잘 맞는 순서로 정렬해.\n"
        "- 맞는 동아리가 없으면 items를 빈 배열로 둬.\n"
        "- reason: 왜 맞는지 1~2문장, 존댓말(~요), 자료에 있는 사실만.\n"
        "- evidence: 근거가 된 문장을 자료에서 글자 그대로 복사해 1~2개. type은 소개면 \"club\", 게시물이면 \"post\"와 post_id.\n"
        "- 출력 형식(JSON만):\n"
        '{"items":[{"club_id":1,"reason":"...","evidence":[{"type":"club","quote":"..."},'
        '{"type":"post","post_id":3,"quote":"..."}]}]}'
    )


def parse_and_validate(raw: str, cands: list[Candidate]) -> list[dict] | None:
    """LLM 응답(JSON)을 검증. 형식이 깨졌으면 None (→ 검색 결과로 대체)"""
    data = _load_json(raw)
    if data is None:
        return None
    items_in = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items_in, list):
        return None

    by_id = {c.club.club_id: c for c in cands}
    items: list[dict] = []
    for it in items_in:
        if not isinstance(it, dict):
            continue
        try:
            cid = int(it.get("club_id"))
        except (TypeError, ValueError):
            continue
        c = by_id.get(cid)
        if c is None or any(x["club_id"] == cid for x in items):
            continue  # 후보에 없는 동아리(지어낸 것)·중복은 버림
        reason = re.sub(r"[*#`]", "", str(it.get("reason") or "")).strip()[:200]
        evidence = []
        for ev in it.get("evidence") or []:
            if not isinstance(ev, dict):
                continue
            quote = _norm(str(ev.get("quote") or ""))
            if len(quote) < 4:
                continue
            src = _find_source(c, ev, quote)
            if src is None:
                continue  # 원문에 없는 근거(지어낸 것)는 버림
            evidence.append({"type": src.type, "post_id": src.post_id, "title": src.title, "snippet": _cut(quote)})
            if len(evidence) >= 2:
                break
        if not evidence:
            evidence = best_evidence(c)
        if not reason:
            reason = fallback_items([c])[0]["reason"]
        items.append({"club_id": cid, "reason": reason, "evidence": evidence})
        if len(items) >= MAX_ITEMS:
            break
    return items


def _load_json(raw: str) -> dict | None:
    """LLM 응답에서 JSON을 꺼냄. 코드블록(```json)으로 감싸거나, 길이 제한으로 끝이 잘린 경우도 앞부분 항목은 살림"""
    text = re.sub(r"```(?:json)?", "", raw)
    start = text.find("{")
    if start < 0:
        return None
    text = text[start:]
    end = text.rfind("}")
    if end > 0:
        try:
            return json.loads(text[: end + 1])
        except ValueError:
            pass
    # 끝이 잘림: 마지막으로 완성된 항목('}]}' 또는 '}]},')까지 자르고 닫아 봄
    for m in reversed(list(re.finditer(r"\]\s*\}", text))):
        try:
            return json.loads(text[: m.end()] + "]}")
        except ValueError:
            continue
    return None


def _find_source(c: Candidate, ev: dict, quote: str) -> Source | None:
    """근거 문장이 실제로 들어 있는 원문을 찾음 (말줄임표·따옴표 차이는 허용)"""
    q = quote.strip("\"'“”‘’ ").rstrip("…").rstrip(".")
    for s in c.sources:
        if q and q in _norm(s.text):
            return s
    return None
