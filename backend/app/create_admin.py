"""관리자 계정 만들기 (서버 첫 배포 후 한 번). 실행: python -m app.create_admin

이메일·이름·비밀번호를 물어봅니다. 비밀번호는 화면에 보이지 않습니다.
이미 있는 이메일이면 그 계정을 관리자로 바꿉니다.
"""
import getpass
import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User
from app.security import hash_password


def main():
    email = input("관리자 이메일: ").strip().lower()
    if "@" not in email:
        sys.exit("이메일 형식이 아닙니다.")
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = "ADMIN"
            db.commit()
            print(f"기존 계정 {email} 을(를) 관리자로 바꿨습니다.")
            return
        name = input("이름: ").strip() or "관리자"
        pw = getpass.getpass("비밀번호 (12자 이상): ")
        if len(pw) < 12 or pw != getpass.getpass("비밀번호 확인: "):
            sys.exit("비밀번호가 12자 미만이거나 확인 값과 다릅니다.")
        db.add(User(email=email, name=name, role="ADMIN", password=hash_password(pw)))
        db.commit()
        print(f"관리자 {email} 계정을 만들었습니다.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
