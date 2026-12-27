"""테스트 공통 준비: 메모리 SQLite로 서버를 띄우고, 계정·동아리를 만들어 둡니다.

실행: cd backend && python -m pytest -q
(MySQL 없이 돌아가며, 매 테스트마다 DB가 새로 만들어집니다)
"""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only-0123456789abcdef")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import database
from app.database import Base, get_db
from app.main import app
from app.models import Club, Membership, User
from app.security import create_access_token, hash_password

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_db
database.SessionLocal = TestingSession


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = TestingSession()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def world(db):
    """관리자 1, 임원 1(CATS 회장), 부원 1(CATS), 학생 2, 동아리 CATS(모집 중)"""
    def user(email, name, role="STUDENT"):
        u = User(email=email, name=name, role=role, password=hash_password("test1234"))
        db.add(u)
        db.flush()
        return u

    admin = user("admin@cbnu.ac.kr", "관리자", "ADMIN")
    officer = user("officer@cbnu.ac.kr", "김임원", "OFFICER")
    member = user("member@cbnu.ac.kr", "박부원")
    s1 = user("s1@cbnu.ac.kr", "학생1")
    s2 = user("s2@cbnu.ac.kr", "학생2")
    club = Club(club_name="CATS", category="학술", description="학술 동아리", recruit_status=True,
                president_id=officer.user_id)  # 임원(김임원)이 회장
    db.add(club)
    db.flush()
    db.add_all([
        Membership(user_id=officer.user_id, club_id=club.club_id, member_role="OFFICER", status="APPROVED"),
        Membership(user_id=member.user_id, club_id=club.club_id, member_role="MEMBER", status="APPROVED"),
    ])
    db.commit()
    ids = dict(admin=admin.user_id, officer=officer.user_id, member=member.user_id,
               s1=s1.user_id, s2=s2.user_id, club=club.club_id)
    return {k: v for k, v in ids.items()}


def auth(user_id: int) -> dict:
    """그 사용자의 '지금' 토큰 버전으로 토큰을 만듦 (비밀번호를 바꾼 뒤에도 새로 로그인한 것처럼 동작)"""
    with TestingSession() as s:
        u = s.get(User, user_id)
        ver = (u.token_version or 0) if u else 0
    return {"Authorization": f"Bearer {create_access_token(user_id, ver)}"}
