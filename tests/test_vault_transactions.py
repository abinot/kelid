"""Only committed vault changes may be visible to the next service call."""

import json
import os
import threading
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from kelid.server import KelidHTTPServer
from kelid.service import KelidService
from kelid.vault import VaultConflict, VaultError

PASSWORD = "Local transaction test fixture! 2026"
VECTORS = Path(__file__).parents[1] / "protocol" / "klp-1.0" / "vectors"


@pytest.fixture
def service(tmp_path):
    client = KelidService(tmp_path)
    client.create_account("درخت", "", PASSWORD, PASSWORD, True, True)
    return client


def reopen(service, name="درخت"):
    fresh = KelidService(service.store.root)
    fresh.unlock_account(name, PASSWORD)
    return fresh


def test_failed_delete_cannot_leak_into_later_save(service):
    service.add_contact("کوه", (VECTORS / "old-public.kelid").read_bytes())
    cid = service.data["contacts"][0]["uuid"]
    service.create_group("گروه", [cid])
    before = deepcopy(service.data)
    revision = service.vault_revision
    with patch.object(service.store, "save", side_effect=OSError("disk full")):
        with pytest.raises(OSError):
            service.delete_contact(cid)
    assert service.data == before and service.vault_revision == revision
    service.update_account_description("تغییر دیگر")
    fresh = reopen(service)
    for field in ("contacts", "groups", "reminders"):
        assert fresh.data[field] == before[field]
    assert fresh.data["description"] == "تغییر دیگر"


def test_failed_contact_transition_does_not_change_trusted_key(service):
    service.add_contact("کوه", (VECTORS / "old-public.kelid").read_bytes())
    cid = service.data["contacts"][0]["uuid"]
    statement = (VECTORS / "transition.kelid").read_bytes()
    before = deepcopy(service.data)
    with patch.object(service.store, "save", side_effect=OSError):
        with pytest.raises(OSError):
            service.accept_key_transition(cid, statement)
    assert service.data == before
    service.accept_key_transition(cid, statement)
    assert reopen(service).data["contacts"][0]["generation"] == 2


def test_failed_key_edits_preserve_selection_and_history(service):
    first = service.selected_keyset_uuid
    service.add_keyset("ابر")
    active = service.selected_keyset_uuid
    exported = service.export_keyset(active, PASSWORD)
    before = deepcopy(service.data)
    actions = [
        lambda: service.select_keyset(first),
        lambda: service.set_keyset_status(active, "revoked"),
        lambda: service.rotate_keyset(active, "سرو"),
        lambda: service.import_keyset(exported, PASSWORD, "آینه"),
        lambda: service.add_keyset("چشمه"),
    ]
    with patch.object(service.store, "save", side_effect=OSError):
        for action in actions:
            with pytest.raises(OSError):
                action()
            assert service.selected_keyset_uuid == active
            assert service.data == before
    service.update_account_description("نمونه")
    fresh = reopen(service)
    assert fresh.selected_keyset_uuid == active
    assert len(fresh.data["keysets"]) == 2


def test_rename_checks_vault_before_changing_registry(service):
    with patch.object(service.store, "save", side_effect=OSError):
        with pytest.raises(OSError):
            service.rename_account("ابر")
    assert service.accounts()[0]["reminder"] == "درخت"
    assert reopen(service).state()["keysets"][0]["reminder"] == "درخت"


def test_registry_failure_restores_exact_vault_and_allows_retry(service):
    revision = service.vault_revision
    first = service.selected_keyset_uuid
    before = deepcopy(service.data)
    with patch.object(service.store, "_write_registry", side_effect=OSError("disk full")):
        for action in (lambda: service.rename_account("ابر"),
                       lambda: service.rotate_keyset(first, "آبشار")):
            with pytest.raises(OSError):
                action()
            assert service.store.vault_revision(service.account_uuid) == revision
            assert service.data == before and service.selected_keyset_uuid == first
            assert service.vault_revision == revision
    assert not list(service.store.root.glob(".kelid-*"))
    service.rename_account("ابر")
    fresh = reopen(service, "ابر")
    assert fresh.state()["keysets"][0]["reminder"] == "ابر"
    assert len(fresh.data["keysets"]) == 1


def test_private_change_never_rewrites_public_registry(service):
    with patch.object(service.store, "_write_registry", side_effect=AssertionError):
        service.update_account_description("توضیح")
        service.update_keyset_reminder(service.selected_keyset_uuid, "کاج", "")
    service.rename_account("برگ")
    fresh = reopen(service, "برگ")
    assert fresh.state()["keysets"][0]["reminder"] == "کاج"
    assert fresh.state()["account_description"] == "توضیح"


