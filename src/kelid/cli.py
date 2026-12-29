"""Command-line interface for the Kelid local client and file workflows."""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import sys
import tempfile
from pathlib import Path, PurePosixPath

from kelid import __version__, klp, plugins
from kelid.container import CHUNK_SIZE, MODE_PASSWORD, decode_container, verify_parsed_container
from kelid.crypto import parse_public_bundle
from kelid.fileformat import unpack_file
from kelid.large_file import decrypt_large_file, encrypt_large_file
from kelid.message_export import TEXT_FORMATS, render_message
from kelid.server import run_server
from kelid.text_codec import ENCODINGS, decode_bytes, encode_bytes
from kelid.service import KelidService
from kelid.transfer import TransferError, join_file, read_bounded, split_file, verify_saved
from kelid.vault import VaultError


def _read_container(path: Path) -> bytes:
    return klp.read_envelope(path.read_bytes())[0]


def _kelid_output_path(path: Path) -> Path:
    """Normalize every portable KELID export to the single .kelid suffix."""
    destination = path.expanduser()
    if destination.suffix.casefold() != ".kelid":
        destination = destination.with_suffix(".kelid") if destination.suffix else destination.with_name(destination.name + ".kelid")
    return destination


def _read_private_notes(paths: list[Path]) -> list[str]:
    return [path.expanduser().read_text(encoding="utf-8") for path in paths]


