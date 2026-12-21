"""Shared password policy for local clients and stateless KLP writers."""

from typing import Any

COMMON_PASSWORDS = {
    "password", "password1", "123456", "12345678", "123456789", "qwerty", "qwerty123",
    "letmein", "welcome", "admin", "admin123", "iloveyou", "abc123", "monkey",
    "dragon", "sunshine", "princess", "football", "changeme", "passw0rd", "secret",
    "111111", "123123", "000000", "1q2w3e4r", "root", "toor", "test1234",
}


def password_feedback(password: str) -> dict[str, Any]:
    normalized = password.strip()
    common = normalized.casefold() in COMMON_PASSWORDS
    score = 0
    if len(password) >= 12:
        score += 1
    if len(password) >= 16:
        score += 1
    if len(password) >= 20:
        score += 1
    if len(set(password)) >= 8:
        score += 1
    if not common and any(ch.isdigit() for ch in password) and any(not ch.isalnum() for ch in password):
        score += 1
    if common or not normalized or len(set(password)) == 1:
        score = 0
        label = "افشاشده یا بسیار رایج"
    else:
        label = {0: "بسیار ضعیف", 1: "ضعیف", 2: "متوسط", 3: "خوب", 4: "قوی", 5: "بسیار قوی"}[score]
    return {"score": score, "label": label, "common": common, "minimum_ok": len(password) >= 12}


def validate_password(password: str) -> None:
    info = password_feedback(password)
    if not info["minimum_ok"]:
        raise ValueError("گذرواژه باید دست‌کم ۱۲ نویسه داشته باشد.")
    if not password.strip() or len(set(password)) == 1:
        raise ValueError("گذرواژهٔ خالی یا تک‌نویسهٔ تکراری پذیرفته نمی‌شود.")
    if info["common"]:
        raise ValueError("این گذرواژه در فهرست محلی گذرواژه‌های رایج قرار دارد؛ گذرواژهٔ دیگری انتخاب کنید.")
    if info["score"] < 3:
        raise ValueError("قدرت گذرواژه کافی نیست؛ یک عبارت طولانی‌تر و متنوع‌تر انتخاب کنید.")
    if len(password.encode("utf-8")) > 1024:
        raise ValueError("گذرواژه بیش از حد طولانی است.")
