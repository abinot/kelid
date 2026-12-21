"""Cryptographic primitives used by Kelid.

No cryptographic algorithm is implemented here. Operations delegate to
``cryptography`` and ``argon2-cffi``. Private and public key material is only
serialized inside the encrypted vault, except when the user explicitly exports
an encrypted private-key backup or an intentionally public .kelid bundle.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from datetime import datetime, timezone
from typing import Any

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from kelid import __version__

APP_VERSION = __version__
SUITE = "RSA-3072-OAEP-SHA256+Ed25519+AES-256-GCM+Argon2id"
ARGON_MEMORY_KIB = 64 * 1024
ARGON_TIME_COST = 3
ARGON_PARALLELISM = 1
RSA_BITS = 3072


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def b64e(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def b64d(value: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError("مقدار Base64 باید متن باشد.")
    return base64.b64decode(value.encode("ascii"), validate=True)


def derive_password_key(password: str, salt: bytes) -> bytes:
    """Derive a 256-bit key using Argon2id with fixed, versioned parameters."""
    if len(salt) != 16:
        raise ValueError("salt must be 16 bytes")
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON_TIME_COST,
        memory_cost=ARGON_MEMORY_KIB,
        parallelism=ARGON_PARALLELISM,
        hash_len=32,
        type=Type.ID,
        version=19,
    )


def encrypt_aead(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes) -> bytes:
    return AESGCM(key).encrypt(nonce, plaintext, aad)


def decrypt_aead(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    return AESGCM(key).decrypt(nonce, ciphertext, aad)


def generate_keyset(generation: int = 1) -> dict[str, Any]:
    """Generate an independent RSA and Ed25519 key pair, with no reminder label."""
    rsa_private = rsa.generate_private_key(public_exponent=65537, key_size=RSA_BITS)
    rsa_public = rsa_private.public_key()
    ed_private = ed25519.Ed25519PrivateKey.generate()
    ed_public = ed_private.public_key()
    return {
        "uuid": secrets.token_hex(16),
        "suite": SUITE,
        "generation": generation,
        "application_version": APP_VERSION,
        "created_at": utc_now(),
        "last_used": None,
        "status": "active",
        "rsa_private": b64e(
            rsa_private.private_bytes(
                serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        ),
        "rsa_public": b64e(
            rsa_public.public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        ),
        "ed25519_private": b64e(
            ed_private.private_bytes(
                serialization.Encoding.Raw,
                serialization.PrivateFormat.Raw,
                serialization.NoEncryption(),
            )
        ),
        "ed25519_public": b64e(
            ed_public.public_bytes(
                serialization.Encoding.Raw,
                serialization.PublicFormat.Raw,
            )
        ),
    }


def load_rsa_private(keyset: dict[str, Any]) -> rsa.RSAPrivateKey:
    key = serialization.load_der_private_key(b64d(keyset["rsa_private"]), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("unexpected private-key type")
    return key


def load_rsa_public(keyset: dict[str, Any]) -> rsa.RSAPublicKey:
    key = serialization.load_der_public_key(b64d(keyset["rsa_public"]))
    if not isinstance(key, rsa.RSAPublicKey):
        raise ValueError("unexpected public-key type")
    return key


def load_ed_private(keyset: dict[str, Any]) -> ed25519.Ed25519PrivateKey:
    return ed25519.Ed25519PrivateKey.from_private_bytes(b64d(keyset["ed25519_private"]))


def load_ed_public(raw: bytes) -> ed25519.Ed25519PublicKey:
    return ed25519.Ed25519PublicKey.from_public_bytes(raw)


def public_bundle(keyset: dict[str, Any]) -> bytes:
    """Build a name-free public bundle for intentional sharing."""
    payload = {
        "format": "KELID-PUBLIC-KEY",
        "version": 1,
        "suite": SUITE,
        "rsa_public": keyset["rsa_public"],
        "ed25519_public": keyset["ed25519_public"],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def parse_public_bundle(raw: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw.decode("utf-8"))
        if (not isinstance(payload, dict) or payload.get("format") != "KELID-PUBLIC-KEY"
                or type(payload.get("version")) is not int or payload["version"] != 1
                or payload.get("suite", SUITE) != SUITE):
            raise ValueError("unsupported public bundle")
        rsa_pub_raw = b64d(payload["rsa_public"])
        ed_pub_raw = b64d(payload["ed25519_public"])
        rsa_pub = serialization.load_der_public_key(rsa_pub_raw)
        if not isinstance(rsa_pub, rsa.RSAPublicKey) or rsa_pub.key_size != 3072:
            raise ValueError("RSA key must be at least 3072 bits")
        if len(ed_pub_raw) != 32:
            raise ValueError("invalid Ed25519 public key")
        load_ed_public(ed_pub_raw)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("بستهٔ کلید عمومی اَبینوت کلید نادرست است.") from exc
    return {
        "rsa_public": b64e(rsa_pub_raw),
        "ed25519_public": b64e(ed_pub_raw),
        "suite": payload.get("suite", SUITE),
    }


def validate_private_keyset(keyset: dict[str, Any]) -> None:
    """Check both key pairs before committing an imported identity."""
    try:
        if (not isinstance(keyset, dict) or keyset.get("suite", SUITE) != SUITE
                or type(keyset.get("generation", 1)) is not int or keyset.get("generation", 1) < 1
                or keyset.get("status", "active") not in ("active", "historical", "deprecated", "revoked")):
            raise ValueError
        rsa_private = load_rsa_private(keyset)
        ed_private = load_ed_private(keyset)
        if (rsa_private.key_size != RSA_BITS
                or rsa_private.public_key().public_numbers() != load_rsa_public(keyset).public_numbers()
                or ed_private.public_key().public_bytes_raw() != b64d(keyset["ed25519_public"])):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("کلیدهای عمومی و خصوصی پرونده معتبر یا همسان نیستند.") from exc


def fingerprint(keyset_or_bundle: dict[str, Any]) -> str:
    """Fingerprint both public keys; no account UUID or reminder is included."""
    digest = hashlib.sha256(
        b"KELID-FINGERPRINT-v1" + b64d(keyset_or_bundle["rsa_public"])
        + b64d(keyset_or_bundle["ed25519_public"])
    ).hexdigest().upper()
    return " ".join(digest[i : i + 4] for i in range(0, len(digest), 4))


def wrap_content_key(public_key: rsa.RSAPublicKey, content_key: bytes) -> bytes:
    return public_key.encrypt(
        content_key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=b"Kelid content key v1",
        ),
    )


def unwrap_content_key(private_key: rsa.RSAPrivateKey, wrapped: bytes) -> bytes:
    return private_key.decrypt(
        wrapped,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=b"Kelid content key v1",
        ),
    )


def sign(private_key: ed25519.Ed25519PrivateKey, data: bytes) -> bytes:
    return private_key.sign(data)


def verify(public_key: ed25519.Ed25519PublicKey, signature: bytes, data: bytes) -> bool:
    try:
        public_key.verify(signature, data)
        return True
    except Exception:
        return False


def encrypt_small_blob(password: str, plaintext: bytes, purpose: bytes) -> bytes:
    """Password-protect a portable export (backup or key export)."""
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    header = b"KELID-EXP1" + salt + nonce + len(purpose).to_bytes(2, "big") + purpose
    key = derive_password_key(password, salt)
    ciphertext = encrypt_aead(key, nonce, plaintext, header)
    return header + len(ciphertext).to_bytes(8, "big") + ciphertext


def decrypt_small_blob(password: str, blob: bytes, expected_purpose: bytes) -> bytes:
    magic = b"KELID-EXP1"
    if len(blob) < len(magic) + 16 + 12 + 2 + 8 + 16 or not blob.startswith(magic):
        raise ValueError("برون‌داد رمزنگاری اَبینوت کلید نادرست است.")
    pos = len(magic)
    salt, nonce = blob[pos : pos + 16], blob[pos + 16 : pos + 28]
    pos += 28
    purpose_len = int.from_bytes(blob[pos : pos + 2], "big")
    pos += 2
    purpose = blob[pos : pos + purpose_len]
    pos += purpose_len
    if purpose != expected_purpose or pos + 8 > len(blob):
        raise ValueError("wrong export type")
    header = blob[:pos]
    ciphertext_len = int.from_bytes(blob[pos : pos + 8], "big")
    pos += 8
    ciphertext = blob[pos : pos + ciphertext_len]
    if len(ciphertext) != ciphertext_len or pos + ciphertext_len != len(blob):
        raise ValueError("truncated export")
    key = derive_password_key(password, salt)
    try:
        return decrypt_aead(key, nonce, ciphertext, header)
    except InvalidTag as exc:
        raise ValueError("گذرواژه نادرست است یا پروندهٔ پشتیبان آسیب دیده است.") from exc
