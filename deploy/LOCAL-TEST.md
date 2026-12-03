# 내 PC에서 운영 구성 실험하기 (Docker Desktop)

서버와 **같은 docker-compose**(Caddy → API → MySQL)를 내 PC에서 띄워서 장애 대응을 실험합니다.
오라클 서버가 준비되면 같은 실험을 서버에서도 한 번 더 합니다.

> 명령은 **Git Bash**에서 실행합니다 (시작 메뉴 → "Git Bash"). `deploy` 폴더에서 시작하세요.
> ```bash
> cd /c/dev/club-it/deploy
> ```

## 0. 준비 (처음 한 번)

1. Docker Desktop 실행 → 왼쪽 아래 **Engine running** 확인
2. 설정 파일 만들기
   ```bash
   cp .env.local.example .env.production
   notepad .env.production
   ```
   - `MYSQL_ROOT_PASSWORD`, `DB_PASSWORD`, `JWT_SECRET` 세 칸에 각각 다른 값을 넣기
     (venv 켠 PowerShell에서 `python -c "import secrets; print(secrets.token_hex(32))"` 를 세 번 실행해서 복사)
   - `DISCORD_WEBHOOK_URL`에 #서버-알림 웹후크 URL (실험 알림 확인용)
3. 띄우기 (처음엔 이미지 받느라 5~10분)
   ```bash
   docker compose --env-file .env.production up -d --build
   docker compose --env-file .env.production ps      # db, api, caddy 3개. api 가 (healthy) 가 될 때까지 1분 정도
   ```
4. DB 테이블 만들기 + 관리자 계정
   ```bash
   docker compose --env-file .env.production exec api python -m app.init_db --yes-drop-all-data
   docker compose --env-file .env.production exec api python -m app.create_admin
   ```
   `the input device is not a TTY` 오류가 나면 명령 맨 앞에 `winpty `를 붙여서 다시 실행하세요.
5. 확인
   ```bash
   curl http://localhost/health        # {"status":"ok","db":"ok",...}
   ```

## 1. 실험 A: DB가 죽었을 때 감지·복구

```bash
date; docker compose --env-file .env.production stop db       # DB 중지 (장애 발생)
curl -i http://localhost/health                                 # → 503
bash scripts/healthcheck.sh                                     # → 디스코드 "서버 응답 없음"
date; docker compose --env-file .env.production start db      # DB 다시 켜기 (복구)
# 10~20초 뒤
curl -i http://localhost/health                                 # → 200 (API 를 재시작하지 않아도 다시 연결되는지)
bash scripts/healthcheck.sh                                     # → 디스코드 "서버 복구됨"
```
기록: 503 응답 여부, 디스코드 알림 2개, DB 재시작 후 API가 **재시작 없이** 정상으로 돌아오기까지 걸린 시간

## 2. 실험 B: API 프로세스가 죽었을 때 자동 재시작

```bash
date; docker compose --env-file .env.production exec api sh -c 'kill 1'   # API 프로세스 종료
docker compose --env-file .env.production ps                       # api 가 다시 Up 되는지
curl http://localhost/health
```
기록: 다시 응답하기까지 걸린 시간 (docker-compose 의 `restart: unless-stopped`)

## 3. 실험 C: 잘못된 버전 배포 → 자동 롤백

```bash
bash scripts/deploy.sh          # ① 정상 버전을 한 번 배포해서 '이전 버전' 기록 만들기 → "배포 완료"
```
일부러 켜지지 않는 버전 만들기 (**push 하지 않음**):
```bash
cd ..
echo 'raise RuntimeError("배포 실험: 일부러 시작 실패")' >> backend/app/main.py
git commit -am "실험용: 시작 실패 버전 (push 금지)"
cd deploy
date; bash scripts/deploy.sh    # ② 최대 2분 상태 확인 → 실패 → 이전 버전으로 자동 롤백 → 디스코드 알림
curl http://localhost/health    # 이전 버전으로 정상 응답하는지
```
실험이 끝나면 실험용 커밋 지우기 (꼭!):
```bash
cd ..
git reset --hard HEAD~1
git log --oneline -1            # 실험용 커밋이 사라졌는지 확인
cd deploy
```
기록: 롤백까지 걸린 시간, 롤백 중 서비스가 끊겼는지, 디스코드 알림

## 4. 실험 D: 백업으로 복구

```bash
bash scripts/backup.sh                                  # 백업 파일 만들기 → backups/clubit_날짜.sql.gz
docker compose --env-file .env.production exec db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" clubit -e "DELETE FROM club; SELECT COUNT(*) FROM club;"'   # 실수로 지운 상황
bash scripts/restore.sh backups/clubit_날짜.sql.gz      # yes 입력
docker compose --env-file .env.production exec db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" clubit -e "SELECT COUNT(*) FROM club;"'     # 원래 개수로 돌아왔는지
```
기록: 지우기 전·후·복구 후 동아리 수, 복구에 걸린 시간

## 정리

```bash
docker compose --env-file .env.production down        # 끄기 (데이터는 남음)
docker compose --env-file .env.production down -v     # 데이터까지 전부 지우기
```

## 결과 기록표

| 실험 | 결과 | 걸린 시간 | 디스코드 알림 |
|---|---|---|---|
| A. DB 중지 | | | |
| A. DB 복구 후 API 자동 재연결 | | | |
| B. API 프로세스 종료 → 자동 재시작 | | | |
| C. 잘못된 버전 → 자동 롤백 | | | |
| D. 백업 → 삭제 → 복구 | | | |
