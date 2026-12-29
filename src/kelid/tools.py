"""Core text utilities that are no longer distributed as plugins."""

from __future__ import annotations

import hashlib
from typing import Any

from kelid.fileformat import KelidFileError, unpack_file
from kelid.text_codec import decode_bytes, encode_bytes

MAX_TEXT = 256 * 1024
MAX_ENCODED = (MAX_TEXT // 4 + 1) * 18
MAX_BINARY = 2 * 1024 * 1024

_FILE_NAMES = {
    "ENCRYPTED_CONTAINER": "بستهٔ رمزشده",
    "PUBLIC_KEY": "کلید همگانی",
    "PRIVATE_KEY": "کلید نهانی",
    "KEY_STATEMENT": "گواه گذار کلید",
    "ACCOUNT_BACKUP": "پشتیبان حساب",
}


def text_stats(text: str) -> dict[str, int]:
    if not isinstance(text, str):
        raise TypeError("text must be str")
    return {
        "characters": len(text),
        "words": len(text.split()),
        "lines": len(text.splitlines()),
        "bytes": len(text.encode("utf-8")),
    }


def hash_data(data: bytes) -> dict[str, Any]:
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def inspect_file(data: bytes) -> dict[str, Any]:
    result: dict[str, Any] = {**hash_data(data), "kelid": None}
    try:
        _payload, faradadeh = unpack_file(data)
    except KelidFileError:
        return result
    if faradadeh.get("format") == "KELID-FILE":
        result["kelid"] = {**faradadeh, "label": _FILE_NAMES[faradadeh["file_type"]]}
    return result


def encode_text(text: str, encoding: str = "persian") -> str:
    return encode_bytes(text.encode(), encoding)


def decode_text(text: str, encoding: str = "persian") -> str:
    raw = decode_bytes(text, encoding)
    if len(raw) > MAX_TEXT:
        raise ValueError("نوشته بیش از اندازه بلند است.")
    return raw.decode("utf-8")
