"""Versioned .kelid envelope format and encrypted payload packaging.

The outer header intentionally reveals only format/version, encryption mode,
a user-authored public note (when supplied), the fixed-size recipient stanza
area, and an optional sender Ed25519 public key for signature verification.
File names, MIME types, sizes, hashes, folder paths, private notes and message
text stay inside the authenticated ciphertext.
"""

from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import secrets
import struct
import zipfile
import zlib
from pathlib import PurePosixPath
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from kelid.crypto import (
    b64d,
    decrypt_aead,
    derive_password_key,
    encrypt_aead,
    load_ed_private,
    load_ed_public,
    load_rsa_public,
    sign,
    unwrap_content_key,
    wrap_content_key,
)
from kelid.persian_encoder import decode_persian_text, encode_persian_text

MAGIC = b"KELIDC01"
FORMAT_VERSION = 1
MODE_PASSWORD = 0
MODE_RECIPIENTS = 1
FLAG_SIGNATURE = 0x01
MAX_PUBLIC_NOTE = 4096
# V2 containers authenticate their contents in independent bounded chunks.
# The 4 GiB ceiling keeps size fields bounded while avoiding the old 256 MiB
# product limit. Callers should still avoid materializing very large payloads.
MAX_CONTAINER_SIZE = 4 * 1024 * 1024 * 1024
CHUNK_SIZE = 70 * 1024 * 1024
_CHUNK_NONCE_PREFIX_SIZE = 8
MAX_FILES = 256
MAX_RECIPIENTS = 7
RSA_CIPHERTEXT_SIZE = 384  # fixed RSA-3072 stanza size, including decoy slots


class ContainerError(ValueError):
    pass


def _read_exact(data: bytes, pos: int, length: int, label: str) -> tuple[bytes, int]:
    if length < 0 or pos + length > len(data):
        raise ContainerError(f"ساختار بسته ناقص است: {label}")
    return data[pos : pos + length], pos + length


def encode_container(
    plaintext: bytes,
    *,
    recipients: list[dict[str, Any]] | None = None,
    password: str | None = None,
    signer: dict[str, Any] | None = None,
    public_note: str = "",
) -> bytes:
    """Encrypt data for a password or up to seven public-key recipients.

    Recipient containers always have seven equal-size RSA-OAEP slots. Unused
    slots contain random decoys, so the file does not reveal the recipient
    count. Recipient IDs, labels, UUIDs and names are never serialized.
    """
    recipients = recipients or []
    if len(plaintext) > MAX_CONTAINER_SIZE:
        raise ContainerError("محتوای بسته از سقف ۴ GiB بزرگ‌تر است.")
    if bool(password) == bool(recipients):
        raise ContainerError("دقیقاً یکی از گذرواژه یا فهرست گیرندگان باید انتخاب شود.")
    if len(recipients) > MAX_RECIPIENTS:
        raise ContainerError("حداکثر ۷ گیرنده پشتیبانی می‌شود.")
    note_bytes = public_note.encode("utf-8")
    if len(note_bytes) > MAX_PUBLIC_NOTE:
        raise ContainerError("یادداشت عمومی نباید بیشتر از ۴۰۹۶ بایت باشد.")
    if "\x00" in public_note:
        raise ContainerError("یادداشت عمومی نویسهٔ نامعتبر دارد.")

    if len(plaintext) > CHUNK_SIZE:
        return _encode_chunked_container(
            plaintext, recipients=recipients, password=password, signer=signer,
            public_note=public_note,
        )

    mode = MODE_PASSWORD if password else MODE_RECIPIENTS
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    content_key = secrets.token_bytes(32) if recipients else derive_password_key(password or "", salt)

    slots: list[bytes] = []
    if recipients:
        for recipient in recipients:
            public = load_rsa_public(recipient)
            if public.key_size != 3072:
                raise ContainerError("در این نسخه فقط RSA-3072 برای گیرندگان پشتیبانی می‌شود.")
            wrapped = wrap_content_key(public, content_key)
            if len(wrapped) != RSA_CIPHERTEXT_SIZE:
                raise ContainerError("اندازهٔ بند RSA با قالب فعلی سازگار نیست.")
            slots.append(wrapped)
        while len(slots) < MAX_RECIPIENTS:
            slots.append(secrets.token_bytes(RSA_CIPHERTEXT_SIZE))
        secrets.SystemRandom().shuffle(slots)

    signer_public = b""
    if signer is not None:
        signer_public = b64d(signer["ed25519_public"])
        if len(signer_public) != 32:
            raise ContainerError("کلید عمومی امضای فرستنده نامعتبر است.")
    flags = FLAG_SIGNATURE if signer is not None else 0

    header = bytearray()
    header += MAGIC
    header += bytes([FORMAT_VERSION, mode, flags])
    header += salt + nonce
    header += struct.pack(">I", len(note_bytes)) + note_bytes
    header += bytes([MAX_RECIPIENTS if recipients else 0])
    for slot in slots:
        header += slot
    header += struct.pack(">H", len(signer_public)) + signer_public
    cipher_len = len(plaintext) + 16
    header += struct.pack(">Q", cipher_len)
    aad = bytes(header)
    ciphertext = encrypt_aead(content_key, nonce, plaintext, aad)
    signed_prefix = b"".join((aad, ciphertext, struct.pack(">H", 64 if signer is not None else 0)))
    del ciphertext
    signature = sign(load_ed_private(signer), signed_prefix) if signer is not None else b""
    return signed_prefix + signature


