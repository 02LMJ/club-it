"""관리자 작업 기록 (admin_log 테이블) + 디스코드 알림.

    record_admin(db, admin, "TEMP_PASSWORD", f"user:{user.user_id}", user.name)
    db.commit()   # 호출한 쪽의 commit 과 함께 저장됨 (작업이 실패해 rollback 되면 기록도 남지 않음)

비밀번호·인증 코드 같은 비밀값은 detail 에 넣지 않습니다.
"""
from sqlalchemy.orm import Session

from app.models import AdminLog, User
from app.monitoring import send_alert


def record_admin(db: Session, admin: User, action: str, target: str, detail: str | None = None) -> None:
    detail = (detail or "")[:500] or None
    db.add(AdminLog(admin_id=admin.user_id, action=action, target=target[:100], detail=detail))
    # 같은 종류 작업이 몰려도 알림이 넘치지 않게 key 에 action+target
    send_alert(f"admin:{action}:{target}", f"관리자 작업: {action}",
               f"관리자 {admin.name}(#{admin.user_id}) → {target}" + (f"\n{detail}" if detail else ""))
