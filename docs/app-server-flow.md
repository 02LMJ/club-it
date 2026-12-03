# Club-it 앱-서버 데이터 흐름

Flutter 앱(`mobile/`)의 화면별로 어떤 서버 API를 언제 부르고, 응답의 어떤 값을 화면에 쓰는지 정리한 문서입니다.
API 전체 목록과 서버 실행 방법은 [`backend/README.md`](../backend/README.md), 실제 요청/응답 모양은 서버 실행 후 `http://localhost:8001/docs`에서 확인합니다.

```
[Flutter 앱]                         [FastAPI 서버 :8001]              [MySQL clubit]
 화면 → Provider → Repository ──HTTP(JSON)──▶ routers/*.py ──SQLAlchemy──▶ 7개 테이블
                    (Mock → Api로 교체)       └─▶ LLM API (작성 보조)
```

---

## 1. 공통 규칙

| 항목 | 규칙 |
|---|---|
| 서버 주소 | 안드로이드 에뮬레이터 `http://10.0.2.2:8001` / 웹·윈도우 `http://localhost:8001` / 실제 폰 `http://<PC IP>:8001` (서버를 `--host 0.0.0.0`으로 실행) |
| 데이터 형식 | 요청·응답 모두 JSON, 필드 이름은 **snake_case** (`club_id`, `recruit_status`) |
| 로그인 토큰 | `POST /auth/login` 응답의 `access_token`을 기기에 저장 → 이후 모든 요청 헤더에 `Authorization: Bearer <토큰>` |
| 토큰 유효기간 | 24시간. 만료되면 서버가 **401** → 토큰 삭제 후 로그인 화면으로 |
| 오류 응답 | 대부분 `{"detail": "사용자에게 보여줄 한글 메시지"}` → 그대로 스낵바에 표시. 단 **422**(입력 형식 오류)는 `detail`이 목록이라 "입력값을 확인해주세요" 정도로 처리 |
| 날짜 | `"2026-10-28T17:05:12"` 형식 문자열 → `DateTime.parse()` |
| 상태 코드 | 200 조회·수정 성공 / 201 생성 성공 / 204 삭제 성공(본문 없음) / 400 잘못된 요청 / 401 로그인 필요 / 403 권한 없음 / 404 없음 / 409 중복 |

추천 패키지: `http`(또는 `dio`) — API 호출, `shared_preferences`(또는 `flutter_secure_storage`) — 토큰 저장

---

## 2. 화면별 흐름

### 로그인 `/login`
| 동작 | API | 처리 |
|---|---|---|
| 로그인 버튼 | `POST /auth/login` `{email, password}` | 200 → `access_token` 저장 → `AuthProvider.isLoggedIn = true` → 홈 이동 / 401 → "이메일 또는 비밀번호가 올바르지 않습니다." |
| 앱 시작 시 | `GET /auth/me` (저장된 토큰이 있을 때) | 200 → 자동 로그인 / 401 → 토큰 삭제, 로그인 화면 |

### 회원가입 `/signup`
| 동작 | API | 처리 |
|---|---|---|
| 가입 버튼 | `POST /auth/signup` `{email, password, name, student_no}` | 201 → 로그인 화면으로(또는 바로 로그인 API 호출) / 409 → `detail` 표시 ("이미 가입된 이메일입니다." 또는 "이미 가입된 학번입니다.") / 422 → 이메일 형식·비밀번호 8자 이상·학번 10자리 숫자 확인 |

> **학번 입력란 추가 필요 (필수):** 숫자 10자리(예: `2024040001`). 학과는 받지 않습니다.
> 학번은 `GET /auth/me`, 가입 신청·부원 목록(`user_student_no`)에도 내려갑니다. 관리자·탈퇴 계정은 `null`.

