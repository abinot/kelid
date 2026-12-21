"""Exercise the browser binary protocol through a real loopback socket."""

import hashlib
import json
import os
import secrets
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid import large_file as large
from kelid.server import KelidHTTPServer
from kelid.service import KelidService


class LocalClient:
    def __init__(self, server):
        self.server = server
        self.sid = secrets.token_urlsafe(24)
        self.service = server.get_session(self.sid, create=True)
        self.password = secrets.token_urlsafe(32)
        self.service.create_account("درخت", "", self.password, self.password, True, True)
        self.token = ""

    def post(self, action, data=b"", number="", *, sid=None, token=None):
        headers = {"X-Kelid-Session": sid or self.sid, "X-Kelid-Token": self.server.token,
                   "X-Kelid-Transfer": self.token if token is None else token,
                   "X-Kelid-Part": str(number), "Content-Type": "application/octet-stream"}
        if isinstance(data, dict):
            headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
        url = f"http://127.0.0.1:{self.server.server_port}/api/large/{action}"
        with urlopen(Request(url, data=data, headers=headers), timeout=90) as response:
            payload = response.read()
            assert response.headers["Cache-Control"] == "no-store"
            if response.headers.get_content_type() == "application/octet-stream":
                assert response.headers["X-Kelid-SHA256"] == hashlib.sha256(payload).hexdigest()
                assert len(payload) <= large.CHUNK_SIZE
                return payload
            result = json.loads(payload)
            if action == "start":
                self.token = result["transfer"]
            return result

    def begin(self, size=1, **kwargs):
        return self.post("start", {"direction": "encrypt", "filename": "نمونه.bin", "size": str(size),
                                   "mode": "recipients", "include_self": True, "sign": True, **kwargs})

    def reject(self, *args, **kwargs):
        with pytest.raises(HTTPError) as error:
            self.post(*args, **kwargs)
        assert error.value.code == 400
        assert json.load(error.value)["error"]


@pytest.fixture
def client(tmp_path):
    with KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path / "vault"), secrets.token_urlsafe()) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield LocalClient(server)
        finally:
            server.shutdown()
            thread.join(5)


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def test_interop_signed_binary(client, tmp_path, monkeypatch):
    # Set KELID_STRESS=1 to run the same assertions at the real 69 MiB boundary.
    if os.environ.get("KELID_STRESS") != "1":
        monkeypatch.setattr(large, "PART_PLAINTEXT_SIZE", 4096)
    size = 2 * large.PART_PLAINTEXT_SIZE + 1
    source = tmp_path / "source.bin"
    with source.open("wb") as stream:
        remaining = size
        while remaining:
            block = os.urandom(min(remaining, 1024 * 1024))
            stream.write(block)
            remaining -= len(block)
    expected = file_digest(source)
    parts = tmp_path / "web"
    parts.mkdir()
    start = client.begin(size)
    assert start["count"] == 3
    with source.open("rb") as stream:
        for i in range(1, 4):
            part = client.post("part", stream.read(start["part_size"]), i)
            (parts / large.part_name(i)).write_bytes(part)
            del part
    manifest = parts / large.MANIFEST_NAME
    manifest.write_bytes(client.post("finish"))
    output = large.decrypt_large_file(client.service, manifest)
    assert file_digest(output) == expected
    assert output.name == "نمونه.bin"
    manifest = large.encrypt_large_file(client.service, source, tmp_path / "cli", mode="recipients",
                                        sign_message=True, include_self=True)
    client.post("start", {"direction": "decrypt"})
    metadata = client.post("manifest", manifest.read_bytes())
    assert metadata["signed"] and metadata["fingerprint"] and metadata["size"] == size
    restored = hashlib.sha256()
    for i in range(1, 4):
        restored.update(client.post("part", (manifest.parent / large.part_name(i)).read_bytes(), i))
    assert client.post("finish")["ok"]
    assert restored.digest() == expected
    client.reject("finish")


def test_isolation_abort_order_expiry(client):
    other = secrets.token_urlsafe(24)
    client.server.get_session(other, create=True).unlock_account("درخت", client.password)
    now = client.server.manager.clock()
    client.server.manager.clock = lambda: now
    client.begin()
    client.reject("part", b"x", 1, sid=other)
    client.reject("part", b"x", 1, token="")
    client.reject("start", {"direction": "decrypt"})
    assert client.post("cancel")["ok"]
    client.reject("part", b"x", 1)
    client.begin()
    client.reject("part", b"x", 2)
    client.reject("part", b"x", 1)
    client.begin()
    client.reject("finish")
    client.begin()
    client.reject("part", b"xx", 1)
    client.begin()
    now += 121
    client.server.manager.expire_idle()
    client.reject("part", b"x", 1)
    client.begin()
    client.server.lock_session(client.sid)
    client.reject("part", b"x", 1)


def test_validate_and_reject_corrupt_part(client):
    client.reject("start", {"direction": "decrypt", "path": "/tmp"})
    client.reject("start", {"direction": "encrypt", "size": "5", "filename": "../x",
                            "mode": "recipients", "include_self": True})
    password = secrets.token_urlsafe()
    client.begin(0, mode="password", password=password, sign=False, include_self=False)
    part = client.post("part", b"", 1)
    manifest = client.post("finish")
    client.post("start", {"direction": "decrypt", "password": password})
    assert client.post("manifest", manifest)["size"] == 0
    client.reject("part", part[:-1], 1)
    client.reject("finish")


def test_stale_transfer_locks_session(client):
    client.begin()
    other = KelidService(client.service.store.root)
    other.unlock_account("درخت", client.password)
    other.add_keyset("باران")
    client.reject("part", b"x", 1)
    assert not client.service.unlocked


def test_missing_vault_cancels_and_locks(client, monkeypatch):
    client.begin()

    def unavailable(*_):
        raise OSError("private path")

    monkeypatch.setattr(client.service.store, "vault_revision", unavailable)
    client.reject("part", b"x", 1)
    assert not client.service.unlocked


def test_start_limits_and_private_audit(client):
    client.reject("start", {"direction": "decrypt", "password": "x" * 65536})
    client.reject("start", {"direction": "decrypt", "password": False})
    client.reject("start", b"{}")
    client.begin(1, mode="password", password=client.password, include_self=False)
    client.post("part", b"x", 1)
    client.post("finish")
    log = client.server.audit.path.read_text("utf-8")
    assert "api.large.start" in log and "api.large.finish" in log
    for private in (client.sid, client.token, client.password, client.server.token, "نمونه.bin"):
        assert private not in log
