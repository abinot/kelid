"""Privacy-preserving security and activity event storage."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_LOG_BYTES = 4 * 1024 * 1024
_ALLOWED_ACTIONS = {
    "ui.navigate", "ui.account_switch", "ui.account_create_open", "ui.session_lock",
    "ui.key_advanced_open", "ui.file_destination_select", "ui.contact_open",
    "ui.button_click", "ui.form_change",
}
_ALLOWED_SECTIONS = {"home", "message", "files", "decrypt", "keys", "contacts", "groups", "backup", "audit", "plugins", "tools"}
_ALLOWED_CONTROLS = {
    'account-description',
    'account-description-edit',
    'account-password',
    'account-password-confirm',
    'account-reminder',
    'account-reminder-edit',
    'account-switcher',
    'audit-list',
    'audit-search',
    'backup-export-password',
    'backup-import-file',
    'backup-import-password',
    'backup-new-password',
    'backup-new-reminder',
    'change-password',
    'choose-output-dir',
    'confirm-cancel',
    'confirm-copy',
    'confirm-dialog',
    'confirm-title',
    'confirm-yes',
    'contact-description',
    'contact-key-file',
    'contact-list',
    'contact-reminder',
    'copy-message',
    'create-account-form',
    'create-dialog',
    'create-group',
    'create-keyset',
    'decrypt-container',
    'decrypt-file',
    'decrypt-message-result',
    'decrypt-output',
    'decrypt-password',
    'decrypt-private-notes',
    'decrypt-public-note',
    'decrypt-signature-tag',
    'decrypt-text',
    'decrypted-files',
    'decrypted-message',
    'download-file-container',
    'download-message',
    'download-restored-archive',
    'encrypt-files',
    'encrypt-message',
    'existing-accounts',
    'export-backup',
    'export-private-key',
    'export-public-key',
    'export-transition',
    'file-include-self',
    'file-input',
    'file-mode',
    'file-output',
    'file-output-details',
    'file-output-name',
    'file-password',
    'file-password-confirm',
    'file-password-options',
    'file-private-note',
    'file-public-note',
    'file-recipient-options',
    'file-recipients',
    'file-sign',
    'folder-input',
    'group-list',
    'group-members',
    'group-name',
    'home-keysets',
    'import-backup',
    'import-contact',
    'import-private-file',
    'import-private-key',
    'import-private-password',
    'import-private-reminder',
    'inspect-container',
    'inspect-output',
    'key-export-password',
    'keyset-list',
    'lock-button',
    'message-include-self',
    'message-mode',
    'message-output',
    'message-output-text',
    'message-password',
    'message-password-confirm',
    'message-password-options',
    'message-private-note',
    'message-public-note',
    'message-recipient-options',
    'message-recipients',
    'message-sign',
    'message-text',
    'navigation',
    'new-account',
    'new-key-description',
    'new-key-reminder',
    'new-password',
    'new-password-confirm',
    'old-password',
    'operation-chart',
    'operation-data',
    'operation-detail',
    'operation-elapsed',
    'operation-monitor',
    'operation-stage',
    'operation-throughput',
    'output-location',
    'page-audit',
    'page-backup',
    'page-contacts',
    'page-decrypt',
    'page-files',
    'page-groups',
    'page-home',
    'page-keys',
    'page-message',
    'page-title',
    'password-strength-bar',
    'password-strength-text',
    'refresh-audit',
    'refresh-sessions',
    'remembered-password',
    'reminder-guide-read',
    'rename-account',
    'rename-keyset-cancel',
    'rename-keyset-description',
    'rename-keyset-dialog',
    'rename-keyset-error',
    'rename-keyset-reminder',
    'rename-keyset-submit',
    'rotate-key-description',
    'rotate-key-reminder',
    'rotate-keyset',
    'rotate-old-select',
    'save-account-description',
    'search-audit',
    'selected-files',
    'session-list',
    'share-keyset-select',
    'share-public-key',
    'signature-identity',
    'start-create',
    'stat-contacts',
    'stat-groups',
    'stat-keysets',
    'stat-local-accounts',
    'suggest-account-reminder',
    'suggest-key-reminder',
    'suggest-rotate-reminder',
    'summary-reminder',
    'toast-region',
    'transition-new',
    'transition-old',
    'transition-reason',
    'unlock-cancel',
    'unlock-dialog',
    'unlock-form',
    'unlock-password',
    'unlock-reminder-label',
    'unlock-submit',
    'verify-transition',
    'verify-transition-file',
    'verify-transition-result',
    'welcome-view',
    'wizard-back',
    'wizard-cancel',
    'wizard-create',
    'wizard-next',
    'wizard-progress',
    'wizard-step',
    'workspace',
    'unnamed-button',
    'unnamed-control',
}
_ALLOWED_API_ACTIONS = {
    "api.sessions.lock", "api.sessions.expire", "api.accounts.create", "api.accounts.unlock", "api.accounts.lock",
    "api.accounts.rename", "api.accounts.description", "api.keysets.create", "api.keysets.rotate",
    "api.keysets.select", "api.keysets.rename", "api.keysets.status", "api.contacts.key-status", "api.keysets.export-public", "api.keysets.transition",
    "api.keysets.transition.verify", "api.keysets.transition.accept", "api.keysets.export-private",
    "api.keysets.import-private", "api.contacts.import", "api.contacts.delete", "api.groups.create",
    "api.groups.delete", "api.encrypt.message", "api.encrypt.files", "api.decrypt", "api.inspect",
    "api.backup.export", "api.backup.import", "api.password.change",
    "api.large.start", "api.large.manifest", "api.large.part", "api.large.finish", "api.large.cancel",
    "api.plugins.list", "api.plugins.preview", "api.plugins.install", "api.plugins.install-local",
    "api.plugins.update", "api.plugins.enable", "api.plugins.disable", "api.plugins.remove", "api.plugins.run",
    "api.plugins.export", "api.plugins.capabilities", "api.plugins.disable-all",
    "api.tools.encode", "api.tools.decode", "api.tools.hash", "api.tools.stats", "api.tools.inspect-file", "api.tools.export",
}


class AuditTrail:
    """Append-only JSONL trail. Request bodies and secret material are never accepted."""

    def __init__(self, root: str | Path):
        self.path = Path(root) / "activity.jsonl"
        self._lock = threading.RLock()

    def record(
        self,
        *,
        action: str,
        section: str = "system",
        result: str = "success",
        account_uuid: str | None = None,
        account_reminder: str | None = None,
        session_id: str | None = None,
        error_class: str | None = None,
        control_id: str | None = None,
    ) -> None:
        # Only bounded enums, server-known account metadata, and a one-way session
        # identifier are written. No caller-supplied free-form text is retained.
        safe_action = action if action in (_ALLOWED_ACTIONS | _ALLOWED_API_ACTIONS) else "ui.other"
        safe_section = section if section in _ALLOWED_SECTIONS else "system"
        session_tag = hashlib.sha256(session_id.encode("ascii", "ignore")).hexdigest()[:16] if session_id else None
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "account_uuid": account_uuid,
            "account": account_reminder,
            "session": session_tag,
            "operation": safe_action,
            "control": control_id if control_id in _ALLOWED_CONTROLS else None,
            "section": safe_section,
            "result": "failure" if result == "failure" else "success",
            "error_class": error_class if error_class in {"VaultError", "ValueError", "TimeoutError"} else None,
        }
        raw = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size + len(raw) > MAX_LOG_BYTES:
                previous = self.path.with_suffix(".jsonl.1")
                try:
                    os.replace(self.path, previous)
                except OSError:
                    pass
            fd = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
            try:
                os.write(fd, raw)
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass

    def read(self, *, limit: int = 250, query: str = "", account_uuid: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        query = query.strip().casefold()[:80]
        if not self.path.exists():
            return []
        with self._lock:
            try:
                lines = self.path.read_text("utf-8").splitlines()
            except OSError:
                return []
        rows: list[dict[str, Any]] = []
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict) or (account_uuid is not None and row.get("account_uuid") != account_uuid):
                continue
            if query and query not in json.dumps(row, ensure_ascii=False).casefold():
                continue
            rows.append(row)
            if len(rows) >= limit:
                break
        return rows