### 홈 (동아리 목록) `/`
| 동작 | API | 처리 |
|---|---|---|
| 화면 진입 | `GET /clubs` (토큰 함께) | 카드 목록. 토큰을 보내면 `is_favorite`, `my_status`가 채워짐 |
| 검색 | `GET /clubs?q=검색어` 또는 받아둔 목록에서 앱이 직접 필터 (지금 방식 유지 가능) | |
| 분야·모집중 필터 | `GET /clubs?category=학술&recruiting=true` | |
| 별(즐겨찾기) 누름 | 켜기 `POST /clubs/{club_id}/favorite` / 끄기 `DELETE /clubs/{club_id}/favorite` | 성공하면 `ClubProvider`의 즐겨찾기 상태 갱신 |

카드에 쓰는 값: `club_name`, `category`, `description`(첫 줄을 한 줄 소개로), `recruit_status`, `member_count`, `is_favorite`

### 동아리 상세 `/clubs/:clubId`
| 동작 | API | 처리 |
|---|---|---|
| 화면 진입 | `GET /clubs/{club_id}` (토큰 함께) | 헤더·[소개] 탭 + 하단 버튼 결정 |
| [게시판] 탭 | `GET /clubs/{club_id}/posts?post_type=` | 최신순 목록. `post_type`으로 모집글/공지/홍보 탭 나누기 가능 |
| 게시물 누름 | → `/posts/:postId` 이동 | |

**하단 버튼은 `recruit_status` + `my_status`로 결정**

| `my_status` | 버튼 | 누르면 |
|---|---|---|
| `null` / `REJECTED` / `CANCELED` / `LEFT` / `REMOVED` + 모집 중 | 가입 신청 | `/clubs/:id/apply` 이동 |
| `null` / `REJECTED` / `CANCELED` / `LEFT` / `REMOVED` + 모집 아님 | 모집 기간이 아닙니다 (비활성) | — |
| `PENDING` | 신청 취소 | `POST /clubs/{club_id}/join/cancel` |
| `APPROVED` | 가입 완료 + 메뉴에 "동아리 탈퇴" | `POST /clubs/{club_id}/leave` (확인 창 필수, 마지막 임원이면 409 메시지 그대로 표시) |

> `LEFT`(본인 탈퇴), `REMOVED`(임원이 내보냄)는 2026-11-29에 추가된 상태입니다. 앱에서 모르는 상태값이 와도 죽지 않게 처리해 주세요.

`my_role == "OFFICER"`이면 임원 메뉴(신청 관리, 글쓰기, 멤버 목록) 표시 → 아래 4번 참고

### 가입 신청 `/clubs/:clubId/apply`
| 동작 | API | 처리 |
|---|---|---|
| 신청하기 | `POST /clubs/{club_id}/join` `{message: "가입 사유"}` | 201 → "신청이 완료되었습니다" 후 상세로 돌아가서 다시 조회 / 400 모집 아님 / 409 이미 신청·가입 |

### 게시물 상세 `/posts/:postId`
| 동작 | API | 처리 |
|---|---|---|
| 화면 진입 | `GET /posts/{post_id}` + `GET /posts/{post_id}/comments` | 제목·작성자(`author_name`)·본문·작성일, 댓글 목록 |
| 댓글 등록 | `POST /posts/{post_id}/comments` `{content}` | 201 → 목록 맨 아래에 추가 |
| 내 댓글 수정·삭제 | `PATCH /comments/{comment_id}` / `DELETE /comments/{comment_id}` | 댓글의 `user_id`가 내 `user_id`(`/auth/me`)일 때만 메뉴 표시 |

### 즐겨찾기 탭 `/favorites`
| 동작 | API | 처리 |
|---|---|---|
| 화면 진입 | `GET /me/favorites` | `club_name`, `notify_enabled` |
| 알림 스위치 | `PATCH /clubs/{club_id}/favorite` `{notify_enabled: false}` | 끄면 그 동아리 새 글 알림이 안 옴 |

