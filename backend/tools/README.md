# 검증 도구 (로컬 전용)

운영 서버가 아니라 **내 PC의 서버 + MySQL**에서 실행하세요. 더미 데이터를 바꿉니다.

준비 (매번 깨끗한 상태로)
```powershell
python -m app.init_db
python -m app.seed
uvicorn app.main:app --port 8001      # 다른 터미널에서 켜 두기
```

## 1. 동시 요청 검사 `race_check.py`
같은 순간에 요청을 몰아 보내서 데이터가 꼬이는지 확인합니다.
```powershell
python tools/race_check.py --rounds 30
```
| 시나리오 | 정상 결과 |
|---|---|
| 중복 신청 (같은 학생이 8개 동시) | 회차마다 201 1건 + 409 7건, 500 없음 |
| 승인 vs 취소 동시 | 둘 중 하나만 성공, 최종 상태가 성공한 쪽과 일치 |
| 임원 2명이 서로 동시에 강등 | 임원이 0명이 되는 회차 없음 |

마지막 줄 `문제가 생긴 회차 합계: 0`이면 정상입니다. 결과는 `tools/race_result_시각.json`에 저장됩니다.

**수정 전 코드와 비교하기** (자소서·보고서 근거용)
```powershell
git stash -u                   # 내 작업 잠시 치워두기 (없으면 생략)
git switch main                # 수정 전 코드
python -m app.init_db; python -m app.seed
uvicorn app.main:app --port 8001          # 다른 터미널
python tools/race_check.py --rounds 30    # 수정 전 결과 (tools 폴더는 복사해 두고 실행)
git switch feature/ops-base               # 수정 후 코드로 돌아와서 같은 순서로 다시 실행
```
수정 전 코드에는 `tools/` 폴더가 없으니, 먼저 `race_check.py`를 바탕화면 등에 복사해 두고 그 경로로 실행하세요.
수정 전 코드에는 역할 변경 API가 없어서 세 번째 시나리오는 "skipped"로 나옵니다.

## 2. 부하 테스트 `locustfile.py`

**먼저 대량 데이터 넣기** (1년 운영을 가정한 데이터: 사용자 2천, 동아리 200, 게시물 5만, 댓글 15만, 알림 30만)
```powershell
python -m app.init_db
python -m app.seed
python tools/seed_bulk.py              # 처음엔 --scale 0.1 로 빠르게 확인해 봐도 됨
```
데이터가 적으면 어떤 쿼리든 빨라서 병목이 안 보입니다. student1~3 계정에는 알림·즐겨찾기를 몰아 넣어서 '헤비 유저'로 테스트할 수 있습니다.

```powershell
pip install locust
locust -f tools/locustfile.py --host http://localhost:8001 --headless -u 100 -r 10 -t 2m --csv tools/load_before --html tools/load_before.html
```
- 동시 사용자 100명이 2분 동안 목록·상세·게시물·알림을 보는 상황
- 개선한 뒤에는 같은 명령에서 `load_before`만 `load_after`로 바꿔 다시 측정 (데이터는 그대로 두기)
- `tools/load_before_stats.csv`(또는 html 보고서)에서 API별 평균, 95%(p95) 응답 시간, 실패 수 확인
- 느린 API가 있으면 MySQL Workbench에서 그 쿼리 앞에 `EXPLAIN`을 붙여 인덱스를 타는지 확인 → 개선 → 같은 조건으로 다시 측정해 전후 비교
- 병목이 없으면 억지로 고치지 말고 "100명 동시, p95 ○ms, 오류 0건"을 결과로 기록

### 개선 → 다시 측정 (알림 인덱스, 2026-12-03)
```powershell
python tools/explain_check.py                       # 개선 전 실행 계획 (읽은 행 수·Sort 확인)
python tools/apply_sql.py db/migrations/2026-12-03_notification_index.sql
python tools/explain_check.py                       # 개선 후: 새 인덱스를 쓰는지, Sort가 사라졌는지
uvicorn app.main:app --port 8001                    # 다른 터미널에서 서버 다시 켜기
locust -f tools/locustfile.py --host http://localhost:8001 --headless -u 100 -r 10 -t 2m --csv tools/load_after --html tools/load_after.html
```
데이터를 지우지 않고 인덱스만 추가하므로, 개선 전과 같은 데이터로 비교할 수 있습니다.

### 서버 프로세스(워커) 수 비교
```powershell
python tools/apply_sql.py db/migrations/2026-12-03_login_fail.sql   # 로그인 제한 기록을 DB로 (워커 여러 개일 때 필요)
uvicorn app.main:app --port 8001 --workers 2
locust -f tools/locustfile.py --host http://localhost:8001 --headless -u 100 -r 10 -t 2m --csv tools/load_workers2 --html tools/load_workers2.html
```
배포 서버는 Dockerfile의 `WEB_CONCURRENCY=2`(워커 2개)로 실행됩니다.
