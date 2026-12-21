import base64
import hashlib
import io
import json
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid import cli, plugins
from kelid.server import KelidHTTPServer
from kelid.service import KelidService
from kelid.vault import VaultConflict, VaultError

PASSWORD = "Isolated account example passphrase 2026!"
EXAMPLE = Path(__file__).parents[1] / "examples" / "persian-cleanup.kelidplugin"
SPEC = json.loads(EXAMPLE.read_text("utf-8"))
LOCAL = {"id": SPEC["id"]}
ENCODER = {"id": "persian-encoder"}
ALLOW_LOCAL = dict(LOCAL, grant="text.apply", version="1")
ALLOW_ENCODER = dict(ENCODER, grant="text.encode,text.decode", version="1")


def manifest(**changes):
    return {"manifest": json.dumps({**SPEC, **changes}, ensure_ascii=False)}


@pytest.fixture
def service(tmp_path):
    client = KelidService(tmp_path)
    client.create_account("باران", "", PASSWORD, PASSWORD, True, True)
    return client


def test_lifecycle_and_account_isolation(service, tmp_path):
    request = service.plugin_request
    revision = service.vault_revision
    assert "plugins" not in service.data
    assert {p["id"] for p in request("list", {})["plugins"]} == {"text-stats", "persian-encoder", "file-inspector"}
    assert request("preview", manifest()) == {"manifest": SPEC, "installed_version": None}
    assert service.vault_revision == revision
    installed = request("install-local", manifest())["plugin"]
    assert installed["source"] == "local" and not installed["enabled"]
    installed["steps"].clear()
    run = dict(LOCAL, operation="apply", text=" \tكي123\r\n۴٥ 🙂  ")
    with pytest.raises(ValueError):
        request("run", run)
    with pytest.raises(ValueError):
        request("install-local", manifest())
    request("enable", ALLOW_LOCAL)
    revision = service.vault_revision
    request("enable", ALLOW_LOCAL)
    assert request("run", run) == {"text": "کی۱۲۳\n۴۵ 🙂"}
    assert service.vault_revision == revision
    assert not any(SPEC["id"].encode() in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    service.lock()
    with pytest.raises(VaultError):
        request("list", {})
    service.create_account("کوه", "", PASSWORD, PASSWORD, True, True)
    assert request("list", {"query": "local."}) == {"plugins": []}
    with pytest.raises(ValueError):
        request("run", run)
    service.unlock_account("باران", PASSWORD)
    assert request("list", {"query": "فارسی"})["plugins"][0]["enabled"]
    assert request("preview", manifest(version=2))["installed_version"] == 1
    assert not request("update", manifest(version=2, steps=["trim"]))["plugin"]["enabled"]
    with pytest.raises(ValueError):
        request("run", run)
    for version in (1, 2):
        with pytest.raises(ValueError):
            request("update", manifest(version=version))
    with pytest.raises(ValueError):
        request("enable", ALLOW_LOCAL)
    request("enable", dict(ALLOW_LOCAL, version="2"))
    assert request("run", run)["text"] == run["text"].strip()
    assert request("remove", LOCAL) == {"removed": LOCAL["id"]}
    service.unlock_account("باران", PASSWORD)
    with pytest.raises(ValueError):
        request("run", run)


def test_stale_session_cannot_run_disabled_plugin(tmp_path, service):
    service.plugin_request("install", ENCODER)
    service.plugin_request("enable", ALLOW_ENCODER)
    stale = KelidService(tmp_path)
    stale.unlock_account("باران", PASSWORD)
    service.plugin_request("disable", ENCODER)
    with pytest.raises(VaultConflict):
        stale.plugin_request("run", dict(ENCODER, operation="encode", text="abc"))
    assert not stale.unlocked


def test_failed_write_does_not_activate(service, monkeypatch):
    service.plugin_request("install", ENCODER)

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(service.store, "save", fail)
    with pytest.raises(OSError):
        service.plugin_request("enable", ALLOW_ENCODER)
    assert not service.data["plugins"]["persian-encoder"]["enabled"]
    service.unlock_account("باران", PASSWORD)
    assert not service.data["plugins"]["persian-encoder"]["enabled"]


def test_backup_revalidates_and_deactivates(service, tmp_path):
    for action, body in [("install", ENCODER), ("install-local", manifest()),
                         ("enable", ALLOW_LOCAL), ("enable", ALLOW_ENCODER)]:
        service.plugin_request(action, body)
    target = KelidService(tmp_path / "restore")
    target.import_backup(service.export_backup(PASSWORD), PASSWORD, "ابر", PASSWORD)
    installed = [p for p in target.plugin_request("list", {})["plugins"] if p["installed"]]
    assert len(installed) == 2 and not any(p["enabled"] or p["grants"] for p in installed)
    target.plugin_request("enable", ALLOW_LOCAL)
    assert target.plugin_request("run", dict(LOCAL, operation="apply", text="9"))["text"] == "۹"
    service.data["plugins"][LOCAL["id"]]["manifest"]["steps"] = ["unknown"]
    with pytest.raises(VaultError):
        target.import_backup(service.export_backup(PASSWORD), PASSWORD, "باغ", PASSWORD)
    assert len(target.accounts()) == 1


@pytest.mark.parametrize("changes", [
    {"schema": True}, {"schema": 2}, {"version": False}, {"version": 0}, {"version": 1.0},
    ENCODER, {"id": "local../abc"}, {"id": "local.a\n"}, {"name": "<b>html</b>"},
    {"name": "a\u202eb"}, {"steps": []}, {"steps": ["trim"] * 9}, {"steps": [{}]},
    {"steps": ["exec"]}, {"code": "untrusted"}, {"url": "https://example.org"},
])
def test_invalid_manifest_is_rejected_without_state_change(changes):
    registry = {}
    with pytest.raises(ValueError):
        plugins.request(registry, "install-local", manifest(**changes))
    assert not registry


def test_strict_format_and_capacity():
    registry = {}
    for raw in ('{"schema":1,' + manifest()["manifest"][1:], " " * plugins.MAX_MANIFEST + "{}",
                "[]", "\ud800", "[" * 1100 + "]" * 1100):
        with pytest.raises(ValueError):
            plugins.request(registry, "preview", {"manifest": raw})
    for index in range(plugins.MAX_LOCAL):
        plugins.request(registry, "install-local", manifest(id=f"local.a{index}"))
    with pytest.raises(ValueError):
        plugins.request(registry, "install-local", manifest())
    plugins.request(registry, "update", manifest(id="local.a0", version=2))
    plugins.request(registry, "install", ENCODER)
    assert plugins.validate_registry(registry) == registry


def test_base42_full_limit_and_rejected_inputs():
    registry = {}
    plugins.request(registry, "install", ENCODER)
    plugins.request(registry, "enable", ALLOW_ENCODER)
    text = "🙂" * (plugins.MAX_TEXT // 4)
    body = dict(ENCODER, operation="encode", text=text)
    encoded = plugins.request(registry, "run", body)["text"]
    assert len(encoded.encode()) == plugins.MAX_ENCODED
    assert len(json.dumps(dict(body, text=encoded))) < plugins.MAX_REQUEST
    assert plugins.request(registry, "run", dict(body, operation="decode", text=encoded))["text"] == text
    for invalid in [dict(body, text=text + "0"), dict(body, text="\ud800"), dict(body, path="key"),
                    dict(body, operation="apply"), dict(body, operation="decode", text="secret")]:
        with pytest.raises(ValueError) as err:
            plugins.request(registry, "run", invalid)
        assert "secret" not in str(err.value)


def test_inspector_binary_limit_and_invalid_base64():
    registry = {}
    inspector = {"id": "file-inspector"}
    plugins.request(registry, "install", inspector)
    plugins.request(registry, "enable", dict(inspector, grant="file.inspect", version="1"))
    body = {"id": "file-inspector", "operation": "inspect"}
    for raw in (b"", bytes(range(256)) * (plugins.MAX_BINARY // 256)):
        result = plugins.request(registry, "run", dict(body, data=base64.b64encode(raw).decode()))
        assert result == {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    for data in ("?", "💡", base64.b64encode(raw + b"0").decode()):
        with pytest.raises(ValueError):
            plugins.request(registry, "run", dict(body, data=data))


def test_plugin_cli(service, tmp_path, monkeypatch, capsysbinary):
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: PASSWORD)

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["kelid", "--data-dir", str(tmp_path), "plugin", "--account", "باران", *args])
        cli.main()
        return capsysbinary.readouterr().out

    assert json.loads(invoke("preview", str(EXAMPLE)))["manifest"] == SPEC
    invoke("install-local", str(EXAMPLE))
    invoke("enable", SPEC["id"], "--grant", "text.apply")
    assert json.loads(invoke("capabilities"))["schema"] == 1
    output = tmp_path / "share.kelidplugin"
    invoke("export", SPEC["id"], "--output", str(output))
    assert json.loads(output.read_text("utf-8")) == SPEC
    with pytest.raises(SystemExit) as exc:
        invoke("export", SPEC["id"], "--output", str(output))
    assert exc.value.code == 2
    assert json.loads(output.read_text("utf-8")) == SPEC
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b" 123\r\n")))
    assert invoke("run", SPEC["id"], "apply") == "۱۲۳".encode()
    assert json.loads(invoke("disable-all")) == {"disabled": 1}