### 알림 탭 `/notifications`
| 동작 | API | 처리 |
|---|---|---|
| 하단 탭 배지 | `GET /notifications/unread-count` → `{unread: 3}` | 앱 시작·탭 이동 시 갱신 |
| 화면 진입 | `GET /notifications` | `message`, `is_read`(안 읽은 건 굵게), `created_at` |
| 알림 누름 | `PATCH /notifications/{notification_id}/read` → `post_id`가 있으면 `/posts/:postId` 이동 | 가입 승인·거절 알림은 `post_id`가 `null` → 마이페이지로 |
| 모두 읽음 | `POST /notifications/read-all` | |

### 마이 `/my`
| 동작 | API | 처리 |
|---|---|---|
| 화면 진입 | `GET /auth/me` + `GET /me/memberships` | 내 정보 + 신청 현황(`club_name`, `status`, 거절 시 `reject_reason`) |
| 로그아웃 | (서버 호출 없음) | 저장한 토큰 삭제 → `AuthProvider.logout()` |

---

## 3. 대표 시나리오: 가입 신청 → 승인 → 알림

```mermaid
sequenceDiagram
    actor S as 학생 (앱)
    actor O as 임원 (앱)
    participant API as FastAPI
    participant DB as MySQL

    S->>API: POST /clubs/1/join {message}
    API->>DB: membership INSERT (PENDING)
    API-->>S: 201 {status: PENDING}
    O->>API: GET /clubs/1/applications
    API-->>O: 신청 목록 (user_name, message)
    O->>API: PATCH /clubs/1/applications/{id} {status: APPROVED}
    API->>DB: membership UPDATE (APPROVED) + notification INSERT
    API-->>O: 200
    S->>API: GET /notifications/unread-count
    API-->>S: {unread: 1}
    S->>API: GET /notifications
    API-->>S: "[CATS] 가입 신청이 승인되었습니다."
```

새 게시물 알림도 같은 방식: 임원이 `POST /clubs/{id}/posts` → 그 동아리를 즐겨찾기하고 `notify_enabled=true`인 사용자에게 `notification`(post_id 포함)이 자동 생성됩니다. 부원 전용 글이면 즐겨찾기와 상관없이 **그 동아리 부원 전체**에게 갑니다.

### 부원 전용 게시물 (`visibility: "MEMBERS"`)
| 상황 | 서버 응답 | 앱 처리 |
|---|---|---|
| 목록, 부원이 아님 | `locked: true`, `title: "부원 전용 게시물입니다"`, `content: ""` | 자물쇠 아이콘, 누르면 "동아리 부원만 볼 수 있어요" 안내 |
| 상세·댓글, 비로그인 | 401 | 로그인 화면으로 |
| 상세·댓글, 부원이 아님 | 403 | 안내 문구 표시 |
| 부원·관리자 | 그대로 | 일반 글과 같음 (배지로 "부원 전용" 표시 권장) |

---

## 4. 임원·관리자 기능

| 기능 | API | 누가 |
|---|---|---|
| 신청 관리 | `GET /clubs/{club_id}/applications` → `PATCH .../applications/{membership_id}` `{status, reject_reason}` | 동아리 임원 |
| 부원 목록 | `GET /clubs/{club_id}/members` (회장 → 임원 → 부원 순, `is_president`로 회장 표시, `approved_at` = 가입일) | 동아리 임원 |
| 부원 내보내기 | `POST /clubs/{club_id}/members/{membership_id}/remove` `{reason}`(선택) | 동아리 임원 |
| 부원↔임원 변경 | `PATCH /clubs/{club_id}/members/{membership_id}/role` `{member_role}` | **회장만** (관리자도 가능). 회장 본인 역할은 변경 불가 |
| 회장 위임 | `POST /clubs/{club_id}/president` `{membership_id}` → 새 회장 정보 | **회장만** (관리자도 가능). 새 회장은 임원, 기존 회장은 부원이 됨 |
| 글쓰기 | `POST /clubs/{club_id}/posts` `{post_type, visibility, title, content}` | 동아리 임원 |
| 글쓰기 AI 보조 | 화면 진입 시 `GET /ai/status` → `enabled && allowed`면 버튼 표시. `POST /ai/assist` `{task, post_type, club_id, text}` → 제목 추천은 `suggestions`(5개), 나머지는 `result`, `remaining_today` | 동아리 임원 |
| 동아리 등록 | 일반 사용자는 `POST /club-requests` 신청 → 관리자 승인 (아래 "동아리 등록 신청") | 누구나 신청 |
| 동아리 정보·모집 여부 수정 | `PATCH /clubs/{club_id}` | 동아리 임원 |
| 동아리 삭제 | `DELETE /clubs/{club_id}` | **관리자만** |

