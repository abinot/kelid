"""Application service layer shared by the browser UI and local API."""

from __future__ import annotations

import base64
import io
import secrets
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

from kelid import __version__, klp, plugins, text_codec, tools
from kelid.container import (
    build_payload,
    decode_container,
    decrypt_container,
    encode_container,
    unpack_payload,
    MAX_CONTAINER_SIZE,
)
from kelid.crypto import (
    b64e,
    derive_password_key,
    fingerprint,
    generate_keyset,
    load_ed_private as load_ed_private,  # Compatibility import for existing clients.
    public_bundle,
    parse_public_bundle,
    utc_now,
)
from kelid.fileformat import pack_file, unpack_file
from kelid.message_export import render_message
from kelid.vault import (
    REMINDER_WORDS,
    VaultError,
    VaultConflict,
    VaultStore,
    WrongPassword,
    add_contact,
    add_group,
    add_keyset,
    password_feedback,
    validate_password,
    validate_reminder,
)


class KelidService:
    def __init__(self, data_dir: str | Path | None = None) -> None:
        self.store = VaultStore(data_dir)
        self.data: dict[str, Any] | None = None
        self.vault_key: bytes | None = None
        self.vault_salt: bytes | None = None
        self.account_uuid: str | None = None
        self.selected_keyset_uuid: str | None = None
        self.vault_revision: str | None = None

    @property
    def unlocked(self) -> bool:
        return self.data is not None and self.vault_key is not None

    def _require_unlocked(self) -> dict[str, Any]:
        if not self.unlocked or self.data is None:
            raise VaultError("ابتدا یکی از حساب‌ها را باز کنید.")
        return self.data

    def _draft(self) -> dict[str, Any]:
        """Keep nested edits private until the store accepts this revision."""
        return deepcopy(self._require_unlocked())

    def _save_vault(
        self, data: dict[str, Any], *, publish: bool = False,
        rename: tuple[str, str] | None = None,
    ) -> None:
        if not self.unlocked or self.vault_key is None or self.vault_salt is None:
            raise VaultError("Vault باز نیست.")
        data["last_saved_at"] = utc_now()
        if self.vault_revision is None:
            raise VaultError("نسخهٔ خزانه مشخص نیست؛ حساب را دوباره باز کنید.")
        try:
            self.vault_revision = self.store.save(
                data, self.vault_key, self.vault_salt,
                expected_revision=self.vault_revision, publish=publish, rename=rename,
            )
        except VaultConflict:
            self.clear_session()
            raise
        self.data = data
        if publish:
            self.selected_keyset_uuid = data["active_keyset"]

    def plugin_request(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        data = self._require_unlocked()
        # A second session may have disabled or removed the plugin since unlock.
        self.ensure_current_vault()
        current = data.get("plugins", {})
        registry = plugins.validate_registry(current)
        response = plugins.request(registry, action, body)
        if registry != current:
            self._save_vault({**data, "plugins": registry})
        return response

    @staticmethod
    def tools_request(action: str, body: dict[str, Any]) -> dict[str, Any]:
        """Core text encoders and hashing/inspection utilities (no plugin needed)."""
        if not isinstance(body, dict) or any(not isinstance(value, str) for value in body.values()):
            raise ValueError("ورودی ابزار معتبر نیست.")
        if action == "export" and set(body) == {"armor", "format"}:
            return {"data": b64e(render_message(body["armor"], body["format"]))}
        if action in {"hash", "inspect-file"} and set(body) == {"data"}:
            raw = base64.b64decode(body["data"], validate=True)
            if len(raw) > tools.MAX_BINARY:
                raise ValueError("پرونده بزرگ‌تر از ۲ مِبی‌بایت است.")
            return tools.inspect_file(raw) if action == "inspect-file" else tools.hash_data(raw)
        if "text" in body:
            text = body["text"]
            if len(text.encode()) > (tools.MAX_ENCODED if action == "decode" else tools.MAX_TEXT):
                raise ValueError("نوشته بیش از اندازه بلند است.")
            if action in {"encode", "decode"} and set(body) <= {"text", "encoding"}:
                mode = text_codec.normalize_encoding(body.get("encoding", "persian"))
                convert = tools.encode_text if action == "encode" else tools.decode_text
                try:
                    return {"text": convert(text, mode), "encoding": mode}
                except (UnicodeError, ValueError) as exc:
                    if action == "encode":
                        raise
                    raise ValueError("این نوشته با شیوهٔ برگزیده خوانده نشد.") from exc
            if action == "stats" and set(body) == {"text"}:
                return tools.text_stats(text)
            if action == "hash" and set(body) == {"text"}:
                return tools.hash_data(text.encode())
        raise ValueError("ابزار یا ورودی آن شناخته نشد.")

    def accounts(self) -> list[dict[str, str]]:
        return self.store.list_accounts()

    def state(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "version": __version__,
            "accounts": self.accounts(),
            "local_accounts": [],
            "unlocked": self.unlocked,
            "active_account_reminder": None,
            "keysets": [],
            "contacts": [],
            "groups": [],
            "selected_keyset_uuid": self.selected_keyset_uuid,
        }
        if not self.unlocked or self.data is None:
            return result
        result["active_account_reminder"] = next(
            (a["reminder"] for a in result["accounts"] if a["uuid"] == self.account_uuid), None
        )
        result["local_accounts"] = [a for a in result["accounts"] if a["uuid"] != self.account_uuid and a.get("public_bundle")]
        result["account_uuid"] = self.account_uuid
        result["account_description"] = self.data.get("description", "")
        labels = {item["uuid"]: item for item in self.data.get("reminders", [])}
        for keyset in self.data["keysets"]:
            label = labels.get(keyset["uuid"], {})
            result["keysets"].append({
                "uuid": keyset["uuid"],
                "reminder": label.get("reminder", ""),
                "description": label.get("description", ""),
                "generation": keyset.get("generation", 1),
                "suite": keyset.get("suite", ""),
                "application_version": keyset.get("application_version", ""),
                "created_at": keyset.get("created_at"),
                "last_used": keyset.get("last_used"),
                "status": keyset.get("status", "active"),
                "fingerprint": fingerprint(keyset),
                "selected": keyset["uuid"] == self.selected_keyset_uuid,
            })
        result["contacts"] = [
            {"uuid": c["uuid"], "reminder": labels.get(c["uuid"], {}).get("reminder", ""),
             "description": labels.get(c["uuid"], {}).get("description", ""),
             "fingerprint": c["fingerprint"], "added_at": c.get("added_at"),
             "status": c.get("status", "active"),
             "generation": c.get("generation", 1),
             "key_versions": [
                 {"fingerprint": item.get("fingerprint"), "status": item.get("status", "historical"), "generation": item.get("generation")}
                 for item in c.get("key_versions", [])
             ]}
            for c in self.data["contacts"]
        ]
        result["groups"] = [
            {"uuid": g["uuid"], "name": g["name"], "members": len(g["members"])}
            for g in self.data["groups"]
        ]
        return result

    def reminder_suggestion(self) -> str:
        if not self.unlocked or self.data is None:
            return self.store.generate_reminder()
        used = {item["reminder"].casefold() for item in self.data.get("reminders", [])}
        used.update(group["name"].casefold() for group in self.data.get("groups", []))
        used.update(account["reminder"].casefold() for account in self.accounts())
        choices = [word for word in REMINDER_WORDS if word.casefold() not in used]
        if choices:
            return secrets.choice(choices)
        return f"{secrets.choice(REMINDER_WORDS)}-{secrets.randbelow(9000) + 1000}"

    def password_check(self, password: str) -> dict[str, Any]:
        return password_feedback(password)

    def create_account(
        self,
        reminder: str,
        description: str,
        password: str,
        password_confirmation: str,
        read_reminder_guide: bool,
        remembered_password: bool,
    ) -> dict[str, Any]:
        if not read_reminder_guide:
            raise VaultError("برای ادامه باید مطالعهٔ راهنمای نام یادآور را تأیید کنید.")
        if not remembered_password:
            raise VaultError("برای ادامه باید تأیید کنید که گذرواژه را به خاطر سپرده‌اید.")
        if password != password_confirmation:
            raise VaultError("دو گذرواژه یکسان نیستند.")
        data, key, salt = self.store.create_account(reminder, description, password)
        self._activate(data, key, salt, data["account_uuid"], self.store.vault_revision(data["account_uuid"]))
        return self.state()

    def unlock_account(self, reminder: str, password: str) -> dict[str, Any]:
        data, key, salt, account_uuid, revision = self.store.unlock_with_revision(reminder, password)
        self._activate(data, key, salt, account_uuid, revision)
        return self.state()

    def _activate(self, data: dict[str, Any], key: bytes, salt: bytes, account_uuid: str, revision: str) -> None:
        self.clear_session()
        self.data = data
        self.vault_key = key
        self.vault_salt = salt
        self.account_uuid = account_uuid
        self.vault_revision = revision
        preferred = data.get("active_keyset")
        active_ids = [item["uuid"] for item in data["keysets"] if item.get("status", "active") == "active"]
        self.selected_keyset_uuid = preferred if preferred in active_ids else (active_ids[0] if active_ids else None)
        self._mark_used(data, self.selected_keyset_uuid)

    def lock(self) -> dict[str, Any]:
        self.clear_session()
        return self.state()

    def clear_session(self) -> None:
        """Drop in-memory references even when storage is unavailable."""
        self.data = None
        self.vault_key = None
        self.vault_salt = None
        self.account_uuid = None
        self.selected_keyset_uuid = None
        self.vault_revision = None

    def select_keyset(self, keyset_uuid: str) -> dict[str, Any]:
        data = self._draft()
        keyset = next((k for k in data["keysets"] if k["uuid"] == keyset_uuid), None)
        if keyset is None:
            raise VaultError("دسته‌کلید پیدا نشد.")
        if keyset.get("status", "active") != "active":
            raise VaultError("این نسل تاریخی است و فقط برای بازکردن داده‌های قدیمی و بررسی امضا نگهداری می‌شود.")
        data["active_keyset"] = keyset_uuid
        self._mark_used(data, keyset_uuid)
        self._save_vault(data, publish=True)
        return self.state()

    def _keyset(self, keyset_uuid: str | None = None) -> dict[str, Any]:
        data = self._require_unlocked()
        wanted = keyset_uuid or self.selected_keyset_uuid
        keyset = next((k for k in data["keysets"] if k["uuid"] == wanted), None)
        if keyset is None:
            raise VaultError("دسته‌کلید انتخاب‌شده پیدا نشد.")
        return keyset

    @staticmethod
    def _mark_used(data: dict[str, Any], keyset_uuid: str | None) -> None:
        if keyset_uuid is None:
            return
        for keyset in data["keysets"]:
            if keyset["uuid"] == keyset_uuid:
                keyset["last_used"] = utc_now()
                return

    def add_keyset(self, reminder: str, description: str = "") -> dict[str, Any]:
        data = self._draft()
        add_keyset(data, reminder, description)
        self._save_vault(data, publish=True)
        return self.state()

    def rotate_keyset(self, old_keyset_uuid: str, reminder: str, description: str = "") -> dict[str, Any]:
        """Create a successor key generation while preserving the previous keys."""
        data = self._draft()
        old = next((item for item in data["keysets"] if item["uuid"] == old_keyset_uuid), None)
        if old is None:
            raise VaultError("دسته‌کلید قدیمی پیدا نشد.")
        if old.get("status", "active") != "active":
            raise VaultError("فقط دسته‌کلید فعال را می‌توان چرخاند.")
        reminder = validate_reminder(reminder)
        if any(r["kind"] == "keyset" and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
            raise VaultError("این نام یادآور قبلاً برای یک دسته‌کلید استفاده شده است.")
        if len(description) > 2000:
            raise VaultError("توضیحات یادآور نباید بیش از ۲۰۰۰ نویسه باشد.")
        successor = generate_keyset(generation=int(old.get("generation", 1)) + 1)
        successor["predecessor_fingerprint"] = fingerprint(old)
        for alias in data["keysets"]:
            if alias.get("status", "active") == "active" and fingerprint(alias) == fingerprint(old):
                alias["status"] = "historical"
        data["keysets"].append(successor)
        data["reminders"].append({
            "uuid": successor["uuid"], "kind": "keyset",
            "reminder": reminder, "description": description,
        })
        data["active_keyset"] = successor["uuid"]
        self._mark_used(data, successor["uuid"])
        self._save_vault(data, publish=True)
        return self.state()

    def rename_account(self, reminder: str) -> dict[str, Any]:
        if not self.account_uuid:
            raise VaultError("ابتدا حساب را باز کنید.")
        old = next((a["reminder"] for a in self.accounts() if a["uuid"] == self.account_uuid), None)
        if old is None:
            raise VaultError("حساب پیدا نشد.")
        reminder = validate_reminder(reminder)
        data = self._draft()
        first = data["keysets"][0]["uuid"]
        label = next((r for r in data["reminders"] if r["uuid"] == first and r["kind"] == "keyset"), None)
        if label and label["reminder"] == old:
            if any(r["uuid"] != first and r["kind"] == "keyset"
                   and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
                raise VaultError("این نام یادآور قبلاً برای یک دسته‌کلید استفاده شده است.")
            label["reminder"] = reminder
        self._save_vault(data, rename=(old, reminder))
        return self.state()

    def update_account_description(self, description: str) -> dict[str, Any]:
        data = self._draft()
        data["description"] = description[:2000]
        self._save_vault(data)
        return self.state()

    def update_keyset_reminder(self, keyset_uuid: str, reminder: str, description: str) -> dict[str, Any]:
        data = self._draft()
        keyset = next((k for k in data["keysets"] if k["uuid"] == keyset_uuid), None)
        if keyset is None:
            raise VaultError("دسته‌کلید پیدا نشد.")
        reminder = validate_reminder(reminder)
        if any(r["uuid"] != keyset_uuid and r["kind"] == "keyset" and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
            raise VaultError("این نام یادآور قبلاً استفاده شده است.")
        label = next((r for r in data["reminders"] if r["uuid"] == keyset_uuid and r["kind"] == "keyset"), None)
        if label is None:
            data["reminders"].append({"uuid": keyset_uuid, "kind": "keyset", "reminder": reminder, "description": description[:2000]})
        else:
            label["reminder"] = reminder
            label["description"] = description[:2000]
        self._save_vault(data)
        return self.state()

    def export_public_key(self, keyset_uuid: str | None = None) -> bytes:
        return pack_file("PUBLIC_KEY", public_bundle(self._keyset(keyset_uuid)))

    def add_contact(self, reminder: str, bundle: bytes, description: str = "") -> dict[str, Any]:
        data = self._draft()
        raw, _faradadeh = unpack_file(bundle, expected_type="PUBLIC_KEY")
        add_contact(data, reminder, raw, description)
        self._save_vault(data)
        return self.state()

    def delete_contact(self, contact_uuid: str) -> dict[str, Any]:
        data = self._draft()
        data["contacts"] = [c for c in data["contacts"] if c["uuid"] != contact_uuid]
        data["reminders"] = [r for r in data["reminders"] if not (r["uuid"] == contact_uuid and r["kind"] == "contact")]
        for group in data["groups"]:
            group["members"] = [m for m in group["members"] if m != contact_uuid]
        data["groups"] = [g for g in data["groups"] if g["members"]]
        self._save_vault(data)
        return self.state()

    def accept_key_transition(self, contact_uuid: str, statement_blob: bytes) -> dict[str, Any]:
        """Append a verified successor public key without discarding the old key."""
        data = self._draft()
        statement = self.verify_key_transition(statement_blob)
        contact = next((item for item in data.get("contacts", []) if item.get("uuid") == contact_uuid), None)
        if contact is None:
            raise VaultError("مخاطب برای پذیرش بیانیه پیدا نشد.")
        if contact.get("status", "active") != "active":
            raise VaultError("کلید کنونی این مخاطب منسوخ یا باطل شده است؛ گذار تازه از این زنجیره پذیرفته نمی‌شود.")
        current_fingerprint = fingerprint(contact)
        # A standalone public bundle carries no generation. For its first
        # transition the old key itself signs the starting generation.
        initial_generation = statement["old_generation"] if statement["statement_version"] == 2 else 1
        trusted_generation = next(
            (int(item.get("generation", 1)) for item in reversed(contact.get("key_versions", []))
             if item.get("fingerprint") == current_fingerprint),
            int(contact.get("generation", initial_generation)),
        )
        if statement.get("statement_version") == 2 and statement.get("old_generation") != trusted_generation:
            raise VaultError("شمارهٔ نسل پیشین در بیانیه با نسل مورد اعتماد دفترچه برابر نیست.")
        # Only the currently trusted generation may authorize a successor.
        # Allowing any historical key to branch the identity would permit a stale
        # or compromised old key to replace the current trust path.
        old_known = current_fingerprint == statement["old_fingerprint"]
        if not old_known:
            raise VaultError("اثر انگشت کلید پیشین با کلید کنونیِ مورد اعتماد این مخاطب برابر نیست؛ گذار شاخه‌ای پذیرفته نشد.")
        versions = list(contact.get("key_versions") or [])
        if not versions:
            versions.append({
                "rsa_public": contact["rsa_public"], "ed25519_public": contact["ed25519_public"],
                "suite": contact.get("suite", ""), "fingerprint": current_fingerprint,
                "status": "historical", "generation": trusted_generation,
                "accepted_at": contact.get("added_at", utc_now()),
            })
        if any(item.get("fingerprint") == statement["new_fingerprint"] for item in versions) or contact.get("fingerprint") == statement["new_fingerprint"]:
            raise VaultError("کلید تازهٔ این بیانیه پیش‌تر به مخاطب افزوده شده است.")
        new_bundle = base64.b64decode(statement["new_public_bundle"], validate=True)
        new_public = parse_public_bundle(new_bundle)
        for item in versions:
            if item.get("fingerprint") == statement["old_fingerprint"]:
                item["status"] = "historical"
        next_generation = statement["new_generation"] if statement["statement_version"] == 2 else trusted_generation + 1
        versions.append({
            **new_public,
            "fingerprint": statement["new_fingerprint"],
            "status": "active",
            "generation": next_generation,
            "accepted_at": utc_now(),
            "transition_created_at": statement["created_at"],
            "transition_reason": statement.get("migration_reason", "بیان نشده؛ بیانیهٔ نسخهٔ پیشین"),
        })
        # The newest approved public key becomes the default encryption target;
        # every earlier version remains in key_versions for historical verification.
        contact["key_versions"] = versions
        contact.update(new_public)
        contact["fingerprint"] = statement["new_fingerprint"]
        contact["status"] = "active"
        contact["generation"] = next_generation
        self._save_vault(data)
        return self.state()

    def set_keyset_status(self, keyset_uuid: str, status: str) -> dict[str, Any]:
        """Manually deprecate or revoke a key while retaining its private history."""
        data = self._draft()
        if status not in {"deprecated", "revoked"}:
            raise VaultError("تنها وضعیت منسوخ یا باطل‌شده را می‌توان با این کنش ثبت کرد.")
        keyset = next((item for item in data.get("keysets", []) if item.get("uuid") == keyset_uuid), None)
        if keyset is None:
            raise VaultError("دسته‌کلید پیدا نشد.")
        current = keyset.get("status", "active")
        if current == "revoked":
            raise VaultError("کلید باطل‌شده دوباره فعال یا بازنویسی نمی‌شود.")
        if current == "deprecated" and status == "deprecated":
            return self.state()
        aliases = [item for item in data["keysets"] if fingerprint(item) == fingerprint(keyset)]
        if any(item.get("status", "active") == "active" for item in aliases):
            alternatives = [item for item in data.get("keysets", [])
                            if item not in aliases and item.get("status", "active") == "active"]
            if not alternatives:
                raise VaultError("پیش از منسوخ یا باطل‌کردن آخرین دسته‌کلید فعال، یک نسل یا دسته‌کلید دیگر بسازید.")
            if self.selected_keyset_uuid in {item["uuid"] for item in aliases}:
                replacement = alternatives[0]
                data["active_keyset"] = replacement["uuid"]
                self._mark_used(data, replacement["uuid"])
        for alias in aliases:
            if alias.get("status") != "revoked":
                alias["status"] = status
        self._save_vault(data, publish=True)
        return self.state()

    def set_contact_key_status(self, contact_uuid: str, key_fingerprint: str, status: str) -> dict[str, Any]:
        """Manually deprecate or revoke one contact key without deleting verification history."""
        data = self._draft()
        if status not in {"deprecated", "revoked"}:
            raise VaultError("تنها وضعیت منسوخ یا باطل‌شده را می‌توان ثبت کرد.")
        contact = next((item for item in data.get("contacts", []) if item.get("uuid") == contact_uuid), None)
        if contact is None:
            raise VaultError("مخاطب پیدا نشد.")
        current_fp = fingerprint(contact)
        target = None
        if current_fp == key_fingerprint:
            target = contact
        else:
            target = next((item for item in contact.get("key_versions", [])
                           if item.get("fingerprint") == key_fingerprint), None)
        if target is None:
            raise VaultError("اثر انگشت این کلید در تاریخچهٔ مخاطب پیدا نشد.")
        current = target.get("status", "active" if target is contact else "historical")
        if current == "revoked":
            raise VaultError("کلید باطل‌شده دوباره فعال یا بازنویسی نمی‌شود.")
        target["status"] = status
        if target is contact:
            for version in contact.get("key_versions", []):
                if version.get("fingerprint") == current_fp:
                    version["status"] = status
        self._save_vault(data)
        return self.state()

    def create_group(self, name: str, member_ids: list[str]) -> dict[str, Any]:
        data = self._draft()
        add_group(data, name, member_ids)
        self._save_vault(data)
        return self.state()

    def delete_group(self, group_uuid: str) -> dict[str, Any]:
        data = self._draft()
        data["groups"] = [g for g in data["groups"] if g["uuid"] != group_uuid]
        self._save_vault(data)
        return self.state()

    def _resolve_recipients(self, contact_ids: list[str], include_self: bool) -> list[dict[str, Any]]:
        data = self._require_unlocked()
        recipients: list[dict[str, Any]] = []
        if include_self:
            recipients.append(self._keyset())
        contacts = {c["uuid"]: c for c in data["contacts"]}
        keysets = {k["uuid"]: k for k in data["keysets"]}
        groups = {g["uuid"]: g for g in data["groups"]}
        local_accounts = {a["uuid"]: a for a in self.accounts() if a["uuid"] != self.account_uuid and a.get("public_bundle")}
        for contact_id in contact_ids:
            if contact_id in contacts:
                contact = contacts[contact_id]
                if contact.get("status", "active") != "active":
                    raise VaultError("کلید این مخاطب منسوخ یا باطل شده است و برای پیام تازه پذیرفته نمی‌شود.")
                recipients.append(contact)
            elif contact_id in local_accounts:
                if local_accounts[contact_id].get("key_status", "active") != "active":
                    raise VaultError("کلید عمومی حساب گیرنده فعال نیست.")
                try:
                    public = parse_public_bundle(base64.b64decode(local_accounts[contact_id]["public_bundle"], validate=True))
                except Exception as exc:
                    raise VaultError("کلید عمومی حساب هم‌دستگاه خوانده نشد؛ آن حساب را یک بار باز و بسته کنید.") from exc
                recipients.append({"uuid": contact_id, **public})
            elif contact_id in keysets:
                recipients.append(keysets[contact_id])
            elif contact_id in groups:
                for member_id in groups[contact_id]["members"]:
                    if member_id in contacts:
                        contact = contacts[member_id]
                        if contact.get("status", "active") != "active":
                            raise VaultError("گروه دارای مخاطبی با کلید منسوخ یا باطل‌شده است؛ پیش از ارسال، گروه را بازبینی کنید.")
                        recipients.append(contact)
            else:
                raise VaultError("یکی از گیرندگان انتخاب‌شده پیدا نشد.")
        dedup: dict[str, dict[str, Any]] = {}
        for recipient in recipients:
            if recipient.get("status", "active") != "active":
                raise VaultError("کلید گیرنده فعال نیست و برای بستهٔ تازه پذیرفته نمی‌شود.")
            dedup[recipient["rsa_public"]] = recipient
        if not dedup:
            raise VaultError("حداقل یک گیرنده یا گزینهٔ ارسال به خودتان را انتخاب کنید.")
        if len(dedup) > 7:
            raise VaultError("حداکثر ۷ گیرنده در هر بسته مجاز است.")
        return list(dedup.values())

    def _signer(self, sign_message: bool, keyset_uuid: str | None = None) -> dict[str, Any] | None:
        if not sign_message:
            return None
        keyset = self._keyset(keyset_uuid)
        if keyset.get("status", "active") != "active":
            raise VaultError("برای امضای پیام جدید از نسل فعال کلید استفاده کنید.")
        return keyset

    pack_checked_container = staticmethod(klp.pack_checked_container)

    def encryption_options(
        self, mode: str, recipients: list[str] | None, password: str | None,
        sign_message: bool, signer_keyset_uuid: str | None, include_self: bool,
    ) -> dict[str, Any]:
        """Resolve the recipient keys once for an entire encryption operation."""
        options: dict[str, Any] = {}
        if mode == "password":
            if not password:
                raise VaultError("گذرواژهٔ بسته لازم است.")
            validate_password(password)
            options["password"] = password
        elif mode == "recipients":
            keys = self._resolve_recipients(recipients or [], include_self)
            options["recipients"] = [{"rsa_public": key["rsa_public"]} for key in keys]
        else:
            raise VaultError("روش رمزنگاری ناشناخته است.")
        options["signer"] = self._signer(sign_message, signer_keyset_uuid)
        return options

    def encrypt_message(
        self,
        message: str,
        mode: str,
        recipients: list[str] | None = None,
        password: str | None = None,
        sign_message: bool = False,
        signer_keyset_uuid: str | None = None,
        include_self: bool = False,
        public_note: str = "",
        private_notes: list[str] | None = None,
        encoding: str = "persian",
    ) -> dict[str, Any]:
        mode_encoding = text_codec.normalize_encoding(encoding)
        data = build_payload(kind="message", message=message, private_notes=private_notes or [])
        options = self.encryption_options(mode, recipients, password, sign_message, signer_keyset_uuid, include_self)
        raw = encode_container(data, public_note=public_note, **options)
        wrapped = self.pack_checked_container(raw)
        return {
            "armor": text_codec.encode_text_armor(raw, mode_encoding),
            "bytes": b64e(wrapped),
            "encoding": mode_encoding,
            "filename": "message.kelid",
            "signature": sign_message,
            "size": len(wrapped),
        }

    def encrypt_files(
        self,
        items: list[dict[str, Any]],
        mode: str,
        recipients: list[str] | None = None,
        password: str | None = None,
        sign_message: bool = False,
        signer_keyset_uuid: str | None = None,
        include_self: bool = False,
        public_note: str = "",
        private_notes: list[str] | None = None,
    ) -> dict[str, Any]:
        wrapped = self.encrypt_files_binary(items, mode, recipients, password, sign_message,
                                            signer_keyset_uuid, include_self, public_note, private_notes)
        return {"bytes": b64e(wrapped), "filename": "file.kelid", "signature": sign_message, "size": len(wrapped)}

    def encrypt_files_binary(
        self, items: list[dict[str, Any]], mode: str, recipients: list[str] | None = None,
        password: str | None = None, sign_message: bool = False, signer_keyset_uuid: str | None = None,
        include_self: bool = False, public_note: str = "", private_notes: list[str] | None = None,
    ) -> bytes:
        data = build_payload(kind="file", items=items, private_notes=private_notes)
        options = self.encryption_options(mode, recipients, password, sign_message, signer_keyset_uuid, include_self)
        raw = encode_container(data, public_note=public_note, **options)
        del data
        return self.pack_checked_container(raw)

    def decrypt(self, raw: bytes, password: str | None = None, *, binary_files: bool = False,
                max_payload_size: int = MAX_CONTAINER_SIZE) -> dict[str, Any]:
        raw, _faradadeh = klp.read_envelope(raw)
        keysets = self._require_unlocked()["keysets"] if self.unlocked else None
        plaintext, info = decrypt_container(raw, password=password, keysets=keysets)
        unpacked = unpack_payload(plaintext, max_size=max_payload_size)
        del plaintext
        if self.unlocked and info.get("recipient_keyset_uuid"):
            draft = self._draft()
            self._mark_used(draft, info["recipient_keyset_uuid"])
            self._save_vault(draft)
        restored_archive = None
        if not binary_files and (len(unpacked["files"]) > 1 or any("/" in f["name"] for f in unpacked["files"])):
            archive_buffer = io.BytesIO()
            with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for item in unpacked["files"]:
                    archive.writestr(item["name"], item["data"])
            restored_archive = b64e(archive_buffer.getvalue())
        signature = dict(info["signature"])
        sender_match = None
        if signature.get("signed") and signature.get("valid"):
            parsed_header = decode_container(raw, views=True)
            sender_ed = b64e(parsed_header["sender_public"])
            if self.unlocked and self.data is not None:
                for keyset in self.data.get("keysets", []):
                    if keyset.get("ed25519_public") == sender_ed:
                        label = next((r.get("reminder") for r in self.data.get("reminders", []) if r.get("uuid") == keyset.get("uuid")), "هویت همین حساب")
                        sender_match = {"name": label, "kind": "self-key", "key_status": keyset.get("status", "active"), "generation": keyset.get("generation", 1), "identity_fingerprint": fingerprint(keyset)}
                        break
                if sender_match is None:
                    for contact in self.data.get("contacts", []):
                        label = next((r.get("reminder") for r in self.data.get("reminders", []) if r.get("uuid") == contact.get("uuid")), "مخاطب")
                        if contact.get("ed25519_public") == sender_ed:
                            sender_match = {"name": label, "kind": "contact", "key_status": contact.get("status", "active"), "generation": contact.get("generation", 1), "identity_fingerprint": contact.get("fingerprint", fingerprint(contact))}
                            break
                        older = next((item for item in contact.get("key_versions", []) if item.get("ed25519_public") == sender_ed), None)
                        if older:
                            sender_match = {"name": label, "kind": "contact", "key_status": older.get("status", "historical"), "generation": older.get("generation"), "identity_fingerprint": older.get("fingerprint", fingerprint(older))}
                            break
            if sender_match is None:
                for account in self.accounts():
                    public_entries = account.get("public_versions") or [{
                        "public_bundle": account.get("public_bundle", ""), "key_status": account.get("key_status", "active"),
                        "generation": account.get("generation"),
                    }]
                    matched_entry = None
                    for public_entry in public_entries:
                        try:
                            public = parse_public_bundle(base64.b64decode(public_entry.get("public_bundle", ""), validate=True))
                        except Exception:
                            continue
                        if public.get("ed25519_public") == sender_ed:
                            matched_entry = public_entry
                            break
                    if matched_entry:
                        sender_match = {"name": account["reminder"], "kind": "local-account", "key_status": matched_entry.get("key_status", "active"), "generation": matched_entry.get("generation"), "identity_fingerprint": matched_entry.get("fingerprint", account.get("fingerprint"))}
                        break
            signature["sender_public_key"] = sender_ed
            signature["identity_matched"] = sender_match is not None
            signature["identity_fingerprint"] = sender_match.get("identity_fingerprint") if sender_match else None
            signature["sender"] = sender_match
        return {
            "public_note": info["public_note"],
            "signature": signature,
            "mode": info["mode"],
            "kind": unpacked["kind"],
            "message": unpacked["message"],
            "private_notes": unpacked["private_notes"],
            "created_at": unpacked["created_at"],
            "restored_archive": restored_archive,
            "files": [
                {"name": f["name"], "mime": f["mime"], "size": f["size"],
                 "sha256": f["sha256"], "role": f["role"], "modified": f["modified"],
                 "data": f["data"] if binary_files else b64e(f["data"])}
                for f in unpacked["files"]
            ],
        }

    inspect = staticmethod(klp.inspect)

    def export_key_transition(self, old_uuid: str, new_uuid: str, reason: str = "به‌روزرسانی ساختار یا نسل کلید") -> bytes:
        """Create an explicit, portable proof that links two key generations.

        This intentionally reveals continuity between these two public keys.
        It is not created automatically and must only be shared when the user
        explicitly wants to attest that both keysets represent the same identity.
        """
        data = self._require_unlocked()
        by_id = {item["uuid"]: item for item in data["keysets"]}
        old = by_id.get(old_uuid)
        new = by_id.get(new_uuid)
        if old is None or new is None or old_uuid == new_uuid:
            raise VaultError("برای بیانیهٔ انتقال، دو دسته‌کلید متفاوت انتخاب کنید.")
        old_generation = int(old.get("generation", 1))
        new_generation = int(new.get("generation", 1))
        if (old.get("status") != "historical" or new.get("status", "active") != "active"
                or new_generation != old_generation + 1
                or new.get("predecessor_fingerprint", fingerprint(old)) != fingerprint(old)):
            raise VaultError("برای گذار هویت، کلید تازه باید نسل فعالِ بی‌درنگ پس از کلید پیشین باشد؛ دو هویت مستقل را به هم پیوند ندهید.")
        if old.get("status", "active") not in {"active", "historical"}:
            raise VaultError("کلید پیشین با این وضعیت نمی‌تواند بیانیهٔ گذار بسازد.")
        reason = " ".join((reason or "به‌روزرسانی ساختار یا نسل کلید").split())
        if not reason or len(reason) > 256 or any(ord(char) < 32 for char in reason):
            raise VaultError("دلیل گذار باید بین ۱ تا ۲۵۶ نویسهٔ نمایان باشد.")
        return klp.build_key_transition(old, new, reason)

    verify_key_transition = staticmethod(klp.verify_key_transition)

    def ensure_current_vault(self) -> None:
        """Lock this client if its account has changed or cannot be verified."""
        try:
            if self.account_uuid and self.store.vault_revision(self.account_uuid) == self.vault_revision:
                return
        except OSError:
            pass
        self.clear_session()
        raise VaultConflict("نسخهٔ خزانه قابل تأیید نیست. حساب را دوباره باز کنید.")

    @contextmanager
    def confirm_export(self, account_password: str) -> Iterator[None]:
        """Authorize one HTTP export while its session lock is held."""
        self._require_unlocked()
        self.ensure_current_vault()
        if not account_password:
            raise WrongPassword("برای تأیید خروجی، گذرواژهٔ حساب را وارد کنید.")
        if self.vault_salt is None or self.vault_key is None:
            raise VaultError("حساب را دوباره باز کنید.")
        if not secrets.compare_digest(derive_password_key(account_password, self.vault_salt), self.vault_key):
            raise WrongPassword("گذرواژهٔ حساب درست نیست.")
        yield
        # A concurrent writer may have changed the vault during either KDF.
        self.ensure_current_vault()

    def export_backup(self, backup_password: str) -> bytes:
        raw = self.store.export_backup(self._require_unlocked(), backup_password)
        return pack_file("ACCOUNT_BACKUP", raw, application_version=__version__)

    def import_backup(self, blob: bytes, backup_password: str, reminder: str, new_password: str) -> dict[str, Any]:
        blob, _faradadeh = unpack_file(blob, expected_type="ACCOUNT_BACKUP")
        data, key, salt = self.store.import_backup(blob, backup_password, reminder, new_password)
        self._activate(data, key, salt, data["account_uuid"], self.store.vault_revision(data["account_uuid"]))
        return self.state()

    def export_keyset(self, keyset_uuid: str, password: str) -> bytes:
        keyset = self._keyset(keyset_uuid)
        encrypted = self.store.export_keyset(keyset, password)
        return pack_file("PRIVATE_KEY", encrypted, application_version=__version__)

    def import_keyset(self, blob: bytes, password: str, reminder: str) -> dict[str, Any]:
        blob, _faradadeh = unpack_file(blob, expected_type="PRIVATE_KEY")
        data = self._draft()
        self.store.stage_keyset(blob, password, data, reminder)
        self._save_vault(data, publish=True)
        return self.state()

    def change_password(self, old_password: str, new_password: str, confirmation: str) -> dict[str, Any]:
        if new_password != confirmation:
            raise VaultError("دو گذرواژهٔ جدید یکسان نیستند.")
        validate_password(new_password)
        if not self.account_uuid:
            raise VaultError("حساب باز نیست.")
        data, _old_key, _old_salt, account_uuid, revision = self.store.unlock_with_revision(
            next(a["reminder"] for a in self.accounts() if a["uuid"] == self.account_uuid), old_password
        )
        if revision != self.vault_revision:
            self.clear_session()
            raise VaultConflict("خزانه در نشست دیگری تغییر کرده است؛ حساب را دوباره باز کنید.")
        new_salt = secrets.token_bytes(16)
        new_key = derive_password_key(new_password, new_salt)
        try:
            new_revision = self.store.save(data, new_key, new_salt, expected_revision=revision)
        except VaultConflict:
            self.clear_session()
            raise
        self._activate(data, new_key, new_salt, account_uuid, new_revision)
        return self.state()
