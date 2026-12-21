"""Bounded-memory 70 MiB transport parts for an existing .kelid file."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import suppress
from pathlib import Path

from kelid.container import CHUNK_SIZE

MANIFEST_FORMAT = "KELID-PARTS"
COPY_SIZE = 1024 * 1024


class TransferError(ValueError):
    """A part set is incomplete, corrupt, or would overwrite an output."""


def _safe_name(name: object) -> str:
    if (not isinstance(name, str) or not name or name in {".", ".."}
            or Path(name).name != name or "/" in name or "\\" in name
            or ":" in name or any(ord(c) < 32 for c in name) or len(name.encode("utf-8")) > 240):
        raise TransferError("نام پرونده در فهرست بخش‌ها معتبر نیست.")
    return name


def read_bounded(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise TransferError("پرونده پیدا نشد یا اندازهٔ آن نادرست است.")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not data or len(data) > limit:
        raise TransferError("اندازهٔ پرونده نادرست است.")
    return data


def verify_saved(path: Path, expected_hash: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected_hash:
            raise TransferError("هش پروندهٔ ذخیره‌شده نادرست است.")


def source_version(path: Path) -> tuple[int, ...]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def cleanup_created(created: dict[Path, os.stat_result]) -> None:
    for path, original in created.items():
        with suppress(OSError):
            if os.path.samestat(original, path.lstat()):
                path.unlink()


def split_file(source: Path, output_dir: Path, *, part_size: int = CHUNK_SIZE) -> Path:
    """Split a .kelid file into fixed-size parts and a checksum manifest."""
    source = source.expanduser().resolve(strict=True)
    output_dir = output_dir.expanduser().absolute()
    if source.suffix.casefold() != ".kelid" or not source.is_file():
        raise TransferError("ورودی باید یک پروندهٔ .kelid باشد.")
    if type(part_size) is not int or not 0 < part_size <= CHUNK_SIZE:
        raise TransferError("اندازهٔ هر بخش باید حداکثر ۷۰ MiB باشد.")
    initial = source_version(source)
    total_size = initial[2]
    if not total_size:
        raise TransferError("پروندهٔ ورودی خالی است.")
    with source.open("rb") as stream:
        prefix = stream.read(11)
    if not (prefix.startswith(b"KELID-FILE\x00") or prefix.startswith(b"KELIDC01")):
        raise TransferError("پروندهٔ ورودی شناسهٔ .kelid ندارد.")
    count = (total_size + part_size - 1) // part_size
    if count > 100_000:
        raise TransferError("شمار بخش‌ها بیش از حد مجاز است.")
    name = _safe_name(source.name)
    manifest_path = output_dir / f"{name}.parts.json"
    part_names = [f"{name}.part{index:05d}" for index in range(1, count + 1)]
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = [manifest_path, *(output_dir / part for part in part_names)]
    if any(path.exists() or path.is_symlink() for path in targets):
        raise TransferError("یکی از بخش‌ها یا فهرست خروجی از پیش وجود دارد.")

    created: dict[Path, os.stat_result] = {}
    try:
        whole = hashlib.sha256()
        parts = []
        with source.open("rb") as input_stream:
            for index, part_name in enumerate(part_names):
                length = min(part_size, total_size - index * part_size)
                part_path = output_dir / part_name
                with part_path.open("xb") as output_stream:
                    created[part_path] = os.fstat(output_stream.fileno())
                    digest = hashlib.sha256()
                    remaining = length
                    while remaining:
                        chunk = input_stream.read(min(COPY_SIZE, remaining))
                        if not chunk:
                            raise TransferError("پروندهٔ ورودی هنگام بخش‌بندی تغییر کرد.")
                        output_stream.write(chunk)
                        digest.update(chunk)
                        whole.update(chunk)
                        remaining -= len(chunk)
                    output_stream.flush()
                    os.fsync(output_stream.fileno())
                verify_saved(part_path, digest.hexdigest())
                parts.append({"name": part_name, "size": length, "sha256": digest.hexdigest()})
            if input_stream.read(1) or source_version(source) != initial:
                raise TransferError("پروندهٔ ورودی هنگام بخش‌بندی تغییر کرد.")
        manifest = {
            "format": MANIFEST_FORMAT,
            "version": 1,
            "filename": name,
            "size": total_size,
            "sha256": whole.hexdigest(),
            "part_size": part_size,
            "parts": parts,
        }
        with manifest_path.open("x", encoding="utf-8") as stream:
            created[manifest_path] = os.fstat(stream.fileno())
            json.dump(manifest, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        return manifest_path
    except BaseException:
        cleanup_created(created)
        raise


def join_file(manifest_path: Path, output: Path | None = None) -> Path:
    """Verify every part and atomically reassemble the original .kelid bytes."""
    manifest_path = manifest_path.expanduser().absolute()
    try:
        manifest = json.loads(read_bounded(manifest_path, 48 * 1024 * 1024).decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise TransferError("فهرست بخش‌ها JSON معتبر نیست.") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_FORMAT or type(manifest.get("version")) is not int or manifest.get("version") != 1:
        raise TransferError("قالب فهرست بخش‌ها معتبر نیست.")
    name = _safe_name(manifest.get("filename"))
    if Path(name).suffix.casefold() != ".kelid":
        raise TransferError("پسوند پروندهٔ اصلی معتبر نیست.")
    parts = manifest.get("parts")
    part_size = manifest.get("part_size")
    total_size = manifest.get("size")
    whole_hash = manifest.get("sha256")
    if (not isinstance(parts, list) or not parts or len(parts) > 100_000
            or type(part_size) is not int or not 0 < part_size <= CHUNK_SIZE
            or type(total_size) is not int or total_size <= 0
            or type(whole_hash) is not str or len(whole_hash) != 64):
        raise TransferError("اندازه یا ساختار فهرست بخش‌ها معتبر نیست.")
    if len(parts) != (total_size + part_size - 1) // part_size:
        raise TransferError("شمار بخش‌ها با اندازهٔ کل سازگار نیست.")
    output = output.expanduser().absolute() if output else manifest_path.parent / name
    if output.exists() or output.is_symlink():
        raise TransferError("پروندهٔ خروجی از پیش وجود دارد.")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".kelid-join-", dir=output.parent)
    try:
        whole = hashlib.sha256()
        with os.fdopen(fd, "wb") as target:
            for index, part in enumerate(parts, 1):
                expected_name = f"{name}.part{index:05d}"
                expected_size = min(part_size, total_size - (index - 1) * part_size)
                if (not isinstance(part, dict) or part.get("name") != expected_name
                        or type(part.get("size")) is not int or part["size"] != expected_size
                        or type(part.get("sha256")) is not str or len(part["sha256"]) != 64):
                    raise TransferError("اطلاعات یکی از بخش‌ها معتبر نیست.")
                part_path = manifest_path.parent / expected_name
                if part_path.is_symlink() or not part_path.is_file() or part_path.stat().st_size != expected_size:
                    raise TransferError("یکی از بخش‌ها گم شده یا اندازهٔ نادرست دارد.")
                with part_path.open("rb") as source:
                    digest = hashlib.sha256()
                    remaining = expected_size
                    while remaining:
                        chunk = source.read(min(COPY_SIZE, remaining))
                        if not chunk:
                            raise TransferError("یکی از بخش‌ها ناقص است.")
                        target.write(chunk)
                        digest.update(chunk)
                        whole.update(chunk)
                        remaining -= len(chunk)
                    if source.read(1) or digest.hexdigest() != part["sha256"]:
                        raise TransferError("هش یا اندازهٔ یکی از بخش‌ها نادرست است.")
            target.flush()
            os.fsync(target.fileno())
        if whole.hexdigest() != whole_hash:
            raise TransferError("هش پروندهٔ بازسازی‌شده نادرست است.")
        with open(temporary, "rb") as stream:
            prefix = stream.read(11)
        if not (prefix.startswith(b"KELID-FILE\x00") or prefix.startswith(b"KELIDC01")):
            raise TransferError("پروندهٔ بازسازی‌شده شناسهٔ .kelid ندارد.")
        verify_saved(Path(temporary), whole_hash)
        os.chmod(temporary, 0o600)
        os.link(temporary, output)
        return output
    except FileExistsError as exc:
        raise TransferError("پروندهٔ خروجی از پیش وجود دارد.") from exc
    finally:
        Path(temporary).unlink(missing_ok=True)