**회장 (2026-12-03 추가)**: 동아리 응답의 `president_id`(회장 user_id), `is_president`(내가 회장인지).
- 부원 목록의 임원 지정·해제 버튼, "회장 위임" 버튼은 `is_president`일 때만 표시
- 회장이 동아리 탈퇴를 누르면 409 → "먼저 회장을 위임해 주세요" 안내

임원 기능에서 서버가 돌려주는 실패 응답 (메시지를 그대로 보여주면 됨)
| 코드 | 상황 |
|---|---|
| 400 | 이미 처리된 신청 승인·거절, 본인 내보내기, 가입 안 된 사람 처리 |
| 403 | 회장이 아닌 임원이 임원 지정·해제·회장 위임 시도 |
| 409 | 회장 탈퇴·강등(먼저 회장 위임), 임원을 바로 내보내기(먼저 부원으로 변경) |
| 429 | AI 하루 사용 횟수 초과 |
| 503 | AI 기능 꺼짐 |
| OFFICER 지정·회수, 임원 목록 | `/admin/users`, `/admin/users/{id}/role`, `/admin/officers` | 관리자 |

---

### 초대 링크 · 일괄 승인 (2026-12-03 추가)
임원이 만든 초대 링크를 열면 그 동아리 **가입 신청 화면**으로 연결됩니다. 초대 링크로 신청하면 **모집 중이 아니어도** 신청할 수 있고,
승인은 일반 신청과 똑같이 임원이 합니다 (신청자 목록에서 구분 표시 없음). 링크가 퍼져도 생기는 건 '신청'뿐이라 임원이 거를 수 있습니다.

| 화면 | API | 처리 |
|---|---|---|
| 동아리 관리(임원) → 초대 링크 | `GET /clubs/{club_id}/invite-code` → `{code, expires_at}` (없거나 만료면 `code: null`) | 링크 `https://clubit.kr/join/{code}` + 만료일 표시(`expires_at: null`이면 "만료 없음"), 복사·공유 버튼 |
| 링크 만들기 | `POST /clubs/{club_id}/invite-code` `{expires_on: "2026-12-10"}`(선택, **비우면 만료 없음**) | 동아리당 링크 하나. 유효한 링크가 있으면 그 링크를 그대로 돌려줌 (새로 안 만듦) |
| 만료일 변경 | `PATCH /clubs/{club_id}/invite-code` `{expires_on}`(비우면 만료 없음) | **링크 주소는 그대로**, 만료일만 바뀜. 400: 지난 날짜·1년 넘음 / 404: 사용 중인 링크 없음 |
| 링크 끄기 | `DELETE /clubs/{club_id}/invite-code` | 204. 끈 링크는 더 이상 못 씀. 다시 만들면 새 주소 |
| 초대 링크 열기 (`/join/{code}`) | (로그인 필요, 안 돼 있으면 로그인 후 이어서) `GET /invites/{code}` → `{club_id, club_name, category, description, member_count}` | 404: 링크 틀림·만료 / 429: 여러 번 틀림 → 성공하면 그 동아리 **가입 신청 화면**으로 (code 기억) |
| 가입 신청 보내기 | `POST /clubs/{club_id}/join` `{message, invite_code}` | 초대 링크로 들어왔으면 `invite_code`를 같이 보냄. 400: 링크 만료 등 |
| 신청 관리(임원) → 체크해서 승인/거절 | `POST /clubs/{club_id}/applications/bulk` `{membership_ids: [..], status: "APPROVED" 또는 "REJECTED", reject_reason}` | 응답 `processed`(처리됨) / `skipped`(그 사이 취소·처리됨). 신청자마다 체크박스 + **전체 선택 / 전체 해제** |

