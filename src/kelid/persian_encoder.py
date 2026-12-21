"""Lossless Base42 text representation using Persian letters and digits.

This is a reversible representation, not encryption. It expands binary data
and is intended for text interchange, not for encrypted files or containers.
"""

from __future__ import annotations

from io import StringIO

LETTERS = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ALPHABET = LETTERS + DIGITS
BASE = len(ALPHABET)
_INDEX = {char: index for index, char in enumerate(ALPHABET)}
_BLOCK_BYTES = 4
_BLOCK_CHARS = 6
_BLOCK_LIMIT = 1 << (_BLOCK_BYTES * 8)
_MAX_BYTES = (1 << 32) - 1

if BASE != 42 or len(_INDEX) != BASE:  # Guard accidental alphabet edits that would change the format.
    raise RuntimeError("Persian Base42 alphabet must contain exactly 42 symbols")


def bytes_to_persian(data: bytes) -> str:
    """Encode bytes as Persian Base42 text, preserving leading and trailing zeros."""
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if len(data) > _MAX_BYTES:
        raise ValueError("data is too large for the 32-bit length prefix")

    output = StringIO()
    for start in range(-_BLOCK_BYTES, len(data), _BLOCK_BYTES):
        value = len(data) if start < 0 else int.from_bytes(
            data[start : start + _BLOCK_BYTES].ljust(_BLOCK_BYTES, b"\x00"), "big"
        )
        block = [""] * _BLOCK_CHARS
        for index in range(_BLOCK_CHARS - 1, -1, -1):
            value, remainder = divmod(value, BASE)
            block[index] = ALPHABET[remainder]
        if value:
            raise RuntimeError("32-bit value did not fit the Base42 block")
        output.write("".join(block))
    return output.getvalue()


def persian_to_bytes(text: str) -> bytes:
    """Decode canonical Persian Base42 text; reject malformed or noncanonical data."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    if not text or len(text) % _BLOCK_CHARS:
        raise ValueError("Persian Base42 text must contain complete six-symbol blocks")

    output = bytearray()
    for start in range(0, len(text), _BLOCK_CHARS):
        value = 0
        for char in text[start : start + _BLOCK_CHARS]:
            digit = _INDEX.get(char)
            if digit is None:
                raise ValueError(f"invalid Persian Base42 symbol: {char!r}")
            value = value * BASE + digit
        if value >= _BLOCK_LIMIT:
            raise ValueError("Persian Base42 block is outside the 32-bit range")
        if start == 0 and (value + 3) // 4 + 1 != len(text) // _BLOCK_CHARS:
            raise ValueError("Persian Base42 length prefix does not match its encoded size")
        output.extend(value.to_bytes(_BLOCK_BYTES, "big"))

    payload_length = int.from_bytes(output[:_BLOCK_BYTES], "big")
    expected_padding = -payload_length % _BLOCK_BYTES
    if expected_padding and any(output[-expected_padding:]):
        raise ValueError("Persian Base42 padding must be zero")
    return bytes(output[_BLOCK_BYTES : _BLOCK_BYTES + payload_length])


def encode_text(text: str, encoding: str = "utf-8") -> str:
    """Encode text bytes as Persian Base42, using a named Python text encoding."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    try:
        raw = text.encode(encoding, errors="strict")
    except (LookupError, UnicodeError) as exc:
        raise ValueError(f"text cannot be encoded as {encoding!r}") from exc
    if raw.decode(encoding, errors="strict") != text:
        raise ValueError("کدگذاری انتخابی متن را تغییر می‌دهد.")
    return bytes_to_persian(raw)


def decode_text(text: str, encoding: str = "utf-8") -> str:
    """Decode Persian Base42 text and then decode the recovered bytes."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    compact = "".join(text.split())
    try:
        return persian_to_bytes(compact).decode(encoding, errors="strict")
    except (LookupError, UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid Persian Base42 text or incompatible {encoding!r} encoding") from exc


def encode_persian_text(text: str) -> bytes:
    """Encode Persian/Unicode payload text as strict UTF-8 without normalization."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    return text.encode("utf-8", errors="strict")


def decode_persian_text(data: bytes) -> str:
    """Decode UTF-8 payload text exactly as written, preserving Persian code points."""
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    return data.decode("utf-8", errors="strict")
