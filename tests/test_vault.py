import json
from pathlib import Path

import pytest

from kelid.crypto import b64d
from kelid.vault import VaultStore, VaultError, WrongPassword, open_vault_blob, password_feedback


def test_vault_encrypted_at_rest_and_unlocks(tmp_path: Path):
    store = VaultStore(tmp_path)
    password = "A very long and unique passphrase 2026!"
    data, key, salt = store.create_account("درخت", "یادداشت خصوصی", password)
    path = tmp_path / f"account_{data['account_uuid']}.kvlt"
    raw = path.read_bytes()
    assert "درخت".encode() not in raw
    assert b"RSA-3072" not in raw
    assert b64d(data["keysets"][0]["rsa_public"]) not in raw
    assert path.stat().st_mode & 0o777 == 0o600
    opened, _key, _salt, _uuid = store.unlock("درخت", password)
    assert opened["account_uuid"] == data["account_uuid"]
    assert opened["description"] == "یادداشت خصوصی"
    with pytest.raises(WrongPassword):
        store.unlock("درخت", "Wrong passphrase entirely 2026")


def test_registry_exposes_public_identity_only_and_never_private_material(tmp_path: Path):
    store = VaultStore(tmp_path)
    data, _, _ = store.create_account("کوه", "private description", "Long unique passphrase 2026! ")
    # The same-device account directory needs public identity material for local contacts.
    from kelid.crypto import parse_public_bundle
    registry_raw = (tmp_path / "registry.json").read_text("utf-8")
    registry = json.loads(registry_raw)
    entry = registry["accounts"][0]
    assert entry["uuid"] == data["account_uuid"]
    assert entry["reminder"] == "کوه"
    assert "public_bundle" in entry
    assert parse_public_bundle(__import__("base64").b64decode(entry["public_bundle"]))["ed25519_public"] == data["keysets"][0]["ed25519_public"]
    assert "private description" not in registry_raw
    for forbidden in ("private_key", "private_keys", "password", "vault_key", "rsa_private", "ed25519_private"):
        assert forbidden not in registry_raw.casefold()


def test_password_policy():
    assert password_feedback("password")["common"] is True
    with pytest.raises(VaultError):
        from kelid.vault import validate_password
        validate_password("password")
    with pytest.raises(VaultError):
        from kelid.vault import validate_password
        validate_password("short")
