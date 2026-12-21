"""Session lifetime and per-route access rules for the local API."""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from kelid.audit import AuditTrail
from kelid.service import KelidService
from kelid.vault import VaultError
from kelid.web_transfer import IDLE_SECONDS as TRANSFER_TIMEOUT, TransferSlot

DEFAULT_IDLE_SECONDS = 15 * 60
OPEN = frozenset({"/api/accounts/create", "/api/accounts/unlock", "/api/backup/import"})
MANAGEMENT = frozenset({"/api/sessions/list", "/api/sessions/lock"})
OPTIONAL = frozenset({
    "/api/state", "/api/audit/event", "/api/password/check", "/api/inspect",
    "/api/keysets/transition/verify", "/api/decrypt", "/api/encrypt/message", "/api/encrypt/files",
})
PASSIVE = frozenset({"/api/state", "/api/audit/event", "/api/audit/list", "/api/password/check"})


def elapsed_time() -> float:
    """Include suspended time on platforms with a boot-time clock."""
    if hasattr(time, "CLOCK_BOOTTIME"):
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    return time.monotonic()


@dataclass
class _Session:
    client: KelidService
    last_active: float
    lock: threading.RLock = field(default_factory=threading.RLock)
    reference: str = field(default_factory=lambda: secrets.token_hex(8))
    transfer: TransferSlot = field(default_factory=TransferSlot)


class SessionManager:
    """Hold only a single session lock during each account operation."""

    def __init__(self, service: KelidService, idle_seconds: int, clock: Callable[[], float] = elapsed_time):
        if type(idle_seconds) is not int or idle_seconds <= 0:
            raise ValueError("زمان قفل خودکار باید مثبت باشد.")
        if service.unlocked:
            raise ValueError("سرویس پیش‌فرض باید قفل باشد.")
        self.service = service
        self.audit = AuditTrail(service.store.root)
        self.idle_seconds = idle_seconds
        self.clock = clock
        self._entries: dict[str, _Session] = {}
        self._guard = threading.RLock()

    @staticmethod
    def valid_session_id(value: str | None) -> bool:
        return bool(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{20,128}", value))

    def _snapshot(self):
        with self._guard:
            return tuple(self._entries.items())

    def _entry(self, sid: str, *, create: bool = False) -> _Session | None:
        if not self.valid_session_id(sid):
            return None
        with self._guard:
            entry = self._entries.get(sid)
            if create and entry is None:
                entry = _Session(KelidService(self.service.store.root), self.clock())
                self._entries[sid] = entry
            return entry

    def _drop(self, sid: str, entry: _Session, action: str = "") -> bool:
        # Called with the entry locked. An expired request cannot close a replacement.
        with self._guard:
            if self._entries.get(sid) is not entry:
                return False
            del self._entries[sid]
        account_uuid = entry.client.account_uuid
        entry.transfer.clear()
        entry.client.clear_session()
        if action and account_uuid:
            try:
                self.audit.record(action=action, account_uuid=account_uuid, session_id=sid)
            except OSError:
                pass  # Failure to append an audit event must not keep a key in memory.
        return True

    def _live(self, sid: str, entry: _Session) -> bool:
        if self._entry(sid) is not entry:
            return False
        if self.clock() - entry.last_active >= self.idle_seconds:
            self._drop(sid, entry, "api.sessions.expire")
            return False
        return True

    def expire_idle(self) -> None:
        for sid, entry in self._snapshot():
            if self.clock() - entry.last_active < self.idle_seconds and not entry.transfer.token:
                continue
            if entry.lock.acquire(blocking=False):
                try:
                    if self._live(sid, entry):
                        entry.transfer.expire(self.clock())
                finally:
                    entry.lock.release()

    def get_session(self, sid: str, *, create: bool = False) -> KelidService | None:
        entry = self._entry(sid, create=create)
        if entry is not None:
            with entry.lock:
                if self._live(sid, entry):
                    return entry.client
        return None

    @contextmanager
    def access(self, path: str, sid: str) -> Iterator[KelidService]:
        """Unknown routes require an unlocked account. Polls never renew a lease."""
        if path in MANAGEMENT:
            yield self.service
            return
        entry = self._entry(sid, create=path in OPEN)
        if entry is None:
            if path in OPTIONAL:
                yield self.service
                return
            raise VaultError("نشست معتبر لازم است. حساب را دوباره باز کنید.")
        with entry.lock:
            if not self._live(sid, entry):
                if path == "/api/state":
                    yield self.service
                    return
                raise VaultError("نشست بسته شده است. حساب را دوباره باز کنید.")
            client = entry.client
            try:
                if not client.unlocked and path not in OPEN:
                    raise VaultError("ابتدا حساب را باز کنید.")
                if path in OPEN or path == "/api/password/change":
                    entry.transfer.clear()
                yield client
                if client.unlocked and path not in PASSIVE:
                    entry.last_active = self.clock()
            finally:
                if not client.unlocked:
                    self._drop(sid, entry)

    def transfer_request(self, sid: str, account: str, action: str, body: dict,
                         token: str, number: str, raw: bytes) -> dict | bytes:
        with self.access("/api/large/" + action, sid) as client:
            entry = self._entry(sid)
            if entry is None or client.account_uuid != account:
                raise VaultError("نشست بسته شده است.")
            slot = entry.transfer
            slot.expire(self.clock())
            result = slot.start(client, body) if action == "start" else slot.step(client, action, token, number, raw)
            if slot.token:
                slot.deadline = self.clock() + TRANSFER_TIMEOUT
            return result

    def active_sessions(self, viewer: str | None = None) -> list[dict[str, Any]]:
        result = []
        for sid, entry in self._snapshot():
            with entry.lock:
                if not self._live(sid, entry) or not entry.client.unlocked:
                    continue
                client = entry.client
                name = next((a["reminder"] for a in client.accounts() if a["uuid"] == client.account_uuid), None)
                row = {"account_uuid": client.account_uuid, "account": name, "status": "unlocked",
                       "session_ref": entry.reference}
                # Internal callers may enumerate ids. HTTP callers get their own only.
                if viewer is None or viewer == sid:
                    row["session_id"] = sid
                    row["idle_remaining"] = max(0, self.idle_seconds - (self.clock() - entry.last_active))
                result.append(row)
        return result

    def lock_session(self, sid: str) -> bool:
        entry = self._entry(sid)
        if entry is None:
            return False
        with entry.lock:
            return self._drop(sid, entry, "api.sessions.lock")

    def invalidate_account_sessions(self, account_uuid: str, keep_session_id: str) -> None:
        for sid, entry in self._snapshot():
            if sid != keep_session_id:
                with entry.lock:
                    if entry.client.account_uuid == account_uuid:
                        self._drop(sid, entry)

    def close_sessions(self) -> None:
        for sid, entry in self._snapshot():
            with entry.lock:
                self._drop(sid, entry)
