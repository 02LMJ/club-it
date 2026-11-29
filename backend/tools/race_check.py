"""동시 요청 검사: 실제로 켜진 서버(+MySQL)에 같은 순간 요청을 몰아 보내고 데이터가 꼬이는지 확인합니다.

준비: python -m app.init_db && python -m app.seed 로 더미 데이터를 만든 뒤 서버 실행
실행: python tools/race_check.py                       (기본 http://localhost:8001, 시나리오마다 30회)
      python tools/race_check.py --base http://localhost:8001 --rounds 50

시나리오
  1. 중복 신청   : 같은 학생이 같은 동아리에 8개 요청을 동시에 → 성공 1건, 나머지 409여야 정상 (500이 나오면 문제)
  ※ 1, 2는 회차마다 새 학생 계정(race시각_번호@cbnu.ac.kr)을 만들어 씀 → 수정 전 코드(main)에서도 같은 방식으로 비교 가능
  2. 승인 vs 취소 : 임원 승인과 학생 취소를 동시에 → 둘 중 하나만 성공해야 정상
                    (둘 다 성공으로 응답했거나, 최종 상태와 성공 응답이 다르면 '꼬임')
  3. 임원 서로 강등: 임원 2명이 동시에 서로를 부원으로 → 임원이 0명이 되면 문제

결과는 화면에 표로 나오고, tools/race_result_<시각>.json 에 저장됩니다 (자소서·보고서 근거용).
※ 더미 데이터를 바꾸므로 로컬 DB에서만 실행하세요.
"""
import argparse
import json
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

PASSWORD = "test1234"
CLUB_ID = 1  # 더미 데이터의 CATS (officer1이 임원)


def login(c: httpx.Client, email: str) -> dict:
    r = c.post("/auth/login", json={"email": email, "password": PASSWORD})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def fire_together(funcs):
    """여러 요청을 같은 순간에 보내기 (모든 스레드가 준비될 때까지 기다렸다가 동시에 출발)"""
    barrier = threading.Barrier(len(funcs))

    def run(f):
        barrier.wait()
        return f()

    with ThreadPoolExecutor(len(funcs)) as ex:
        return list(ex.map(run, funcs))


def my_status(c, h):
    rows = c.get("/me/memberships", headers=h).json()
    return next((m for m in rows if m["club_id"] == CLUB_ID), None)


_seq = iter(range(1_000_000))
RUN_ID = datetime.now().strftime("%H%M%S")


def new_student(c) -> dict:
    """회차마다 새 학생 계정을 만들어 씀 (수정 전·후 코드 모두에서 같은 방식으로 비교 가능)"""
    email = f"race{RUN_ID}_{next(_seq)}@cbnu.ac.kr"
    r = c.post("/auth/signup", json={"email": email, "password": PASSWORD, "name": "동시성테스트"})
    r.raise_for_status()
    return login(c, email)


def scenario_double_apply(base, rounds):
    codes = Counter()
    bad_rounds = 0
    with httpx.Client(base_url=base, timeout=30) as c:
        for _ in range(rounds):
            h = new_student(c)
            results = fire_together([
                (lambda: httpx.post(f"{base}/clubs/{CLUB_ID}/join", headers=h, json={"message": "race"}, timeout=30))
                for _ in range(8)
            ])
            round_codes = Counter(r.status_code for r in results)
            codes.update(round_codes)
            if round_codes.get(201, 0) != 1 or round_codes.get(500, 0) > 0:
                bad_rounds += 1
    return {"name": "중복 신청 (8개 동시)", "rounds": rounds, "status_codes": dict(codes), "bad_rounds": bad_rounds}


def scenario_approve_vs_cancel(base, rounds):
    outcomes = Counter()
    bad_rounds = 0
    with httpx.Client(base_url=base, timeout=30) as c:
        h_o = login(c, "officer1@cbnu.ac.kr")
        for _ in range(rounds):
            h_s = new_student(c)
            r = c.post(f"/clubs/{CLUB_ID}/join", headers=h_s, json={"message": "race"})
            r.raise_for_status()
            mid = r.json()["membership_id"]
            approve, cancel = fire_together([
                lambda: httpx.patch(f"{base}/clubs/{CLUB_ID}/applications/{mid}", headers=h_o,
                                    json={"status": "APPROVED"}, timeout=30),
                lambda: httpx.post(f"{base}/clubs/{CLUB_ID}/join/cancel", headers=h_s, timeout=30),
            ])
            final = my_status(c, h_s)["status"]
            a_ok, c_ok = approve.status_code == 200, cancel.status_code == 200
            outcomes[f"승인 {approve.status_code} / 취소 {cancel.status_code} → 최종 {final}"] += 1
            if approve.status_code not in (200, 400) or cancel.status_code not in (200, 400):
                raise RuntimeError(f"예상 못한 응답 (승인 {approve.status_code}, 취소 {cancel.status_code}): "
                                   "officer1이 CATS 임원인지 확인하세요 (init_db/seed 다시 실행)")
            consistent = (a_ok != c_ok) and ((a_ok and final == "APPROVED") or (c_ok and final == "CANCELED"))
            if not consistent:
                bad_rounds += 1
    return {"name": "승인 vs 취소 동시", "rounds": rounds, "outcomes": dict(outcomes), "bad_rounds": bad_rounds}