def test_plugin_http_authorization_and_private_audit(tmp_path):
    server = KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path), "local-test")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(path, body, expected=200, session="A" * 32, token="local-test"):
        headers = {"X-Kelid-Token": token, "X-Kelid-Session": session, "Content-Type": "application/json"}
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        req = Request(f"http://127.0.0.1:{server.server_port}/api/{path}", data=raw, headers=headers)
        try:
            with urlopen(req, timeout=10) as response:
                assert response.status == expected
                return json.load(response)
        except HTTPError as exc:
            assert exc.code == expected
            return json.load(exc)

    try:
        post("plugins/list", {}, 403, token="bad")
        post("plugins/list", {}, 400)
        post("accounts/create", dict(reminder="باران", password=PASSWORD, password_confirmation=PASSWORD,
                                     read_reminder_guide=True, remembered_password=True))
        post("plugins/list", {}, 400, session="B" * 32)
        post("plugins/capabilities", {}, 400, session="B" * 32)
        post("plugins/disable-all", {}, 400, session="B" * 32)
        assert post("plugins/capabilities", {})["limits"]["manifest"] == plugins.MAX_MANIFEST
        post("plugins/list", b" " * 65537, 400)
        post("plugins/install", b'{"id":"abc","id":"persian-encoder"}', 400)
        post("plugins/install-local", manifest())
        post("plugins/enable", LOCAL, 400)
        post("plugins/enable", dict(ALLOW_LOCAL, grant="file.inspect"), 400)
        post("plugins/enable", ALLOW_LOCAL, 400, session="B" * 32)
        post("plugins/enable", ALLOW_LOCAL)
        assert json.loads(post("plugins/export", LOCAL)["manifest"]) == SPEC
        run = dict(LOCAL, operation="apply", text="sensitive-input-12")
        assert post("plugins/run", run) == {"text": "sensitive-input-۱۲"}
        post("plugins/disable", LOCAL)
        post("plugins/run", run, 400)
        post("plugins/enable", ALLOW_LOCAL)
        assert post("plugins/disable-all", {}) == {"disabled": 1}
        post("plugins/run", run, 400)
        post("plugins/remove", LOCAL)
        post("accounts/lock", {})
        post("plugins/list", {}, 400)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    audit = server.audit.path.read_text("utf-8")
    assert all(secret not in audit for secret in ("sensitive-input", PASSWORD, SPEC["id"], SPEC["name"]))
    events = [json.loads(line) for line in audit.splitlines()]
    assert {e["result"] for e in events if e["section"] == "plugins"
            and e["operation"] == "api.plugins.run"} == {"success", "failure"}
    assert any(e["operation"] == "api.plugins.disable-all" and e["result"] == "success" for e in events)


