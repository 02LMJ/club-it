"""시연용 가상 동아리 데이터 (AI 동아리 추천 시연용)

실행:   python -m app.seed_demo            가상 동아리 12개 + 게시물 추가 (이미 있으면 건너뜀)
삭제:   python -m app.seed_demo --remove   이 스크립트가 넣은 동아리·게시물·계정을 모두 지움

- 모두 지어낸 동아리이며 실제 충북대 동아리와 관계없음. 소개 첫머리에 '(시연용 가상 동아리)'를 붙임
- 실제 동아리 정보는 회장 동의를 받아 수집한 뒤 이 데이터 대신 넣을 예정
- 게시물 작성자는 시연용 계정 demo@cbnu.ac.kr (비밀번호 test1234, 가상 동아리들의 회장)

시연 때 이름만 바꾸고 싶으면 backend/seed_demo_names.local.json 을 만들어 {"코드랩": "바꿀 이름", ...} 처럼 적음.
이 파일은 .gitignore 에 들어 있어 커밋되지 않음 (공개 저장소에 올라가지 않게). 소개의 '(시연용 가상 동아리)' 표시는 그대로 붙음
"""
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta

from sqlalchemy import delete, select

from app.database import SessionLocal
from app.models import Club, Membership, Post, User
from app.security import hash_password

DEMO_EMAIL = "demo@cbnu.ac.kr"
NAMES_FILE = Path(__file__).resolve().parent.parent / "seed_demo_names.local.json"
MARK = "(시연용 가상 동아리)"