def scenario_mutual_demote(base, rounds):
    """officer1과 student2(임원으로 승격)가 동시에 서로를 강등 → 임원 0명이 되면 안 됨"""
    zero_officer_rounds = 0
    codes = Counter()
    with httpx.Client(base_url=base, timeout=30) as c:
        tokens = {"officer1@cbnu.ac.kr": login(c, "officer1@cbnu.ac.kr"),
                  "student2@cbnu.ac.kr": login(c, "student2@cbnu.ac.kr")}  # 더미 데이터에서 CATS 승인된 부원

        def members():
            """임원 권한이 남아 있는 쪽 토큰으로 부원 목록 조회 → (목록, 그 토큰)"""
            for h in tokens.values():
                r = c.get(f"/clubs/{CLUB_ID}/members", headers=h)
                if r.status_code == 200:
                    return {m["user_email"]: m for m in r.json()}, h
            return {}, None

        def set_role(email, role):
            rows, h = members()
            return c.patch(f"/clubs/{CLUB_ID}/members/{rows[email]['membership_id']}/role", headers=h,
                           json={"member_role": role})

        rows, _ = members()
        if "student2@cbnu.ac.kr" not in rows:
            return {"name": "임원 서로 강등", "skipped": "student2가 CATS 부원이 아님 (init_db/seed 다시 실행)"}
        if set_role("student2@cbnu.ac.kr", rows["student2@cbnu.ac.kr"]["member_role"]).status_code in (404, 405):
            return {"name": "임원 서로 강등", "skipped": "이 서버에는 역할 변경 API가 없음 (수정 전 코드)"}

        for _ in range(rounds):
            set_role("officer1@cbnu.ac.kr", "OFFICER")
            set_role("student2@cbnu.ac.kr", "OFFICER")
            rows, _ = members()
            id_o1 = rows["officer1@cbnu.ac.kr"]["membership_id"]
            id_s2 = rows["student2@cbnu.ac.kr"]["membership_id"]
            r1, r2 = fire_together([
                lambda: httpx.patch(f"{base}/clubs/{CLUB_ID}/members/{id_s2}/role",
                                    headers=tokens["officer1@cbnu.ac.kr"], json={"member_role": "MEMBER"}, timeout=30),
                lambda: httpx.patch(f"{base}/clubs/{CLUB_ID}/members/{id_o1}/role",
                                    headers=tokens["student2@cbnu.ac.kr"], json={"member_role": "MEMBER"}, timeout=30),
            ])
            codes.update([r1.status_code, r2.status_code])
            rows, h = members()
            if h is None or not any(m["member_role"] == "OFFICER" for m in rows.values()):
                zero_officer_rounds += 1
                break  # 임원이 없어지면 더 진행 불가 (DB 초기화 필요)

        # 정리: officer1 임원, student2 부원으로 되돌림
        if members()[1] is not None:
            set_role("officer1@cbnu.ac.kr", "OFFICER")
            set_role("student2@cbnu.ac.kr", "MEMBER")
    return {"name": "임원 서로 강등", "rounds": rounds, "status_codes": dict(codes), "bad_rounds": zero_officer_rounds}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8001")
    p.add_argument("--rounds", type=int, default=30)
    args = p.parse_args()

    with httpx.Client(base_url=args.base, timeout=10) as c:
        h = login(c, "officer1@cbnu.ac.kr")
        c.patch(f"/clubs/{CLUB_ID}", headers=h, json={"recruit_status": True})

    results = []
    for fn in (scenario_double_apply, scenario_approve_vs_cancel, scenario_mutual_demote):
        try:
            res = fn(args.base, args.rounds)
        except (httpx.HTTPError, RuntimeError, KeyError) as e:
            res = {"name": fn.__name__, "error": f"{type(e).__name__}: {e}"}
        results.append(res)
        print(f"\n[{res['name']}]")
        for k, v in res.items():
            if k != "name":
                print(f"  {k}: {v}")

    out = Path(__file__).with_name(f"race_result_{datetime.now():%Y%m%d_%H%M%S}.json")
    out.write_text(json.dumps({"base": args.base, "at": datetime.now().isoformat(), "results": results},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    total_bad = sum(r.get("bad_rounds", 0) for r in results)
    print(f"\n문제가 생긴 회차 합계: {total_bad}  (0이면 정상)")
    print(f"결과 저장: {out}")


if __name__ == "__main__":
    main()
