"""Encrypted local account registry and Vault persistence."""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
import hashlib
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from kelid import plugins
from kelid.passwords import (
    COMMON_PASSWORDS as COMMON_PASSWORDS,
    password_feedback as password_feedback,
    validate_password as _validate_password,
)
from kelid.crypto import (
    APP_VERSION,
    b64d,
    b64e,
    decrypt_small_blob,
    derive_password_key,
    encrypt_small_blob,
    fingerprint,
    generate_keyset,
    parse_public_bundle,
    public_bundle,
    utc_now,
    validate_private_keyset,
)

VAULT_MAGIC = b"KELIDV01"
REGISTRY_VERSION = 1
_REGISTRY_LOCK = threading.RLock()
REMINDER_WORDS = [
    "درخت", "کوه", "باران", "فانوس", "انار", "پنجره", "آینه", "رود", "ابر", "شبنم",
    "برگ", "چشمه", "دشت", "سنگ", "سپیده", "گردو", "کاغذ", "موج", "قاصدک", "صدف",
    "بادبادک", "گندم", "چنار", "نارون", "مهتاب", "قندیل", "زیتون", "کاج", "ستاره",
    "مه", "نیلوفر", "لاله", "مرجان", "شهاب", "آذرخش", "نسترن", "ارغوان", "آبشار",
    "دریاچه", "پرستو", "پونه", "سرو", "بلوط", "نخ", "مس", "آج", "مروارید", "نقره",
]


class VaultError(Exception):
    pass


class WrongPassword(VaultError):
    pass


class VaultConflict(VaultError):
    """The on-disk vault changed after this session opened it."""


