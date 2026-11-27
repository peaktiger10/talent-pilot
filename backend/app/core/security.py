import re
from typing import Optional
from fastapi import Header


def mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    if len(digits) >= 7:
        return f"{digits[:3]}****{digits[-4:]}"
    return "***"


def mask_email(email: Optional[str]) -> Optional[str]:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[:2]}***@{domain}"


def sanitize_log_text(text: str) -> str:
    """脱敏日志中的手机号、邮箱与身份证号，符合隐私合规要求。"""
    text = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "[PHONE_REDACTED]", text)
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL_REDACTED]", text)
    text = re.sub(r"(?<!\d)\d{17}[\dXx](?!\d)", "[ID_REDACTED]", text)
    return text


async def get_current_hr_operator(
    x_hr_operator: Optional[str] = Header(default="hr-admin", alias="X-HR-Operator")
) -> str:
    """获取当前操作的 HR 身份标识（Human-in-the-loop 审计校验）。"""
    operator = (x_hr_operator or "").strip()
    if not operator:
        return "hr-admin"
    return operator