# (이름, 분야, 모집 중, 소개, [(종류, 공개범위, 제목, 본문)])
CLUBS = [
    ("코드랩", "학술", True,
     "웹·앱 서비스를 직접 기획하고 개발하는 프로젝트 동아리입니다. 학기마다 3~4명이 한 팀이 되어 서비스를 하나씩 만들고, "
     "교내외 해커톤과 공모전에 함께 나갑니다. 작년에는 대학생 앱 개발 공모전에서 우수상을 받았습니다. "
     "프로그래밍이 처음인 분을 위한 초보 스터디반도 따로 운영합니다.",
     [("RECRUIT", "PUBLIC", "코드랩 신입 부원 모집",
       "웹·앱 개발에 관심 있는 분 누구나 지원할 수 있습니다. 초보 스터디반에서 기초부터 함께 배우고, "
       "2학기에는 해커톤에 팀으로 나갈 예정입니다. 매주 목요일 저녁 정기 모임이 있습니다."),
      ("PROMO", "PUBLIC", "해커톤 참가 후기",
       "지난달 교외 해커톤에 두 팀이 참가해 한 팀이 장려상을 받았습니다. 밤새 함께 만든 경험이 정말 값졌어요.")]),
    ("알고마루", "학술", True,
     "알고리즘 문제 풀이로 실력을 키우는 동아리입니다. 주 2회 스터디에서 난이도별로 문제를 풀고 서로 풀이를 설명합니다. "
     "매년 대학생 프로그래밍 경진대회에 출전하는 것을 목표로 하며, 코딩 테스트 준비에도 도움이 됩니다.",
     [("RECRUIT", "PUBLIC", "알고마루 스터디원 모집",
       "주 2회(화·목) 알고리즘 스터디를 함께할 분을 찾습니다. 기초반과 대회반으로 나눠 진행하며 "
       "올해 프로그래밍 경진대회 출전을 준비합니다.")]),
    ("데이터숲", "학술", True,
     "데이터 분석과 AI를 입문부터 함께 공부하는 동아리입니다. 파이썬 기초부터 시작해 데이터 시각화, "
     "머신러닝 순서로 배우며 비전공자도 환영합니다. 학기말에는 데이터 분석 대회에 팀으로 참가합니다.",
     [("RECRUIT", "PUBLIC", "비전공자 환영! 데이터숲 모집",
       "파이썬을 한 번도 안 써 봤어도 괜찮습니다. 입문 세션부터 차근차근 진행하고, 학기말 분석 대회에 같이 나가요.")]),
    ("어쿠스틱문", "문화", True,
     "통기타와 어쿠스틱 악기로 합주하는 밴드 동아리입니다. 악기를 처음 잡아 보는 분도 선배들이 기초부터 알려 드려요. "
     "분위기는 편하고, 학기말에 작은 어쿠스틱 공연을 엽니다.",
     [("RECRUIT", "PUBLIC", "악기 처음이어도 OK, 어쿠스틱문 모집",
       "기타를 한 번도 안 쳐 봤어도 괜찮아요. 매주 수요일 저녁 기초 레슨이 있고, 학기말 공연 무대에 함께 서요."),
      ("NOTICE", "MEMBERS", "[부원 전용] 이번 주 합주 일정",
       "이번 주 합주는 금요일 7시입니다. 초보 반은 6시에 먼저 모여 코드 연습을 해요.")]),
    ("비트온", "문화", False,
     "록 음악을 중심으로 공연하는 밴드 동아리입니다. 자체 합주실을 갖추고 있으며 매년 축제 무대에 섭니다. "
     "보컬, 기타, 베이스, 드럼 포지션별 오디션을 거쳐 부원을 뽑습니다.",
     [("PROMO", "PUBLIC", "축제 무대 공연 안내",
       "이번 축제 둘째 날 저녁 메인 무대에서 비트온 공연이 있습니다. 많이 와 주세요!")]),
    ("필름로그", "문화", True,
     "사진과 영상을 찍는 동아리입니다. 한 달에 한 번 출사를 나가고, 교내 행사 촬영을 맡기도 합니다. "
     "학기말에는 부원들의 사진으로 작은 사진전을 엽니다. 카메라가 없어도 휴대폰으로 시작할 수 있어요.",
     [("RECRUIT", "PUBLIC", "필름로그 신입 부원 모집",
       "사진·영상에 관심 있는 분 모두 환영합니다. 휴대폰 촬영 기초 세션부터 시작하고, 이번 학기 출사는 3번 예정입니다.")]),
    ("개신러닝크루", "체육", True,
     "함께 달리는 러닝 동아리입니다. 매주 토요일 아침에 캠퍼스와 근처 공원을 5km 정도 가볍게 달립니다. "
     "기록보다 꾸준함을 중요하게 생각하고, 봄·가을에는 마라톤 대회에 같이 나갑니다.",
     [("RECRUIT", "PUBLIC", "주말 아침 같이 달려요",
       "운동을 막 시작하는 분도 부담 없이 오세요. 주말 아침 5km를 각자 속도에 맞춰 달리고 끝나면 같이 아침을 먹어요.")]),
    ("스매시", "체육", True,
     "배드민턴 동아리입니다. 주 3회 체육관에서 운동하며, 교내 배드민턴 리그에서 2년 연속 우승했습니다. "
     "초보 부원을 위한 기본기 레슨을 따로 진행합니다.",
     [("RECRUIT", "PUBLIC", "스매시 부원 모집 (초보 레슨 있음)",
       "월·수·금 저녁 체육관에서 운동합니다. 라켓이 없어도 동아리 라켓을 빌려 드려요. 리그전 출전도 함께 준비합니다.")]),
    ("풋살나이트", "체육", True,
     "평일 저녁에 모여 풋살을 하는 친목 위주 동아리입니다. 실력보다 즐겁게 뛰는 것을 중요하게 생각하고, "
     "학기마다 MT와 뒤풀이가 있습니다.",
     [("RECRUIT", "PUBLIC", "풋살나이트 새 멤버 모집",
       "화요일, 목요일 저녁 8시에 교내 풋살장에서 만나요. 실력 상관없이 친목 위주로 즐겁게 합니다.")]),
    ("손길나눔", "봉사", True,
     "지역 아동센터 아이들의 공부를 돕는 학습 멘토링 봉사 동아리입니다. 매주 토요일 오전에 활동하며 "
     "봉사시간이 인정됩니다. 방학에는 아이들과 체험 활동도 함께합니다.",
     [("RECRUIT", "PUBLIC", "학습 멘토링 봉사자 모집",
       "매주 토요일 오전 10시부터 12시까지 지역 아동센터에서 초등학생 학습을 도와요. 봉사시간이 인정됩니다.")]),
    ("초록발자국", "봉사", True,
     "환경 정화와 플로깅을 하는 봉사 동아리입니다. 한 달에 1~2번 캠퍼스와 무심천 주변을 걸으며 쓰레기를 줍습니다. "
     "활동 부담이 적어 다른 동아리와 함께 하기에도 좋습니다.",
     [("PROMO", "PUBLIC", "이번 달 플로깅 안내",
       "이번 달 플로깅은 둘째 주 일요일 오후에 진행합니다. 장갑과 봉투는 동아리에서 준비해요.")]),
    ("북스테이", "교양", False,
     "한 달에 한 권 책을 읽고 이야기 나누는 독서 토론 동아리입니다. 조용하고 편한 분위기에서 "
     "학교 근처 북카페에 모여 토론합니다.",
     [("NOTICE", "PUBLIC", "12월 독서 모임 도서 안내",
       "12월에는 에세이 한 권을 함께 읽습니다. 마지막 주 금요일 북카페에서 만나요.")]),
]