@contextmanager
def _vault_file_lock(path: Path):
    """Serialize read/compare/write across processes; keep the lock file stable."""
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path) + ".lock", flags, 0o600)
    try:
        if os.name == "nt":
            import msvcrt

            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _revision(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


@contextmanager
def _staged_file(path: Path, data: bytes, mode: int = 0o600):
    """Prepare and verify bytes on the destination filesystem before replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".kelid-", dir=path.parent)
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        if temporary.read_bytes() != data:
            raise OSError("وارسی دادهٔ نوشته‌شده ناموفق بود.")
        yield temporary
    finally:
        temporary.unlink(missing_ok=True)


def _replace(temporary: Path, path: Path) -> None:
    os.replace(temporary, path)
    _sync_directory(path.parent)


def _registry_bytes(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


def _sync_directory(directory: Path) -> None:
    try:
        dir_fd = os.open(directory, os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except (AttributeError, OSError):
        # Directory sync is not available on all supported platforms.
        pass


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    with _staged_file(path, data, mode) as temporary:
        _replace(temporary, path)


def validate_reminder(value: str) -> str:
    value = " ".join((value or "").strip().split())
    if not value or len(value) > 40:
        raise VaultError("نام یادآور باید بین ۱ تا ۴۰ نویسه باشد.")
    if any(ord(ch) < 32 for ch in value):
        raise VaultError("نام یادآور نویسهٔ کنترلی نمی‌تواند داشته باشد.")
    return value


def validate_password(password: str) -> None:
    """Keep the original VaultError contract for existing account clients."""
    try:
        _validate_password(password)
    except ValueError as exc:
        raise VaultError(str(exc)) from exc


def _vault_aad(salt: bytes, nonce: bytes) -> bytes:
    return VAULT_MAGIC + b"\x00\x01" + salt + nonce


def serialize_vault(data: dict[str, Any], key: bytes, salt: bytes | None = None) -> bytes:
    salt = salt or secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    aad = _vault_aad(salt, nonce)
    plaintext = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return aad + len(ciphertext).to_bytes(8, "big") + ciphertext


def open_vault_blob(blob: bytes, password: str) -> tuple[dict[str, Any], bytes, bytes]:
    min_len = len(VAULT_MAGIC) + 2 + 16 + 12 + 8 + 16
    if len(blob) < min_len or not blob.startswith(VAULT_MAGIC):
        raise VaultError("فایل Vault معتبر نیست یا آسیب دیده است.")
    pos = len(VAULT_MAGIC)
    version = int.from_bytes(blob[pos : pos + 2], "big")
    pos += 2
    if version != 1:
        raise VaultError("نسخهٔ Vault پشتیبانی نمی‌شود.")
    salt = blob[pos : pos + 16]
    nonce = blob[pos + 16 : pos + 28]
    pos += 28
    aad = blob[:pos]
    length = int.from_bytes(blob[pos : pos + 8], "big")
    pos += 8
    ciphertext = blob[pos : pos + length]
    if len(ciphertext) != length or pos + length != len(blob):
        raise VaultError("طول دادهٔ Vault معتبر نیست.")
    key = derive_password_key(password, salt)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
    except Exception as exc:
        raise WrongPassword("گذرواژه نادرست است یا فایل Vault دست‌کاری شده است.") from exc
    try:
        data = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultError("محتوای Vault قابل خواندن نیست.") from exc
    if not isinstance(data, dict):
        raise VaultError("ساختار Vault نامعتبر است.")
    return data, key, salt


def _validate_backup(data: Any) -> None:
    """Reject damaged backup records before writing a vault or registry entry."""
    if (not isinstance(data, dict) or data.get("format") != "KELID-VAULT"
            or type(data.get("version")) is not int or data["version"] != 1
            or not all(isinstance(data.get(k), list) for k in ("keysets", "contacts", "groups", "reminders"))):
        raise VaultError("قالب پشتیبان حساب نامعتبر است.")
    ids = set()
    for record in [*data["keysets"], *data["contacts"], *data["groups"]]:
        if (not isinstance(record, dict) or not isinstance(record.get("uuid"), str)
                or not record["uuid"] or record["uuid"] in ids):
            raise VaultError("شناسهٔ تکراری یا نادرست در پشتیبان حساب.")
        ids.add(record["uuid"])
    for keyset in data["keysets"]:
        validate_private_keyset(keyset)
    if not any(k["uuid"] == data.get("active_keyset") and k.get("status", "active") == "active"
               for k in data["keysets"]):
        raise VaultError("کلید فعال در پشتیبان حساب پیدا نشد.")
    for reminder in data["reminders"]:
        if (not isinstance(reminder, dict) or not isinstance(reminder.get("uuid"), str)
                or reminder["uuid"] not in ids or reminder.get("kind") not in ("keyset", "contact")
                or not isinstance(reminder.get("reminder"), str)):
            raise VaultError("نام یادآور در پشتیبان حساب معتبر نیست.")
    contacts = {c["uuid"] for c in data["contacts"]}
    for contact in data["contacts"]:
        versions = contact.get("key_versions", [])
        if not isinstance(versions, list):
            raise VaultError("تاریخچهٔ کلید مخاطب نادرست است.")
        for version in [contact, *versions]:
            if (not isinstance(version, dict) or not {"rsa_public", "ed25519_public"} <= version.keys()
                    or fingerprint(version) != version.get("fingerprint")):
                raise VaultError("اثر انگشت مخاطب در پشتیبان نادرست است.")
            parse_public_bundle(public_bundle(version))
    for group in data["groups"]:
        if (not isinstance(group.get("name"), str) or not isinstance(group.get("members"), list)
                or not group["members"] or any(not isinstance(m, str) or m not in contacts for m in group["members"])):
            raise VaultError("گروه در پشتیبان حساب معتبر نیست.")


class VaultStore:
    """Filesystem store; registry keeps reminders and public-only identity bundles."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or (Path.home() / ".kelid"))
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            self.root.chmod(0o700)
        except OSError:
            pass
        self.registry_path = self.root / "registry.json"
        self.pending_path = self.root / ".kelid-pending.json"
        with self._registry_guard():
            if not self.registry_path.exists():
                self._write_registry({"version": REGISTRY_VERSION, "accounts": []})

    @contextmanager
    def _registry_guard(self):
        """One writer across processes, including any interrupted predecessor."""
        with _REGISTRY_LOCK, _vault_file_lock(self.registry_path):
            self._recover_pending()
            yield

    def _clear_pending(self) -> None:
        self.pending_path.unlink(missing_ok=True)
        _sync_directory(self.root)

    def _recover_pending(self) -> None:
        """Finish a public update only when its exact encrypted vault is present."""
        if self.pending_path.is_symlink():
            raise VaultError("پروندهٔ بازیابی نباید پیوند باشد.")
        if not self.pending_path.exists():
            return
        try:
            raw = self.pending_path.read_bytes()
            checksum, payload = raw.split(b"\n", 1)
            if checksum != _revision(payload).encode("ascii"):
                raise ValueError
            record = json.loads(payload)
            if record["version"] != 1:
                raise ValueError
            account = record["account"]
            path = self._account_path(account)
            registry = record["registry"]
            if registry["version"] != REGISTRY_VERSION or not isinstance(registry["accounts"], list):
                raise ValueError
            self._entry(registry, account)
            old_registry = record["previous_registry"]
            old_vault = record["previous_vault"]
            new_vault = record["next_vault"]
            rollback = record["rollback"]
            if rollback is not None and not re.fullmatch(r"\.kelid-[a-z0-9_]{8}", rollback):
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError, AttributeError) as exc:
            raise VaultError("یادداشت بازیابی ناخواناست. فایل‌ها بدون تغییر نگه داشته شدند.") from exc

        with _vault_file_lock(path):
            current = self.registry_path.read_bytes()
            actual = _revision(path.read_bytes()) if path.exists() else None
            if actual == new_vault and _revision(current) == old_registry:
                self._write_registry(registry)
            elif actual == new_vault and current == _registry_bytes(registry):
                pass  # Both replacements completed before the interruption.
            elif actual == old_vault and _revision(current) == old_registry:
                pass  # The first replacement never happened or was rolled back.
            else:
                raise VaultConflict("وضعیت پرونده‌ها با یادداشت بازیابی سازگار نیست. بازنویسی متوقف شد.")
            if rollback is not None:
                backup = self.root / rollback
                if backup.is_file() and not backup.is_symlink() and _revision(backup.read_bytes()) == old_vault:
                    backup.unlink()
            self._clear_pending()

    def _commit_pair(
        self, account: str, blob: bytes, previous: bytes | None,
        registry: dict[str, Any], rollback: Path | None,
    ) -> None:
        """Persist only public metadata and encrypted file revisions in the redo record."""
        path = self._account_path(account)
        payload = json.dumps({
            "version": 1, "account": account, "registry": registry,
            "previous_registry": _revision(self.registry_path.read_bytes()),
            "previous_vault": _revision(previous) if previous is not None else None,
            "next_vault": _revision(blob),
            "rollback": rollback.name if rollback else None,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        _atomic_write(self.pending_path, _revision(payload).encode("ascii") + b"\n" + payload)
        try:
            _atomic_write(path, blob)
        except Exception:
            # The next guarded read can reconcile an ambiguous late I/O error.
            if not path.exists() or path.read_bytes() != blob:
                self._clear_pending()
            raise
        undo = path.unlink if rollback is None else lambda: _replace(rollback, path)
        try:
            self._commit_registry(registry, undo)
        except VaultConflict:
            raise  # Keep the recovery record if rollback itself was unsuccessful.
        except Exception:
            self._clear_pending()
            raise
        self._clear_pending()

    def _read_registry(self) -> dict[str, Any]:
        with _REGISTRY_LOCK:
            try:
                data = json.loads(self.registry_path.read_text("utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise VaultError("فهرست محلی حساب‌ها خراب یا ناخواناست.") from exc
            if (not isinstance(data, dict) or data.get("version") != REGISTRY_VERSION
                    or not isinstance(data.get("accounts"), list)
                    or any(not isinstance(a, dict) or not isinstance(a.get("uuid"), str)
                           or not isinstance(a.get("reminder"), str) for a in data["accounts"])):
                raise VaultError("نسخهٔ فهرست محلی حساب‌ها پشتیبانی نمی‌شود.")
            return data

    def _write_registry(self, data: dict[str, Any]) -> None:
        raw = _registry_bytes(data)
        with _REGISTRY_LOCK:
            _atomic_write(self.registry_path, raw, 0o600)

    def _commit_registry(self, registry: dict[str, Any], undo_vault: Callable[[], None]) -> None:
        """Complete a two-file edit while holding the registry lock."""
        try:
            self._write_registry(registry)
        except Exception:
            # A late error can occur after replacement. Never discard an already
            # registered vault. If the result is unknowable, stop using the session.
            try:
                if self._read_registry() == registry:
                    return
                undo_vault()
            except (OSError, VaultError) as exc:
                raise VaultConflict(
                    "وضعیت ذخیره‌سازی مشخص نیست. پیش از ادامه، نام حساب و کلید عمومی "
                    "را پس از بازگشایی خزانه بررسی کنید."
                ) from exc
            raise

    def list_accounts(self) -> list[dict[str, Any]]:
        with self._registry_guard():
            accounts = self._read_registry()["accounts"]
        # Only public material is cached beside the encrypted Vault. Private keys,
        # passwords and descriptive Vault fields are never copied to the registry.
        allowed = {"reminder", "uuid", "public_bundle", "public_versions", "fingerprint", "generation", "key_status", "suite"}
        return [{key: value for key, value in account.items() if key in allowed} for account in accounts]

    @staticmethod
    def _public_fields(keyset: dict[str, Any], keysets: list[dict[str, Any]]) -> dict[str, Any]:
        def public_version(item: dict[str, Any]) -> dict[str, Any]:
            return {
                "public_bundle": b64e(public_bundle(item)),
                "fingerprint": fingerprint(item),
                "generation": int(item.get("generation", 1)),
                "key_status": item.get("status", "active"),
                "suite": item.get("suite", ""),
            }

        return {**public_version(keyset), "public_versions": [public_version(item) for item in keysets]}

    @staticmethod
    def _entry(registry: dict[str, Any], account_uuid: str) -> dict[str, Any]:
        entry = next((a for a in registry["accounts"] if a["uuid"] == account_uuid), None)
        if entry is None:
            raise VaultError("حساب پیدا نشد.")
        return entry

    @staticmethod
    def _check_name(registry: dict[str, Any], reminder: str, exclude: str | None = None) -> None:
        if any(a["uuid"] != exclude and a["reminder"].casefold() == reminder.casefold()
               for a in registry["accounts"]):
            raise VaultError("این نام یادآور قبلاً استفاده شده است.")

    def update_account_public(self, account_uuid: str, keyset: dict[str, Any], all_keysets: list[dict[str, Any]] | None = None) -> None:
        """Publish only the allowed public fields for a local account."""
        with self._registry_guard():
            registry = self._read_registry()
            entry = self._entry(registry, account_uuid)
            entry.update(self._public_fields(keyset, all_keysets or [keyset]))
            self._write_registry(registry)

    def _register(self, reminder: str, data: dict[str, Any], key: bytes, salt: bytes) -> None:
        account_uuid = data["account_uuid"]
        path = self._account_path(account_uuid)
        active = next(k for k in data["keysets"] if k["uuid"] == data["active_keyset"])
        public = self._public_fields(active, data["keysets"])
        with self._registry_guard():
            registry = self._read_registry()
            self._check_name(registry, reminder)
            if path.exists() or path.is_symlink() or any(a["uuid"] == account_uuid for a in registry["accounts"]):
                raise VaultError("شناسهٔ حساب تکراری است.")
            registry["accounts"].append({"uuid": account_uuid, "reminder": reminder, **public})
            self._commit_pair(account_uuid, serialize_vault(data, key, salt), None, registry, None)

    def _account_path(self, account_uuid: str) -> Path:
        if len(account_uuid) != 32 or any(ch not in "0123456789abcdef" for ch in account_uuid):
            raise VaultError("شناسهٔ داخلی حساب نامعتبر است.")
        return self.root / f"account_{account_uuid}.kvlt"

    def generate_reminder(self) -> str:
        used = {a["reminder"] for a in self.list_accounts()}
        choices = [word for word in REMINDER_WORDS if word not in used]
        if not choices:
            return f"{secrets.choice(REMINDER_WORDS)}-{secrets.randbelow(9000) + 1000}"
        return secrets.choice(choices)

    def create_account(self, reminder: str, description: str, password: str) -> tuple[dict[str, Any], bytes, bytes]:
        reminder = validate_reminder(reminder)
        validate_password(password)
        if len(description) > 2000:
            raise VaultError("توضیحات یادآور نباید بیش از ۲۰۰۰ نویسه باشد.")
        account_uuid = secrets.token_hex(16)
        keyset = generate_keyset()
        data: dict[str, Any] = {
            "format": "KELID-VAULT",
            "version": 1,
            "account_uuid": account_uuid,
            "created_at": utc_now(),
            "application_version": APP_VERSION,
            "description": description,
            "keysets": [keyset],
            "reminders": [{"uuid": keyset["uuid"], "kind": "keyset", "reminder": reminder, "description": description}],
            "active_keyset": keyset["uuid"],
            "contacts": [],
            "groups": [],
        }
        salt = secrets.token_bytes(16)
        key = derive_password_key(password, salt)
        self._register(reminder, data, key, salt)
        return data, key, salt

    def unlock(self, reminder: str, password: str) -> tuple[dict[str, Any], bytes, bytes, str]:
        data, key, salt, account_uuid, _revision_id = self.unlock_with_revision(reminder, password)
        return data, key, salt, account_uuid

    def unlock_with_revision(self, reminder: str, password: str) -> tuple[dict[str, Any], bytes, bytes, str, str]:
        # Read a consistent name/blob pair, releasing locks before password derivation.
        with self._registry_guard():
            registry = self._read_registry()
            entry = next((a for a in registry["accounts"] if a["reminder"].casefold() == reminder.casefold()), None)
            if entry is None:
                raise VaultError("حسابی با این نام یادآور پیدا نشد.")
            path = self._account_path(entry["uuid"])
            try:
                blob = path.read_bytes()
            except OSError as exc:
                raise VaultError("فایل Vault این حساب پیدا نشد.") from exc
        data, key, salt = open_vault_blob(blob, password)
        if data.get("account_uuid") != entry["uuid"] or data.get("format") != "KELID-VAULT":
            raise VaultError("اطلاعات Vault با فهرست حساب‌ها تطبیق ندارد.")
        return data, key, salt, entry["uuid"], _revision(blob)

    def vault_revision(self, account_uuid: str) -> str:
        path = self._account_path(account_uuid)
        with _vault_file_lock(path):
            return _revision(path.read_bytes())

    def save(
        self, data: dict[str, Any], key: bytes, salt: bytes, *, expected_revision: str,
        publish: bool = False, rename: tuple[str, str] | None = None,
    ) -> str:
        """Commit a draft, coordinating public changes in registry-then-vault lock order."""
        account_uuid = str(data.get("account_uuid", ""))
        path = self._account_path(account_uuid)
        with ExitStack() as locks:
            locks.enter_context(self._registry_guard())
            registry = self._read_registry() if publish or rename is not None else None
            locks.enter_context(_vault_file_lock(path))
            try:
                previous = path.read_bytes()
            except FileNotFoundError as exc:
                raise VaultConflict("خزانهٔ حساب دیگر وجود ندارد؛ حساب را دوباره باز کنید.") from exc
            if _revision(previous) != expected_revision:
                raise VaultConflict("خزانه در نشست دیگری تغییر کرده است؛ حساب را دوباره باز کنید.")
            blob = serialize_vault(data, key, salt)
            if registry is None:
                _atomic_write(path, blob)
                return _revision(blob)

            entry = self._entry(registry, account_uuid)
            if rename is not None:
                old, new = rename
                if entry["reminder"] != old:
                    raise VaultConflict("نام حساب تغییر کرده است. حساب را دوباره باز کنید.")
                new = validate_reminder(new)
                self._check_name(registry, new, exclude=account_uuid)
                entry["reminder"] = new
            if publish:
                active = next(k for k in data["keysets"] if k["uuid"] == data["active_keyset"])
                entry.update(self._public_fields(active, data["keysets"]))

            # Reserve the original encrypted bytes before the first replacement.
            # Restoring on a failed registry write then needs no new file allocation.
            with _staged_file(path, previous) as rollback:
                self._commit_pair(account_uuid, blob, previous, registry, rollback)
            return _revision(blob)

    def rename_account(self, account_uuid: str, new_reminder: str) -> None:
        new_reminder = validate_reminder(new_reminder)
        with self._registry_guard():
            registry = self._read_registry()
            self._check_name(registry, new_reminder, exclude=account_uuid)
            self._entry(registry, account_uuid)["reminder"] = new_reminder
            self._write_registry(registry)

    def delete_account(self, account_uuid: str) -> None:
        with self._registry_guard():
            registry = self._read_registry()
            registry["accounts"] = [a for a in registry["accounts"] if a["uuid"] != account_uuid]
            self._write_registry(registry)
            path = self._account_path(account_uuid)
            with _vault_file_lock(path):
                path.unlink(missing_ok=True)

    def export_backup(self, data: dict[str, Any], backup_password: str) -> bytes:
        validate_password(backup_password)
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return encrypt_small_blob(backup_password, raw, b"account-backup-v1")

    def import_backup(self, blob: bytes, backup_password: str, new_reminder: str, new_password: str) -> tuple[dict[str, Any], bytes, bytes]:
        validate_password(new_password)
        raw = decrypt_small_blob(backup_password, blob, b"account-backup-v1")
        data = json.loads(raw.decode("utf-8"))
        _validate_backup(data)
        if "plugins" in data:
            try:
                data["plugins"] = plugins.validate_registry(data["plugins"], restoring=True)
            except ValueError as exc:
                raise VaultError("فهرست افزونه‌های پشتیبان نامعتبر است.") from exc
        new_reminder = validate_reminder(new_reminder)
        new_uuid = secrets.token_hex(16)
        data["account_uuid"] = new_uuid
        data["restored_at"] = utc_now()
        salt = secrets.token_bytes(16)
        key = derive_password_key(new_password, salt)
        self._register(new_reminder, data, key, salt)
        return data, key, salt

    def export_keyset(self, keyset: dict[str, Any], password: str) -> bytes:
        validate_password(password)
        raw = json.dumps(keyset, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return encrypt_small_blob(password, raw, b"private-keyset-v1")

    def import_keyset(self, blob: bytes, password: str, data: dict[str, Any], key: bytes, salt: bytes, reminder: str, *, expected_revision: str) -> tuple[dict[str, Any], str]:
        draft = {**data, "keysets": list(data["keysets"]), "reminders": list(data["reminders"])}
        keyset = self.stage_keyset(blob, password, draft, reminder)
        revision = self.save(draft, key, salt, expected_revision=expected_revision, publish=True)
        data.update(draft)
        return keyset, revision

    @staticmethod
    def stage_keyset(blob: bytes, password: str, data: dict[str, Any], reminder: str) -> dict[str, Any]:
        raw = decrypt_small_blob(password, blob, b"private-keyset-v1")
        keyset = json.loads(raw.decode("utf-8"))
        validate_private_keyset(keyset)
        status = keyset.get("status", "active")
        if status == "active" and any(fingerprint(item) == fingerprint(keyset)
                                      and item.get("status", "active") != "active" for item in data["keysets"]):
            raise VaultError("کلیدی که قبلاً غیرفعال شده است دوباره فعال نمی‌شود.")
        keyset["uuid"] = secrets.token_hex(16)
        reminder = validate_reminder(reminder)
        if any(r["kind"] == "keyset" and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
            raise VaultError("این نام یادآور قبلاً برای یک دسته‌کلید استفاده شده است.")
        keyset["last_used"] = None
        keyset["status"] = status
        data["keysets"].append(keyset)
        data["reminders"].append({"uuid": keyset["uuid"], "kind": "keyset", "reminder": reminder, "description": ""})
        if status == "active":
            data["active_keyset"] = keyset["uuid"]
        return keyset


def add_keyset(data: dict[str, Any], reminder: str, description: str = "") -> dict[str, Any]:
    reminder = validate_reminder(reminder)
    if any(r["kind"] == "keyset" and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
        raise VaultError("این نام یادآور قبلاً استفاده شده است.")
    # A newly-created keyset is a separate identity, not a successor of an
    # existing keyset. Successor links are created only by an explicit,
    # user-approved key-transition statement.
    keyset = generate_keyset(generation=1)
    data["keysets"].append(keyset)
    data["reminders"].append({"uuid": keyset["uuid"], "kind": "keyset", "reminder": reminder, "description": description})
    data["active_keyset"] = keyset["uuid"]
    return keyset


def safe_contact_name(value: str) -> str:
    value = validate_reminder(value)
    if len(value) > 40:
        raise VaultError("نام محلی مخاطب بیش از حد طولانی است.")
    return value


def add_contact(data: dict[str, Any], reminder: str, bundle: bytes, description: str = "") -> dict[str, Any]:
    reminder = safe_contact_name(reminder)
    parsed = parse_public_bundle(bundle)
    fp = fingerprint(parsed)
    if any(c["fingerprint"] == fp for c in data["contacts"]):
        raise VaultError("این کلید عمومی قبلاً وارد شده است.")
    if any(r["kind"] == "contact" and r["reminder"].casefold() == reminder.casefold() for r in data["reminders"]):
        raise VaultError("این نام یادآور مخاطب قبلاً استفاده شده است.")
    contact = {
        "uuid": secrets.token_hex(16),
        "fingerprint": fp,
        **parsed,
        "added_at": utc_now(),
    }
    data["contacts"].append(contact)
    data["reminders"].append({"uuid": contact["uuid"], "kind": "contact", "reminder": reminder, "description": description})
    return contact


def add_group(data: dict[str, Any], name: str, contact_ids: list[str]) -> dict[str, Any]:
    name = validate_reminder(name)
    valid = {c["uuid"] for c in data["contacts"]}
    unique = list(dict.fromkeys(contact_ids))
    if not unique or any(item not in valid for item in unique):
        raise VaultError("گروه باید حداقل یک مخاطب معتبر داشته باشد.")
    if len(unique) > 7:
        raise VaultError("نسخهٔ فعلی حداکثر ۷ گیرنده برای هر بسته پشتیبانی می‌کند.")
    if any(g["name"].casefold() == name.casefold() for g in data["groups"]):
        raise VaultError("گروهی با این نام وجود دارد.")
    group = {"uuid": secrets.token_hex(16), "name": name, "members": unique, "created_at": utc_now()}
    data["groups"].append(group)
    return group


def build_public_bundle_for_keyset(keyset: dict[str, Any]) -> bytes:
    return public_bundle(keyset)