def test_capabilities_are_current_and_detached():
    info = plugins.request({}, "capabilities", {})
    assert info["limits"]["local"] == plugins.MAX_LOCAL
    info["permissions"]["apply"].clear()
    assert plugins.capabilities()["permissions"]["apply"]["id"] == "text.apply"
    for step in info["steps"]:
        assert plugins.request({}, "preview", manifest(steps=[step]))["manifest"]["steps"] == [step]
    info["steps"].clear()
    assert "sha256" in plugins.request({}, "capabilities", {})["steps"]
    for action in ("disable-all", "capabilities"):
        with pytest.raises(ValueError):
            plugins.request({}, action, {"id": "text-stats"})


@pytest.mark.parametrize(("text", "words", "lines"), [
    ("", 0, 0), ("   ", 0, 1), ("سلام\r\nدنیا 🙂\n", 3, 2), ("می‌روم\t123", 2, 1),
])
def test_text_stats(text, words, lines):
    registry = {}
    plugin = {"id": "text-stats"}
    body = dict(plugin, operation="count", text=text)
    plugins.request(registry, "install", plugin)
    with pytest.raises(ValueError):
        plugins.request(registry, "run", body)
    plugins.request(registry, "enable", dict(plugin, grant="text.count", version="1"))
    assert plugins.request(registry, "run", body) == {
        "bytes": len(text.encode()), "characters": len(text), "words": words, "lines": lines,
    }
    for invalid in [dict(body, text="a" * (plugins.MAX_TEXT + 1)), dict(body, data=""),
                    dict(body, operation="encode")]:
        with pytest.raises(ValueError):
            plugins.request(registry, "run", invalid)


