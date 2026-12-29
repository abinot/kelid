"""Reversible display encodings for short text, separate from the KLP wire format."""

from __future__ import annotations

import base64

from kelid.container import MAGIC, ContainerError, unarmor_message
from kelid.persian_encoder import bytes_to_persian, persian_to_bytes

BEGIN_MARKER = "-----آغاز نوشته های رمزنگاری شده | سامانه کلید ابینوت -----"
END_MARKER = "-----پایان نوشته های رمزنگاری شده | سامانه کلید ابینوت -----"
LEGACY_BEGIN = "-----BEGIN KELID MESSAGE-----"
ENCODINGS = ("persian", "base58", "base64")
BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_INDEX = {char: index for index, char in enumerate(BASE58_ALPHABET)}
# Whole-number Base58 conversion is quadratic. Bound it independently of files.
MAX_BASE58 = 32 * 1024
_BASE58_GROUP = 58 ** 9


def normalize_encoding(encoding: str) -> str:
    if not isinstance(encoding, str) or encoding.lower() not in ENCODINGS:
        raise ValueError("شیوهٔ نویسه‌گردانی شناخته نشد.")
    return encoding.lower()


def encode_base58(data: bytes) -> str:
    if len(data) > MAX_BASE58:
        raise ValueError("برای نوشتهٔ بلندتر، فارسی یا پایهٔ ۶۴ را برگزینید.")
    zeros = len(data) - len(data.lstrip(b"\0"))
    number = int.from_bytes(data, "big")
    digits = []
    while number:
        number, group = divmod(number, _BASE58_GROUP)
        for _ in range(9):
            group, digit = divmod(group, 58)
            digits.append(BASE58_ALPHABET[digit])
            if not group and not number:
                break
    return "1" * zeros + "".join(reversed(digits))


def decode_base58(compact: str) -> bytes:
    if len(compact) > MAX_BASE58 * 138 // 100 + 1:
        raise ValueError("نوشتهٔ پایهٔ ۵۸ بیش از اندازه بلند است.")
    zeros = len(compact) - len(compact.lstrip("1"))
    number = 0
    for start in range(zeros, len(compact), 9):
        group = compact[start:start + 9]
        value = 0
        for char in group:
            if char not in _BASE58_INDEX:
                raise ValueError("نویسهٔ نادرست در پایهٔ ۵۸.")
            value = value * 58 + _BASE58_INDEX[char]
        number = number * 58 ** len(group) + value
    size = (number.bit_length() + 7) // 8
    if zeros + size > MAX_BASE58:
        raise ValueError("نوشتهٔ پایهٔ ۵۸ بیش از اندازه بلند است.")
    return b"\0" * zeros + number.to_bytes(size, "big")


def encode_bytes(data: bytes, encoding: str = "persian") -> str:
    mode = normalize_encoding(encoding)
    if mode == "persian":
        return " ".join(bytes_to_persian(data))
    if mode == "base58":
        return encode_base58(data)
    return base64.b64encode(data).decode("ascii")


def decode_bytes(text: str, encoding: str = "persian") -> bytes:
    mode = normalize_encoding(encoding)
    compact = "".join(text.split())
    if mode == "persian":
        return persian_to_bytes(compact)
    if mode == "base58":
        return decode_base58(compact)
    result = base64.b64decode(compact, validate=True)
    if base64.b64encode(result).decode("ascii") != compact:
        raise ValueError("نوشتهٔ پایهٔ ۶۴ نادرست است.")
    return result


def encode_text_armor(raw: bytes, encoding: str = "persian") -> str:
    mode = normalize_encoding(encoding)
    body = encode_bytes(raw, mode)
    if mode != "persian":
        body = "\n".join(body[i:i + 72] for i in range(0, len(body), 72))
    return f"{BEGIN_MARKER}\n{body}\n{END_MARKER}"


def decode_text_armor(text: str) -> bytes:
    cleaned = text.strip()
    if cleaned.startswith(LEGACY_BEGIN):
        return unarmor_message(cleaned)
    if not cleaned.startswith(BEGIN_MARKER) or not cleaned.endswith(END_MARKER):
        raise ContainerError("نشان آغاز یا پایان نوشتهٔ رمزشده پیدا نشد.")
    body = cleaned[len(BEGIN_MARKER):-len(END_MARKER)].strip()
    # ASCII alphabets overlap. Only accept a decoding with the packet identifier.
    for mode in (("base64", "base58") if body.isascii() else ("persian",)):
        try:
            data = decode_bytes(body, mode)
        except ValueError:
            continue
        if data.startswith(MAGIC):
            return data
    raise ContainerError("بدنهٔ نوشتهٔ رمزشده خوانا نیست.")
