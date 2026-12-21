"""Black-box KLP SDK checks against public vectors and the account client."""

import json
import os
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

from kelid import sdk
from kelid.service import KelidService

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "protocol" / "klp-1.0" / "vectors"
INDEX = json.loads((VECTORS / "index.json").read_text(encoding="utf-8"))
PASSWORD = INDEX["public_test_password"]
OLD = (VECTORS / "old-public.kelid").read_bytes()
NEW = (VECTORS / "new-public.kelid").read_bytes()


def test_standalone_example(tmp_path):
    check = """
import runpy, sys
runpy.run_path(sys.argv[1], run_name="__main__")
for module in ("vault", "service", "server", "sessions", "plugins"):
    assert f"kelid.{module}" not in sys.modules
"""
    subprocess.run(
        [sys.executable, "-c", check, str(ROOT / "examples" / "klp_sdk.py")],
        cwd=tmp_path, check=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "HOME": str(tmp_path),
             "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert not (tmp_path / ".kelid").exists()


def test_signed_fixture_and_key_transition():
    packet = (VECTORS / "signed.kelid").read_bytes()
    armor = sdk.to_armor(packet)
    assert armor == (VECTORS / "signed.asc").read_text(encoding="ascii")
    assert sdk.inspect(armor)["signature_valid"] is True
    assert sdk.inspect((VECTORS / "recipients.kelid").read_bytes())["signature_valid"] is True
    opened = sdk.decrypt(armor, password=PASSWORD, expected_signer=OLD)
    assert opened.kind == "message" and opened.mode == "password"
    assert opened.message == INDEX["message"] and opened.public_note == INDEX["public_note"]
    assert opened.signer_fingerprint == INDEX["files"]["signed.kelid"]["signer"]
    assert opened.message not in repr(opened)
    statement = sdk.verify_key_transition((VECTORS / "transition.kelid").read_bytes())
    assert statement["old_fingerprint"] == sdk.identity_fingerprint(OLD)
    assert statement["new_fingerprint"] == sdk.identity_fingerprint(NEW)
    with pytest.raises(ValueError, match="فرستنده"):
        sdk.decrypt(packet, password=PASSWORD, expected_signer=NEW)


def test_binary_fixture_and_limits():
    packet = (VECTORS / "binary.kelid").read_bytes()
    opened = sdk.decrypt(packet, password=PASSWORD)
    item, = opened.files
    assert opened.kind == "file" and opened.signer_fingerprint is None
    assert item.name == INDEX["binary_name"] and item.data.hex() == INDEX["binary_hex"]
    assert item.size == len(item.data) and item.name not in repr(item)
    with pytest.raises(ValueError, match="فرستنده"):
        sdk.decrypt(packet, password=PASSWORD, expected_signer=OLD)
    with pytest.raises(ValueError):
        sdk.decrypt(packet, password=PASSWORD, max_payload_size=item.size)
    with pytest.raises(ValueError):
        sdk.decrypt(packet, password="wrong")
    with pytest.raises(ValueError):
        sdk.decrypt(packet[:-1], password=PASSWORD)


def test_client_interop_and_key_lifetime(tmp_path):
    service = KelidService(tmp_path)
    service.create_account("کاج", "", PASSWORD, PASSWORD, True, True)
    public = service.export_public_key()
    key_id = service.state()["selected_keyset_uuid"]
    exported = service.export_keyset(key_id, PASSWORD)
    with pytest.raises(ValueError):
        sdk.PrivateKey(exported, password="wrong")
    with sdk.PrivateKey(exported, password=PASSWORD) as key:
        assert sdk.identity_fingerprint(key.public_key()) == sdk.identity_fingerprint(public)
        with pytest.raises(TypeError):
            pickle.dumps(key)
        payload = {"آزمایش/sample.bin": bytes(range(256))}
        packet = sdk.encrypt_files(payload, recipients=[OLD, public], signer=key)
        result = service.decrypt(packet, binary_files=True)
        assert result["signature"]["valid"] is True
        assert {file["name"]: file["data"] for file in result["files"]} == payload
        incoming = service.encrypt_message(
            "ابر", "recipients", include_self=True, sign_message=True, private_notes=["آسمان"],
        )["armor"]
        opened = sdk.decrypt(incoming, private_key=key, expected_signer=public)
        assert opened.mode == "recipients" and opened.message == "ابر"
        assert opened.private_notes == ("آسمان",)
    with pytest.raises(ValueError, match="بسته شده"):
        sdk.decrypt(incoming, private_key=key)

    service.rotate_keyset(key_id, "درخت")
    with sdk.PrivateKey(service.export_keyset(key_id, PASSWORD), password=PASSWORD) as retired:
        assert sdk.decrypt(incoming, private_key=retired).message == "ابر"
        with pytest.raises(ValueError, match="فعال"):
            sdk.encrypt_message("نمونه", recipients=[public], signer=retired)


@pytest.mark.parametrize("options", [
    {}, {"password": "short"}, {"password": PASSWORD, "recipients": [OLD]},
    {"recipients": [OLD, OLD]}, {"recipients": [OLD] * 8},
])
def test_invalid_encryption_options(options):
    with pytest.raises(ValueError):
        sdk.encrypt_message("آزمون", **options)


def test_invalid_collections():
    with pytest.raises(TypeError):
        sdk.encrypt_message("آزمون", recipients=OLD)
    with pytest.raises(TypeError):
        sdk.encrypt_message("آزمون", password=PASSWORD, private_notes="متن")
    with pytest.raises(ValueError):
        sdk.encrypt_files({}, password=PASSWORD)
    with pytest.raises(ValueError):
        sdk.encrypt_files({"../sample": b"data"}, password=PASSWORD)
