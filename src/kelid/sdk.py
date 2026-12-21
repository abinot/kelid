"""In-memory KLP messages and files for clients without a Kelid vault or server."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from kelid import klp
from kelid.container import (
    MAX_CONTAINER_SIZE,
    MAX_FILES,
    MAX_RECIPIENTS,
    armor_message,
    build_payload,
    decode_container,
    decrypt_container,
    encode_container,
    unpack_payload,
    verify_container,
)
from kelid.crypto import (
    b64d,
    decrypt_small_blob,
    fingerprint,
    parse_public_bundle,
    public_bundle,
    validate_private_keyset,
)
from kelid.fileformat import pack_file, unpack_file
from kelid.passwords import validate_password

__all__ = [
    "Decrypted", "File", "PrivateKey", "decrypt", "encrypt_files", "encrypt_message",
    "identity_fingerprint", "inspect", "to_armor", "verify_key_transition",
]

verify_key_transition = klp.verify_key_transition


@dataclass(frozen=True, slots=True, repr=False)
class File:
    """Verified file bytes and their metadata. No automatic filesystem extraction."""

    name: str
    data: bytes
    size: int
    sha256: str
    mime: str
    role: str
    modified: int


@dataclass(frozen=True, slots=True, repr=False)
class Decrypted:
    """A verified payload. An absent signer fingerprint denotes an unsigned packet."""

    kind: Literal["message", "file"]
    mode: Literal["password", "recipients"]
    message: str | None
    files: tuple[File, ...]
    private_notes: tuple[str, ...]
    public_note: str
    signer_fingerprint: str | None


class PrivateKey:
    """An explicitly opened KLP private-key export, held only by its caller."""

    __slots__ = ("_keyset",)

    def __init__(self, exported: bytes, *, password: str):
        if not isinstance(exported, bytes) or not isinstance(password, str):
            raise TypeError("خروجی کلید باید بایت و گذرواژه باید متن باشد.")
        raw, _ = unpack_file(exported, expected_type="PRIVATE_KEY")
        try:
            keyset = json.loads(decrypt_small_blob(password, raw, b"private-keyset-v1"))
            validate_private_keyset(keyset)
        except (ValueError, RecursionError):
            raise ValueError("خروجی کلید خصوصی یا گذرواژهٔ آن معتبر نیست.") from None
        self._keyset: dict[str, Any] | None = keyset

    def __enter__(self) -> PrivateKey:
        self._require_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def __reduce__(self):
        raise TypeError("ذخیرهٔ مستقیم کلید خصوصی مجاز نیست.")

    def close(self) -> None:
        """Release this handle's references. Python cannot guarantee zeroization."""
        self._keyset = None

    def _require_open(self) -> dict[str, Any]:
        if self._keyset is None:
            raise ValueError("کلید خصوصی بسته شده است.")
        return self._keyset

    def public_key(self) -> bytes:
        return pack_file("PUBLIC_KEY", public_bundle(self._require_open()))


def _public(blob: bytes) -> dict[str, Any]:
    if not isinstance(blob, bytes):
        raise TypeError("کلید عمومی باید به صورت بایت داده شود.")
    raw, _ = unpack_file(blob, expected_type="PUBLIC_KEY")
    return parse_public_bundle(raw)


def identity_fingerprint(public_key: bytes) -> str:
    """Fingerprint both public keys. Compare it with the owner out of band."""
    return fingerprint(_public(public_key))


def _binary(packet: bytes | str) -> bytes:
    if isinstance(packet, str):
        return packet.encode("utf-8")
    if not isinstance(packet, bytes):
        raise TypeError("بسته باید باینری یا متن قاب‌دار باشد.")
    return packet


def inspect(packet: bytes | str) -> dict[str, Any]:
    """Inspect public fields and signature validity without decrypting."""
    return klp.inspect(_binary(packet))


def to_armor(packet: bytes) -> str:
    """Convert the inner container to KLP Base64 armor."""
    raw, _ = klp.read_envelope(_binary(packet))
    if verify_container(raw)["valid"] is False:
        raise ValueError("امضای دیجیتال معتبر نیست.")
    return armor_message(raw)


