"""메일 발송: 가입 인증 코드, 비밀번호 재설정 코드 등.

다른 기능에서 쓰는 법
    from app.mailer import MailError, send_code_mail
    try:
        send_code_mail(email, "signup", code)       # 또는 "reset"
    except MailError:
        raise HTTPException(503, "메일을 보내지 못했습니다. 잠시 후 다시 시도해 주세요.")

설정 (.env)
- MAIL_BACKEND=console : 실제로 보내지 않고 서버 로그에 내용 출력 (로컬 개발·테스트용, 코드가 로그에 보임)
- MAIL_BACKEND=smtp    : SMTP_HOST/PORT/USER/PASSWORD 로 실제 발송 (서버)
  Gmail은 2단계 인증을 켠 뒤 '앱 비밀번호'를 만들어 SMTP_PASSWORD에 넣음 (backend/README.md 참고)

로그에는 받는 사람과 성공 여부만 남기고, 인증 코드·본문은 남기지 않습니다 (console 모드 제외).
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.config import settings
from app.monitoring import log_event, send_alert

PURPOSES = {
    "signup": ("[Club-it] 이메일 인증 코드", "회원가입을 마치려면 아래 인증 코드를 앱에 입력해 주세요."),
    "reset": ("[Club-it] 비밀번호 재설정 코드", "비밀번호를 다시 설정하려면 아래 코드를 앱에 입력해 주세요."),
}


class MailError(Exception):
    pass


def _mask(email: str) -> str:
    """로그용: abc123@cbnu.ac.kr → ab***@cbnu.ac.kr"""
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}"


def send_mail(to: str, subject: str, body: str) -> None:
    """메일 1통 발송. 실패하면 MailError (호출한 쪽에서 사용자에게 안내)"""
    if settings.MAIL_BACKEND == "console":
        log_event(logging.INFO, event="mail_console", to=to, subject=subject, body=body)
        return

    sender = settings.MAIL_FROM or settings.SMTP_USER
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.MAIL_FROM_NAME, sender))
    msg["To"] = to
    msg.set_content(body)
    try:
        if settings.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, 465, timeout=settings.MAIL_TIMEOUT,
                                      context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.MAIL_TIMEOUT)
            server.starttls(context=ssl.create_default_context())
        with server:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        log_event(logging.ERROR, event="mail_failed", to=_mask(to), error=f"{type(e).__name__}: {e}")
        send_alert(f"mail:{type(e).__name__}", "메일 발송 실패", f"{type(e).__name__}: {e}")
        raise MailError("메일을 보내지 못했습니다.") from e
    log_event(logging.INFO, event="mail_sent", to=_mask(to), subject=subject)


def send_code_mail(to: str, purpose: str, code: str, valid_minutes: int = 10) -> None:
    """인증 코드 메일. purpose: signup(가입 인증) / reset(비밀번호 재설정)"""
    subject, intro = PURPOSES[purpose]
    body = (
        f"{intro}\n\n"
        f"인증 코드: {code}\n\n"
        f"이 코드는 {valid_minutes}분 동안만 쓸 수 있습니다.\n"
        f"본인이 요청하지 않았다면 이 메일은 무시해 주세요. 코드는 누구에게도 알려주지 마세요.\n\n"
        f"- Club-it (충북대학교 동아리 앱)"
    )
    send_mail(to, subject, body)
