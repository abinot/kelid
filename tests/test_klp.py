"""Compatibility with the frozen KLP 1.0 draft.1 corpus."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from kelid.container import (
    CHUNK_SIZE, ContainerError, armor_message, build_payload, decode_container,
    decrypt_container, encode_container, unarmor_message, unpack_payload, verify_container,
)
from kelid.crypto import fingerprint, generate_keyset, parse_public_bundle
from kelid.fileformat import KelidFileError, unpack_file
from kelid.persian_encoder import bytes_to_persian, persian_to_bytes
from kelid.service import KelidService
from kelid.transfer import join_file, split_file

DRAFT = Path(__file__).resolve().parents[1] / "protocol" / "klp-1.0"
VECTORS = DRAFT / "vectors"
INDEX = json.loads((VECTORS / "index.json").read_text(encoding="utf-8"))


def inner(name):
    value = INDEX["files"][name]
    data = (VECTORS / name).read_bytes()
    body, metadata = unpack_file(data, expected_type=value["type"])
    assert metadata["version"] == 2 and body == data[value["offset"]:]
    return body


def test_standalone_reader():
    subprocess.run([sys.executable, "-I", str(DRAFT / "check_vectors.py")], check=True)


def test_signed_message_and_armor():
    raw = inner("signed.kelid")
    armor = (VECTORS / "signed.asc").read_text(encoding="ascii")
    assert unarmor_message(armor) == raw and armor_message(raw) == armor
    assert verify_container(raw)["fingerprint"] == INDEX["files"]["signed.kelid"]["signer"]
    payload, info = decrypt_container(raw, password=INDEX["public_test_password"])
    assert info["public_note"] == INDEX["public_note"]
    assert info["signature"]["valid"] is True
    assert unpack_payload(payload)["message"] == INDEX["message"]


def test_binary_payload(tmp_path):
    data = (VECTORS / "binary.kelid").read_bytes()
    result = KelidService(tmp_path).decrypt(data, INDEX["public_test_password"], binary_files=True)
    assert result["signature"]["signed"] is False
    item, = result["files"]
    assert item["name"] == INDEX["binary_name"]
    assert item["data"] == bytes(range(256)) + b"\x00\xff\x00" == bytes.fromhex(INDEX["binary_hex"])


def test_public_identity_and_transition():
    result = KelidService.verify_key_transition((VECTORS / "transition.kelid").read_bytes())
    assert result["valid"] and result["statement_version"] == 2
    for prefix in ("old", "new"):
        name = f"{prefix}-public.kelid"
        key = parse_public_bundle(inner(name))
        assert fingerprint(key) == INDEX["files"][name]["identity"] == result[f"{prefix}_fingerprint"]
        assert key["ed25519_public"] == result[f"{prefix}_ed25519_public"]


def test_recipient_layout_and_ephemeral_keys():
    template = inner("recipients.kelid")
    expected = decode_container(template)
    assert verify_container(template)["valid"] is True
    assert [len(slot) for slot in expected["slots"]] == [384] * 7
    keys = [generate_keyset(), generate_keyset()]
    data = build_payload(kind="message", message=INDEX["message"])
    encoded = encode_container(data, recipients=keys, signer=keys[0])
    assert len(decode_container(encoded)["aad"]) == len(expected["aad"]) == 2774
    for key in keys:
        payload, info = decrypt_container(encoded, keysets=[key])
        assert payload == data and info["recipient_keyset_uuid"] == key["uuid"]


def test_parts_reassemble_exact_bytes(tmp_path):
    source = VECTORS / "signed.kelid"
    manifest = split_file(source, tmp_path / "parts", part_size=257)
    assert len(json.loads(manifest.read_text(encoding="utf-8"))["parts"]) == 4
    assert join_file(manifest, tmp_path / "out.kelid").read_bytes() == source.read_bytes()


@pytest.mark.parametrize("case", INDEX["base42"])
def test_base42(case):
    raw = bytes.fromhex(case["hex"])
    assert bytes_to_persian(raw) == case["text"]
    assert persian_to_bytes(case["text"]) == raw


def test_reject_incompatible_frames():
    wrapped = (VECTORS / "signed.kelid").read_bytes()
    with pytest.raises(KelidFileError):
        unpack_file(wrapped, expected_type="PUBLIC_KEY")
    with pytest.raises(KelidFileError):
        unpack_file(wrapped[:11] + b"\x03" + wrapped[12:])
    raw = inner("signed.kelid")
    for invalid in (raw[:-1], raw + b"\x00", raw[:8] + b"\x03" + raw[9:]):
        with pytest.raises(ContainerError):
            decode_container(invalid)


def test_exact_wire_boundary():
    assert CHUNK_SIZE == 73_400_320
    # Size here means bytes supplied to the container after ZIP packaging.
    data = bytes(CHUNK_SIZE)
    raw = encode_container(data, password=INDEX["public_test_password"])
    assert raw[:9] == b"KELIDC01\x01"
    assert decrypt_container(raw, password=INDEX["public_test_password"])[0] == data
