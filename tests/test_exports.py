"""Fresh confirmation for sensitive exports over the local HTTP API."""

import base64
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid.crypto import decrypt_small_blob
from kelid.fileformat import unpack_file
from kelid.server import KelidHTTPServer
from kelid.service import KelidService

ACCOUNT = "Current account password 2026!"
FILE = "Independent file password 2026!"
SESSION = "X" * 32


@pytest.fixture
def local_api(tmp_path):
    with KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path), "test-local") as server:
        client = server.get_session(SESSION, create=True)
        client.create_account("کاج", "", ACCOUNT, ACCOUNT, True, True)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()

        def post(path, body):
            request = Request(
                f"http://127.0.0.1:{server.server_port}" + path, data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "X-Kelid-Token": "test-local",
                         "X-Kelid-Session": SESSION},
            )
            try:
                response = urlopen(request, timeout=10)
            except HTTPError as exc:
                response = exc
            with response:
                return response.status, json.load(response)

        try:
            yield server, client, post
        finally:
            server.shutdown()
            thread.join(5)


@pytest.mark.parametrize("path,field,kind,purpose", [
    ("/api/keysets/export-private", "export_password", "PRIVATE_KEY", b"private-keyset-v1"),
    ("/api/backup/export", "backup_password", "ACCOUNT_BACKUP", b"account-backup-v1"),
])
def test_export_requires_fresh_confirmation(local_api, tmp_path, path, field, kind, purpose):
    server, client, post = local_api
    other = server.get_session("Y" * 32, create=True)
    other.create_account("ابر", "", FILE, FILE, True, True)
    body = {field: FILE}
    if kind == "PRIVATE_KEY":
        body["uuid"] = client.selected_keyset_uuid
    for extra in ({}, {"account_password": FILE}, {"account_password": True}):
        status, denied = post(path, {**body, **extra})
        assert status == 400 and not denied["session_locked"]
        assert "data" not in denied and FILE not in denied["error"]
    status, result = post(path, {**body, "account_password": ACCOUNT})
    assert status == 200
    blob, metadata = unpack_file(base64.b64decode(result["data"], validate=True), expected_type=kind)
    assert not metadata["legacy"]
    contents = json.loads(decrypt_small_blob(FILE, blob, purpose))
    if kind == "PRIVATE_KEY":
        assert contents["uuid"] == client.selected_keyset_uuid
    else:
        assert contents["account_uuid"] == client.account_uuid
    status, denied = post(path, body)
    assert status == 400 and "data" not in denied
    assert client.unlocked and other.unlocked
    audit = (tmp_path / "activity.jsonl").read_text("utf-8")
    assert ACCOUNT not in audit and FILE not in audit and result["data"] not in audit


@pytest.mark.parametrize("during", [False, True])
def test_stale_session_cannot_return_backup(local_api, tmp_path, monkeypatch, during):
    server, client, post = local_api
    writer = KelidService(tmp_path)
    writer.unlock_account("کاج", ACCOUNT)
    original = client.export_backup

    def export(password):
        # If already stale, the export must never begin.
        assert during
        result = original(password)
        writer.update_account_description("نسخهٔ تازه")
        return result

    monkeypatch.setattr(client, "export_backup", export)
    if not during:
        writer.update_account_description("نسخهٔ تازه")
    status, result = post("/api/backup/export", {"account_password": ACCOUNT, "backup_password": FILE})
    assert status == 400 and result["session_locked"] and "data" not in result
    assert client.data is None and client.vault_key is None
    assert server.get_session(SESSION) is None
    assert writer.unlocked


def test_unreadable_vault_closes_session(local_api, monkeypatch):
    server, client, post = local_api

    def unavailable(account_uuid):
        raise OSError("test I/O failure")

    monkeypatch.setattr(client.store, "vault_revision", unavailable)
    status, result = post("/api/keysets/export-private", {
        "account_password": ACCOUNT, "export_password": FILE, "uuid": client.selected_keyset_uuid,
    })
    assert status == 400 and result["session_locked"] and "data" not in result
    assert "test I/O failure" not in result["error"]
    assert client.vault_key is None and server.get_session(SESSION) is None


def test_password_change_uses_new_session_key(local_api):
    _, client, post = local_api
    new = "Changed local account password 2026!"
    client.change_password(ACCOUNT, new, new)
    status, denied = post("/api/backup/export", {"account_password": ACCOUNT, "backup_password": FILE})
    assert status == 400 and "data" not in denied
    status, accepted = post("/api/backup/export", {"account_password": new, "backup_password": FILE})
    assert status == 200 and accepted["data"]
