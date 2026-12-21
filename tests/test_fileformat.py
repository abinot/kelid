import json
import struct

import pytest

from kelid.fileformat import MAGIC, KelidFileError, pack_file, unpack_file


def test_kelid_envelope_round_trip_and_public_metadata_only():
    payload = b'public-key-payload'
    wrapped = pack_file('PUBLIC_KEY', payload)
    restored, metadata = unpack_file(wrapped, expected_type='PUBLIC_KEY')
    assert restored == payload
    assert metadata['format'] == 'KELID-FILE'
    assert metadata['version'] == 2
    assert metadata['file_type'] == 'PUBLIC_KEY'
    offset = len(MAGIC)
    header_size = struct.unpack('>I', wrapped[offset:offset + 4])[0]
    header = json.loads(wrapped[offset + 4:offset + 4 + header_size])
    assert 'faradade' in header and 'فراداده' not in header
    assert header['faradade']['گونه'] == 'کلید_عمومی'
    assert 'private_key' not in json.dumps(metadata).casefold()


def test_kelid_envelope_rejects_wrong_type_and_unknown_version():
    wrapped = pack_file('KEY_STATEMENT', b'signed statement')
    with pytest.raises(KelidFileError):
        unpack_file(wrapped, expected_type='PUBLIC_KEY')
    offset = len(MAGIC)
    header_size = struct.unpack('>I', wrapped[offset:offset + 4])[0]
    start = offset + 4
    metadata = json.loads(wrapped[start:start + header_size])
    metadata['faradade']['نسخه'] = 999
    header = json.dumps(metadata, separators=(',', ':')).encode()
    tampered = MAGIC + struct.pack('>I', len(header)) + header + b'signed statement'
    with pytest.raises(KelidFileError):
        unpack_file(tampered)


def test_kelid_envelope_accepts_legacy_raw_payload():
    legacy = b'KELID-PUBLIC-KEY legacy-v1'
    payload, metadata = unpack_file(legacy, expected_type='PUBLIC_KEY')
    assert payload == legacy
    assert metadata['legacy'] is True


def test_kelid_envelope_reads_previous_outer_version_one():
    payload = b"legacy-v1-public-key"
    header = json.dumps({"faradade": {
        "شناسه": "KELID-FILE", "نسخه": 1, "گونه": "کلید_عمومی",
        "maqsad": "وارسی", "mohtava": "کلید همگانی", "ravand": "ورود",
        "algoritm": "RSA-3072", "نسخه_اَبینوت": "0.1.0", "زمان_ساخت": "2026-01-01T00:00:00+00:00"
    }}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    wrapped = b"KELID-FILE\x00\x01" + struct.pack(">I", len(header)) + header + payload
    restored, metadata = unpack_file(wrapped, expected_type="PUBLIC_KEY")
    assert restored == payload
    assert metadata["version"] == 1
