"""메일 발송 모듈, 계정 단위 로그인 잠금 테스트."""
import smtplib

import pytest

from conftest import auth
from app import mailer
from app.config import settings
from app.routers import auth as auth_router


# ---------- 메일 ----------
class FakeSMTP:
    sent = []
    fail_login = False

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, pw):
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture()
def smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail_login = [], False
    monkeypatch.setattr(settings, "MAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "SMTP_USER", "clubit.noreply@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "app-password")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_code_mail_content(smtp):
    mailer.send_code_mail("student@cbnu.ac.kr", "signup", "482913")
    msg = smtp.sent[0]
    assert msg["To"] == "student@cbnu.ac.kr" and "인증 코드" in msg["Subject"]
    assert "Club-it" in msg["From"] and "clubit.noreply@gmail.com" in msg["From"]
    body = msg.get_content()
    assert "482913" in body and "10분" in body


def test_reset_mail(smtp):
    mailer.send_code_mail("a@cbnu.ac.kr", "reset", "111222", valid_minutes=15)
    assert "재설정" in smtp.sent[0]["Subject"] and "15분" in smtp.sent[0].get_content()


def test_mail_failure_raises(smtp):
    smtp.fail_login = True
    with pytest.raises(mailer.MailError):
        mailer.send_code_mail("a@cbnu.ac.kr", "signup", "123456")


def test_console_backend_does_not_send(smtp, monkeypatch):
    monkeypatch.setattr(settings, "MAIL_BACKEND", "console")
    mailer.send_code_mail("a@cbnu.ac.kr", "signup", "123456")
    assert smtp.sent == []


def test_admin_mail_test(client, world, smtp):
    r = client.post("/admin/mail-test", headers=auth(world["admin"]), json={"to": "me@cbnu.ac.kr"})
    assert r.status_code == 200 and r.json() == {"sent": True, "backend": "smtp"}
    assert client.post("/admin/mail-test", headers=auth(world["officer"]), json={"to": "me@cbnu.ac.kr"}).status_code == 403
    smtp.fail_login = True
    assert client.post("/admin/mail-test", headers=auth(world["admin"]), json={"to": "me@cbnu.ac.kr"}).status_code == 502


def test_production_requires_smtp_credentials():
    from app.config import Settings
    s = Settings(_env_file=None, APP_ENV="production", JWT_SECRET="x" * 40, DB_PASSWORD="pw",
                 ALLOWED_EMAIL_DOMAINS="cbnu.ac.kr", MAIL_BACKEND="smtp", SMTP_USER="", SMTP_PASSWORD="")
    with pytest.raises(RuntimeError) as e:
        s.check_production()
    assert "SMTP" in str(e.value)


# ---------- 계정 단위 로그인 잠금 ----------
def test_account_lock_across_ips(client, world, monkeypatch):
    """IP를 바꿔 가며 한 계정을 공격 → IP 단위 제한에는 안 걸려도 계정 단위로 잠김"""
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 3)
    monkeypatch.setattr(settings, "ACCOUNT_MAX_FAILS", 6)
    ips = iter(f"10.0.0.{i}" for i in range(100))
    monkeypatch.setattr(auth_router, "_client_ip", lambda request: next(ips))
    bad = {"email": "member@cbnu.ac.kr", "password": "wrong-pass"}
    for _ in range(6):  # 매번 다른 IP라 IP 단위 제한(3회)에는 안 걸림
        assert client.post("/auth/login", json=bad).status_code == 401
    r = client.post("/auth/login", json=bad)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    # 계정이 잠기면 맞는 비밀번호도 잠금 시간 동안은 막힘
    assert client.post("/auth/login", json={**bad, "password": "test1234"}).status_code == 429
    # 다른 계정은 영향 없음
    assert client.post("/auth/login", json={"email": "s1@cbnu.ac.kr", "password": "test1234"}).status_code == 200


def test_unknown_email_counts_too(client, world, monkeypatch):
    """없는 이메일도 똑같이 잠겨서, 응답으로 가입 여부를 알 수 없음"""
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 3)
    bad = {"email": "nobody@cbnu.ac.kr", "password": "wrong-pass"}
    codes = [client.post("/auth/login", json=bad).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_success_resets_account_count(client, world, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILS", 100)
    monkeypatch.setattr(settings, "ACCOUNT_MAX_FAILS", 3)
    bad = {"email": "member@cbnu.ac.kr", "password": "wrong-pass"}
    for _ in range(2):
        client.post("/auth/login", json=bad)
    assert client.post("/auth/login", json={**bad, "password": "test1234"}).status_code == 200
    for _ in range(2):
        assert client.post("/auth/login", json=bad).status_code == 401


def test_limiter_is_shared_between_workers(db):
    """워커(프로세스)가 여러 개여도 실패 횟수를 같이 셈: 기록이 DB에 있으므로 다른 인스턴스에서도 보임"""
    from app.routers.auth import LoginLimiter
    worker1, worker2 = LoginLimiter(), LoginLimiter()
    for _ in range(3):
        worker1.fail("login|1.2.3.4|a@cbnu.ac.kr")
    for _ in range(2):
        worker2.fail("login|1.2.3.4|a@cbnu.ac.kr")
    assert worker1.retry_after("login|1.2.3.4|a@cbnu.ac.kr", max_fails=5, minutes=10) > 0
    assert worker2.retry_after("login|1.2.3.4|a@cbnu.ac.kr", max_fails=5, minutes=10) > 0
    worker2.reset("login|1.2.3.4|a@cbnu.ac.kr")
    assert worker1.retry_after("login|1.2.3.4|a@cbnu.ac.kr", max_fails=5, minutes=10) == 0