만료일은 **날짜만** 고르게 해주세요 (달력). 그날 **23:59:59(한국 시간)**까지 유효하고, 화면에는 "12월 10일까지"처럼 표시하면 됩니다. 오늘~1년 뒤까지 선택 가능.
- 만료일 선택칸 아래 안내 문구: **"비워두면 만료 없이 계속 사용돼요. 링크를 막고 싶으면 '링크 끄기'를 누르세요."**
- 링크 화면의 만료 표시: `expires_at`이 있으면 "12월 10일까지", null이면 **"만료 없음"**

딥링크: 앱이 설치돼 있으면 `clubit.kr/join/...`을 앱이 열도록 App Links(안드로이드)·Universal Links(iOS) 설정 필요.
카톡 내부 브라우저처럼 앱이 안 열리는 경우는 웹 앱(clubit.kr)의 `/join/{code}` 경로가 같은 흐름을 처리하면 됩니다.

### 동아리 등록 신청 (2026-12-03 추가)
동아리 등록은 이제 **신청 → 관리자 승인**으로 합니다. 승인되면 서버가 동아리를 바로 만들고 신청자가 회장이 됩니다.
(기존 `POST /clubs`는 관리자, 그리고 관리자가 직접 등록 권한을 준 예외 계정만 사용)

| 화면 | API | 처리 |
|---|---|---|
| 마이 → 동아리 등록 신청 | `POST /club-requests` `{request_type: "NEW_CLUB", club_name, category, description, position, message}` | 201 → "신청했어요. 관리자 확인 후 알림으로 알려드려요". 409: 대기 중인 신청이 이미 있음 / 같은 이름 동아리 있음 |
| 동아리 상세 → 회장 인수 신청 (회장이 졸업·연락 두절일 때) | `POST /club-requests` `{request_type: "TAKEOVER", club_id, position, message}` | 400: 이미 회장 / 409: 대기 중인 신청 있음 |
| 마이 → 내 신청 | `GET /club-requests/me` | `status`: PENDING(검토 중) / APPROVED(승인, `club_id`로 이동) / REJECTED(`reject_reason` 표시) / CANCELED |
| 내 신청 취소 | `POST /club-requests/{request_id}/cancel` | 대기 중일 때만 |
| 관리자 → 등록 신청 탭 | `GET /admin/club-requests?status=PENDING` | 신청자 이름·이메일·**학번**, 회장 인수는 `current_president_name`도 표시 → 동아리 명단과 대조 |
| 승인 / 거절 | `POST /admin/club-requests/{id}/approve` / `POST .../reject` `{reason}`(선택) | 결과는 신청자에게 알림으로 감 |

`message` 칸 안내 문구 예: "관리자가 확인할 내용 (예: 총동연 등록 여부, 지도교수, 신규 동아리 설립 정보)"

### 공통 오류 응답 (2026-11-29 추가)
| 코드 | 상황 | 앱 처리 |
|---|---|---|
| 429 (로그인) | 비밀번호를 여러 번 틀림 | `detail` 메시지 그대로 표시 ("○분 뒤에 다시 시도") |
| 400 (회원가입) | 학교 메일이 아님 | `detail` 메시지 표시 |
| 500 | 서버 내부 오류 | "잠시 후 다시 시도" + 응답의 `request_id`를 작게 표시 (문의 시 원인 추적용) |

