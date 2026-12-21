"""Bounded local transformations. No account data, file paths or code loading."""

from __future__ import annotations

import base64
import hashlib

from kelid.persian_encoder import decode_text, encode_text

MAX_TEXT = 256 * 1024
MAX_ENCODED = (MAX_TEXT // 4 + 1) * 12  # Six two-byte Persian symbols per block.
MAX_BINARY = 2 * 1024 * 1024

BUILTINS = {
    "persian-encoder": {
        "name": "کدگذاری فارسی Base42", "version": 1, "operations": ["encode", "decode"],
        "description": "متن را با حروف و ارقام فارسی نمایش دهید یا برگردانید. این تبدیل محرمانگی ایجاد نمی‌کند.",
    },
    "file-inspector": {
        "name": "بررسی فایل", "version": 1, "operations": ["inspect"],
        "description": "اندازه و اثرانگشت SHA-256 فایل را برای مقایسه بررسی کنید.",
    },
    "text-stats": {
        "name": "آمار متن", "version": 1, "operations": ["count"],
        "description": "تعداد نویسه‌ها، واژه‌ها، سطرها و حجم متن در UTF-8 را ببینید.",
    },
}

_DIGITS = str.maketrans("0123456789٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹")
_LETTERS = str.maketrans("يك", "یک")
STEPS = {
    "trim": ("حذف فاصله‌های دو سر متن", str.strip),
    "newlines": ("یکسان‌سازی پایان سطرها", lambda s: s.replace("\r\n", "\n").replace("\r", "\n")),
    "persian-digits": ("تبدیل ارقام به فارسی", lambda s: s.translate(_DIGITS)),
    "persian-letters": ("تبدیل ي و ك به ی و ک", lambda s: s.translate(_LETTERS)),
    "sha256": ("محاسبهٔ SHA-256 متن", lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()),
}


def bounded(value: str, limit: int) -> str:
    try:
        if len(value.encode("utf-8")) > limit:
            raise ValueError("اندازهٔ ورودی افزونه بیش از حد مجاز است.")
    except UnicodeError:
        raise ValueError("متن افزونه باید UTF-8 معتبر باشد.") from None
    return value


def operations(pid: str) -> list[str]:
    return list(BUILTINS[pid]["operations"]) if pid in BUILTINS else ["apply"]


def require_fields(body: dict, *fields: str) -> None:
    if set(body) != set(fields):
        raise ValueError("فیلدهای درخواست افزونه معتبر نیستند.")


def run(pid: str, body: dict, steps: tuple[str, ...]) -> dict:
    if body.get("operation") not in operations(pid):
        raise ValueError("عملیات برای این افزونه مجاز نیست.")
    if pid == "file-inspector":
        require_fields(body, "id", "operation", "data")
        try:
            raw = base64.b64decode(bounded(body["data"], 4 * ((MAX_BINARY + 2) // 3)), validate=True)
        except ValueError:
            raise ValueError("دادهٔ Base64 معتبر نیست یا بیش از حد بزرگ است.") from None
        if len(raw) > MAX_BINARY:
            raise ValueError("اندازهٔ پرونده بیش از حد مجاز است.")
        return {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    require_fields(body, "id", "operation", "text")
    if pid == "persian-encoder":
        if body["operation"] == "encode":
            return {"text": encode_text(bounded(body["text"], MAX_TEXT))}
        encoded = bounded(body["text"], MAX_ENCODED)
        try:
            return {"text": decode_text(encoded)}
        except ValueError:
            raise ValueError("متن کدگذاری‌شدهٔ فارسی معتبر نیست.") from None
    text = bounded(body["text"], MAX_TEXT)
    if pid == "text-stats":
        return {
            "characters": len(text), "words": len(text.split()),
            "lines": len(text.splitlines()), "bytes": len(text.encode("utf-8")),
        }
    for step in steps:
        text = STEPS[step][1](text)
    return {"text": text}
