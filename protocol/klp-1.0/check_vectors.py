"""بررسی نمونه‌های ثابت KLP بدون فراخوانی کلید. فقط برای داده‌های آزمایشی همراه."""

import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VECTORS = Path(__file__).resolve().parent / "vectors"
TYPES = {
    "ENCRYPTED_CONTAINER": "بستهٔ_رمزشده",
    "PUBLIC_KEY": "کلید_عمومی",
    "KEY_STATEMENT": "بیانیهٔ_گذار_کلید",
}


def check(condition, field):
    if not condition:
        raise ValueError(f"نمونهٔ ناسازگار در بخش {field}")


def b64(value):
    return base64.b64decode(value, validate=True)


def fingerprint(data):
    digest = hashlib.sha256(data).hexdigest().upper()
    return " ".join(digest[i:i + 4] for i in range(0, 64, 4))


def read_fixture(name, expected):
    data = (VECTORS / name).read_bytes()
    check(len(data) == expected["bytes"], name)
    check(hashlib.sha256(data).hexdigest() == expected["sha256"], name)
    if name == "signed.asc":
        lines = data.splitlines()
        check(lines[0] == b"-----BEGIN KELID MESSAGE-----", "armor.begin")
        check(lines[-1] == b"-----END KELID MESSAGE-----", "armor.end")
        return b64(b"".join(lines[1:-1]))
    check(data[:12] == b"KELID-FILE\0\x02", "magic")
    offset = 16 + int.from_bytes(data[12:16], "big")
    check(offset == expected["offset"] and 16 < offset <= 16400, "offset")
    header = json.loads(data[16:offset].decode())["faradade"]
    check(header["شناسه"] == "KELID-FILE" and header["نسخه"] == 2, "version")
    check(header["گونه"] == TYPES[expected["type"]], "type")
    return data[offset:]


def verify_transition(statement, keys):
    body = json.loads(statement)
    check(body["format"] == "KELID-KEY-TRANSITION" and body["version"] == 2, "transition")
    check(body["new_generation"] == body["old_generation"] + 1, "generation")
    for prefix, key in keys.items():
        for field in ("rsa_public", "ed25519_public", "suite"):
            check(body[f"{prefix}_{field}"] == key[field], field)
    proof = b64(body.pop("new_key_possession"))
    authorization = b64(body.pop("old_key_authorization"))
    canonical = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(b"KELID-KEY-TRANSITION-v2" + canonical).digest()
    new = Ed25519PublicKey.from_public_bytes(b64(keys["new"]["ed25519_public"]))
    old = Ed25519PublicKey.from_public_bytes(b64(keys["old"]["ed25519_public"]))
    new.verify(proof, b"KELID-NEW-KEY-POSSESSION-v2" + digest)
    old.verify(authorization, b"KELID-OLD-KEY-AUTHORIZATION-v2" + digest + proof)


def verify_container(name, data, index, signing_key):
    """Check only the three known v1 fixtures. Never extract to disk."""
    expected = index["files"][name]
    recipients = name == "recipients.kelid"
    signed = name != "binary.kelid"
    check(data[:11] == b"KELIDC01\x01" + bytes([recipients, signed]), "v1")
    salt, nonce = data[11:27], data[27:39]
    note_end = 43 + int.from_bytes(data[39:43], "big")
    note = index["public_note"] if name == "signed.kelid" else ""
    check(data[43:note_end].decode() == note, "note")
    slots = data[note_end]
    check(slots == (7 if recipients else 0), "slots")
    pos = note_end + 1 + slots * 384
    length = int.from_bytes(data[pos:pos + 2], "big")
    check(length == (32 if signed else 0), "sender.length")
    pos += 2
    sender = data[pos:pos + length]
    pos += length
    size = int.from_bytes(data[pos:pos + 8], "big")
    pos += 8
    check(pos == expected["aad_bytes"] and size == expected["cipher_bytes"], "lengths")
    end = pos + size
    check(data[end:end + 2] == (64 if signed else 0).to_bytes(2, "big"), "signature.length")
    check(len(data) == end + 2 + (64 if signed else 0), "end")
    if signed:
        check(sender == signing_key, "sender")
        check(fingerprint(b"KELID-SIGNER-v1" + sender) == expected["signer"], "signer")
        Ed25519PublicKey.from_public_bytes(sender).verify(data[end + 2:], data[:end + 2])
    if recipients:
        return  # The disposable recipient's private key is deliberately absent.
    key = hash_secret_raw(index["public_test_password"].encode(), salt,
                          time_cost=3, memory_cost=65536, parallelism=1,
                          hash_len=32, type=Type.ID, version=19)
    payload = AESGCM(key).decrypt(nonce, data[pos:end], data[:pos])
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        check(sum(item.file_size for item in archive.infolist()) < 16384, "fixture.size")
        manifest = json.loads(archive.read("manifest.json"))
        check(manifest["format"] == "KELID-PAYLOAD" and manifest["version"] == 1, "payload")
        if name == "signed.kelid":
            check(manifest["kind"] == "message" and not manifest["items"], "message.kind")
            check(manifest["message"] == index["message"], "message")
        else:
            item, = manifest["items"]
            check(manifest["kind"] == "file" and item["name"] == index["binary_name"], "file")
            check(item["internal"] == "data/0000.bin", "internal")
            content = archive.read(item["internal"])
            check(content.hex() == index["binary_hex"] and len(content) == item["size"], "bytes")
            check(hashlib.sha256(content).hexdigest() == item["sha256"], "file.sha256")


def main():
    index = json.loads((VECTORS / "index.json").read_text(encoding="utf-8"))
    names = ("signed.asc", "signed.kelid", "binary.kelid", "recipients.kelid",
             "old-public.kelid", "new-public.kelid", "transition.kelid")
    check(set(index["files"]) == set(names), "index")
    fixtures = {name: read_fixture(name, index["files"][name]) for name in names}
    check(fixtures["signed.asc"] == fixtures["signed.kelid"], "armor")
    keys = {}
    for prefix in ("old", "new"):
        name = f"{prefix}-public.kelid"
        key = keys[prefix] = json.loads(fixtures[name])
        check(key["format"] == "KELID-PUBLIC-KEY" and key["version"] == 1, "public")
        identity = fingerprint(b"KELID-FINGERPRINT-v1" + b64(key["rsa_public"]) + b64(key["ed25519_public"]))
        check(identity == index["files"][name]["identity"], "identity")
    verify_transition(fixtures["transition.kelid"], keys)
    for name in ("signed.kelid", "binary.kelid", "recipients.kelid"):
        verify_container(name, fixtures[name], index, b64(keys["old"]["ed25519_public"]))
    print("KLP draft.1 | 7/7 | OK")


if __name__ == "__main__":
    main()