def load_names() -> dict[str, str]:
    """시연용 표시 이름 (로컬 파일이 있을 때만, 없으면 원래 가상 이름)"""
    if not NAMES_FILE.exists():
        return {}
    return {k: str(v).strip() for k, v in json.loads(NAMES_FILE.read_text(encoding="utf-8")).items() if str(v).strip()}


def add(db=None, names: dict[str, str] | None = None) -> int:
    """가상 동아리 추가. db를 넘기면 그 세션 사용 (테스트용). names: 표시 이름 바꾸기"""
    names = names or {}
    own = db is None
    db = db or SessionLocal()
    try:
        demo = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if demo is None:
            demo = User(email=DEMO_EMAIL, name="시연용회장", role="OFFICER", password=hash_password("test1234"))
            db.add(demo)
            db.flush()
        now = datetime.now()
        added = 0
        for i, (base_name, category, recruiting, desc, posts) in enumerate(CLUBS):
            name = names.get(base_name, base_name)
            if db.scalar(select(Club).where(Club.club_name == name)) is not None:
                continue
            club = Club(club_name=name, category=category, recruit_status=recruiting,
                        description=f"{MARK} {desc.replace(base_name, name)}", president_id=demo.user_id)
            db.add(club)
            db.flush()
            db.add(Membership(user_id=demo.user_id, club_id=club.club_id, member_role="OFFICER",
                              status="APPROVED", approved_at=now))
            for j, (ptype, vis, title, content) in enumerate(posts):
                db.add(Post(user_id=demo.user_id, club_id=club.club_id, title=title.replace(base_name, name),
                            content=content.replace(base_name, name),
                            post_type=ptype, visibility=vis, created_at=now - timedelta(days=i + j)))
            added += 1
        db.commit()
        if own:
            print(f"시연용 가상 동아리 {added}개를 추가했습니다. (전체 {len(CLUBS)}개, 이미 있던 것은 건너뜀)")
        return added
    finally:
        if own:
            db.close()


def remove():
    db = SessionLocal()
    try:
        # 이름을 바꿔 넣었어도 '(시연용 가상 동아리)' 표시 + 시연용 회장으로 찾아서 지움
        demo = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        ids = db.scalars(select(Club.club_id).where(Club.description.like(f"{MARK}%"),
                                                    Club.president_id == (demo.user_id if demo else -1))).all()
        if ids:
            db.execute(delete(Post).where(Post.club_id.in_(ids)))
            db.execute(delete(Membership).where(Membership.club_id.in_(ids)))
            db.execute(delete(Club).where(Club.club_id.in_(ids)))
        db.execute(delete(User).where(User.email == DEMO_EMAIL))
        db.commit()
        print(f"시연용 가상 동아리 {len(ids)}개와 시연용 계정을 지웠습니다.")
    finally:
        db.close()


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else add(names=load_names())