def _atomic_write(path: Path, data: bytes, *, overwrite: bool = False) -> Path:
    destination = path.expanduser().absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise VaultError("پروندهٔ مقصد پیوند نمادین است و برای نوشتن پذیرفته نمی‌شود.")
    fd, temporary = tempfile.mkstemp(prefix=".abinot-kelid-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        verify_saved(Path(temporary), hashlib.sha256(data).hexdigest())
        os.chmod(temporary, 0o600)
        if overwrite:
            os.replace(temporary, destination)
        else:
            # Hard-link creation is atomic and refuses to replace an existing target.
            # On filesystems without hard-link support, use exclusive creation and
            # remove the target if writing fails; never leave a partial output behind.
            try:
                os.link(temporary, destination)
            except OSError as link_error:
                if isinstance(link_error, FileExistsError):
                    raise
                target_fd = None
                created_by_us = False
                try:
                    target_fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    created_by_us = True
                    with os.fdopen(target_fd, "wb") as target_stream:
                        target_fd = None
                        with open(temporary, "rb") as source_stream:
                            while chunk := source_stream.read(1024 * 1024):
                                target_stream.write(chunk)
                        target_stream.flush()
                        os.fsync(target_stream.fileno())
                except Exception:
                    if target_fd is not None:
                        os.close(target_fd)
                    # Remove only a partial file created by this invocation. A
                    # competing writer's pre-existing target must never be deleted.
                    if created_by_us:
                        destination.unlink(missing_ok=True)
                    raise
        try:
            dir_fd = os.open(destination.parent, os.O_DIRECTORY)
            try: os.fsync(dir_fd)
            finally: os.close(dir_fd)
        except (AttributeError, OSError):
            pass
        return destination
    except FileExistsError as exc:
        raise VaultError(f"پرونده از پیش وجود دارد و بازنویسی نشد: {destination}") from exc
    finally:
        try: os.unlink(temporary)
        except FileNotFoundError: pass


def _validate_kelid_bundle(data: bytes, file_type: str) -> None:
    payload, _faradadeh = unpack_file(data, expected_type=file_type)
    if file_type == "ENCRYPTED_CONTAINER":
        parsed = decode_container(payload, views=True)
        signature = verify_parsed_container(parsed)
        if parsed["file_size"] != len(payload) or (signature["signed"] and not signature["valid"]):
            raise VaultError("وارسی باینریِ بستهٔ رمز‌شده ناموفق بود.")
    elif file_type == "PUBLIC_KEY":
        parse_public_bundle(payload)
    elif file_type == "KEY_STATEMENT":
        KelidService.verify_key_transition(data)


def _write_checked_kelid(path: Path, data: bytes, file_type: str, *, overwrite: bool = False) -> Path:
    """Validate a bundle, persist it atomically, then verify the saved bytes."""
    _validate_kelid_bundle(data, file_type)
    saved = _atomic_write(path, data, overwrite=overwrite)
    persisted = saved.read_bytes()
    if (len(persisted) != len(data)
            or not hmac.compare_digest(hashlib.sha256(persisted).digest(), hashlib.sha256(data).digest())):
        raise VaultError("وارسی باینریِ پروندهٔ ذخیره‌شده ناموفق بود.")
    _validate_kelid_bundle(persisted, file_type)
    return saved


def _resolve_local_ids(service: KelidService, labels: list[str]) -> list[str]:
    state = service.state()
    choices: dict[str, set[str]] = {}
    for category in ("keysets", "contacts", "local_accounts", "groups"):
        for entry in state.get(category, []):
            name = entry["name" if category == "groups" else "reminder"]
            choices.setdefault(name.casefold(), set()).add(entry["uuid"])
    selected = []
    for label in labels:
        matches = choices.get(label.casefold(), set())
        if not matches:
            raise VaultError(f"گیرنده یا گروه پیدا نشد: {label}")
        if len(matches) != 1:
            raise VaultError(f"نام گیرنده مبهم است، نام‌های تکراری را تغییر دهید: {label}")
        selected.append(next(iter(matches)))
    return selected


def _write_decrypted_files(result: dict, output_dir: Path) -> list[Path]:
    if not result.get("files"):
        return []
    output_root = output_dir.expanduser().absolute()
    if output_root.is_symlink():
        raise VaultError("پوشهٔ مقصد پیوند نمادین است.")
    output_root.mkdir(parents=True, exist_ok=True)
    output_root = output_root.resolve()
    destinations = {}
    written: list[Path] = []
    for item in result.get("files", []):
        relative = PurePosixPath(item["name"])
        if not relative.parts or relative.is_absolute() or any(part in {"", ".", ".."} or ":" in part or "\\" in part for part in relative.parts):
            raise VaultError("مسیر پروندهٔ رمزگشایی‌شده امن نیست.")
        destination = output_root.joinpath(*relative.parts)
        if any(parent in destinations for parent in destination.parents):
            raise VaultError("نام فایل با مسیر پوشه تداخل دارد.")
        probe = output_root
        for part in relative.parts[:-1]:
            probe = probe / part
            if probe.is_symlink():
                raise VaultError("پوشهٔ مقصد شامل پیوند نمادین است و نوشتن متوقف شد.")
            if probe.exists() and not probe.is_dir():
                raise VaultError("یکی از بخش‌های مسیر خروجی پوشه نیست.")
            probe.mkdir(exist_ok=True)
        if not destination.resolve().is_relative_to(output_root):
            raise VaultError("مسیر خروجی از پوشهٔ تعیین‌شده خارج می‌شود.")
        if destination in destinations or destination.exists() or destination.is_symlink():
            raise VaultError(f"پروندهٔ مقصد تکراری است یا از پیش وجود دارد: {destination}")
        destinations[destination] = item
    for destination, item in destinations.items():
        content = item["data"]
        if isinstance(content, str):
            content = base64.b64decode(content, validate=True)
        written.append(_atomic_write(destination, content, overwrite=False))
    return written


def _plugin_consent(service: KelidService, pid: str, grant: str | None) -> dict[str, str]:
    matches = service.plugin_request("list", {"query": pid})["plugins"]
    plugin = next((p for p in matches if p["id"] == pid and p["installed"]), None)
    if not plugin:
        raise ValueError("افزونه پیدا نشد یا نصب نیست.")
    if grant is None:
        if not sys.stdin.isatty():
            raise ValueError("مجوزهای افزونه را با گزینهٔ --grant مشخص کنید.")
        config = plugins.capabilities()
        permissions = [config["permissions"][op] for op in plugin["operations"]]
        print(f'{plugin["name"]} ({pid}) · نسخهٔ {plugin["version"]}', file=sys.stderr)
        if "steps" in plugin:
            print(" ← ".join(config["steps"].get(step, step) for step in plugin["steps"]), file=sys.stderr)
        for permission in permissions:
            print(f'• {permission["label"]} ({permission["id"]})', file=sys.stderr)
        print("همهٔ مجوزهای بالا تا زمان غیرفعال‌سازی یا تغییر نسخه داده شوند؟ [y/N]", file=sys.stderr)
        if sys.stdin.readline().strip().casefold() not in {"y", "yes", "بله"}:
            raise ValueError("فعال‌سازی لغو شد.")
        grant = ",".join(permission["id"] for permission in permissions)
    return {"id": pid, "grant": grant, "version": str(plugin["version"])}


def _plugin_command(service: KelidService, args: argparse.Namespace) -> None:
    action = args.action
    body = {}
    try:
        if action == "list":
            body["query"] = args.query
        elif action in {"preview", "install-local", "update"}:
            body["manifest"] = read_bounded(args.manifest, plugins.MAX_MANIFEST).decode("utf-8")
        elif action not in {"disable-all", "capabilities"}:
            body["id"] = args.id
            if action == "run":
                body["operation"] = args.operation
                body["text"] = sys.stdin.buffer.read(plugins.MAX_TEXT + 1).decode("utf-8")
    except UnicodeError:
        raise ValueError("ورودی متنی افزونه باید UTF-8 معتبر باشد.") from None
    service.unlock_account(args.account, getpass.getpass("گذرواژهٔ حساب: "))
    if action == "enable":
        body = _plugin_consent(service, args.id, args.grant)
    result = service.plugin_request(action, body)
    if action == "export":
        print(_atomic_write(args.output, result["manifest"].encode("utf-8")))
    elif "text" in result:
        sys.stdout.buffer.write(result["text"].encode("utf-8"))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kelid",
        description="اَبینوت کلید | ابزار رمزنگاری و مدیریت هویت",
    )
    parser.add_argument("--data-dir", help="مسیر Vault محلی (پیش‌فرض: ~/.kelid)")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="اجرای رابط وب محلی و API روی loopback")
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--idle-minutes", type=int, default=15, metavar="MINUTES",
                       help="قفل خودکار هر نشست پس از ۱ تا ۲۴۰ دقیقه بی‌کاری (پیش‌فرض ۱۵)")
    serve.add_argument("--no-browser", action="store_true")

    sub.add_parser("accounts", help="نمایش نام یادآور حساب‌های محلی")
    create = sub.add_parser("create", help="ساخت حساب محلی جدید")
    create.add_argument("--reminder")

    export_public = sub.add_parser("export-public", help="خروجی گرفتن از کلید عمومی یک حساب")
    export_public.add_argument("--account", required=True, help="نام یادآور حساب")
    export_public.add_argument("--keyset", help="نام یادآور دسته‌کلید؛ پیش‌فرض: دسته‌کلید انتخاب‌شده")
    export_public.add_argument("--output", type=Path, default=Path("public-key.kelid"))
    export_public.add_argument("--force", action="store_true", help="بازنویسی آگاهانهٔ پروندهٔ مقصد")

    encrypt = sub.add_parser("encrypt-file", help="رمزنگاری یک یا چند فایل در قالب file.kelid")
    encrypt.add_argument("inputs", nargs="+", type=Path)
    encrypt.add_argument("-o", "--output", type=Path, default=Path("file.kelid"))
    encrypt.add_argument("--account", help="نام یادآور حساب؛ برای گیرندگان یا امضا لازم است")
    encrypt.add_argument("--to", action="append", default=[], help="نام یادآور مخاطب/گروه؛ قابل تکرار")
    encrypt.add_argument("--include-self", action="store_true", help="افزودن دسته‌کلید انتخاب‌شدهٔ خودتان به گیرندگان")
    encrypt.add_argument("--password-mode", action="store_true", help="رمزنگاری با گذرواژه به‌جای کلید عمومی")
    encrypt.add_argument("--sign", action="store_true", help="امضای اختیاری با Ed25519")
    encrypt.add_argument("--signer", help="نام یادآور دسته‌کلید امضاکننده")
    encrypt.add_argument("--public-note", default="", help="یادداشت عمومی؛ پیش از رمزگشایی قابل‌مشاهده است")
    encrypt.add_argument("--note-file", action="append", type=Path, default=[], help="خواندن پانوشت خصوصی از پرونده؛ قابل تکرار")
    encrypt.add_argument("--force", action="store_true", help="بازنویسی آگاهانهٔ پروندهٔ مقصد")

    message = sub.add_parser("encrypt-message", help="رمزنگاری پیام خوانده‌شده از ورودی استاندارد")
    message.add_argument("-o", "--output", type=Path, default=Path("message.kelid"))
    message.add_argument("--encoding", choices=ENCODINGS, default="persian", help="شیوهٔ نمایش در txt، md، html یا pdf")
    message.add_argument("--account", help="نام یادآور حساب؛ برای گیرندگان یا امضا لازم است")
    message.add_argument("--to", action="append", default=[], help="نام یادآور مخاطب/گروه؛ قابل تکرار")
    message.add_argument("--include-self", action="store_true", help="افزودن دسته‌کلید انتخاب‌شدهٔ خودتان به گیرندگان")
    message.add_argument("--password-mode", action="store_true", help="رمزنگاری با گذرواژه به‌جای کلید عمومی")
    message.add_argument("--sign", action="store_true", help="امضای اختیاری با Ed25519")
    message.add_argument("--signer", help="نام یادآور دسته‌کلید امضاکننده")
    message.add_argument("--public-note", default="", help="یادداشت عمومی؛ پیش از رمزگشایی قابل‌مشاهده است")
    message.add_argument("--note-file", action="append", type=Path, default=[], help="خواندن پانوشت خصوصی از پرونده؛ قابل تکرار")
    message.add_argument("--force", action="store_true", help="بازنویسی آگاهانهٔ پروندهٔ مقصد")

    decrypt = sub.add_parser("decrypt", help="رمزگشایی پیام یا فایل .kelid")
    decrypt.add_argument("input", type=Path)
    decrypt.add_argument("--account", help="نام یادآور حساب گیرنده؛ برای بستهٔ کلیدعمومی لازم است")
    decrypt.add_argument("--output-dir", type=Path, default=Path("kelid-restored"))

    inspect = sub.add_parser("inspect", help="بررسی قالب و امضای بسته بدون رمزگشایی")
    inspect.add_argument("input", type=Path)

    transition = sub.add_parser("verify-transition", help="اعتبارسنجی بیانیهٔ انتقال میان دو کلید")
    transition.add_argument("input", type=Path)

    encode_persian = sub.add_parser(
        "encode-persian", help="تبدیل متن ورودی استاندارد به نمایش Base42 فارسی (رمزنگاری نیست)"
    )
    encode_persian.add_argument("--encoding", default="utf-8", help="کدگذاری متن ورودی؛ پیش‌فرض: utf-8")

    decode_persian = sub.add_parser(
        "decode-persian", help="بازگردانی متن Base42 فارسی از ورودی استاندارد"
    )
    decode_persian.add_argument("--encoding", default="utf-8", help="کدگذاری متن بازیابی‌شده؛ پیش‌فرض: utf-8")

    text_encode = sub.add_parser("encode-text", help="کدگذاری نوشتهٔ کوتاه با شیوهٔ فارسی، Base58 یا Base64")
    text_encode.add_argument("--mode", default="persian", choices=ENCODINGS)
    text_encode.add_argument("--encoding", default="utf-8", help="کدگذاری نویسهٔ متن ورودی؛ پیش‌فرض: utf-8")
    text_decode = sub.add_parser("decode-text", help="بازگردانی نوشتهٔ کوتاه کدگذاری‌شده")
    text_decode.add_argument("--mode", default="persian", choices=ENCODINGS)
    text_decode.add_argument("--encoding", default="utf-8", help="کدگذاری نویسهٔ خروجی؛ پیش‌فرض: utf-8")
    sub.add_parser("text-stats", help="شمارش نویسه‌ها، واژه‌ها، سطرها و حجم UTF-8 ورودی استاندارد")
    hash_file = sub.add_parser("hash-file", help="محاسبهٔ اثرانگشت SHA-256 پرونده")
    hash_file.add_argument("input", type=Path)
    inspect_file = sub.add_parser("inspect-file", help="بررسی اندازه، اثرانگشت و فرادادهٔ بیرونی پرونده")
    inspect_file.add_argument("input", type=Path)

    split = sub.add_parser("split-file", help="تقسیم فایل .kelid به بخش‌های ۷۰ MiB با فهرست SHA-256")
    split.add_argument("input", type=Path)
    split.add_argument("--output-dir", type=Path, default=Path("."))

    join = sub.add_parser("join-file", help="وارسی بخش‌ها و بازسازی فایل .kelid")
    join.add_argument("manifest", type=Path)
    join.add_argument("--output", type=Path)

    large = sub.add_parser("encrypt-large-file", help="رمزنگاری فایل بزرگ به بخش‌های مستقل حداکثر ۷۰ MiB")
    large.add_argument("input", type=Path)
    large.add_argument("--output-dir", type=Path)
    large.add_argument("--account")
    large.add_argument("--to", action="append", default=[])
    large.add_argument("--include-self", action="store_true")
    large.add_argument("--password-mode", action="store_true")
    large.add_argument("--sign", action="store_true")
    large.add_argument("--signer")

    large_decrypt = sub.add_parser("decrypt-large-file", help="بازسازی مرحله‌ای فایل بزرگ از بخش‌های رمز‌شده")
    large_decrypt.add_argument("manifest", type=Path)
    large_decrypt.add_argument("--output", type=Path)
    large_decrypt.add_argument("--account")

    plugin = sub.add_parser("plugin", help="مدیریت و اجرای افزونه‌های محلی")
    plugin.add_argument("--account", required=True, help="نام یادآور حساب")
    actions = plugin.add_subparsers(dest="action", required=True)
    catalog = actions.add_parser("list", help="فهرست افزونه‌ها و وضعیت نصب")
    catalog.add_argument("--query", default="", help="جست‌وجو در نام یا شناسه")
    actions.add_parser("capabilities", help="نمایش گام‌ها و محدودیت‌های افزونه‌های شخصی")
    actions.add_parser("disable-all", help="غیرفعال‌سازی همهٔ افزونه‌های حساب بدون حذف آن‌ها")
    for action in ("preview", "install-local", "update"):
        actions.add_parser(action).add_argument("manifest", type=Path, help="پروندهٔ تعریف افزونه")
    enable = actions.add_parser("enable", help="فعال‌سازی با اجازهٔ صریح برای عملیات انتخابی")
    enable.add_argument("id", help="شناسهٔ افزونه")
    enable.add_argument("--grant", help="اجازهٔ اجرای گام‌ها: text.apply")
    for action in ("disable", "remove"):
        actions.add_parser(action).add_argument("id", help="شناسهٔ افزونه")
    export = actions.add_parser("export", help="ذخیرهٔ تعریف افزونهٔ شخصی برای اشتراک‌گذاری")
    export.add_argument("id", help="شناسهٔ افزونه")
    export.add_argument("--output", required=True, type=Path, help="پروندهٔ خروجی")
    run = actions.add_parser("run", help="پردازش داده از ورودی استاندارد")
    run.add_argument("id", help="شناسهٔ افزونه")
    run.add_argument("operation", choices=("apply",))
    sub.add_parser("version", help="نمایش نسخه")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command in (None, "serve"):
        minutes = getattr(args, "idle_minutes", 15)
        if not 1 <= minutes <= 240:
            parser.error("زمان قفل خودکار باید بین ۱ تا ۲۴۰ دقیقه باشد.")
        run_server(args.data_dir, getattr(args, "port", 0), not getattr(args, "no_browser", False),
                   idle_seconds=minutes * 60)
        return

    if args.command == "version":
        print(__version__)
        return

    if args.command in {"encode-persian", "decode-persian", "encode-text", "decode-text", "text-stats"}:
        try:
            redirected = hasattr(sys.stdin, "buffer") and not sys.stdin.isatty()
            if args.command == "text-stats":
                from kelid.tools import text_stats
                text = sys.stdin.buffer.read().decode("utf-8") if redirected else sys.stdin.read()
                print(json.dumps(text_stats(text), ensure_ascii=False))
                return
            mode = getattr(args, "mode", "persian")
            if args.command in {"encode-persian", "encode-text"}:
                raw = sys.stdin.buffer.read() if redirected else sys.stdin.read().encode(args.encoding)
                raw.decode(args.encoding)  # Validate the selected codec without changing line endings or BOM.
                result = encode_bytes(raw, mode)
                output = result.encode("utf-8")
            else:
                text = sys.stdin.buffer.read().decode("utf-8") if redirected else sys.stdin.read()
                output = decode_bytes(text, mode)
                result = output.decode(args.encoding)
            if hasattr(sys.stdout, "buffer") and not sys.stdout.isatty():
                sys.stdout.buffer.write(output)
            else:
                sys.stdout.write(result)
        except (TypeError, ValueError, LookupError) as exc:
            parser.error(str(exc))
        return

    if args.command in {"hash-file", "inspect-file"}:
        try:
            from kelid.tools import MAX_BINARY, inspect_file
            if args.command == "hash-file":
                with args.input.open("rb") as stream:
                    result = {"size": os.fstat(stream.fileno()).st_size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
            else:
                result = inspect_file(read_bounded(args.input, MAX_BINARY))
            print(json.dumps(result, ensure_ascii=False, indent=2))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        return

    if args.command in {"split-file", "join-file"}:
        try:
            saved = (
                split_file(args.input, args.output_dir)
                if args.command == "split-file"
                else join_file(args.manifest, args.output)
            )
        except (TransferError, OSError) as exc:
            parser.error(str(exc))
        print(saved)
        return

    try:
        if getattr(args, "signer", None) and not args.sign:
            raise VaultError("برای تعیین امضاکننده باید --sign را هم وارد کنید.")
        if args.command in {"encrypt-file", "encrypt-message"}:
            document = args.command == "encrypt-message" and args.output.suffix.lower()[1:] in TEXT_FORMATS
            target = args.output.expanduser() if document else _kelid_output_path(args.output)
            inputs = [*getattr(args, "inputs", []), *args.note_file]
            if target.exists() and any(target.samefile(p.expanduser()) for p in inputs):
                raise VaultError("پروندهٔ خروجی نباید همان ورودی یا پانوشت باشد.")
        service = KelidService(args.data_dir)
        if args.command == "plugin":
            _plugin_command(service, args)
            return
        if args.command == "encrypt-large-file":
            if args.password_mode and (args.to or args.include_self):
                raise VaultError("حالت گذرواژه با فهرست گیرندگان قابل ترکیب نیست.")
            signer_uuid = None
            recipient_ids: list[str] = []
            if not args.password_mode or args.sign:
                if not args.account:
                    raise VaultError("برای گیرندگان یا امضا باید --account مشخص شود.")
                service.unlock_account(args.account, getpass.getpass("گذرواژهٔ حساب: "))
                recipient_ids = _resolve_local_ids(service, args.to)
                if args.sign and args.signer:
                    signer = next((k for k in service.state()["keysets"] if k["reminder"] == args.signer), None)
                    if signer is None:
                        raise VaultError("دسته‌کلید امضاکننده پیدا نشد.")
                    signer_uuid = signer["uuid"]
            package_password = None
            if args.password_mode:
                package_password = getpass.getpass("گذرواژهٔ بسته: ")
                if getpass.getpass("تکرار گذرواژهٔ بسته: ") != package_password:
                    raise VaultError("دو گذرواژهٔ بسته یکسان نیستند.")
            output_dir = args.output_dir or Path(f"kelid-parts-{secrets.token_hex(8)}")
            manifest = encrypt_large_file(
                service, args.input, output_dir,
                mode="password" if args.password_mode else "recipients",
                password=package_password, recipients=recipient_ids,
                include_self=args.include_self, sign_message=args.sign,
                signer_keyset_uuid=signer_uuid,
            )
            print(f"فایل رمز‌شده بخش‌بندی شد: {manifest}")
            return

        if args.command == "decrypt-large-file":
            inner, _ = unpack_file(read_bounded(args.manifest.expanduser(), CHUNK_SIZE),
                                   expected_type="ENCRYPTED_CONTAINER")
            mode = decode_container(inner, views=True)["mode"]
            del inner
            package_password = None
            if mode == MODE_PASSWORD:
                package_password = getpass.getpass("گذرواژهٔ بسته: ")
            else:
                if not args.account:
                    raise VaultError("برای بازکردن بستهٔ کلیدعمومی، --account لازم است.")
                service.unlock_account(args.account, getpass.getpass("گذرواژهٔ حساب گیرنده: "))
            restored = decrypt_large_file(service, args.manifest, args.output, password=package_password)
            print(f"فایل بازیابی و تأیید شد: {restored}")
            return

        if args.command == "accounts":
            accounts = service.accounts()
            if not accounts:
                print("حسابی ثبت نشده است.")
            for account in accounts:
                print(account["reminder"])
            return

        if args.command == "create":
            reminder = args.reminder or service.reminder_suggestion()
            print(f"نام یادآور پیشنهادی: {reminder}")
            print("نام یادآور نباید به هویت یا کاربرد واقعی اشاره کند.")
            description = input("توضیحات غیرتوصیفی (اختیاری): ").strip()
            if input("راهنمای نام‌گذاری را خوانده‌اید؟ (بله): ").strip() not in {"بله", "ب"}:
                print("ساخت حساب لغو شد.", file=sys.stderr)
                return
            password = getpass.getpass("گذرواژه (حداقل ۱۲ نویسه): ")
            confirmation = getpass.getpass("تکرار گذرواژه: ")
            if input("گذرواژه را به خاطر سپرده‌اید؟ (بله): ").strip() not in {"بله", "ب"}:
                print("ساخت حساب لغو شد.", file=sys.stderr)
                return
            service.create_account(reminder, description, password, confirmation, True, True)
            print("حساب ساخته شد.")
            return

        if args.command == "export-public":
            password = getpass.getpass("گذرواژهٔ حساب: ")
            service.unlock_account(args.account, password)
            keyset_uuid = None
            if args.keyset:
                keyset = next((k for k in service.state()["keysets"] if k["reminder"] == args.keyset), None)
                if keyset is None:
                    raise VaultError("دسته‌کلید با این نام یادآور پیدا نشد.")
                keyset_uuid = keyset["uuid"]
            saved = _write_checked_kelid(_kelid_output_path(args.output), service.export_public_key(keyset_uuid), "PUBLIC_KEY", overwrite=args.force)
            print(f"کلید عمومی ذخیره و تأیید شد: {saved}")
            return

        if args.command == "encrypt-file":
            if args.password_mode and (args.to or args.include_self):
                raise VaultError("حالت گذرواژه با فهرست گیرندگان یا افزودن حساب خودتان قابل ترکیب نیست.")
            for path in args.inputs:
                if not path.is_file():
                    raise VaultError(f"فایل ورودی پیدا نشد: {path}")
            basenames = [path.name for path in args.inputs]
            if len(set(basenames)) != len(basenames):
                raise VaultError("نام فایل‌های ورودی تکراری است؛ آن‌ها را پیش از رمزنگاری متمایز کنید.")
            signer_uuid = None
            recipient_ids: list[str] = []
            if not args.password_mode or args.sign:
                if not args.account:
                    raise VaultError("برای گیرندگان یا امضای دیجیتال باید --account مشخص شود.")
                account_password = getpass.getpass("گذرواژهٔ حساب: ")
                service.unlock_account(args.account, account_password)
                recipient_ids = _resolve_local_ids(service, args.to)
                if args.sign:
                    signer_label = args.signer
                    if signer_label:
                        signer = next((k for k in service.state()["keysets"] if k["reminder"] == signer_label), None)
                        if signer is None:
                            raise VaultError("دسته‌کلید امضاکننده پیدا نشد.")
                        signer_uuid = signer["uuid"]
            elif args.to or args.include_self:
                raise VaultError("حالت گذرواژه با فهرست گیرندگان قابل ترکیب نیست.")

            items = []
            for index, path in enumerate(args.inputs):
                stat = path.stat()
                items.append({
                    "name": path.name,
                    "mime": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                    "data": path.read_bytes(),
                    "role": "primary" if index == 0 else "attachment",
                    "modified": int(stat.st_mtime),
                })
            package_password = None
            if args.password_mode:
                package_password = getpass.getpass("گذرواژهٔ بسته: ")
                if getpass.getpass("تکرار گذرواژهٔ بسته: ") != package_password:
                    raise VaultError("دو گذرواژهٔ بسته یکسان نیستند.")
            result = service.encrypt_files_binary(
                items=items,
                mode="password" if args.password_mode else "recipients",
                recipients=recipient_ids,
                password=package_password,
                sign_message=args.sign,
                signer_keyset_uuid=signer_uuid,
                include_self=args.include_self,
                public_note=args.public_note,
                private_notes=_read_private_notes(args.note_file),
            )
            saved = _write_checked_kelid(_kelid_output_path(args.output), result, "ENCRYPTED_CONTAINER", overwrite=args.force)
            if args.public_note:
                print("هشدار: یادداشت عمومی در فایل رمزنگاری‌نشده و قابل‌مشاهده است.")
            print(f"بستهٔ رمزنگاری‌شده ذخیره و تأیید شد: {saved}")
            return

        if args.command == "encrypt-message":
            if args.password_mode and (args.to or args.include_self):
                raise VaultError("حالت گذرواژه با فهرست گیرندگان یا افزودن حساب خودتان قابل ترکیب نیست.")
            signer_uuid = None
            recipient_ids: list[str] = []
            if not args.password_mode or args.sign:
                if not args.account:
                    raise VaultError("برای گیرندگان یا امضای دیجیتال باید --account مشخص شود.")
                account_password = getpass.getpass("گذرواژهٔ حساب: ")
                service.unlock_account(args.account, account_password)
                recipient_ids = _resolve_local_ids(service, args.to)
                if args.sign and args.signer:
                    signer = next((k for k in service.state()["keysets"] if k["reminder"] == args.signer), None)
                    if signer is None:
                        raise VaultError("دسته‌کلید امضاکننده پیدا نشد.")
                    signer_uuid = signer["uuid"]
            package_password = None
            if args.password_mode:
                package_password = getpass.getpass("گذرواژهٔ بسته: ")
                if getpass.getpass("تکرار گذرواژهٔ بسته: ") != package_password:
                    raise VaultError("دو گذرواژهٔ بسته یکسان نیستند.")
            if sys.stdin.isatty():
                print("متن پیام را وارد کنید و برای پایان Ctrl-D (یا Ctrl-Z) را بزنید.", file=sys.stderr)
            message_text = sys.stdin.read()
            result = service.encrypt_message(
                message=message_text,
                encoding=args.encoding,
                mode="password" if args.password_mode else "recipients",
                recipients=recipient_ids,
                password=package_password,
                sign_message=args.sign,
                signer_keyset_uuid=signer_uuid,
                include_self=args.include_self,
                public_note=args.public_note,
                private_notes=_read_private_notes(args.note_file),
            )
            extension = args.output.suffix.lower().lstrip(".")
            if extension in TEXT_FORMATS:
                document = render_message(result["armor"], extension)
                saved = _atomic_write(args.output, document, overwrite=args.force)
            else:
                saved = _write_checked_kelid(_kelid_output_path(args.output), base64.b64decode(result["bytes"], validate=True), "ENCRYPTED_CONTAINER", overwrite=args.force)
            if args.public_note:
                print("هشدار: یادداشت عمومی در فایل رمزنگاری‌نشده و قابل‌مشاهده است.")
            print(f"پیام رمزنگاری‌شده ذخیره و تأیید شد: {saved}")
            return

        if args.command == "decrypt":
            raw = _read_container(args.input)
            if decode_container(raw, views=True)["mode"] == MODE_PASSWORD:
                package_password = getpass.getpass("گذرواژهٔ بسته: ")
                result = service.decrypt(raw, package_password, binary_files=True)
            else:
                if not args.account:
                    raise VaultError("برای بازکردن بستهٔ کلیدعمومی، --account لازم است.")
                account_password = getpass.getpass("گذرواژهٔ حساب گیرنده: ")
                service.unlock_account(args.account, account_password)
                result = service.decrypt(raw, binary_files=True)
            if result.get("message"):
                print("\n--- پیام رمزگشایی‌شده ---\n")
                print(result["message"])
            for note in result.get("private_notes", []):
                print("\n--- پانوشت خصوصی ---\n" + str(note))
            written = _write_decrypted_files(result, args.output_dir)
            if written:
                print("\nفایل‌های بازیابی‌شده:")
                for path in written:
                    print(path)
            if result.get("public_note"):
                print("\nیادداشت عمومی بسته:")
                print(result["public_note"])
            sig = result.get("signature", {})
            if sig.get("signed"):
                print(f"وضعیت امضا: {'معتبر' if sig.get('valid') else 'نامعتبر'}؛ اثرانگشت: {sig.get('fingerprint')}")
                sender = sig.get("sender")
                if sig.get("valid") and sender:
                    print(f"فرستندهٔ ثبت‌شده: {sender.get('name')} · وضعیت کلید: {sender.get('key_status')} · نسل: {sender.get('generation')}")
                elif sig.get("valid"):
                    print("هشدار: امضا معتبر است، اما هویت فرستنده در دفترچه یا حساب‌های این دستگاه ثبت نشده است.")
            else:
                print("این بسته امضای دیجیتال ندارد.")
            return

        if args.command == "inspect":
            result = service.inspect(args.input.read_bytes())
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return

        if args.command == "verify-transition":
            result = service.verify_key_transition(args.input.read_bytes())
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return

        parser.print_help()
    except (VaultError, OSError, ValueError) as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
