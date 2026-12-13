import re


def normalize_phone(phone: str | None) -> str | None:
    """전화번호를 숫자만 남긴 국내 형식으로 표준화한다. (+82 10-1234-5678 -> 01012345678)"""
    if not phone:
        return None
    digits = re.sub(r"\D", "", str(phone))
    if digits.startswith("82") and len(digits) >= 11:
        digits = "0" + digits[2:]
    if len(digits) < 9 or len(digits) > 11:
        return None
    return digits


def format_phone(normalized: str | None) -> str | None:
    if not normalized:
        return None
    if len(normalized) == 11:
        return f"{normalized[:3]}-{normalized[3:7]}-{normalized[7:]}"
    if len(normalized) == 10:
        if normalized.startswith("02"):
            return f"{normalized[:2]}-{normalized[2:6]}-{normalized[6:]}"
        return f"{normalized[:3]}-{normalized[3:6]}-{normalized[6:]}"
    return normalized


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    e = str(email).strip().lower()
    return e if EMAIL_RE.match(e) else None
