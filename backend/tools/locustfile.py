"""부하 테스트 (Locust). 동시 사용자 N명이 앱을 쓰는 상황을 흉내 내서 응답 시간과 오류율을 측정합니다.

설치: pip install locust
실행: locust -f tools/locustfile.py --host http://localhost:8001
      → 브라우저에서 http://localhost:8089 → Number of users 100, Spawn rate 10 → Start
      화면 없이: locust -f tools/locustfile.py --host http://localhost:8001 --headless -u 100 -r 10 -t 2m --csv tools/load

사용자 행동 비율 (실제 사용 패턴 추정)
  - 동아리 목록 보기 (검색·분야 필터 포함)  가장 많음
  - 동아리 상세 + 게시물 목록
  - 게시물 상세 + 댓글
  - 내 알림 확인, 내 가입 현황
결과에서 볼 것: 각 API의 평균·95%(p95) 응답 시간, 실패율 → 가장 느린 API부터 EXPLAIN으로 쿼리 확인

※ 더미 데이터(init_db + seed)가 있는 로컬 서버에서 실행하세요. 운영 서버에 하지 마세요.
※ 가상 사용자는 더미 학생 계정 3개 중 하나로 로그인합니다 (비밀번호가 맞으므로 로그인 시도 제한에 걸리지 않음).
"""
import random

from locust import HttpUser, between, task

ACCOUNTS = ["student1@cbnu.ac.kr", "student2@cbnu.ac.kr", "student3@cbnu.ac.kr"]
SEARCH_WORDS = ["", "", "", "스터디", "봉사", "C"]
CATEGORIES = [None, None, "학술", "봉사"]


class AppUser(HttpUser):
    wait_time = between(1, 3)  # 화면을 보는 시간

    def on_start(self):
        r = self.client.post("/auth/login", json={"email": random.choice(ACCOUNTS), "password": "test1234"},
                             name="/auth/login")
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"} if r.ok else {}
        clubs = self.client.get("/clubs", headers=self.headers, name="/clubs").json()
        self.club_ids = [c["club_id"] for c in clubs] or [1]
        self.post_ids = []

    @task(5)
    def browse_clubs(self):
        params = {}
        if q := random.choice(SEARCH_WORDS):
            params["q"] = q
        if cat := random.choice(CATEGORIES):
            params["category"] = cat
        self.client.get("/clubs", params=params, headers=self.headers, name="/clubs?(검색·필터)")

    @task(3)
    def club_detail(self):
        cid = random.choice(self.club_ids)
        self.client.get(f"/clubs/{cid}", headers=self.headers, name="/clubs/{id}")
        r = self.client.get(f"/clubs/{cid}/posts", headers=self.headers, name="/clubs/{id}/posts")
        if r.ok:
            self.post_ids = [p["post_id"] for p in r.json() if not p.get("locked")] or self.post_ids

    @task(2)
    def post_detail(self):
        if not self.post_ids:
            return
        pid = random.choice(self.post_ids)
        self.client.get(f"/posts/{pid}", headers=self.headers, name="/posts/{id}")
        self.client.get(f"/posts/{pid}/comments", headers=self.headers, name="/posts/{id}/comments")

    @task(2)
    def my_page(self):
        self.client.get("/notifications/unread-count", headers=self.headers, name="/notifications/unread-count")
        self.client.get("/notifications", headers=self.headers, name="/notifications")
        self.client.get("/me/memberships", headers=self.headers, name="/me/memberships")