### 비밀번호 변경·임시 비밀번호 (2026-12-02 추가)
| 화면 | API | 처리 |
|---|---|---|
| 마이페이지 → 비밀번호 변경 | `PATCH /auth/me/password` `{current_password, new_password}` | 204 → "변경했어요". 401 현재 비밀번호 틀림, 400 같은 비밀번호, 422 8자 미만, 429 여러 번 틀림 (메시지 그대로 표시) |
| 로그인 직후 | `GET /auth/me`의 `must_change_password` | **true면 다른 화면으로 못 가고 비밀번호 변경 화면으로** (관리자가 임시 비밀번호를 발급한 경우) |
| 관리자 → 사용자 목록 → 임시 비밀번호 발급 | `POST /admin/users/{user_id}/temp-password` | 응답의 `temp_password`를 화면에 크게 표시 + 복사 버튼. 다시 볼 수 없다는 안내 |
| 로그인 화면 "비밀번호를 잊으셨나요?" | (API 없음) | "관리자에게 문의해 주세요" 안내와 연락처 (메일 재설정은 정식 공개 전 추가 예정) |

### 회원 탈퇴 (마이페이지 → 설정)
`DELETE /auth/me` `{password}` → 204면 토큰 지우고 첫 화면으로. 401: 비밀번호 틀림, 409: 회장인 동아리가 있음(먼저 위임) (메시지 그대로 표시).
앱스토어 심사에 **필수**인 기능입니다.

---

## 5. Flutter 모델 ↔ 서버 응답 매핑

### Club (`mobile/lib/data/models/club.dart`)

| Flutter 필드 | 서버 응답 | 비고 |
|---|---|---|
| `id` | `club_id` | |
| `name` | `club_name` | |
| `category` | `category` | null일 수 있음 → `'기타'` |
| `summary` | (없음) | `description`의 첫 줄 사용 |
| `description` | `description` | null 가능 |
| `isRecruiting` | `recruit_status` | |
| `memberCount` | `member_count` | 승인된 멤버 수 |
| (추가 권장) `isFavorite` | `is_favorite` | 토큰 보낼 때만 의미 있음 |
| (추가 권장) `myStatus` | `my_status` | `PENDING/APPROVED/REJECTED/CANCELED/LEFT/REMOVED/null` |
| (추가 권장) `myRole` | `my_role` | `OFFICER/MEMBER/null` |

`fromJson`을 서버 응답에 맞게 바꾼 예:

```dart
factory Club.fromJson(Map<String, dynamic> json) {
  final description = json['description'] as String? ?? '';
  return Club(
    id: json['club_id'] as int,
    name: json['club_name'] as String,
    category: json['category'] as String? ?? '기타',
    summary: description.split('\n').first,
    description: description,
    isRecruiting: json['recruit_status'] as bool? ?? false,
    memberCount: json['member_count'] as int? ?? 0,
  );
}
```

### 다른 응답 모델 (새로 만들 때 참고)

| 모델 | 서버 필드 |
|---|---|
| User | `user_id, email, name, role, created_at` |
| Post | `post_id, club_id, user_id, author_name, post_type, visibility, locked, title, content, created_at, comment_count` |
| Comment | `comment_id, post_id, user_id, author_name, content, created_at` |
| Membership(내 신청) | `membership_id, club_id, club_name, member_role, status, join_date(신청일), approved_at(승인일, null 가능), message, reject_reason` |
| Favorite | `favorite_id, club_id, club_name, notify_enabled, created_at` |
| Notification | `notification_id, message, post_id, is_read, created_at` |

---

## 6. 연결 순서 제안

1. `ApiClient` (서버 주소 + 토큰 헤더 + 401 처리) 만들기
2. 로그인·회원가입 → `AuthProvider`에 토큰 저장 연결
3. `ApiClubRepository implements ClubRepository` → `main.dart`에서 Mock 대신 사용 (홈·상세)
4. 즐겨찾기 → 가입 신청 → 마이페이지
5. 게시물·댓글 → 알림
6. 임원 화면 + AI 글쓰기 보조

테스트 계정 (서버에서 `python -m app.init_db` → `python -m app.seed` 후, 비밀번호 모두 `test1234`)
- 학생 `student1@cbnu.ac.kr` (CATS 가입 대기, IPSE 대기·즐겨찾기 알림 꺼짐)
- 임원 `officer1@cbnu.ac.kr` (CATS·COSMIC), `officer2@cbnu.ac.kr` (IPSE·CERT)
- 관리자 `admin@cbnu.ac.kr`
