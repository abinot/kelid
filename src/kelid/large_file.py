"""Bounded-memory CLI and browser transfers using KELID-LARGE-FILE v1."""

from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import suppress
import tempfile
from pathlib import Path
from typing import Any

from kelid.container import CHUNK_SIZE, build_payload, encode_container
from kelid.service import KelidService
from kelid.transfer import TransferError, _safe_name, cleanup_created, read_bounded, source_version, verify_saved

PART_PLAINTEXT_SIZE = CHUNK_SIZE - 1024 * 1024
MANIFEST_NAME = "manifest.kelid"
MANIFEST_FORMAT = "KELID-LARGE-FILE"
MAX_PARTS = 100_000


def part_name(number: int) -> str:
    return f"part-{number:05d}.kelid"


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise TransferError("فیلد تکراری در فهرست مجاز نیست.")
    return result


def _valid_digest(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))


def _count(size: int) -> int:
    if type(size) is not int or not 0 <= size <= MAX_PARTS * PART_PLAINTEXT_SIZE:
        raise TransferError("اندازهٔ فایل یا شمار بخش‌ها نامعتبر است.")
    return max(1, (size + PART_PLAINTEXT_SIZE - 1) // PART_PLAINTEXT_SIZE)


class LargeWriter:
    """Sequential encoder. Resolve recipients once and publish the manifest last."""

    def __init__(self, filename: str, size: int, options: dict[str, Any]):
        self.filename = _safe_name(filename)
        self.count = _count(size)
        self.size = size
        self.options = options
        self.parts: list[dict[str, Any]] = []
        self.whole = hashlib.sha256()

    def add(self, service: KelidService, number: int, data: bytes) -> bytes:
        if number != len(self.parts) + 1 or number > self.count:
            raise TransferError("ترتیب بخش‌ها درست نیست.")
        expected = min(PART_PLAINTEXT_SIZE, self.size - (number - 1) * PART_PLAINTEXT_SIZE)
        if len(data) != expected:
            raise TransferError("اندازهٔ بخش ورودی تغییر کرده است.")
        payload = build_payload(kind="file", items=[
            {"name": f"part-{number:05d}.bin", "data": data, "role": "primary"}
        ])
        inner = encode_container(payload, **self.options)
        del payload
        raw = service.pack_checked_container(inner)
        if len(raw) > CHUNK_SIZE:
            raise TransferError("اندازهٔ بخش رمز‌شده از ۷۰ MiB بیشتر شد.")
        self.parts.append({"name": part_name(number), "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        self.whole.update(data)
        return raw

    def finish(self, service: KelidService) -> bytes:
        if len(self.parts) != self.count:
            raise TransferError("همهٔ بخش‌ها دریافت نشده‌اند.")
        manifest = {
            "format": MANIFEST_FORMAT, "version": 1, "filename": self.filename,
            "size": self.size, "sha256": self.whole.hexdigest(),
            "part_size": PART_PLAINTEXT_SIZE, "parts": self.parts,
        }
        payload = build_payload(kind="message", message=json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ))
        raw = service.pack_checked_container(encode_container(payload, **self.options))
        if len(raw) > CHUNK_SIZE:
            raise TransferError("فهرست از سقف اندازه بزرگ‌تر است.")
        return raw


class LargeReader:
    """Validate metadata first. Consumers must commit their output only after finish()."""

    def __init__(self, service: KelidService, raw: bytes, password: str | None):
        result = service.decrypt(raw, password, binary_files=True, max_payload_size=CHUNK_SIZE)
        if result.get("kind") != "message" or not isinstance(result.get("message"), str):
            raise TransferError("فهرست رمز‌شده معتبر نیست.")
        try:
            manifest = json.loads(result["message"], object_pairs_hook=_unique_fields)
        except (json.JSONDecodeError, RecursionError) as exc:
            raise TransferError("محتوای فهرست رمز‌شده معتبر نیست.") from exc
        if (not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_FORMAT
                or type(manifest.get("version")) is not int or manifest["version"] != 1):
            raise TransferError("قالب فهرست رمز‌شده معتبر نیست.")
        self.filename = _safe_name(manifest.get("filename"))
        self.size = manifest.get("size")
        self.count = _count(self.size)
        self.parts = manifest.get("parts")
        self.digest = manifest.get("sha256")
        if (not isinstance(self.parts, list) or len(self.parts) != self.count
                or type(manifest.get("part_size")) is not int or manifest["part_size"] != PART_PLAINTEXT_SIZE
                or not _valid_digest(self.digest)):
            raise TransferError("اندازه یا شمار بخش‌های فهرست معتبر نیست.")
        for number, part in enumerate(self.parts, 1):
            expected = min(PART_PLAINTEXT_SIZE, self.size - (number - 1) * PART_PLAINTEXT_SIZE)
            if (not isinstance(part, dict) or part.get("name") != part_name(number)
                    or type(part.get("size")) is not int or part["size"] != expected
                    or not _valid_digest(part.get("sha256"))):
                raise TransferError("اطلاعات یکی از بخش‌ها معتبر نیست.")
        self.mode = result["mode"]
        self.signature = result["signature"]
        self.password = password
        self.completed = 0
        self.whole = hashlib.sha256()

    def add(self, service: KelidService, number: int, raw: bytes) -> bytes:
        if number != self.completed + 1 or number > self.count:
            raise TransferError("ترتیب بخش‌ها درست نیست.")
        part = self.parts[self.completed]
        result = service.decrypt(raw, self.password, binary_files=True, max_payload_size=part["size"] + 1024 * 1024)
        if (result["mode"] != self.mode or result["signature"].get("sender_public_key")
                != self.signature.get("sender_public_key")):
            raise TransferError("روش رمزنگاری یا امضای بخش با فهرست سازگار نیست.")
        files = result.get("files")
        if (result.get("kind") != "file" or not isinstance(files, list) or len(files) != 1
                or files[0].get("name") != f"part-{number:05d}.bin"):
            raise TransferError("محتوای یکی از بخش‌ها با فهرست برابر نیست.")
        data = files[0]["data"]
        if len(data) != part["size"] or hashlib.sha256(data).hexdigest() != part["sha256"]:
            raise TransferError("هش یا اندازهٔ یکی از بخش‌ها نادرست است.")
        self.whole.update(data)
        self.completed += 1
        return data

    def finish(self) -> None:
        if self.completed != self.count or self.whole.hexdigest() != self.digest:
            raise TransferError("تعداد بخش‌ها یا هش فایل بازسازی‌شده نادرست است.")


def _write_part(path: Path, raw: bytes, created: dict[Path, os.stat_result]) -> None:
    if len(raw) > CHUNK_SIZE:
        raise TransferError("اندازهٔ بخش رمز‌شده از ۷۰ MiB بیشتر شد.")
    with path.open("xb") as target:
        created[path] = os.fstat(target.fileno())
        target.write(raw)
        target.flush()
        os.fsync(target.fileno())
    verify_saved(path, hashlib.sha256(raw).hexdigest())


def encrypt_large_file(
    service: KelidService,
    source: Path,
    output_dir: Path,
    *,
    mode: str,
    password: str | None = None,
    recipients: list[str] | None = None,
    include_self: bool = False,
    sign_message: bool = False,
    signer_keyset_uuid: str | None = None,
) -> Path:
    """Read at most one 69 MiB plaintext part at a time."""
    source = source.expanduser().resolve(strict=True)
    if not source.is_file():
        raise TransferError("فایل ورودی پیدا نشد.")
    filename = _safe_name(source.name)
    output_dir = output_dir.expanduser().absolute()
    options = service.encryption_options(mode, recipients, password, sign_message, signer_keyset_uuid, include_self)
    initial = source_version(source)
    writer = LargeWriter(filename, initial[2], options)
    created: dict[Path, os.stat_result] = {}
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        with source.open("rb") as stream:
            for number in range(1, writer.count + 1):
                raw = writer.add(service, number, stream.read(PART_PLAINTEXT_SIZE))
                _write_part(output_dir / part_name(number), raw, created)
                del raw
            if stream.read(1) or source_version(source) != initial:
                raise TransferError("فایل ورودی هنگام رمزنگاری تغییر کرد.")
        manifest_path = output_dir / MANIFEST_NAME
        _write_part(manifest_path, writer.finish(service), created)
        return manifest_path
    except BaseException:
        cleanup_created(created)
        with suppress(OSError):
            output_dir.rmdir()
        raise


def decrypt_large_file(
    service: KelidService,
    manifest_path: Path,
    output: Path | None = None,
    *,
    password: str | None = None,
) -> Path:
    """Verify every encrypted part before exposing the assembled output."""
    manifest_path = manifest_path.expanduser().absolute()
    if manifest_path.name != MANIFEST_NAME:
        raise TransferError("نام فهرست رمز‌شده باید manifest.kelid باشد.")
    reader = LargeReader(service, read_bounded(manifest_path, CHUNK_SIZE), password)
    if output is None:
        filename = reader.filename
        output = manifest_path.parent / filename
        if filename == MANIFEST_NAME or any(p["name"] == filename for p in reader.parts):
            output = manifest_path.parent / ("restored-" + filename)
    else:
        output = output.expanduser().absolute()
    if output.exists() or output.is_symlink():
        raise TransferError("فایل خروجی از پیش وجود دارد.")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".kelid-large-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as target:
            for number in range(1, reader.count + 1):
                raw = read_bounded(manifest_path.parent / part_name(number), CHUNK_SIZE)
                target.write(reader.add(service, number, raw))
                del raw
            reader.finish()
            target.flush()
            os.fsync(target.fileno())
        verify_saved(Path(temporary), reader.digest)
        os.chmod(temporary, 0o600)
        os.link(temporary, output)
        return output
    except FileExistsError as exc:
        raise TransferError("فایل خروجی از پیش وجود دارد.") from exc
    finally:
        Path(temporary).unlink(missing_ok=True)
