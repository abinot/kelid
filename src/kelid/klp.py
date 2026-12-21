"""Stateless KLP wire operations. No account store, HTTP or UI dependencies."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from kelid import __version__
from kelid.container import decode_container, unarmor_message, verify_parsed_container
from kelid.crypto import (
    b64d, b64e, fingerprint, load_ed_private, load_ed_public, parse_public_bundle, sign, utc_now,
)
from kelid.fileformat import pack_file, unpack_file


def read_envelope(raw: bytes) -> tuple[bytes, dict[str, Any]]:
    raw, file_metadata = unpack_file(raw, expected_type="ENCRYPTED_CONTAINER")
    if raw.lstrip().startswith(b"-----BEGIN KELID MESSAGE-----"):
        raw = unarmor_message(raw.decode("utf-8"))
    return raw, file_metadata


def pack_checked_container(raw: bytes) -> bytes:
    """Package and parse-check a newly generated encrypted container."""
    wrapped = pack_file("ENCRYPTED_CONTAINER", raw, application_version=__version__)
    inner, _metadata = unpack_file(wrapped, expected_type="ENCRYPTED_CONTAINER")
    parsed = decode_container(inner, views=True)
    signature = verify_parsed_container(parsed)
    if parsed["file_size"] != len(inner) or (signature["signed"] and not signature["valid"]):
        raise ValueError("وارسی باینریِ بستهٔ ساخته‌شده ناموفق بود.")
    return wrapped


def inspect(raw: bytes) -> dict[str, Any]:
    raw, file_metadata = read_envelope(raw)
    parsed = decode_container(raw, views=True)
    signature = verify_parsed_container(parsed)
    return {
        "format": "اَبینوت کلید",
        "mode": "گذرواژه" if parsed["mode"] == 0 else "کلید عمومی",
        "signed": signature["signed"],
        "signature_valid": signature["valid"],
        "signer_fingerprint": signature["fingerprint"],
        "public_note": parsed["public_note"],
        "file_size": parsed["file_size"],
        "private_metadata_visible": False,
        "file_metadata": file_metadata,
    }


def build_key_transition(old: dict[str, Any], new: dict[str, Any], reason: str) -> bytes:
    """Serialize a pair already approved by the caller's key transition policy."""
    old_generation = int(old.get("generation", 1))
    new_generation = int(new.get("generation", 1))
    core = {
        "format": "KELID-KEY-TRANSITION",
        "version": 2,
        "created_at": utc_now(),
        "old_suite": old.get("suite"),
        "new_suite": new.get("suite"),
        "old_generation": old_generation,
        "new_generation": new_generation,
        "old_key_structure_version": 1,
        "new_key_structure_version": 1,
        "migration_reason": reason,
        "old_rsa_public": old["rsa_public"],
        "old_ed25519_public": old["ed25519_public"],
        "new_rsa_public": new["rsa_public"],
        "new_ed25519_public": new["ed25519_public"],
    }
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(b"KELID-KEY-TRANSITION-v2" + canonical).digest()
    new_proof = sign(load_ed_private(new), b"KELID-NEW-KEY-POSSESSION-v2" + digest)
    old_authorization = sign(load_ed_private(old), b"KELID-OLD-KEY-AUTHORIZATION-v2" + digest + new_proof)
    statement = {**core, "new_key_possession": b64e(new_proof), "old_key_authorization": b64e(old_authorization)}
    raw_statement = json.dumps(statement, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return pack_file("KEY_STATEMENT", raw_statement, application_version=__version__)


def verify_key_transition(blob: bytes) -> dict[str, Any]:
    """Verify a portable transition statement without needing a Vault."""
    try:
        blob, _metadata = unpack_file(blob, expected_type="KEY_STATEMENT")
        statement = json.loads(blob.decode("utf-8"))
        if (not isinstance(statement, dict) or statement.get("format") != "KELID-KEY-TRANSITION"
                or type(statement.get("version")) is not int or statement["version"] not in (1, 2)):
            raise ValueError("قالب بیانیهٔ انتقال کلید پشتیبانی نمی‌شود.")
        statement_version = statement["version"]
        if statement_version == 2:
            old_generation = statement.get("old_generation")
            new_generation = statement.get("new_generation")
            old_structure = statement.get("old_key_structure_version")
            new_structure = statement.get("new_key_structure_version")
            reason = statement.get("migration_reason")
            if (type(old_generation) is not int or old_generation < 1
                    or type(new_generation) is not int or new_generation != old_generation + 1):
                raise ValueError("شمارهٔ نسل‌های کلید در بیانیه پیوسته نیست.")
            if (type(old_structure) is not int or old_structure < 1
                    or type(new_structure) is not int or new_structure < old_structure):
                raise ValueError("نسخهٔ ساختار کلید در بیانیه نادرست است.")
            if (not isinstance(reason, str) or not reason.strip() or len(reason) > 256
                    or any(ord(char) < 32 for char in reason)):
                raise ValueError("دلیل گذار در بیانیه نادرست است.")
        legacy_fields = {
            "format", "version", "created_at", "old_suite", "new_suite",
            "old_rsa_public", "old_ed25519_public", "new_rsa_public", "new_ed25519_public",
        }
        current_fields = legacy_fields | {
            "old_generation", "new_generation", "old_key_structure_version",
            "new_key_structure_version", "migration_reason",
        }
        core_fields = current_fields if statement_version == 2 else legacy_fields
        if set(statement) != core_fields | {"new_key_possession", "old_key_authorization"}:
            raise ValueError("ساختار بیانیهٔ انتقال کلید معتبر نیست.")
        core = {key: statement[key] for key in core_fields}
        canonical = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")
        domain = f"KELID-KEY-TRANSITION-v{statement_version}".encode("ascii")
        proof_domain = f"KELID-NEW-KEY-POSSESSION-v{statement_version}".encode("ascii")
        authorization_domain = f"KELID-OLD-KEY-AUTHORIZATION-v{statement_version}".encode("ascii")
        digest = hashlib.sha256(domain + canonical).digest()
        new_proof = b64d(statement["new_key_possession"])
        old_authorization = b64d(statement["old_key_authorization"])
        if len(new_proof) != 64 or len(old_authorization) != 64:
            raise ValueError("طول امضای بیانیه معتبر نیست.")
        load_ed_public(b64d(statement["new_ed25519_public"])).verify(
            new_proof, proof_domain + digest
        )
        load_ed_public(b64d(statement["old_ed25519_public"])).verify(
            old_authorization, authorization_domain + digest + new_proof
        )
        for prefix in ("old", "new"):
            bundle = json.dumps({
                "format": "KELID-PUBLIC-KEY", "version": 1,
                "suite": statement[f"{prefix}_suite"],
                "rsa_public": statement[f"{prefix}_rsa_public"],
                "ed25519_public": statement[f"{prefix}_ed25519_public"],
            }, separators=(",", ":")).encode("utf-8")
            parse_public_bundle(bundle)
        old_public = {"rsa_public": statement["old_rsa_public"], "ed25519_public": statement["old_ed25519_public"]}
        new_public = {"rsa_public": statement["new_rsa_public"], "ed25519_public": statement["new_ed25519_public"]}
        return {
            "valid": True,
            "created_at": statement["created_at"],
            "old_suite": statement["old_suite"],
            "new_suite": statement["new_suite"],
            "statement_version": statement_version,
            "old_generation": statement.get("old_generation", 1),
            "new_generation": statement.get("new_generation", 1),
            "old_key_structure_version": statement.get("old_key_structure_version", 1),
            "new_key_structure_version": statement.get("new_key_structure_version", 1),
            "migration_reason": statement.get("migration_reason", "بیان نشده؛ بیانیهٔ نسخهٔ پیشین"),
            "old_ed25519_public": statement["old_ed25519_public"],
            "new_ed25519_public": statement["new_ed25519_public"],
            "old_fingerprint": fingerprint(old_public),
            "new_fingerprint": fingerprint(new_public),
            "new_public_bundle": b64e(json.dumps({"format": "KELID-PUBLIC-KEY", "version": 1, "suite": statement["new_suite"], **new_public}, sort_keys=True, separators=(",", ":")).encode("utf-8")),
        }
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("امضا یا اثبات مالکیت در بیانیهٔ انتقال کلید معتبر نیست.") from exc