def _encrypt(
    *,
    message: str | None,
    items: list[dict[str, Any]] | None,
    password: str | None,
    recipients: Sequence[bytes],
    signer: PrivateKey | None,
    public_note: str,
    private_notes: Sequence[str],
) -> bytes:
    if (not isinstance(public_note, str) or not isinstance(private_notes, Sequence)
            or isinstance(private_notes, (str, bytes))):
        raise TypeError("یادداشت عمومی باید متن و پانوشت‌ها باید فهرست متن باشند.")
    if not isinstance(recipients, Sequence) or isinstance(recipients, (str, bytes)):
        raise TypeError("گیرندگان باید فهرست کلیدهای عمومی باشند.")
    if signer is not None and not isinstance(signer, PrivateKey):
        raise TypeError("برای امضا کلید خصوصی بازشده لازم است.")
    if (password is not None) == bool(recipients):
        raise ValueError("یکی از گذرواژه یا کلیدهای عمومی گیرندگان را انتخاب کنید.")
    if password is not None:
        if not isinstance(password, str):
            raise TypeError("گذرواژه باید متن باشد.")
        validate_password(password)
    if len(recipients) > MAX_RECIPIENTS:
        raise ValueError("حداکثر ۷ گیرنده مجاز است.")
    keys = [_public(blob) for blob in recipients]
    if len({key["rsa_public"] for key in keys}) != len(keys):
        raise ValueError("کلید گیرنده تکراری است.")
    signing_key = signer._require_open() if signer is not None else None
    if signing_key is not None and signing_key.get("status", "active") != "active":
        raise ValueError("برای امضای جدید باید از کلید فعال استفاده کنید.")
    payload = build_payload(kind="message" if items is None else "file", message=message or "",
                            items=items, private_notes=list(private_notes))
    raw = encode_container(payload, password=password, recipients=keys,
                           signer=signing_key, public_note=public_note)
    return klp.pack_checked_container(raw)


def encrypt_message(
    message: str, *, password: str | None = None, recipients: Sequence[bytes] = (),
    signer: PrivateKey | None = None, public_note: str = "", private_notes: Sequence[str] = (),
) -> bytes:
    """Return a .kelid packet. Treat public_note as visible before decryption."""
    if not isinstance(message, str):
        raise TypeError("پیام باید متن باشد.")
    return _encrypt(message=message, items=None, password=password, recipients=recipients,
                    signer=signer, public_note=public_note, private_notes=private_notes)


def encrypt_files(
    files: Mapping[str, bytes], *, password: str | None = None, recipients: Sequence[bytes] = (),
    signer: PrivateKey | None = None, public_note: str = "", private_notes: Sequence[str] = (),
) -> bytes:
    """Bundle relative names and byte strings. Never interpret names as disk paths."""
    if not isinstance(files, Mapping):
        raise TypeError("پرونده‌ها باید نگاشتی از نام به بایت باشند.")
    if not 1 <= len(files) <= MAX_FILES:
        raise ValueError("تعداد پرونده‌ها باید بین ۱ تا ۲۵۶ باشد.")
    items = []
    for name, content in files.items():
        if not isinstance(name, str) or not isinstance(content, bytes):
            raise TypeError("نام پرونده باید متن و محتوای آن باید بایت باشد.")
        items.append({"name": name, "data": content, "mime": "application/octet-stream"})
    return _encrypt(message=None, items=items, password=password, recipients=recipients,
                    signer=signer, public_note=public_note, private_notes=private_notes)


def decrypt(
    packet: bytes | str, *, password: str | None = None, private_key: PrivateKey | None = None,
    expected_signer: bytes | None = None, max_payload_size: int = MAX_CONTAINER_SIZE,
) -> Decrypted:
    """Open one packet and optionally require a previously trusted signing key.

    max_payload_size limits the expanded ZIP including manifest.json. The caller
    should bound input bytes before reading a packet into memory.
    """
    if (password is None) == (private_key is None):
        raise ValueError("یکی از گذرواژه یا کلید خصوصی را انتخاب کنید.")
    if password is not None and not isinstance(password, str):
        raise TypeError("گذرواژه باید متن باشد.")
    if private_key is not None and not isinstance(private_key, PrivateKey):
        raise TypeError("برای رمزگشایی کلید خصوصی بازشده لازم است.")
    if type(max_payload_size) is not int or not 1 <= max_payload_size <= MAX_CONTAINER_SIZE:
        raise ValueError("سقف اندازهٔ دادهٔ بازشده معتبر نیست.")
    raw, _ = klp.read_envelope(_binary(packet))
    if expected_signer is not None:
        # The packet carries only Ed25519. decrypt_container verifies the actual signature.
        expected = b64d(_public(expected_signer)["ed25519_public"])
        if decode_container(raw, views=True)["sender_public"] != expected:
            raise ValueError("امضای فرستندهٔ مورد انتظار در این بسته وجود ندارد.")
    keys = [private_key._require_open()] if private_key is not None else None
    payload, info = decrypt_container(raw, password=password, keysets=keys)
    opened = unpack_payload(payload, max_size=max_payload_size)
    return Decrypted(
        kind=opened["kind"], mode=info["mode"], message=opened["message"],
        files=tuple(File(**item) for item in opened["files"]),
        public_note=info["public_note"], private_notes=tuple(opened["private_notes"]),
        signer_fingerprint=info["signature"]["fingerprint"],
    )
