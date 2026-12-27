"""설정값: .env 파일에서 읽어옵니다."""
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


WEAK_SECRETS = {"", "change-me", "change-this-to-a-long-random-string"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- 실행 환경 ---
    APP_ENV: str = "development"  # development | production (production이면 아래 안전 검사 + /docs 끔)
    ENABLE_DOCS: bool | None = None  # 비워두면 development에서만 /docs 켜짐

    # --- DB ---
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str = "clubit"
    DATABASE_URL: str | None = None  # 직접 지정하면 위 DB_* 대신 사용 (테스트·배포용)
    DB_CONNECT_TIMEOUT: int = 3  # DB 연결 시도 최대 대기(초). 장애 때 요청이 오래 붙잡히지 않게
    HEALTH_DB_TIMEOUT: float = 2.0  # /health 의 DB 확인 최대 대기(초). 넘으면 바로 503

    # --- 로그인 토큰 ---
    JWT_SECRET: str = "change-me"
    JWT_EXPIRE_MINUTES: int = 1440

    # --- LLM 작성 보조 ---
    LLM_PROVIDER: str = "mock"  # mock | anthropic | openai | ollama
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    OLLAMA_URL: str = "http://localhost:11434"
    LLM_TIMEOUT: float = 30.0
    AI_ENABLED: bool = True  # false면 AI 작성보조를 끔 (API 키 없어도 서버는 정상 동작, 앱은 버튼 숨김)
    AI_DAILY_LIMIT: int = 20  # 사용자 1명이 하루에 호출할 수 있는 횟수
    RECOMMEND_DAILY_LIMIT: int = 5  # AI 동아리 추천: 학생 1명이 하루에 쓸 수 있는 횟수 (작성보조와 따로 셈)

    # --- CORS (쉼표로 구분, 배포 시 실제 주소만) ---
    CORS_ORIGINS: str = "*"

    # --- 회원 ---
    ALLOWED_EMAIL_DOMAINS: str = ""  # 쉼표로 구분 (예: cbnu.ac.kr). 비워두면 모든 이메일 허용 (개발용)
    LOGIN_MAX_FAILS: int = 5  # 같은 IP+이메일로 이 횟수만큼 틀리면
    LOGIN_LOCK_MINUTES: int = 10  # 이 시간 동안 로그인 시도를 막음
    ACCOUNT_MAX_FAILS: int = 10  # 계정 단위: IP와 상관없이 한 이메일로 이 횟수만큼 틀리면
    ACCOUNT_LOCK_MINUTES: int = 30  # 이 시간 동안 그 계정 로그인을 막음
    # 가입 메일 인증: 비워두면 production에서만 켜짐 (켜지면 가입할 때 메일로 받은 6자리 코드 필수)
    SIGNUP_EMAIL_VERIFY: bool | None = None
    SIGNUP_CODE_MINUTES: int = 10  # 인증 코드 유효 시간
    SIGNUP_CODE_MAX_TRIES: int = 5  # 코드 하나당 틀릴 수 있는 횟수
    SIGNUP_CODE_COOLDOWN_SEC: int = 60  # 같은 이메일로 코드를 다시 받기까지 기다리는 시간
    # 같은 IP에서 1시간 동안 할 수 있는 가입·코드 요청 수 (한 명 가입에 보통 2번: 코드 받기 + 가입)
    # 학교 와이파이는 여러 학생이 같은 IP로 보일 수 있어서 넉넉하게 둠
    SIGNUP_IP_PER_HOUR: int = 200

    # --- 메일 발송 (가입 인증 코드, 비밀번호 재설정) ---
    MAIL_BACKEND: str = "console"  # console: 보내지 않고 서버 로그에 출력(개발용) / smtp: 실제 발송
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587  # 587: STARTTLS, 465: SSL
    SMTP_USER: str = ""  # 보내는 계정 (Gmail이면 주소)
    SMTP_PASSWORD: str = ""  # Gmail이면 '앱 비밀번호' 16자리 (계정 비밀번호 아님)
    MAIL_FROM: str = ""  # 비우면 SMTP_USER
    MAIL_FROM_NAME: str = "Club-it"
    MAIL_TIMEOUT: float = 10.0

    # --- 운영 모니터링 ---
    DISCORD_WEBHOOK_URL: str = ""  # 비워두면 알림을 보내지 않음
    SLOW_REQUEST_MS: int = 2000  # 이보다 오래 걸린 요청은 경고 로그 + 알림
    LOG_FILE: str = ""  # 예: logs/access.log (비워두면 화면(stdout)에만 출력)

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        return (not self.is_production) if self.ENABLE_DOCS is None else self.ENABLE_DOCS

    @property
    def signup_verify(self) -> bool:
        return self.is_production if self.SIGNUP_EMAIL_VERIFY is None else self.SIGNUP_EMAIL_VERIFY

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_domains(self) -> list[str]:
        return [d.strip().lower().lstrip("@") for d in self.ALLOWED_EMAIL_DOMAINS.split(",") if d.strip()]

    def check_production(self) -> None:
        """운영 모드에서 위험한 설정이면 서버를 켜지 않음 (실수로 기본 비밀키로 배포하는 것 방지)"""
        if not self.is_production:
            return
        problems = []
        if self.JWT_SECRET in WEAK_SECRETS or len(self.JWT_SECRET) < 32:
            problems.append("JWT_SECRET을 32자 이상의 임의 문자열로 바꾸세요.")
        if not self.DATABASE_URL and not self.DB_PASSWORD:
            problems.append("DB_PASSWORD가 비어 있습니다.")
        if not self.allowed_domains:
            problems.append("ALLOWED_EMAIL_DOMAINS를 설정하세요 (예: cbnu.ac.kr).")
        if self.MAIL_BACKEND == "smtp" and not (self.SMTP_USER and self.SMTP_PASSWORD):
            problems.append("MAIL_BACKEND=smtp 인데 SMTP_USER/SMTP_PASSWORD가 비어 있습니다.")
        if self.signup_verify and self.MAIL_BACKEND != "smtp":
            problems.append("가입 메일 인증이 켜져 있으니 MAIL_BACKEND=smtp 로 설정하세요 (console이면 코드가 로그에만 찍힘).")
        if not self.cors_origins or "*" in self.cors_origins:
            problems.append("CORS_ORIGINS를 실제 웹 주소로 설정하세요 (예: https://clubit.kr). '*'는 운영에서 쓸 수 없습니다.")
        if problems:
            raise RuntimeError("운영 모드 설정 오류: " + " / ".join(problems))

    @property
    def db_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        pw = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{self.DB_USER}:{pw}@{self.DB_HOST}:{self.DB_PORT}"
            f"/{self.DB_NAME}?charset=utf8mb4"
        )


settings = Settings()
