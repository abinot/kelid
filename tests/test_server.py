import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid.server import KelidHTTPServer
from kelid.service import KelidService


def test_local_api_requires_token_and_password_is_post_only(tmp_path):
    service = KelidService(tmp_path)
    token = "test-local-session-token"
    server = KelidHTTPServer(("127.0.0.1", 0), service, token)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        request = Request(root + "/api/state")
        try:
            urlopen(request, timeout=3)
        except HTTPError as exc:
            assert exc.code == 403
        else:
            raise AssertionError("API accepted a request without a token")

        request = Request(root + "/api/state", headers={"X-Kelid-Token": token})
        with urlopen(request, timeout=3) as response:
            assert json.loads(response.read())["state"]["unlocked"] is False

        # The welcome runs before unlock. Only a gateway-authorized language
        # choice may persist, even when the next launch uses another port.
        language_url = root + "/api/preferences/language"
        for headers, body, code in [({}, {"language": "en"}, 403),
                                    ({"X-Kelid-Token": token}, {"language": "unknown"}, 400)]:
            with pytest.raises(HTTPError) as exc:
                urlopen(Request(language_url, data=json.dumps(body).encode(), headers=headers), timeout=3)
            assert exc.value.code == code
        assert not server.language_path.exists()
        with urlopen(Request(language_url, data=b'{"language":"en"}', headers={"X-Kelid-Token": token}), timeout=3):
            assert server.language_path.read_bytes() == b"en"
        with KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path), "second-token") as second:
            other = threading.Thread(target=second.serve_forever, daemon=True)
            other.start()
            try:
                with urlopen(f"http://127.0.0.1:{second.server_port}/", timeout=3) as response:
                    assert b'name="kelid-language" content="en"' in response.read()
            finally:
                second.shutdown()
                other.join(timeout=3)

        request = Request(root + "/", headers={"Host": "attacker.example"})
        with pytest.raises(HTTPError) as exc:
            urlopen(request, timeout=3)
        assert exc.value.code == 403

        request = Request(root + "/api/state", headers={
            "X-Kelid-Token": token, "Origin": "http://localhost:9999",
        })
        with pytest.raises(HTTPError) as exc:
            urlopen(request, timeout=3)
        assert exc.value.code == 403

        # Password evaluation is POST-only: never place a password in a URL.
        request = Request(root + "/api/password/check?value=secret", headers={"X-Kelid-Token": token})
        try:
            urlopen(request, timeout=3)
        except HTTPError as exc:
            assert exc.code == 404
        else:
            raise AssertionError("GET password-check endpoint must not exist")

        body = json.dumps({"password": "short"}).encode()
        request = Request(
            root + "/api/password/check", data=body, method="POST",
            headers={"X-Kelid-Token": token, "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=3) as response:
            result = json.loads(response.read())
            assert result["minimum_ok"] is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        service.lock()


def test_two_unlocked_accounts_keep_independent_sessions_and_locks(tmp_path):
    server_service = KelidService(tmp_path)
    token = "multi-account-test-token"
    server = KelidHTTPServer(("127.0.0.1", 0), server_service, token)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, session_id, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {"X-Kelid-Token": token, "X-Kelid-Session": session_id}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(root + path, data=data, headers=headers, method="GET" if data is None else "POST")
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    session_a = "A" * 32
    session_b = "B" * 32
    password_a = "Independent session Alpha 2026!"
    password_b = "Independent session Bravo 2026!"
    try:
        result_a = call("/api/accounts/create", session_a, {
            "reminder": "نامه", "description": "", "password": password_a,
            "password_confirmation": password_a, "read_reminder_guide": True,
            "remembered_password": True,
        })
        result_b = call("/api/accounts/create", session_b, {
            "reminder": "سرو", "description": "", "password": password_b,
            "password_confirmation": password_b, "read_reminder_guide": True,
            "remembered_password": True,
        })
        uuid_a = result_a["state"]["account_uuid"]
        uuid_b = result_b["state"]["account_uuid"]
        assert uuid_a != uuid_b
        assert call("/api/state", session_a)["state"]["account_uuid"] == uuid_a
        assert call("/api/state", session_b)["state"]["account_uuid"] == uuid_b
        active = call("/api/sessions/list", session_a)["sessions"]
        assert {entry["account_uuid"] for entry in active} == {uuid_a, uuid_b}
        call("/api/accounts/lock", session_a, {})
        assert call("/api/state", session_b)["state"]["unlocked"] is True
        assert call("/api/sessions/list", session_b)["sessions"][0]["account_uuid"] == uuid_b
        audit_text = (tmp_path / "activity.jsonl").read_text("utf-8")
        assert password_a not in audit_text and password_b not in audit_text
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        server_service.lock()


def test_password_change_invalidates_other_sessions_for_same_account(tmp_path):
    service = KelidService(tmp_path)
    token = "password-change-token"
    server = KelidHTTPServer(("127.0.0.1", 0), service, token)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_address[1]}"
    first, second = "A" * 32, "B" * 32
    old = "Independent old passphrase 2026!"
    new = "Independent new passphrase 2026!"

    def post(path, session_id, body):
        request = Request(
            root + path, data=json.dumps(body).encode(), method="POST",
            headers={"X-Kelid-Token": token, "X-Kelid-Session": session_id,
                     "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    try:
        post("/api/accounts/create", first, {
            "reminder": "درخت", "description": "", "password": old,
            "password_confirmation": old, "read_reminder_guide": True,
            "remembered_password": True,
        })
        post("/api/accounts/unlock", second, {"reminder": "درخت", "password": old})
        assert len(server.active_sessions()) == 2
        post("/api/password/change", first, {
            "old_password": old, "new_password": new, "confirmation": new,
        })
        assert [item["session_id"] for item in server.active_sessions()] == [first]
        assert server.get_session(second) is None
        KelidService(tmp_path).unlock_account("درخت", new)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        service.lock()


def test_token_write_does_not_follow_existing_symlink(tmp_path, monkeypatch):
    from kelid import server as server_module

    target = tmp_path / "other-file"
    target.write_text("preserve me", encoding="utf-8")
    (tmp_path / "api.token").symlink_to(target)

    def stop_before_listening(*_args, **_kwargs):
        raise RuntimeError("stop after token write")

    monkeypatch.setattr(server_module, "KelidHTTPServer", stop_before_listening)
    with pytest.raises(RuntimeError):
        server_module.run_server(tmp_path, open_browser=False)
    assert target.read_text(encoding="utf-8") == "preserve me"
    assert not (tmp_path / "api.token").exists()


def test_live_operation_metrics_are_measured_and_never_fake_progress(tmp_path):
    import time
    from kelid.server import TerminalOperationMonitor

    service = KelidService(tmp_path)
    server = KelidHTTPServer(("127.0.0.1", 0), service, "operation-metrics-token")
    monitor = TerminalOperationMonitor(server, "آزمون رمزنگاری", input_bytes=2048)
    try:
        time.sleep(0.42)
        state = server.operation_state()
        assert state["active"] is True
        assert state["stage"] == "آزمون رمزنگاری"
        assert state["input_bytes"] == 2048
        assert state["progress_percent"] is None
        assert isinstance(state["process_cpu_seconds"], float)
        monitor.stop()
        final = server.operation_state()
        assert final["active"] is False
        assert final["progress_percent"] is None
        assert final["elapsed_seconds"] >= 0.35
    finally:
        if monitor.enabled:
            # stop() is idempotent for a monitor whose lock was already released.
            pass
        server.server_close()
        service.lock()

def test_session_isolation_and_bad_requests(tmp_path):
    server = KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path), "local-test")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_port}"
    session = "C" * 32

    def post(path, body, sid=session):
        request = Request(root + path, data=json.dumps(body).encode(),
                          headers={"X-Kelid-Token": "local-test", "X-Kelid-Session": sid})
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    try:
        password = "Isolated account example passphrase 2026!"
        details = dict(reminder="باران", password=password, password_confirmation=password,
                       read_reminder_guide=True, remembered_password=True)
        for path, body, sid in [
            ("/api/accounts/create", details, ""),
            ("/api/accounts/create", dict(details, remembered_password="false"), session),
            ("/api/accounts/unlock", dict(reminder="باران", password="bad"), session),
            ("/api/encrypt/files", {"items": [{}]}, session),
            ("/api/password/check", {"password": []}, session),
        ]:
            with pytest.raises(HTTPError) as exc:
                post(path, body, sid)
            assert exc.value.code == 400
        assert not server.service.unlocked
        assert not server.sessions and not server.session_locks
        original = post("/api/accounts/create", details)["state"]
        backup = post("/api/backup/export", {"account_password": password, "backup_password": password})["data"]
        restored = post("/api/backup/import", dict(data=backup, backup_password=password,
                        reminder="ابر", new_password=password), "D" * 32)["state"]
        assert restored["account_uuid"] != original["account_uuid"]
        assert server.get_session(session).account_uuid == original["account_uuid"]
        assert len(server.active_sessions()) == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
