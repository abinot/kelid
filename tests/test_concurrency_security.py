"""Regression tests for stale vault sessions and password changes."""

import multiprocessing
import time

import pytest

from kelid.service import KelidService
from kelid.vault import VaultConflict, VaultStore, WrongPassword


OLD = "Old independent passphrase 2026!"
NEW = "New independent passphrase 2026!"


def _two_sessions(tmp_path):
    first = KelidService(tmp_path)
    first.create_account("درخت", "", OLD, OLD, True, True)
    second = KelidService(tmp_path)
    second.unlock_account("درخت", OLD)
    return first, second


def test_stale_session_cannot_restore_old_password(tmp_path):
    first, second = _two_sessions(tmp_path)
    first.change_password(OLD, NEW, NEW)

    with pytest.raises(VaultConflict):
        second.update_account_description("stale write")
    assert not second.unlocked

    fresh = KelidService(tmp_path)
    fresh.unlock_account("درخت", NEW)
    with pytest.raises(WrongPassword):
        KelidService(tmp_path).unlock_account("درخت", OLD)


def test_stale_session_cannot_erase_new_keyset(tmp_path):
    first, second = _two_sessions(tmp_path)
    first.add_keyset("کوه")

    with pytest.raises(VaultConflict):
        second.update_account_description("stale write")

    fresh = KelidService(tmp_path)
    fresh.unlock_account("درخت", OLD)
    assert len(fresh.state()["keysets"]) == 2


def _rename_in_process(root, account_uuid, reminder, start):
    store = VaultStore(root)
    original_read = store._read_registry

    def slow_read():
        result = original_read()
        time.sleep(0.15)
        return result

    store._read_registry = slow_read
    start.wait(timeout=10)
    store.rename_account(account_uuid, reminder)


def test_registry_updates_from_two_processes_are_not_lost(tmp_path):
    store = VaultStore(tmp_path)
    one, _, _ = store.create_account("درخت", "", OLD)
    two, _, _ = store.create_account("کوه", "", NEW)
    context = multiprocessing.get_context("spawn")
    start = context.Event()
    workers = [
        context.Process(target=_rename_in_process, args=(str(tmp_path), one["account_uuid"], "باران", start)),
        context.Process(target=_rename_in_process, args=(str(tmp_path), two["account_uuid"], "سرو", start)),
    ]
    for worker in workers:
        worker.start()
    start.set()
    for worker in workers:
        worker.join(timeout=15)
        if worker.is_alive():
            worker.terminate()
            worker.join(timeout=3)
        assert worker.exitcode == 0
    assert {item["reminder"] for item in store.list_accounts()} == {"باران", "سرو"}
