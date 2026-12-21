import random

import pytest

from kelid.container import build_payload, unpack_payload
from kelid.persian_encoder import (
    ALPHABET,
    bytes_to_persian,
    decode_persian_text,
    decode_text,
    encode_persian_text,
    encode_text,
    persian_to_bytes,
)


def test_persian_encoder_round_trips_without_normalizing_text():
    text = "می‌خواهم قَفلِ فارسی و 👋 را دقیقاً نگه دارم"
    encoded = encode_persian_text(text)
    assert encoded.decode("utf-8") == text
    assert decode_persian_text(encoded) == text


def test_persian_message_and_private_note_survive_payload_encoding():
    message = "سلام، فایل آماده‌ست؛ نیم‌فاصله حفظ شود."
    note = "یادداشت خصوصی: شمارهٔ ۱۲۳۴"
    payload = build_payload(kind="message", message=message, private_notes=[note])
    result = unpack_payload(payload)
    assert result["message"] == message
    assert result["private_notes"] == [note]


def test_encoder_rejects_non_text_and_unpaired_surrogates():
    with pytest.raises(TypeError):
        encode_persian_text(b"text")
    with pytest.raises(UnicodeEncodeError):
        encode_persian_text("bad\ud800")


@pytest.mark.parametrize("size", [0, 1, 2, 3, 4, 5, 6, 7, 31, 255, 256, 257, 4096, 65_537])
def test_base42_bytes_round_trip_at_padding_and_block_boundaries(size):
    data = bytes((index * 73 + size) % 256 for index in range(size))
    encoded = bytes_to_persian(data)
    assert encoded
    assert all(char in ALPHABET for char in encoded)
    assert persian_to_bytes(encoded) == data


def test_base42_bytes_randomized_round_trips():
    randomizer = random.Random(142)
    for size in [0, 1, 2, 3, 4, 5, 8, 13, 31, 128, 1024, 8193]:
        data = randomizer.randbytes(size)
        assert persian_to_bytes(bytes_to_persian(data)) == data


@pytest.mark.parametrize("text", ["", "سلام", "می\u200cروم", "Hello 👋", "line one\nline two", "ا\u0301"])
def test_base42_text_round_trips_exactly(text):
    assert decode_text(encode_text(text)) == text


def test_base42_rejects_nonzero_padding_and_trailing_blocks():
    encoded = bytes_to_persian(b"x")
    blocks = []
    for start in range(0, len(encoded), 6):
        value = 0
        for char in encoded[start : start + 6]:
            value = value * 42 + ALPHABET.index(char)
        blocks.append(bytearray(value.to_bytes(4, "big")))
    blocks[-1][-1] = 1
    malformed = "".join(
        ALPHABET[(value // (42 ** power)) % 42]
        for block in blocks
        for value in [int.from_bytes(block, "big")]
        for power in range(5, -1, -1)
    )
    with pytest.raises(ValueError, match="padding"):
        persian_to_bytes(malformed)
    with pytest.raises(ValueError, match="length prefix"):
        persian_to_bytes(encoded + encoded)


@pytest.mark.parametrize("malformed", ["", "x", "ا", "اااااx", "🦊ااااا"])
def test_base42_rejects_invalid_alphabet_or_block_lengths(malformed):
    with pytest.raises(ValueError):
        decode_text(malformed)


def test_base42_rejects_six_symbol_value_outside_uint32():
    with pytest.raises(ValueError, match="32-bit range"):
        persian_to_bytes(ALPHABET[-1] * 6)


def test_base42_text_supports_explicit_legacy_encoding():
    text = "سلام"
    assert decode_text(encode_text(text, "cp1256"), "cp1256") == text
    with pytest.raises(ValueError):
        encode_text("سلام", "ascii")