def _encode_chunked_container(
    plaintext: bytes,
    *,
    recipients: list[dict[str, Any]],
    password: str | None,
    signer: dict[str, Any] | None,
    public_note: str,
) -> bytes:
    """Encode a V2 container with independently authenticated 70 MiB chunks."""
    mode = MODE_PASSWORD if password else MODE_RECIPIENTS
    salt = secrets.token_bytes(16)
    nonce_prefix = secrets.token_bytes(_CHUNK_NONCE_PREFIX_SIZE)
    content_key = secrets.token_bytes(32) if recipients else derive_password_key(password or "", salt)
    slots: list[bytes] = []
    if recipients:
        for recipient in recipients:
            public = load_rsa_public(recipient)
            if public.key_size != 3072:
                raise ContainerError("در این نسخه فقط RSA-3072 برای گیرندگان پشتیبانی می‌شود.")
            wrapped = wrap_content_key(public, content_key)
            if len(wrapped) != RSA_CIPHERTEXT_SIZE:
                raise ContainerError("اندازهٔ بند RSA با قالب فعلی سازگار نیست.")
            slots.append(wrapped)
        while len(slots) < MAX_RECIPIENTS:
            slots.append(secrets.token_bytes(RSA_CIPHERTEXT_SIZE))
        secrets.SystemRandom().shuffle(slots)

    signer_public = b""
    if signer is not None:
        signer_public = b64d(signer["ed25519_public"])
        if len(signer_public) != 32:
            raise ContainerError("کلید عمومی امضای فرستنده نامعتبر است.")
    flags = FLAG_SIGNATURE if signer is not None else 0
    note_bytes = public_note.encode("utf-8")
    chunk_count = (len(plaintext) + CHUNK_SIZE - 1) // CHUNK_SIZE

    header = bytearray(MAGIC)
    header += bytes([2, mode, flags])
    header += salt + nonce_prefix
    header += struct.pack(">I", len(note_bytes)) + note_bytes
    header += bytes([MAX_RECIPIENTS if recipients else 0])
    for slot in slots:
        header += slot
    header += struct.pack(">H", len(signer_public)) + signer_public
    header += struct.pack(">QII", len(plaintext), CHUNK_SIZE, chunk_count)
    aad = bytes(header)

    overhead = len(aad) + chunk_count * 20 + 2 + (64 if signer is not None else 0)
    if len(plaintext) + overhead > MAX_CONTAINER_SIZE:
        raise ContainerError("اندازهٔ نهایی بسته از سقف ۴ GiB بیشتر است.")
    output = bytearray(aad)
    aes = AESGCM(content_key)
    for index, offset in enumerate(range(0, len(plaintext), CHUNK_SIZE)):
        chunk = plaintext[offset : offset + CHUNK_SIZE]
        index_raw = struct.pack(">I", index)
        length_raw = struct.pack(">I", len(chunk))
        nonce = nonce_prefix + index_raw
        chunk_aad = aad + b"KELID-CHUNK-v2" + index_raw + length_raw
        ciphertext = aes.encrypt(nonce, chunk, chunk_aad)
        output.extend(length_raw)
        output.extend(ciphertext)
        del chunk, ciphertext

    if signer is not None:
        digest = hashlib.sha256(output).digest()
        signature = sign(load_ed_private(signer), b"KELID-CONTAINER-SIGNATURE-v2" + digest)
    else:
        signature = b""
    output += struct.pack(">H", len(signature)) + signature
    return bytes(output)


