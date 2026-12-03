# Club-it 서버 배포 가이드 (오라클 클라우드 무료 서버)

```
[휴대폰 앱] ──HTTPS──▶ [Caddy :443] ──▶ [API :8001] ──▶ [MySQL :3306]
[브라우저]  ──HTTPS──▶   (인증서 자동)      (FastAPI)        (데이터는 Docker 볼륨)
  clubit.kr → Caddy가 Flutter 웹 앱 파일을 바로 제공 / api.clubit.kr → API
```
외부에 열리는 포트는 80, 443뿐입니다. API와 MySQL은 서버 안에서만 접근할 수 있습니다.

| 파일 | 역할 |
|---|---|
| `docker-compose.yml` | db, api, caddy 3개 컨테이너 구성 |
| `Caddyfile` | HTTPS, 보안 헤더, 요청 크기 제한 |
| `.env.production.example` | 서버 설정 예시 (복사해서 `.env.production` 작성, **GitHub에 올리지 않음**) |
| `scripts/deploy.sh` | 새 버전 배포 (백업 → 빌드 → 상태 확인 → 실패 시 자동 롤백) |
| `scripts/rollback.sh` | 이전 버전으로 되돌리기 |
| `scripts/backup.sh` / `restore.sh` | DB 백업 / 복구 |
| `scripts/migrate.sh` | DB 변경 SQL 적용 |
| `scripts/healthcheck.sh` | 5분마다 상태 확인, 장애·복구 시 디스코드 알림 |
| `scripts/upload_web.ps1` | (내 PC에서) Flutter 웹 앱 빌드 → 서버에 올리기 |

---

## 1. 서버 만들기 (처음 한 번)

### 1-1. 오라클 클라우드
1. 가입할 때 **홈 리전** 선택 (나중에 못 바꿈, 무료 자원은 홈 리전에서만). 우리는 서울이 목록에 없어 **도쿄(ap-tokyo-1)** 사용
2. 콘솔 → Compute → Instances → **Create instance**
   - Image: **Ubuntu 24.04**
   - Shape: **Ampere(VM.Standard.A1.Flex)**, 1~2 OCPU / 6~12GB (무료 범위)
   - "Out of capacity"가 나오면 시간대를 바꿔 다시 시도하거나 OCPU를 1로
   - SSH 키: **Generate a key pair → 개인 키 다운로드** (잃어버리면 접속 불가, 안전한 곳에 백업)
3. 만든 인스턴스의 **Public IP** 메모
4. 인스턴스 → Subnet → Security List → **Ingress Rule 추가**: TCP 80, TCP 443 (Source `0.0.0.0/0`)
   - 22(SSH)는 기본으로 열려 있음. 3306, 8001은 **열지 않음**
5. 계정을 **Pay As You Go로 업그레이드**하고 **Budget 알림(예: 1,000원)** 설정
   - 무료 계정의 서버는 오래 거의 안 쓰면 회수될 수 있음. 업그레이드해도 무료 범위 안에서는 0원

### 1-2. 도메인
도메인 업체(가비아 등)의 DNS 관리에서 **A 레코드 2개**를 만들어 서버 Public IP로 연결합니다.

| 타입 | 호스트 | 값 | 용도 |
|---|---|---|---|
| A | `api` | 서버 Public IP | API 서버 (`api.clubit.kr`) |
| A | `@` | 서버 Public IP | 웹 앱 (`clubit.kr`) |

반영까지 몇 분~몇 시간 걸릴 수 있습니다. 확인: `nslookup api.clubit.kr`

### 1-3. 서버 접속과 기본 설정
```bash
# 내 PC (PowerShell)
ssh -i C:\경로\ssh-key.key ubuntu@<Public IP>
```
```bash
# 서버
sudo apt update && sudo apt upgrade -y
sudo timedatectl set-timezone Asia/Seoul

# 오라클 우분투 이미지는 서버 안 방화벽(iptables)이 80/443을 막고 있음 → 열기
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save

# Docker 설치
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit   # 다시 접속해야 docker 권한 적용
```

## 2. 처음 배포

```bash
git clone https://github.com/02LMJ/club-it.git
cd club-it/deploy
cp .env.production.example .env.production
nano .env.production
```
- `DOMAIN`: 1-2에서 연결한 주소
- 비밀값 3개(`MYSQL_ROOT_PASSWORD`, `DB_PASSWORD`, `JWT_SECRET`)는 각각 `openssl rand -hex 32` 결과를 붙여 넣기
- `DISCORD_WEBHOOK_URL`: 디스코드 채널 설정 → 연동 → 웹후크 → URL 복사
- 저장 후 권한 제한: `chmod 600 .env.production`