def test_failed_registration_leaves_no_orphan_or_session_change(service):
    backup = service.export_backup(PASSWORD)
    root = service.store.root
    before = set(root.glob("*.kvlt"))
    original = service.account_uuid
    with patch.object(service.store, "_write_registry", side_effect=OSError):
        with pytest.raises(OSError):
            service.create_account("ابر", "", PASSWORD, PASSWORD, True, True)
        with pytest.raises(OSError):
            service.import_backup(backup, PASSWORD, "برگ", PASSWORD)
    assert set(root.glob("*.kvlt")) == before
    assert service.account_uuid == original and len(service.accounts()) == 1


def test_concurrent_rename_does_not_overwrite_newer_keys(service):
    other = reopen(service)
    service.add_keyset("رود")
    with pytest.raises(VaultConflict):
        other.rename_account("ماه")
    assert not other.unlocked
    assert reopen(service).selected_keyset_uuid == service.selected_keyset_uuid


@pytest.mark.parametrize("target", ["vault", "registry"])
def test_failed_replace_preserves_both_files(service, target):
    store = service.store
    path = store._account_path(service.account_uuid)
    registry = store.registry_path
    before = path.read_bytes(), registry.read_bytes()
    replace = os.replace

    def reject_one_file(source, destination):
        if destination == (path if target == "vault" else registry):
            raise OSError("replace failed")
        replace(source, destination)

    with patch.object(os, "replace", reject_one_file), pytest.raises(OSError):
        service.rename_account("ابر")
    assert before == (path.read_bytes(), registry.read_bytes())
    assert service.unlocked and not list(store.root.glob(".kelid-*"))
    assert reopen(service).state()["active_account_reminder"] == "درخت"


def test_late_registry_exception_does_not_remove_committed_vault(service):
    write = service.store._write_registry

    def late_failure(registry):
        write(registry)
        raise OSError("after replacement")

    with patch.object(service.store, "_write_registry", late_failure):
        service.rename_account("چشمه")
        service.create_account("کاج", "", PASSWORD, PASSWORD, True, True)
    assert reopen(service, "چشمه").state()["keysets"][0]["reminder"] == "چشمه"
    assert reopen(service, "کاج").account_uuid == service.account_uuid


def test_failed_rollback_locks_session(service):
    replace = os.replace
    calls = 0

    def fail_after_first_file(source, destination):
        nonlocal calls
        if destination != service.store.pending_path:
            calls += 1
            if calls > 1:
                raise OSError("write unavailable")
        replace(source, destination)

    with patch.object(os, "replace", fail_after_first_file), pytest.raises(VaultConflict):
        service.rename_account("سپیده")
    assert calls >= 3
    assert not service.unlocked and service.vault_revision is None
    assert service.selected_keyset_uuid is None and service.data is None


def test_registry_name_collision_and_wrong_type_are_isolated(service):
    second = KelidService(service.store.root)
    second.create_account("سرو", "", PASSWORD, PASSWORD, True, True)
    before = deepcopy(service.data)
    with pytest.raises(VaultError):
        service.rename_account("سرو")
    with pytest.raises(TypeError):
        service.update_keyset_reminder(service.selected_keyset_uuid, "تغییر", None)
    assert service.data == before and reopen(service).data["reminders"] == before["reminders"]


def test_failed_http_delete_then_successful_edit(tmp_path):
    token = "local-http-test-token"
    sid = "transaction-fixture-session"
    server = KelidHTTPServer(("127.0.0.1", 0), KelidService(tmp_path), token)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(path, body):
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/{path}", json.dumps(body).encode(),
            {"X-Kelid-Token": token, "X-Kelid-Session": sid, "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response)["state"]

    try:
        session = server.get_session(sid, create=True)
        session.create_account("درخت", "", PASSWORD, PASSWORD, True, True)
        session.add_contact("کوه", (VECTORS / "old-public.kelid").read_bytes())
        cid = session.data["contacts"][0]["uuid"]
        with patch.object(session.store, "save", side_effect=OSError("internal I/O detail")):
            with pytest.raises(HTTPError) as failed:
                post("contacts/delete", {"uuid": cid})
            assert failed.value.code == 500
            assert b"internal I/O detail" not in failed.value.read()
        state = post("accounts/description", {"description": "بعد از خطا"})
        assert state["contacts"][0]["uuid"] == cid
        assert reopen(session).data["contacts"][0]["uuid"] == cid
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
        server.lock_session(sid)
