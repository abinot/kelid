"""Interrupt a disposable child at each durable boundary of a two-file save."""

import json
import multiprocessing
import os

import pytest

from kelid import vault
from kelid.service import KelidService
from kelid.vault import VaultConflict, VaultError

PASSWORD = "Temporary process crash fixture! 2026"


def interrupt(root, action, point):
    client = KelidService(root)
    if action != "create":
        client.unlock_account("ابر", PASSWORD)
    replace = vault._replace

    def stop_after(temporary, path):
        replace(temporary, path)
        kind = "vault" if path.suffix == ".kvlt" else path.name
        if kind == point:
            os._exit(79)  # No context manager cleanup in this child.

    vault._replace = stop_after
    if action == "create":
        client.create_account("کاج", "private fixture", PASSWORD, PASSWORD, True, True)
    elif action == "rotate":
        client.rotate_keyset(client.selected_keyset_uuid, "برگ")
    else:
        client.rename_account("کاج")


def stop_child(root, action, point):
    child = multiprocessing.get_context("spawn").Process(target=interrupt, args=(root, action, point))
    child.start()
    child.join(20)
    if child.is_alive():
        child.terminate()
        child.join(5)
    assert child.exitcode == 79
    marker = root / ".kelid-pending.json"
    raw = marker.read_bytes()
    for forbidden in (b"private fixture", PASSWORD.encode(), b"rsa_private", b"ed25519_private"):
        assert forbidden not in raw
    return marker


@pytest.mark.parametrize("point", [".kelid-pending.json", "vault", "registry.json"])
@pytest.mark.parametrize("action", ["create", "rename", "rotate"])
def test_crash_and_reopen(tmp_path, action, point):
    existing = KelidService(tmp_path)
    if action != "create":
        existing.create_account("ابر", "private fixture", PASSWORD, PASSWORD, True, True)
    marker = stop_child(tmp_path, action, point)
    committed = point != ".kelid-pending.json"
    # Also exercise a client that was already running before the writer died.
    accounts = existing.accounts() if point == "vault" else KelidService(tmp_path).accounts()
    assert not marker.exists() and not list(tmp_path.glob(".kelid-*"))
    fresh = KelidService(tmp_path)
    assert fresh.accounts() == accounts
    if not committed and action == "create":
        assert not accounts and not list(tmp_path.glob("*.kvlt"))
        return
    name = "کاج" if committed and action != "rotate" else "ابر"
    state = fresh.unlock_account(name, PASSWORD)
    assert state["account_description"] == "private fixture"
    active = next(k for k in state["keysets"] if k["selected"])
    assert accounts[0]["fingerprint"] == active["fingerprint"]
    assert active["generation"] == (2 if action == "rotate" and committed else 1)
    if action == "rename":
        assert active["reminder"] == name


def test_recovery_refuses_unrelated_registry_change(tmp_path):
    marker = stop_child(tmp_path, "create", "vault")
    registry = tmp_path / "registry.json"
    changed = json.dumps({"version": 1, "accounts": [], "other": 1}).encode()
    registry.write_bytes(changed)
    with pytest.raises(VaultConflict):
        KelidService(tmp_path)
    assert registry.read_bytes() == changed and marker.exists()


def test_unreadable_record_preserves_both_files(tmp_path):
    marker = stop_child(tmp_path, "create", "vault")
    marker.write_bytes(marker.read_bytes()[:-1])
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(VaultError):
        KelidService(tmp_path)
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
