"""Bounded local transformations. No account data, file paths or code loading."""

from __future__ import annotations

MAX_TEXT = 256 * 1024

_DIGITS = str.maketrans("0123456789٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹")
_LETTERS = str.maketrans("يك", "یک")
STEPS = {
    "trim": ("حذف فاصله‌های دو سر متن", str.strip),
    "newlines": ("یکسان‌سازی پایان سطرها", lambda s: s.replace("\r\n", "\n").replace("\r", "\n")),
    "persian-digits": ("تبدیل ارقام به فارسی", lambda s: s.translate(_DIGITS)),
    "persian-letters": ("تبدیل ي و ك به ی و ک", lambda s: s.translate(_LETTERS)),
}


def bounded(value: str, limit: int) -> str:
    try:
        if len(value.encode("utf-8")) > limit:
            raise ValueError("اندازهٔ ورودی افزونه بیش از حد مجاز است.")
    except UnicodeError:
        raise ValueError("متن افزونه باید UTF-8 معتبر باشد.") from None
    return value


def require_fields(body: dict, *fields: str) -> None:
    if set(body) != set(fields):
        raise ValueError("فیلدهای درخواست افزونه معتبر نیستند.")


def run(body: dict, steps: tuple[str, ...]) -> dict:
    if body.get("operation") != "apply":
        raise ValueError("عملیات برای این افزونه مجاز نیست.")
    require_fields(body, "id", "operation", "text")
    text = bounded(body["text"], MAX_TEXT)
    for step in steps:
        text = STEPS[step][1](text)
    return {"text": text}