def test_disable_all_is_atomic_persistent_and_idempotent(service, monkeypatch):
    request = service.plugin_request
    request("install", ENCODER)
    request("enable", ALLOW_ENCODER)
    request("install-local", manifest())
    request("enable", ALLOW_LOCAL)
    request("install", {"id": "text-stats"})
    before = request("list", {})

    def fail(*args, **kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(service.store, "save", fail)
        with pytest.raises(OSError):
            request("disable-all", {})
        assert request("list", {}) == before
    assert request("disable-all", {}) == {"disabled": 2}
    revision = service.vault_revision
    assert request("disable-all", {}) == {"disabled": 0}
    assert service.vault_revision == revision
    service.unlock_account("باران", PASSWORD)
    installed = [p for p in request("list", {})["plugins"] if p["installed"]]
    assert len(installed) == 3 and not any(p["enabled"] or p["grants"] for p in installed)
    assert json.loads(request("export", LOCAL)["manifest"]) == SPEC


def test_explicit_scopes_replace_previous_consent_and_gate_runtime(service, monkeypatch):
    request = service.plugin_request
    request("install", ENCODER)
    encode = dict(ENCODER, operation="encode", text="سلام")
    response = request("enable", dict(ALLOW_ENCODER, grant="text.encode"))
    assert response["plugin"]["grants"] == ["text.encode"]
    response["plugin"]["grants"].append("text.decode")
    service.lock()
    service.unlock_account("باران", PASSWORD)
    encoded = request("run", encode)["text"]
    decode = dict(ENCODER, operation="decode", text=encoded)
    with monkeypatch.context() as patch:
        patch.setattr(plugins.runtime, "run", lambda *args: pytest.fail("ungranted operation reached runtime"))
        with pytest.raises(ValueError):
            request("run", decode)
    request("enable", dict(ALLOW_ENCODER, grant="text.decode"))
    assert request("run", decode)["text"] == encode["text"]
    with pytest.raises(ValueError):
        request("run", encode)
    assert request("disable", ENCODER)["plugin"]["grants"] == []
    assert service.data["plugins"][ENCODER["id"]] == {"enabled": False}
    with pytest.raises(ValueError):
        request("run", decode)


def test_invalid_consent_never_changes_existing_permissions():
    registry = {}
    plugins.request(registry, "install", ENCODER)
    plugins.request(registry, "enable", dict(ALLOW_ENCODER, grant="text.decode"))
    for grant in ["", "text.encode,", "text.encode,text.encode", "text.apply", "file.inspect",
                  "text.encode,text.count", " text.encode", "TEXT.ENCODE", "a" * 257, ["text.encode"]]:
        with pytest.raises(ValueError):
            plugins.request(registry, "enable", dict(ALLOW_ENCODER, grant=grant))
    for body in [ENCODER, dict(ALLOW_ENCODER, version="01"), dict(ALLOW_ENCODER, extra="1")]:
        with pytest.raises(ValueError):
            plugins.request(registry, "enable", body)
    assert registry[ENCODER["id"]]["grants"] == ["text.decode"]


def test_legacy_and_changed_versions_require_new_consent():
    pid = ENCODER["id"]
    legacy = {pid: {"enabled": True}}
    disabled = {pid: {"enabled": False}}
    assert plugins.validate_registry(legacy) == disabled
    assert plugins.validate_registry({LOCAL["id"]: {"enabled": True, "manifest": SPEC}}) == {
        LOCAL["id"]: {"enabled": False, "manifest": SPEC}
    }
    active = dict(enabled=True, grant_version=1, grants=["text.encode"])
    assert plugins.validate_registry({pid: dict(active, grant_version=2)}) == disabled
    for entry in [dict(active, grant_version=True), dict(active, enabled=False),
                  {"enabled": True, "grants": ["text.encode"]}, {"enabled": True, "grant_version": 1},
                  *(dict(active, grants=value) for value in (None, [], [{}], "text.encode", ["text.count"]))]:
        with pytest.raises(ValueError):
            plugins.validate_registry({pid: entry}, restoring=True)


def test_cli_consent_requires_terminal_or_explicit_flag(service, monkeypatch):
    pid = ENCODER["id"]
    service.plugin_request("install", ENCODER)
    stdin = io.StringIO("y\nno\nبله\n")
    monkeypatch.setattr(sys, "stdin", stdin)
    with pytest.raises(ValueError, match="--grant"):
        cli._plugin_consent(service, pid, None)
    monkeypatch.setattr(stdin, "isatty", lambda: True)
    assert cli._plugin_consent(service, pid, None) == ALLOW_ENCODER
    with pytest.raises(ValueError):
        cli._plugin_consent(service, pid, None)
    assert cli._plugin_consent(service, pid, None) == ALLOW_ENCODER
    with pytest.raises(ValueError):
        cli._plugin_consent(service, pid, None)
