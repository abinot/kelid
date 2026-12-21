import pytest

from kelid.container import (
    CHUNK_SIZE,
    ContainerError,
    build_payload,
    decode_container,
    decrypt_container,
    encode_container,
    unpack_payload,
    verify_container,
)
from kelid.crypto import generate_keyset, public_bundle, parse_public_bundle, fingerprint


def test_public_bundle_has_no_local_identity_material():
    keyset = generate_keyset()
    raw = public_bundle(keyset)
    assert "درخت".encode() not in raw
    assert 'یادداشت خصوصی'.encode() not in raw
    parsed = parse_public_bundle(raw)
    assert fingerprint(parsed) == fingerprint(keyset)


def test_password_container_round_trip_and_public_note():
    keyset = generate_keyset()
    payload = build_payload(kind="message", message="پیام محرمانه", private_notes=["پانوشت محرمانه"])
    raw = encode_container(
        payload,
        password="Correct horse battery staple! 2026",
        signer=keyset,
        public_note="این یادداشت عمومی است",
    )
    parsed = decode_container(raw)
    assert parsed["public_note"] == "این یادداشت عمومی است"
    assert verify_container(raw)["valid"] is True
    plaintext, info = decrypt_container(raw, password="Correct horse battery staple! 2026")
    unpacked = unpack_payload(plaintext)
    assert unpacked["message"] == "پیام محرمانه"
    assert unpacked["private_notes"] == ["پانوشت محرمانه"]
    assert info["signature"]["valid"] is True


def test_wrong_password_is_rejected():
    payload = build_payload(kind="message", message="secret")
    raw = encode_container(payload, password="Correct horse battery staple! 2026")
    try:
        decrypt_container(raw, password="a different password")
    except Exception:
        pass
    else:
        raise AssertionError("wrong password was accepted")


def test_recipient_container_round_trip_and_fixed_slots():
    receiver = generate_keyset()
    sender = generate_keyset()
    payload = build_payload(kind="message", message="برای گیرنده")
    raw = encode_container(payload, recipients=[receiver], signer=sender)
    parsed = decode_container(raw)
    assert len(parsed["slots"]) == 7
    # The reminder and UUID are local-only and absent from the outer container.
    assert "کوه".encode() not in raw
    assert receiver["uuid"].encode() not in raw
    plaintext, info = decrypt_container(raw, keysets=[receiver])
    assert unpack_payload(plaintext)["message"] == "برای گیرنده"
    assert info["signature"]["valid"] is True


def test_file_metadata_is_inside_ciphertext():
    sender = generate_keyset()
    original_name = "secret-project-report.txt"
    payload = build_payload(kind="file", items=[{
        "name": original_name,
        "mime": "text/plain",
        "data": b"classified text",
        "role": "primary",
    }], private_notes=["private footnote"])
    raw = encode_container(payload, password="Another independent password 2026", signer=sender)
    assert original_name.encode() not in raw
    assert b"text/plain" not in raw
    plaintext, _ = decrypt_container(raw, password="Another independent password 2026")
    result = unpack_payload(plaintext)
    assert result["files"][0]["name"] == original_name
    assert result["files"][0]["data"] == b"classified text"


def test_large_container_is_split_into_authenticated_70_mib_chunks():
    keyset = generate_keyset()
    plaintext = b"x" * (CHUNK_SIZE + 1)
    raw = encode_container(
        plaintext,
        password="Large independent container passphrase 2026!",
        signer=keyset,
    )

    parsed = decode_container(raw)
    assert parsed["version"] == 2
    assert parsed["chunk_size"] == CHUNK_SIZE
    assert [length for length, _ in parsed["chunks"]] == [CHUNK_SIZE, 1]
    assert verify_container(raw)["valid"] is True

    restored, info = decrypt_container(
        raw, password="Large independent container passphrase 2026!"
    )
    assert restored == plaintext
    assert info["signature"]["valid"] is True

    # A damaged chunk invalidates both the whole-file signature and its AEAD tag.
    damaged = bytearray(raw)
    damaged[len(parsed["aad"]) + 4] ^= 1
    assert verify_container(bytes(damaged))["valid"] is False
    with pytest.raises(ContainerError):
        decrypt_container(
            bytes(damaged), password="Large independent container passphrase 2026!"
        )