```bash
# 실행
docker compose --env-file .env.production up -d --build
docker compose --env-file .env.production ps        # 3개 모두 running, api는 healthy

# 테이블 만들기 (더미 데이터 없이)
docker compose --env-file .env.production exec api python -m app.init_db --no-sample --yes-drop-all-data

# 관리자 계정 만들기
docker compose --env-file .env.production exec api python -m app.create_admin

# 확인
curl https://<DOMAIN>/health      # {"status":"ok","db":"ok",...}
git rev-parse --short HEAD > .deploy_tags
```
`init_db`에서 권한 오류가 나면 root로 실행: 명령 앞부분을 `exec -e DB_USER=root -e DB_PASSWORD=<MYSQL_ROOT_PASSWORD 값> api ...`로 바꾸세요.

운영 모드라 `/docs`는 꺼져 있습니다. 서버에서 API를 직접 확인할 일이 있으면 `.env.production`에 `ENABLE_DOCS=true`를 잠깐 넣었다가 빼세요.

## 2-1. 웹 앱 올리기 (브라우저·아이폰 사용자용)
내 PC의 PowerShell에서, 저장소 맨 위(`club-it`) 폴더에서 실행합니다. Flutter가 설치돼 있어야 합니다.
```powershell
.\deploy\scripts\upload_web.ps1 -ServerIp <Public IP> -KeyPath C:\경로\ssh-key.key
```
- 앱을 `https://api.clubit.kr`에 붙도록 웹용으로 빌드 → 서버의 `deploy/web` 폴더에 올림
- 끝나면 `https://clubit.kr`로 접속 (휴대폰 브라우저 포함). 서버 재시작은 필요 없음
- 앱 화면을 고친 뒤 다시 실행하면 새 버전으로 바뀜
- `.env.production`의 `CORS_ORIGINS`가 `https://clubit.kr`이어야 웹 앱이 API를 부를 수 있음

## 3. 자동 작업 등록 (백업, 상태 확인)

```bash
crontab -e
```
맨 아래에 추가 (경로는 실제 위치로):
```
# 매일 새벽 4시 DB 백업
0 4 * * * bash /home/ubuntu/club-it/deploy/scripts/backup.sh >> /home/ubuntu/club-it/deploy/backups/cron.log 2>&1
# 5분마다 상태 확인 (장애·복구 때만 디스코드 알림)
*/5 * * * * bash /home/ubuntu/club-it/deploy/scripts/healthcheck.sh >/dev/null 2>&1
```
백업은 서버 안에 있으므로, **일주일에 한 번은 내 PC로도 복사**하세요.
```powershell
scp -i C:\경로\ssh-key.key ubuntu@<IP>:/home/ubuntu/club-it/deploy/backups/clubit_*.sql.gz C:\clubit-backups\
```

## 4. 새 버전 배포 (평소)
main에 PR이 머지된 뒤 서버에서:
```bash
cd ~/club-it/deploy
bash scripts/deploy.sh
```
1. 최신 코드 받기 → 2. DB 백업 → 3. 새 이미지 빌드·실행 → 4. 최대 2분 동안 `/health` 확인
→ 실패하면 **이전 버전으로 자동 롤백** + 디스코드 알림

**DB 변경(migrations)이 있는 PR이면** 배포 전에 먼저 적용합니다.
```bash
git pull
bash scripts/migrate.sh ../backend/db/migrations/2026-11-29_member_manage.sql
bash scripts/deploy.sh
```

## 5. 문제가 생겼을 때

| 상황 | 할 일 |
|---|---|
| 새 버전에 버그 | `bash scripts/rollback.sh` (직전 버전으로) |
| 데이터가 잘못 바뀜 | `ls backups/` → `bash scripts/restore.sh backups/<파일>` |
| 오류 원인 찾기 | 앱의 오류 응답·헤더에 있는 `request_id`로 검색: `docker compose --env-file .env.production exec api grep <request_id> logs/access.log` |
| 최근 오류만 보기 | `docker compose --env-file .env.production logs --tail 100 api \| grep '"status": 5'` |
| 서버 전체 상태 | `docker compose --env-file .env.production ps`, `df -h`(디스크), `free -h`(메모리) |
| HTTPS 인증서 오류 | DNS A 레코드가 서버 IP인지, 80/443이 Security List와 iptables 둘 다 열렸는지 확인 → `docker compose ... logs caddy` |

**복구 연습은 베타 전에 한 번 꼭 해 보세요.** 백업 파일이 있어도 복구가 되는지 확인하지 않으면 쓸모가 없습니다.
(테스트 데이터로 `backup.sh` → 게시물 하나 삭제 → `restore.sh` → 게시물이 돌아왔는지 확인)

## 6. 보안 체크리스트
- [ ] `.env.production`이 GitHub에 올라가지 않음 (`git status`에 안 보임)
- [ ] `JWT_SECRET`, DB 비밀번호가 예시 값이 아님 (운영 모드에서는 약한 값이면 서버가 안 켜짐)
- [ ] Security List에 3306, 8001이 열려 있지 않음
- [ ] SSH 개인 키를 안전한 곳에 백업
- [ ] `ALLOWED_EMAIL_DOMAINS=cbnu.ac.kr`
- [ ] 개인정보처리방침 페이지 준비 (스토어 등록에 필요)
