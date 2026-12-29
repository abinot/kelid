"""قالب بیرونیِ نسخه‌دار برای همهٔ پرونده‌های همراه اَبینوت کلید.

The serialized header uses Persian field names; Python-facing constants remain
stable technical identifiers so existing APIs and integrations do not break.
The header contains public structure only; private data remains encrypted.
"""

from __future__ import annotations

import json
import struct
from datetime import datetime, timezone
from typing import Any

from kelid import __version__

MAGIC_PREFIX = b"KELID-FILE\x00"
MAGIC_V1 = MAGIC_PREFIX + b"\x01"
MAGIC = MAGIC_PREFIX + b"\x02"
SUPPORTED_VERSIONS = {1, 2}
FORMAT_VERSION = 2
MAX_HEADER = 16 * 1024

# فراداده (faradadeh) ساختار پرونده را می‌شناساند. کلید «faradade» از نگارش یک پایدار است.
# Faradadeh means metadata; keep the published wire key “faradade” for v1 and v2.
_FILE_TYPE_LABELS = {
    "PUBLIC_KEY": "کلید_عمومی",
    "PRIVATE_KEY": "کلید_خصوصی",
    "KEY_STATEMENT": "بیانیهٔ_گذار_کلید",
    "ENCRYPTED_CONTAINER": "بستهٔ_رمزشده",
    "ACCOUNT_BACKUP": "پشتیبان_حساب",
}
_LABEL_TO_FILE_TYPE = {label: code for code, label in _FILE_TYPE_LABELS.items()}

FILE_TYPES: dict[str, dict[str, str]] = {
    "PUBLIC_KEY": {
        "maqsad": "وارسی هویت رمزنگاری‌شده",
        "mohtava": "بستهٔ کلید رمزنگاری‌شدهٔ همگانی",
        "ravand": "ورود به دفترچهٔ مخاطبان و سنجش اثرانگشت از راهی جداگانه",
        "algoritm": "RSA-3072؛ Ed25519",
    },
    "PRIVATE_KEY": {
        "maqsad": "پشتیبان رمزنگاری‌شدهٔ هویت",
        "mohtava": "بستهٔ کلیدهای نهانیِ رمز‌شده با گذرواژه",
        "ravand": "ورود پس از نوشتن گذرواژهٔ برون‌داد",
        "algoritm": "Argon2id؛ AES-256-GCM؛ RSA-3072؛ Ed25519",
    },
    "KEY_STATEMENT": {
        "maqsad": "گذار کلید و گواه پیوستگی هویت",
        "mohtava": "بیانیهٔ همگانیِ گذار کلید با امضای کلید پیشین و تازه",
        "ravand": "وارسی، بازبینی و سپس پذیرش دستی کلید همگانی تازه",
        "algoritm": "SHA-256؛ Ed25519",
    },
    "ENCRYPTED_CONTAINER": {
        "maqsad": "فرستادن پیام یا پروندهٔ نهانی",
        "mohtava": "دادهٔ رمز‌شده با وارسی درستی",
        "ravand": "وارسی امضا و گشودن با حساب یا گذرواژهٔ گیرنده",
        "algoritm": "AES-256-GCM؛ RSA-OAEP-SHA256؛ Ed25519؛ Argon2id",
    },
    "ACCOUNT_BACKUP": {
        "maqsad": "جابجایی رمز‌شدهٔ حساب کاربری",
        "mohtava": "پشتیبان حسابِ رمز‌شده با گذرواژه",
        "ravand": "بازگردانی با گذرواژهٔ پشتیبان و گزینش گذرواژهٔ تازهٔ خزانه",
        "algoritm": "Argon2id؛ AES-256-GCM",
    },
}


class KelidFileError(ValueError):
    """پروندهٔ .kelid خراب یا از گونهٔ نادرست است."""


def pack_file(file_type: str, payload: bytes, *, application_version: str = __version__) -> bytes:
    if file_type not in FILE_TYPES:
        raise KelidFileError("گونهٔ درونی پروندهٔ اَبینوت شناخته‌شده نیست.")
    if not isinstance(payload, bytes) or not payload:
        raise KelidFileError("محتوای پروندهٔ اَبینوت خالی یا نادرست است.")
    # The outer JSON is intentionally a Persian-keyed structural block.
    faradadeh = {
        "شناسه": "KELID-FILE",
        "نسخه": FORMAT_VERSION,
        "گونه": _FILE_TYPE_LABELS[file_type],
        **FILE_TYPES[file_type],
        "نسخه_اَبینوت": application_version,
        "زمان_ساخت": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    header = json.dumps({"faradade": faradadeh}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(header) > MAX_HEADER:
        raise KelidFileError("سرآیند پرونده بیش از اندازه است.")
    return MAGIC + struct.pack(">I", len(header)) + header + payload


def unpack_file(blob: bytes, *, expected_type: str | None = None) -> tuple[bytes, dict[str, Any]]:
    """Return payload and normalized safe fields; unwrapped legacy files remain accepted."""
    if not isinstance(blob, bytes):
        raise KelidFileError("دادهٔ پرونده نادرست است.")
    if not blob.startswith(MAGIC_PREFIX):
        return blob, {"legacy": True, "format": None, "version": None, "file_type": None}
    if len(blob) <= len(MAGIC_PREFIX):
        raise KelidFileError("شناسه و نسخهٔ درونی پرونده ناقص است.")
    magic_version = blob[len(MAGIC_PREFIX)]
    if magic_version not in SUPPORTED_VERSIONS:
        raise KelidFileError("نسخهٔ شناسهٔ درونی پرونده پشتیبانی نمی‌شود.")
    offset = len(MAGIC_PREFIX) + 1
    if len(blob) < offset + 4:
        raise KelidFileError("سرآیند پرونده ناقص است.")
    header_size = struct.unpack(">I", blob[offset:offset + 4])[0]
    offset += 4
    if header_size <= 0 or header_size > MAX_HEADER or len(blob) <= offset + header_size:
        raise KelidFileError("اندازهٔ سرآیند پرونده نادرست است.")
    try:
        outer = json.loads(blob[offset:offset + header_size].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise KelidFileError("فرادادهٔ پرونده خوانا نیست.") from exc
    faradadeh = outer.get("faradade") if isinstance(outer, dict) else None
    if not isinstance(faradadeh, dict) or faradadeh.get("شناسه") != "KELID-FILE":
        raise KelidFileError("شناسهٔ درونی پرونده نادرست است.")
    version = faradadeh.get("نسخه")
    if type(version) is not int or version != magic_version or version not in SUPPORTED_VERSIONS:
        raise KelidFileError("نسخهٔ سرآیند با شناسهٔ درونی پرونده سازگار نیست.")
    label = faradadeh.get("گونه")
    file_type = _LABEL_TO_FILE_TYPE.get(label) if isinstance(label, str) else None
    if file_type not in FILE_TYPES:
        raise KelidFileError("گونهٔ درونی پرونده شناخته‌شده نیست.")
    if expected_type is not None and file_type != expected_type:
        raise KelidFileError(f"این پرونده از گونهٔ {file_type} است؛ گونهٔ {expected_type} انتظار می‌رفت.")
    normalized = {
        "legacy": False,
        "format": "KELID-FILE",
        "version": version,
        "file_type": file_type,
        "application_version": faradadeh.get("نسخه_اَبینوت"),
        "created_at": faradadeh.get("زمان_ساخت"),
    }
    return blob[offset + header_size:], normalized
