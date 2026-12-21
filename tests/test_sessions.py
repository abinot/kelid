"""Clock-controlled session lifecycle and real loopback access tests."""

import json
import subprocess
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid.server import KelidHTTPServer
from kelid.service import KelidService
from kelid.sessions import SessionManager
from kelid.vault import VaultError

FIRST, SECOND = "a" * 32, "b" * 32
PASSWORD = "Disposable test user password! 2026"


@pytest.fixture
def manager(tmp_path):
    service = KelidService(tmp_path)
    service.create_account("کاج", "", PASSWORD, PASSWORD, True, True)
    service.clear_session()
    now = [0]
    sessions = SessionManager(service, 60, lambda: now[0])
    with sessions.access("/api/accounts/unlock", FIRST) as client:
        client.unlock_account("کاج", PASSWORD)
    return sessions, now


def test_passive_requests_and_failures_do_not_renew(manager):
    sessions, now = manager
    client = sessions.get_session(FIRST)
    now[0] = 59
    for route in ("/api/state", "/api/audit/event", "/api/password/check", "/api/sessions/list"):
        with sessions.access(route, FIRST):
            pass
    with pytest.raises(ValueError):
        with sessions.access("/api/accounts/description", FIRST):
            raise ValueError
    now[0] = 60
    with pytest.raises(VaultError):
        with sessions.access("/api/sessions/activity", FIRST):
            pytest.fail("expired session accepted")
    assert client.data is None and client.vault_key is None
    assert not sessions.active_sessions()
    assert sessions.audit.read()[0]["operation"] == "api.sessions.expire"


def test_activity_renews_only_its_own_session(manager):
    sessions, now = manager
    with sessions.access("/api/accounts/unlock", SECOND) as other:
        other.unlock_account("کاج", PASSWORD)
    now[0] = 52
    with sessions.access("/api/sessions/activity", FIRST):
        pass
    now[0] = 60
    sessions.expire_idle()
    assert not other.unlocked
    assert sessions.get_session(FIRST).unlocked
    now[0] = 112
    sessions.expire_idle()
    assert not sessions.active_sessions()


def test_expiry_skips_busy_session_then_rechecks(manager):
    sessions, now = manager
    started, release = threading.Event(), threading.Event()

    def operation():
        with sessions.access("/api/decrypt", FIRST) as client:
            started.set()
            assert release.wait(5)
            assert client.unlocked

    thread = threading.Thread(target=operation)
    thread.start()
    try:
        assert started.wait(3)
        now[0] = 65
        sessions.expire_idle()
    finally:
        release.set()
        thread.join(5)
    assert sessions.get_session(FIRST).unlocked
    now[0] = 125
    sessions.expire_idle()
    assert not sessions.active_sessions()


def test_new_routes_require_an_open_account(manager):
    sessions, _ = manager
    for route in ("/api/unknown", "/api/keysets/export-private", "/api/plugins/list",
                  "/api/backup/export", "/api/sessions/activity"):
        with pytest.raises(VaultError):
            with sessions.access(route, SECOND):
                pytest.fail("unavailable session accepted")
    assert not sessions.service.unlocked


def test_http_session_list_and_activity(tmp_path):
    service = KelidService(tmp_path)
    service.create_account("ابر", "", PASSWORD, PASSWORD, True, True)
    service.clear_session()
    now = [0]
    with KelidHTTPServer(("127.0.0.1", 0), service, "test", idle_seconds=60) as server:
        server.manager.clock = lambda: now[0]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def call(sid, path, body=None):
            data = json.dumps(body).encode() if body is not None else None
            request = Request(f"http://127.0.0.1:{server.server_port}/api/{path}", data,
                              {"X-Kelid-Token": "test", "X-Kelid-Session": sid, "Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)

        try:
            for sid in (FIRST, SECOND):
                call(sid, "accounts/unlock", {"reminder": "ابر", "password": PASSWORD})
            server.audit.record(action="api.accounts.unlock", account_uuid="other-account")
            events = call(FIRST, "audit/list")["events"]
            assert events and all(e["account_uuid"] == service.accounts()[0]["uuid"] for e in events)
            for path, body in (("state", None), ("sessions/list", None), ("sessions/list", {})):
                response = call(FIRST, path, body)
                assert SECOND not in json.dumps(response)
                assert [row.get("session_id") for row in response["sessions"]] == [FIRST, None]
            now[0] = 50
            assert call(SECOND, "sessions/activity", {})["active"]
            now[0] = 60
            assert not call(FIRST, "state")["state"]["unlocked"]
            with pytest.raises(HTTPError) as denied:
                call(FIRST, "audit/list")
            assert denied.value.code == 403
            assert call(SECOND, "state")["state"]["unlocked"]
            with pytest.raises(HTTPError) as error:
                call(FIRST, "sessions/activity", {})
            assert json.load(error.value)["session_locked"]
            assert FIRST not in (tmp_path / "activity.jsonl").read_text("utf-8")
        finally:
            server.shutdown()
            thread.join(5)


def test_klp_import_is_storage_independent():
    vectors = Path(__file__).parents[1] / "protocol/klp-1.0/vectors"
    subprocess.run([sys.executable, "-c", """
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[1]).parents[2] / "src"))
from kelid import klp
root = Path(sys.argv[1])
assert klp.inspect((root / 'signed.kelid').read_bytes())['signature_valid']
assert klp.verify_key_transition((root / 'transition.kelid').read_bytes())['valid']
assert not {'kelid.server', 'kelid.service', 'kelid.vault', 'kelid.sessions'} & set(sys.modules)
""", str(vectors)], check=True)
