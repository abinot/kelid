"""One sequential, short-lived binary transfer per unlocked browser session."""

from __future__ import annotations

import re
import secrets

from kelid import large_file
from kelid.service import KelidService
from kelid.transfer import TransferError

IDLE_SECONDS = 120


class TransferSlot:
    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self.token = ""
        self.revision = None
        self.password = None
        self.stream: large_file.LargeWriter | large_file.LargeReader | None = None
        self.deadline = 0.0

    def expire(self, now: float) -> None:
        if self.token and now >= self.deadline:
            self.clear()

    def start(self, service: KelidService, body: dict) -> dict:
        if self.token:
            raise TransferError("یک انتقال در این نشست فعال است. آن را لغو کنید یا دو دقیقه صبر کنید.")
        service.ensure_current_vault()
        direction = body.get("direction")
        if direction == "encrypt":
            fields = {"direction", "filename", "size", "mode", "password", "sign", "include_self", "recipients"}
            if body.keys() - fields or not re.fullmatch(r"[0-9]{1,14}", body.get("size", "")):
                raise TransferError("درخواست رمزنگاری فایل بزرگ معتبر نیست.")
            options = service.encryption_options(
                body.get("mode"), body.get("recipients"), body.get("password"),
                body.get("sign", False), None, body.get("include_self", False),
            )
            self.stream = large_file.LargeWriter(body.get("filename"), int(body["size"]), options)
        elif direction == "decrypt" and not body.keys() - {"direction", "password"}:
            self.password = body.get("password")
        else:
            raise TransferError("درخواست آغاز انتقال معتبر نیست.")
        self.revision = service.vault_revision
        self.token = secrets.token_urlsafe(24)
        return {"transfer": self.token, "count": self.stream.count if self.stream else None,
                "part_size": large_file.PART_PLAINTEXT_SIZE}

    def step(self, service: KelidService, action: str, token: str, number: str, raw: bytes) -> dict | bytes:
        if not self.token or not token.isascii() or not secrets.compare_digest(self.token, token):
            raise TransferError("انتقال پیدا نشد یا مهلت آن پایان یافته است.")
        try:
            if action == "cancel":
                self.clear()
                return {"ok": True}
            service.ensure_current_vault()
            if self.revision != service.vault_revision:
                raise TransferError("خزانه تغییر کرد. انتقال را دوباره آغاز کنید.")
            result = self._process(service, action, number, raw)
            service.ensure_current_vault()
            # Recipient decryption updates key usage and may advance the revision.
            self.revision = service.vault_revision
            if action == "finish":
                self.clear()
            return result
        except Exception:
            self.clear()
            raise

    def _process(self, service: KelidService, action: str, number: str, raw: bytes) -> dict | bytes:
        if action == "manifest" and self.stream is None:
            reader = large_file.LargeReader(service, raw, self.password)
            self.password = None
            self.stream = reader
            return {"filename": reader.filename, "size": reader.size, "count": reader.count,
                    "signed": reader.signature["signed"], "fingerprint": reader.signature["fingerprint"]}
        if self.stream and action == "part" and re.fullmatch(r"[1-9][0-9]{0,5}", number):
            return self.stream.add(service, int(number), raw)
        if self.stream and action == "finish":
            if isinstance(self.stream, large_file.LargeWriter):
                return self.stream.finish(service)
            self.stream.finish()
            return {"ok": True}
        raise TransferError("ترتیب مراحل انتقال معتبر نیست.")