def decode_container(raw: bytes, *, views: bool = False) -> dict[str, Any]:
    if len(raw) > MAX_CONTAINER_SIZE:
        raise ContainerError("بسته از سقف اندازهٔ نسخهٔ فعلی بزرگ‌تر است.")
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ContainerError("بسته باید دادهٔ باینری باشد.")
    if not isinstance(raw, bytes):
        raw = bytes(raw)
    source = memoryview(raw) if views else raw
    if len(raw) < 8 + 3 + 16 + 8 + 4 + 1 + 2 + 8 + 16 + 2:
        raise ContainerError("فایل کوتاه‌تر از قالب اَبینوت کلید است.")
    if raw[:8] != MAGIC:
        raise ContainerError("این فایل یک بستهٔ اَبینوت کلید نیست.")
    pos = 8
    version, mode, flags = raw[pos], raw[pos + 1], raw[pos + 2]
    pos += 3
    if version not in (1, 2):
        raise ContainerError(f"نسخهٔ قالب پشتیبانی نمی‌شود: {version}")
    if mode not in (MODE_PASSWORD, MODE_RECIPIENTS):
        raise ContainerError("حالت رمزنگاری ناشناخته است.")
    if flags & ~FLAG_SIGNATURE:
        raise ContainerError("پرچم ناشناخته در هدر بسته وجود دارد.")
    salt, pos = _read_exact(raw, pos, 16, "salt")
    nonce_size = 12 if version == 1 else _CHUNK_NONCE_PREFIX_SIZE
    nonce, pos = _read_exact(raw, pos, nonce_size, "nonce")
    note_len_raw, pos = _read_exact(raw, pos, 4, "public note length")
    note_len = struct.unpack(">I", note_len_raw)[0]
    if note_len > MAX_PUBLIC_NOTE:
        raise ContainerError("اندازهٔ یادداشت عمومی غیرمجاز است.")
    note_raw, pos = _read_exact(raw, pos, note_len, "public note")
    try:
        public_note = note_raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ContainerError("یادداشت عمومی UTF-8 معتبر نیست.") from exc
    slot_count_raw, pos = _read_exact(raw, pos, 1, "slot count")
    slot_count = slot_count_raw[0]
    slots: list[bytes] = []
    if mode == MODE_RECIPIENTS:
        if slot_count != MAX_RECIPIENTS:
            raise ContainerError("قالب بندهای گیرنده معتبر نیست.")
        for _ in range(slot_count):
            slot, pos = _read_exact(raw, pos, RSA_CIPHERTEXT_SIZE, "recipient slot")
            slots.append(slot)
    elif slot_count != 0:
        raise ContainerError("بستهٔ گذرواژه‌ای نباید بند گیرنده داشته باشد.")
    sender_len_raw, pos = _read_exact(raw, pos, 2, "sender key length")
    sender_len = struct.unpack(">H", sender_len_raw)[0]
    sender_public, pos = _read_exact(raw, pos, sender_len, "sender public key")
    if flags & FLAG_SIGNATURE:
        if sender_len != 32:
            raise ContainerError("کلید عمومی امضاکننده معتبر نیست.")
    elif sender_len != 0:
        raise ContainerError("کلید فرستنده بدون پرچم امضا مجاز نیست.")
    chunks: list[tuple[int, bytes | memoryview]] = []
    chunk_size = None
    plaintext_size = None
    if version == 1:
        cipher_len_raw, pos = _read_exact(raw, pos, 8, "ciphertext length")
        cipher_len = struct.unpack(">Q", cipher_len_raw)[0]
        if cipher_len < 16 or cipher_len > MAX_CONTAINER_SIZE or pos + cipher_len + 2 > len(raw):
            raise ContainerError("طول دادهٔ رمز‌شده نامعتبر است.")
        aad = raw[:pos]
        ciphertext = source[pos:pos + cipher_len]
        pos += cipher_len
    else:
        descriptor, pos = _read_exact(raw, pos, 16, "chunk descriptor")
        plaintext_size, chunk_size, chunk_count = struct.unpack(">QII", descriptor)
        if (plaintext_size <= CHUNK_SIZE or plaintext_size > MAX_CONTAINER_SIZE
                or chunk_size != CHUNK_SIZE
                or chunk_count != (plaintext_size + chunk_size - 1) // chunk_size):
            raise ContainerError("اندازه یا شمار بخش‌های بسته معتبر نیست.")
        if chunk_count > (MAX_CONTAINER_SIZE // CHUNK_SIZE) + 1:
            raise ContainerError("شمار بخش‌های بسته از سقف مجاز بیشتر است.")
        aad = raw[:pos]
        ciphertext = b""
        for index in range(chunk_count):
            length_raw, pos = _read_exact(raw, pos, 4, "chunk length")
            plain_len = struct.unpack(">I", length_raw)[0]
            expected_len = min(chunk_size, plaintext_size - index * chunk_size)
            if plain_len != expected_len or plain_len <= 0:
                raise ContainerError("اندازهٔ یکی از بخش‌های رمز‌شده معتبر نیست.")
            end = pos + plain_len + 16
            if end > len(raw):
                raise ContainerError("بخش رمز‌شده ناقص است.")
            chunk_ciphertext = source[pos:end]
            pos = end
            chunks.append((plain_len, chunk_ciphertext))
        signed_digest = hashlib.sha256(memoryview(raw)[:pos]).digest()
    sig_len_raw, pos = _read_exact(raw, pos, 2, "signature length")
    sig_len = struct.unpack(">H", sig_len_raw)[0]
    signature, pos = _read_exact(raw, pos, sig_len, "signature")
    if pos != len(raw):
        raise ContainerError("دادهٔ اضافی پس از پایان بسته وجود دارد.")
    signed_prefix = raw[: pos - sig_len] if version == 1 else b""
    signed = bool(flags & FLAG_SIGNATURE)
    if signed and sig_len != 64:
        raise ContainerError("طول امضا معتبر نیست.")
    if not signed and sig_len != 0:
        raise ContainerError("امضای بدون پرچم در بسته وجود دارد.")
    return {
        "mode": mode,
        "version": version,
        "flags": flags,
        "salt": salt,
        "nonce": nonce,
        "public_note": public_note,
        "slots": slots,
        "sender_public": sender_public,
        "ciphertext": ciphertext,
        "chunks": chunks,
        "chunk_size": chunk_size,
        "plaintext_size": plaintext_size,
        "signed_digest": signed_digest if version == 2 else None,
        "aad": aad,
        "signed_prefix": signed_prefix,
        "signature": signature,
        "signed": signed,
        "file_size": len(raw),
    }


def verify_container(raw: bytes) -> dict[str, Any]:
    parsed = decode_container(raw, views=True)
    return verify_parsed_container(parsed)


def verify_parsed_container(parsed: dict[str, Any]) -> dict[str, Any]:
    if not parsed["signed"]:
        return {"signed": False, "valid": None, "fingerprint": None}
    try:
        public = load_ed_public(parsed["sender_public"])
        signed_data = (
            b"KELID-CONTAINER-SIGNATURE-v2" + parsed["signed_digest"]
            if parsed["version"] == 2 else parsed["signed_prefix"]
        )
        public.verify(parsed["signature"], signed_data)
        fp = hashlib.sha256(b"KELID-SIGNER-v1" + parsed["sender_public"]).hexdigest().upper()
        return {"signed": True, "valid": True, "fingerprint": " ".join(fp[i:i+4] for i in range(0, len(fp), 4))}
    except Exception:
        return {"signed": True, "valid": False, "fingerprint": None}


def decrypt_container(
    raw: bytes,
    *,
    password: str | None = None,
    keysets: list[dict[str, Any]] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    parsed = decode_container(raw, views=True)
    signature_info = verify_parsed_container(parsed)
    if signature_info["signed"] and not signature_info["valid"]:
        raise ContainerError("امضای دیجیتال معتبر نیست؛ محتوا باز نمی‌شود.")
    if parsed["mode"] == MODE_PASSWORD:
        if password is None:
            raise ContainerError("برای باز کردن این بسته گذرواژه لازم است.")
        content_key = derive_password_key(password, parsed["salt"])
    else:
        if not keysets:
            raise ContainerError("برای باز کردن این بسته، Vault حاوی کلید خصوصی گیرنده را باز کنید.")
        content_key = None
        matched_keyset = None
        for keyset in keysets:
            try:
                from kelid.crypto import load_rsa_private

                private = load_rsa_private(keyset)
            except Exception:
                continue
            for slot in parsed["slots"]:
                try:
                    candidate = unwrap_content_key(private, slot)
                    if len(candidate) == 32:
                        content_key = candidate
                        matched_keyset = keyset.get("uuid")
                        break
                except Exception:
                    continue
            if content_key is not None:
                break
        if content_key is None:
            raise ContainerError("هیچ‌یک از کلیدهای خصوصی این Vault گیرندهٔ این بسته نیستند.")
    try:
        if parsed["version"] == 1:
            plaintext = decrypt_aead(content_key, parsed["nonce"], parsed["ciphertext"], parsed["aad"])
        else:
            aes = AESGCM(content_key)
            output = bytearray()
            for index, (plain_len, ciphertext) in enumerate(parsed["chunks"]):
                index_raw = struct.pack(">I", index)
                length_raw = struct.pack(">I", plain_len)
                nonce = parsed["nonce"] + index_raw
                aad = parsed["aad"] + b"KELID-CHUNK-v2" + index_raw + length_raw
                output += aes.decrypt(nonce, ciphertext, aad)
            if len(output) != parsed["plaintext_size"]:
                raise ContainerError("اندازهٔ محتوای گشوده‌شده با سرآیند برابر نیست.")
            plaintext = bytes(output)
    except Exception as exc:
        raise ContainerError("رمزگشایی ناموفق بود؛ گذرواژه نادرست است یا داده دست‌کاری شده.") from exc
    return plaintext, {
        "public_note": parsed["public_note"],
        "signature": signature_info,
        "mode": "password" if parsed["mode"] == MODE_PASSWORD else "recipients",
        "recipient_keyset_uuid": matched_keyset if parsed["mode"] == MODE_RECIPIENTS else None,
    }


def armor_message(raw: bytes) -> str:
    import base64

    encoded = base64.b64encode(raw).decode("ascii")
    lines = [encoded[i : i + 72] for i in range(0, len(encoded), 72)]
    return "-----BEGIN KELID MESSAGE-----\n" + "\n".join(lines) + "\n-----END KELID MESSAGE-----"


def unarmor_message(text: str) -> bytes:
    import base64

    cleaned = text.strip()
    begin, end = "-----BEGIN KELID MESSAGE-----", "-----END KELID MESSAGE-----"
    if not cleaned.startswith(begin) or not cleaned.endswith(end):
        raise ContainerError("متن ورودی قاب پیام اَبینوت کلید را ندارد.")
    body = cleaned[len(begin) : -len(end)].strip()
    try:
        return base64.b64decode("".join(body.split()), validate=True)
    except Exception as exc:
        raise ContainerError("بدنهٔ پیام کدگذاری معتبر ندارد.") from exc


def build_payload(
    *,
    kind: str,
    items: list[dict[str, Any]] | None = None,
    message: str = "",
    private_notes: list[str] | None = None,
) -> bytes:
    """Build an encrypted ZIP payload with all names and metadata inside."""
    if kind not in {"file", "message"}:
        raise ContainerError("نوع داده ناشناخته است.")
    items = [] if items is None else items
    private_notes = [] if private_notes is None else private_notes
    if not isinstance(items, list) or not isinstance(private_notes, list):
        raise ContainerError("ساختار فهرست فایل‌ها یا پانوشت‌ها معتبر نیست.")
    if len(private_notes) > 64 or any(not isinstance(note, str) for note in private_notes):
        raise ContainerError("حداکثر ۶۴ پانوشت متنی پشتیبانی می‌شود.")
    try:
        private_notes = [decode_persian_text(encode_persian_text(note)) for note in private_notes]
    except (TypeError, UnicodeError) as exc:
        raise ContainerError("پانوشت خصوصی کدگذاری UTF-8 معتبر ندارد.") from exc
    if sum(len(note.encode("utf-8")) for note in private_notes) > 1024 * 1024:
        raise ContainerError("حجم مجموع پانوشت‌ها از ۱ MiB بیشتر است.")
    if kind == "message" and (not isinstance(message, str) or not message.strip()):
        raise ContainerError("متن پیام خالی یا نامعتبر است.")
    if kind == "message":
        try:
            message = decode_persian_text(encode_persian_text(message))
        except (TypeError, UnicodeError) as exc:
            raise ContainerError("متن پیام کدگذاری UTF-8 معتبر ندارد.") from exc
    if kind == "file" and message:
        raise ContainerError("بستهٔ فایل نباید فیلد متن پیام داشته باشد.")
    if kind == "message" and items:
        raise ContainerError("بستهٔ پیام نباید فایل پیوست داشته باشد؛ فایل‌ها را در بستهٔ فایل قرار دهید.")
    if any(not isinstance(item, dict) for item in items):
        raise ContainerError("اطلاعات فایل معتبر نیست.")
    if len(items) > MAX_FILES:
        raise ContainerError(f"حداکثر {MAX_FILES} فایل در هر بسته مجاز است.")
    if kind == "file" and not items:
        raise ContainerError("حداقل یک فایل برای رمزنگاری انتخاب کنید.")
    if any(not isinstance(item.get("data"), (bytes, bytearray)) for item in items):
        raise ContainerError("دادهٔ فایل نامعتبر است.")
    total = sum(len(item["data"]) for item in items)
    if total > MAX_CONTAINER_SIZE - (2 * 1024 * 1024):
        raise ContainerError("مجموع فایل‌ها از سقف ۴ GiB بیشتر است.")

    manifest: dict[str, Any] = {
        "format": "KELID-PAYLOAD",
        "version": 1,
        "kind": kind,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "message": message if kind == "message" else None,
        "private_notes": private_notes,
        "items": [],
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for index, item in enumerate(items):
            name = str(item.get("name", "file"))
            safe = PurePosixPath(name.replace("\\", "/"))
            if (not name or len(name.encode("utf-8")) > 4096 or not safe.parts or safe.is_absolute()
                    or any(part in {"", ".", ".."} or ":" in part or "\x00" in part for part in safe.parts)):
                raise ContainerError("مسیر فایل نامعتبر است.")
            normalized_name = safe.as_posix()
            if any(row["name"] == normalized_name for row in manifest["items"]):
                raise ContainerError("نام فایل‌های داخل بسته تکراری است.")
            data = bytes(item.get("data", b""))
            internal = f"data/{index:04d}.bin"
            mime = str(item.get("mime") or mimetypes.guess_type(name)[0] or "application/octet-stream")
            if len(mime) > 255 or any(ord(char) < 32 for char in mime):
                raise ContainerError("نوع محتوای فایل معتبر نیست.")
            role = str(item.get("role", "file"))
            if role not in ("primary", "attachment", "file"):
                raise ContainerError("نقش فایل در بسته معتبر نیست.")
            archive.writestr(internal, data)
            manifest["items"].append({
                "internal": internal,
                "name": normalized_name,
                "mime": mime,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "role": role,
                "modified": int(item.get("modified", 0) or 0),
            })
        faradadeh = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if total + len(faradadeh) > MAX_CONTAINER_SIZE:
            raise ContainerError("حجم فایل‌ها و فراداده از سقف مجاز بیشتر است.")
        archive.writestr("manifest.json", faradadeh)
    return output.getvalue()


def unpack_payload(raw: bytes, *, max_size: int = MAX_CONTAINER_SIZE) -> dict[str, Any]:
    """Validate and unpack authenticated data; return filenames only after decryption."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]
            if ("manifest.json" not in names or len(names) > MAX_FILES + 1
                    or len(names) != len(set(names))):
                raise ContainerError("ساختار محتوای رمز‌شده معتبر نیست.")
            if sum(item.file_size for item in infos) > max_size:
                raise ContainerError("حجم دادهٔ بازشده از سقف مجاز بیشتر است.")
            if any(info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                   or info.flag_bits & 1 for info in infos):
                raise ContainerError("روش ذخیره‌سازی پروندهٔ داخلی پشتیبانی نمی‌شود.")
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            if not isinstance(manifest, dict):
                raise ContainerError("ساختار manifest داخلی معتبر نیست.")
            if manifest.get("format") != "KELID-PAYLOAD" or type(manifest.get("version")) is not int or manifest.get("version") != 1:
                raise ContainerError("نسخهٔ محتوای رمز‌شده پشتیبانی نمی‌شود.")
            if manifest.get("kind") not in ("file", "message"):
                raise ContainerError("نوع محتوای رمز‌شده معتبر نیست.")
            entries = manifest.get("items", [])
            notes = manifest.get("private_notes", [])
            if not isinstance(entries, list) or len(entries) > MAX_FILES:
                raise ContainerError("فهرست فایل‌های داخلی معتبر نیست.")
            if (not isinstance(notes, list) or len(notes) > 64
                    or any(not isinstance(note, str) for note in notes)):
                raise ContainerError("پانوشت‌های خصوصی معتبر نیستند.")
            try:
                notes = [decode_persian_text(encode_persian_text(note)) for note in notes]
            except (TypeError, UnicodeError) as exc:
                raise ContainerError("پانوشت‌های خصوصی کدگذاری UTF-8 معتبر ندارند.") from exc
            if sum(len(encode_persian_text(note)) for note in notes) > 1024 * 1024:
                raise ContainerError("پانوشت‌های خصوصی بیش از اندازه بزرگ هستند.")
            message = manifest.get("message")
            if manifest["kind"] == "message" and (not isinstance(message, str) or not message.strip() or entries):
                raise ContainerError("متن پیام داخلی معتبر نیست.")
            if manifest["kind"] == "message":
                try:
                    message = decode_persian_text(encode_persian_text(message))
                except (TypeError, UnicodeError) as exc:
                    raise ContainerError("متن پیام داخلی کدگذاری UTF-8 معتبر ندارد.") from exc
            if manifest["kind"] == "file" and (not entries or message not in (None, "")):
                raise ContainerError("فهرست فایل‌های داخلی معتبر نیست.")
            files = []
            seen_internal = set()
            seen_names = set()
            for index, entry in enumerate(entries):
                if not isinstance(entry, dict):
                    raise ContainerError("فرادادهٔ فایل معتبر نیست.")
                internal = entry.get("internal", "")
                if not isinstance(internal, str):
                    raise ContainerError("مسیر داخلی فایل معتبر نیست.")
                path = PurePosixPath(internal)
                expected_internal = f"data/{index:04d}.bin"
                if (internal != expected_internal or path.is_absolute()
                        or any(part in {"", ".", ".."} for part in path.parts)
                        or internal in seen_internal):
                    raise ContainerError("مسیر داخلی فایل نامعتبر است.")
                seen_internal.add(internal)
                expected_size = entry.get("size", -1)
                if not isinstance(expected_size, int) or isinstance(expected_size, bool) or expected_size < 0 or archive.getinfo(internal).file_size != expected_size:
                    raise ContainerError("اندازهٔ فایل با فراداده تطبیق ندارد.")
                data = archive.read(internal)
                expected_hash = entry.get("sha256")
                if not isinstance(expected_hash, str) or len(expected_hash) != 64 or hashlib.sha256(data).hexdigest() != expected_hash:
                    raise ContainerError("هش فایل با فراداده تطبیق ندارد.")
                original_value = entry.get("name")
                if not isinstance(original_value, str):
                    raise ContainerError("نام فایل اصلی نامعتبر است.")
                original = PurePosixPath(original_value.replace("\\", "/"))
                if (len(original_value.encode("utf-8")) > 4096 or not original.parts or original.is_absolute()
                        or any(part in {"", ".", ".."} or ":" in part or "\x00" in part for part in original.parts)):
                    raise ContainerError("نام فایل اصلی نامعتبر است.")
                original_name = original.as_posix()
                mime = entry.get("mime", "application/octet-stream")
                role = entry.get("role", "file")
                modified = entry.get("modified", 0)
                if not isinstance(mime, str) or len(mime) > 255 or any(ord(char) < 32 for char in mime):
                    raise ContainerError("نوع محتوای فایل رمزگشایی‌شده معتبر نیست.")
                if role not in ("primary", "attachment", "file") or not isinstance(modified, int) or isinstance(modified, bool):
                    raise ContainerError("فرادادهٔ فایل معتبر نیست.")
                if original_name in seen_names:
                    raise ContainerError("نام فایل‌های بازیابی‌شده تکراری است.")
                seen_names.add(original_name)
                files.append({
                    "name": original_name,
                    "mime": mime,
                    "size": len(data),
                    "sha256": entry["sha256"],
                    "role": role,
                    "modified": modified,
                    "data": data,
                })
            if set(names) != {"manifest.json", *seen_internal}:
                raise ContainerError("بسته شامل دادهٔ ناشناخته است.")
            return {
                "kind": manifest.get("kind"),
                "message": message,
                "private_notes": notes,
                "created_at": manifest.get("created_at"),
                "files": files,
            }
    except ContainerError:
        raise
    except (zipfile.BadZipFile, zlib.error, KeyError, json.JSONDecodeError, UnicodeError, OSError, EOFError, RecursionError) as exc:
        raise ContainerError("محتوای داخلی پس از رمزگشایی معتبر نیست.") from exc
