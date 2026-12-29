"""Loopback-only local web client and JSON API."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import collections
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from kelid import plugins
from kelid.container import CHUNK_SIZE
from kelid.sessions import DEFAULT_IDLE_SECONDS, SessionManager
from kelid.service import KelidService
from kelid.vault import VaultError, _atomic_write

MAX_REQUEST = 600 * 1024 * 1024


class KelidHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], service: KelidService, token: str,
                 *, idle_seconds: int = DEFAULT_IDLE_SECONDS):
        self.service = service  # registry-backed, locked fallback for old local clients
        self.token = token
        self.web_root = Path(__file__).parent / "web"
        self.language_path = service.store.root / "web-language"
        self.manager = SessionManager(service, idle_seconds)
        self.transfer_lock = threading.Lock()
        self.audit = self.manager.audit
        self.operation_history: collections.deque[tuple[str, float]] = collections.deque(maxlen=32)
        self.live_operation_lock = threading.Lock()
        self.live_operation_data_lock = threading.RLock()
        self.live_operation_data: dict[str, Any] | None = None
        super().__init__(address, KelidHandler)

    def operation_state(self) -> dict[str, Any]:
        with self.live_operation_data_lock:
            if self.live_operation_data is None:
                return {"active": False}
            return dict(self.live_operation_data)

    def service_actions(self) -> None:
        self.manager.expire_idle()

    def server_close(self) -> None:
        super().server_close()
        self.manager.close_sessions()

    @property
    def sessions(self):
        return {sid: entry.client for sid, entry in self.manager._snapshot()}

    @property
    def session_locks(self):
        return {sid: entry.lock for sid, entry in self.manager._snapshot()}

    def get_session(self, session_id: str, *, create: bool = False) -> KelidService | None:
        return self.manager.get_session(session_id, create=create)

    def lock_session(self, session_id: str) -> bool:
        return self.manager.lock_session(session_id)

    def active_sessions(self):
        return self.manager.active_sessions()

    def record_operation(self, name: str, elapsed_ms: float, input_bytes: int, output_bytes: int) -> None:
        self.operation_history.append((name, elapsed_ms))
        samples = [duration for _label, duration in self.operation_history]
        if samples:
            maximum = max(max(samples), 1.0)
            glyphs = " .:-=+*#%@"
            chart = "".join(glyphs[min(len(glyphs) - 1, int(value / maximum * (len(glyphs) - 1)))] for value in samples)
            print(
                f"\n[اَبینوت کلید] {name} | زمان: {elapsed_ms:.1f} ms | "
                f"داده: {input_bytes} B | خروجی: {output_bytes} B\n"
                f"زمان‌های واقعی عملیات پیشین (چپ به راست): {chart}",
                flush=True,
            )


class TerminalOperationMonitor:
    """Measured process CPU and elapsed-time monitor for terminal and web clients."""

    def __init__(self, server: KelidHTTPServer, label: str, input_bytes: int = 0):
        self.server = server
        self.label = label
        self.enabled = server.live_operation_lock.acquire(blocking=False)
        self.terminal_enabled = self.enabled and bool(getattr(sys.stderr, "isatty", lambda: False)())
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.samples: list[float] = []
        self.started_wall = time.perf_counter()
        self.started_cpu = time.process_time()
        self.input_bytes = max(0, int(input_bytes))
        if self.enabled:
            with self.server.live_operation_data_lock:
                self.server.live_operation_data = {
                    "active": True, "stage": self.label, "elapsed_seconds": 0.0,
                    "process_cpu_percent": 0.0, "process_cpu_seconds": 0.0,
                    "input_bytes": self.input_bytes, "samples": [],
                    "progress_percent": None,
                }
            self.thread = threading.Thread(target=self._run, name="kelid-operation-monitor", daemon=True)
            self.thread.start()

    def _run(self) -> None:
        previous_wall = time.perf_counter()
        previous_cpu = time.process_time()
        while not self.stop_event.wait(0.35):
            now_wall = time.perf_counter()
            now_cpu = time.process_time()
            wall_delta = max(now_wall - previous_wall, 0.001)
            # This is process-wide CPU load sampled during the operation, not a completion estimate.
            cpu_percent = max(0.0, (now_cpu - previous_cpu) / wall_delta * 100.0)
            self.samples.append(cpu_percent)
            self.samples = self.samples[-48:]
            elapsed = now_wall - self.started_wall
            cpu_used = max(0.0, now_cpu - self.started_cpu)
            with self.server.live_operation_data_lock:
                self.server.live_operation_data = {
                    "active": True, "stage": self.label, "elapsed_seconds": elapsed,
                    "process_cpu_percent": min(cpu_percent, 1000.0),
                    "process_cpu_seconds": cpu_used, "input_bytes": self.input_bytes,
                    "samples": list(self.samples), "progress_percent": None,
                }
            if self.terminal_enabled:
                maximum = max(max(self.samples, default=1.0), 1.0)
                graph = "".join(" .:-=+*#%@"[min(9, int(value / maximum * 9))] for value in self.samples[-48:])
                line = (f"[اَبینوت کلید] {self.label} | زمان {elapsed:6.1f}s | "
                        f"بار پردازه {cpu_percent:5.1f}% | {graph}")
                sys.stderr.write("\r" + line[:180].ljust(180))
                sys.stderr.flush()
            previous_wall, previous_cpu = now_wall, now_cpu

    def stop(self) -> list[float]:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=1.0)
        if self.enabled:
            self.enabled = False
            elapsed = max(time.perf_counter() - self.started_wall, 0.0)
            cpu_used = max(0.0, time.process_time() - self.started_cpu)
            with self.server.live_operation_data_lock:
                self.server.live_operation_data = {
                    "active": False, "stage": self.label, "elapsed_seconds": elapsed,
                    "process_cpu_percent": None, "process_cpu_seconds": cpu_used,
                    "input_bytes": self.input_bytes, "samples": list(self.samples),
                    "progress_percent": None,
                }
            if self.terminal_enabled:
                sys.stderr.write("\r" + " " * 180 + "\r")
                sys.stderr.write(f"[اَبینوت کلید] {self.label} پایان یافت؛ زمان سنجیده‌شده: {elapsed:.2f}s\n")
                sys.stderr.flush()
            self.server.live_operation_lock.release()
        return self.samples


class KelidHandler(BaseHTTPRequestHandler):
    server: KelidHTTPServer

    def log_message(self, _format: str, *_args: Any) -> None:
        # Never log request bodies, tokens, messages, file names or passwords.
        return

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )

    def _send(self, status: int, payload: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        if content_type == "application/octet-stream":
            self.send_header("X-Kelid-SHA256", hashlib.sha256(payload).hexdigest())
        self._security_headers()
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, raw)

    def _body(self, path: str) -> dict[str, Any]:
        plugin_request = path.startswith("/api/plugins/")
        limit = 64 * 1024 if path == "/api/large/start" else MAX_REQUEST
        if plugin_request:
            limit = plugins.MAX_REQUEST if path == "/api/plugins/run" else 64 * 1024
        if path.startswith("/api/tools/"):
            limit = 16 * 1024 * 1024 if path == "/api/tools/export" else 4 * 1024 * 1024
        if path == "/api/preferences/language":
            limit = 64
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("طول درخواست نامعتبر است.") from exc
        if length < 0 or length > limit:
            self.close_connection = True
            raise ValueError("اندازهٔ درخواست از سقف مجاز بیشتر است.")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("بدنهٔ درخواست ناقص است.")
        try:
            hook = plugins.unique_fields if plugin_request or path == "/api/large/start" else None
            body = json.loads(raw.decode("utf-8"), object_pairs_hook=hook) if raw else {}
        except (ValueError, RecursionError) as exc:
            raise ValueError("بدنهٔ درخواست JSON معتبر نیست.") from exc
        if not isinstance(body, dict):
            raise ValueError("ساختار درخواست معتبر نیست.")
        for field, value in body.items():
            if field in {"sign", "include_self", "read_reminder_guide", "remembered_password"}:
                valid = type(value) is bool
            elif field in {"private_notes", "recipients", "members"}:
                valid = isinstance(value, list) and all(isinstance(entry, str) for entry in value)
            elif field == "items":
                valid = isinstance(value, list) and all(
                    isinstance(item, dict) and isinstance(item.get("data"), str)
                    and all(isinstance(item.get(k, ""), str) for k in ("name", "mime", "role"))
                    and type(item.get("modified", 0)) is int for item in value
                )
            elif field in {"signer_uuid", "uuid"} and value is None:
                valid = True
            else:
                valid = isinstance(value, str)
            if not valid:
                raise ValueError("نوع یکی از فیلدهای درخواست نامعتبر است.")
        return body

    def _check_local_request(self) -> bool:
        try:
            host = urlparse("http://" + self.headers.get("Host", ""))
            valid_host = (
                host.hostname in {"127.0.0.1", "localhost"}
                and host.port == self.server.server_address[1]
                and host.username is None and host.password is None
            )
        except ValueError:
            valid_host = False
        if not valid_host:
            self._json(403, {"error": "این سرویس فقط از طریق loopback در دسترس است."})
            return False
        origin = self.headers.get("Origin")
        if origin:
            try:
                parsed = urlparse(origin)
                valid_origin = (
                    parsed.scheme == "http" and parsed.hostname == host.hostname
                    and parsed.port == self.server.server_address[1]
                    and parsed.username is None and parsed.password is None
                )
            except ValueError:
                valid_origin = False
            if not valid_origin:
                self._json(403, {"error": "درخواست cross-origin پذیرفته نشد."})
                return False
        return True

    def _authorize(self) -> bool:
        if not self._check_local_request():
            return False
        token = self.headers.get("X-Kelid-Token", "")
        if not token.isascii() or not secrets.compare_digest(token, self.server.token):
            self._json(403, {"error": "نشست محلی معتبر نیست؛ صفحه را دوباره بارگذاری کنید."})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_local_request():
            return
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        if path == "/":
            index = (self.server.web_root / "index.html").read_text("utf-8")
            index = index.replace("__KELID_TOKEN__", self.server.token)
            # The loopback port can change on every launch. Remember the choice
            # per data directory, even before there is an account to unlock.
            try:
                with self.server.language_path.open("rb") as stream:
                    saved = stream.read(3)
            except OSError:
                saved = b""
            language = saved.decode("ascii") if saved in (b"fa", b"en") else ""
            index = index.replace("__KELID_LANGUAGE__", language)
            self._send(200, index.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path.startswith("/static/"):
            name = path.removeprefix("/static/")
            if name not in {"app.js", "appearance.js", "guide.js", "i18n.js", "plugins.js", "sessions.js", "large.js", "style.css"}:
                self._json(404, {"error": "فایل پیدا نشد."})
                return
            file_path = self.server.web_root / name
            content_type = "text/javascript; charset=utf-8" if name.endswith(".js") else "text/css; charset=utf-8"
            self._send(200, file_path.read_bytes(), content_type)
            return
        if path.startswith("/help/"):
            name = path.removeprefix("/help/")
            if not name.endswith(".md") or not name.removeprefix("en/")[:-3].isalpha():
                self._json(404, {"error": "راهنما پیدا نشد."})
                return
            file_path = self.server.web_root / "help" / name
            if not file_path.is_file():
                self._json(404, {"error": "راهنما پیدا نشد."})
                return
            self._send(200, file_path.read_bytes(), "text/markdown; charset=utf-8")
            return
        if not self._authorize():
            return
        if path == "/api/state":
            session_id = self.headers.get("X-Kelid-Session", "")
            with self.server.manager.access(path, session_id) as service:
                current_state = service.state()
                suggestion = service.reminder_suggestion()
            self._json(200, {
                "state": current_state,
                "reminder_suggestion": suggestion,
                "sessions": self.server.manager.active_sessions(session_id),
                "idle_seconds": self.server.manager.idle_seconds,
            })
        elif path == "/api/sessions/list":
            self._json(200, {"sessions": self.server.manager.active_sessions(self.headers.get("X-Kelid-Session", ""))})
        elif path == "/api/operations/current":
            self._json(200, self.server.operation_state())
        elif path == "/api/audit/list":
            query = parse_qs(parsed_url.query)
            try:
                limit = int((query.get("limit") or [250])[0])
            except ValueError:
                limit = 250
            search = (query.get("q") or [""])[0]
            try:
                with self.server.manager.access(path, self.headers.get("X-Kelid-Session", "")) as service:
                    events = self.server.audit.read(limit=limit, query=search, account_uuid=service.account_uuid)
            except VaultError as exc:
                self._json(403, {"error": str(exc), "session_locked": True})
                return
            self._json(200, {"events": events})
        else:
            self._json(404, {"error": "مسیر پیدا نشد."})

    def _large(self, path: str, sid: str) -> None:
        action = path.removeprefix("/api/large/")
        if action not in {"start", "manifest", "part", "finish", "cancel"}:
            raise ValueError("مرحلهٔ انتقال ناشناخته است.")
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") is not None or len(lengths) != 1
                or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 9):
            raise ValueError("طول درخواست نامعتبر است.")
        length = int(lengths[0])
        limit = {"start": 65536, "part": CHUNK_SIZE, "manifest": CHUNK_SIZE}.get(action, 0)
        if length > limit:
            raise ValueError("اندازهٔ درخواست از سقف مجاز بیشتر است.")
        expected = "application/json" if action == "start" else "application/octet-stream"
        if self.headers.get_content_type() != expected:
            raise ValueError("نوع بدنهٔ درخواست درست نیست.")
        manager = self.server.manager
        client = manager.get_session(sid)
        if not client or not client.unlocked:
            raise VaultError("نشست معتبر لازم است. حساب را دوباره باز کنید.")
        account = client.account_uuid
        self.connection.settimeout(60)
        # Bound peak memory across tabs, including reads and binary responses.
        with self.server.transfer_lock:
            body = self._body(path) if action == "start" else {}
            raw = self.rfile.read(length) if action != "start" else b""
            if action != "start" and len(raw) != length:
                raise ValueError("بدنهٔ درخواست ناقص است.")
            result = manager.transfer_request(sid, account, action, body, self.headers.get("X-Kelid-Transfer", ""),
                                              self.headers.get("X-Kelid-Part", ""), raw)
            del raw
            if action in {"start", "finish", "cancel"}:
                self.server.audit.record(action="api.large." + action, section="files",
                                         account_uuid=account, session_id=sid)
            if isinstance(result, bytes):
                self._send(200, result, "application/octet-stream")
            else:
                self._json(200, result)

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorize():
            return
        path = urlparse(self.path).path
        session_id = self.headers.get("X-Kelid-Session", "")
        started = time.perf_counter()
        body: dict[str, Any] = {}
        service: KelidService | None = None
        account_before: dict[str, Any] = {}
        try:
            if path.startswith("/api/large/"):
                self._large(path, session_id)
                return
            body = self._body(path)
            if path == "/api/preferences/language":
                if body not in ({"language": "fa"}, {"language": "en"}):
                    raise ValueError("زبان برگزیده شناخته نشد.")
                _atomic_write(self.server.language_path, body["language"].encode("ascii"))
                self._json(200, body)
                return
            operation_labels = {
                "/api/encrypt/message": "رمزنگاری پیام",
                "/api/encrypt/files": "رمزنگاری پرونده‌ها",
                "/api/decrypt": "رمزگشایی و وارسی امضا",
                "/api/keysets/create": "ساخت دسته‌کلید مستقل",
                "/api/keysets/rotate": "گذار به نسل تازهٔ کلید",
                "/api/keysets/transition": "ساخت بیانیهٔ گذار",
            }
            monitor = TerminalOperationMonitor(
                self.server, operation_labels[path], self._measured_input_size(path, body)
            ) if path in operation_labels else None
            try:
                with self.server.manager.access(path, session_id) as service:
                    if path == "/api/sessions/activity":
                        if body:
                            raise ValueError("درخواست فعالیت باید خالی باشد.")
                        self._json(200, {"active": True})
                        return
                    account_before = service.state()
                    result = self._dispatch(path, body, service)
                    account_after = service.state()
            finally:
                if monitor is not None:
                    monitor.stop()
            if path == "/api/password/change":
                self.server.manager.invalidate_account_sessions(account_after["account_uuid"], session_id)
            self._json(200, result if isinstance(result, dict) else {"result": result})
            if path != "/api/audit/event":
                self.server.audit.record(
                    action=f"api.{path.removeprefix('/api/').replace('/', '.')}",
                    section=self._section_for_path(path), result="success",
                    account_uuid=account_after.get("account_uuid") or account_before.get("account_uuid"),
                    account_reminder=account_after.get("active_account_reminder") or account_before.get("active_account_reminder"),
                    session_id=session_id,
                )
            if path in {"/api/encrypt/message", "/api/encrypt/files", "/api/decrypt"}:
                elapsed = (time.perf_counter() - started) * 1000
                input_bytes = self._measured_input_size(path, body)
                output_bytes = int(result.get("size", 0)) if isinstance(result, dict) else 0
                if path == "/api/decrypt":
                    opened = result["result"]
                    output_bytes = sum(item["size"] for item in opened["files"])
                    output_bytes += len((opened["message"] or "").encode("utf-8"))
                self.server.record_operation(path.rsplit("/", 1)[-1], elapsed, input_bytes, output_bytes)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except (VaultError, ValueError) as exc:
            elapsed = (time.perf_counter() - started) * 1000
            self.server.audit.record(
                action=f"api.{path.removeprefix('/api/').replace('/', '.')}",
                section=self._section_for_path(path), result="failure",
                account_uuid=account_before.get("account_uuid"),
                account_reminder=account_before.get("active_account_reminder"),
                session_id=session_id, error_class=type(exc).__name__,
            )
            self._json(400, {"error": str(exc), "session_locked": bool(
                self.server.manager.valid_session_id(session_id) and self.server.get_session(session_id) is None
            )})
        except Exception:
            self.server.audit.record(
                action=f"api.{path.removeprefix('/api/').replace('/', '.')}",
                section=self._section_for_path(path), result="failure",
                account_uuid=account_before.get("account_uuid"),
                account_reminder=account_before.get("active_account_reminder"),
                session_id=session_id, error_class="ValueError",
            )
            self._json(500, {"error": "عملیات انجام نشد. ورودی‌ها را بررسی کنید و دوباره تلاش کنید."})

    @staticmethod
    def _section_for_path(path: str) -> str:
        value = path.removeprefix("/api/").split("/", 1)[0]
        if value == "plugins":
            return "plugins"
        if value == "large":
            return "files"
        if value == "tools":
            return "tools"
        return {"accounts": "home", "sessions": "home", "keysets": "keys", "contacts": "contacts", "groups": "groups", "encrypt": "files", "decrypt": "decrypt", "backup": "backup", "password": "backup", "audit": "audit"}.get(value, "system")

    @staticmethod
    def _measured_input_size(path: str, body: dict[str, Any]) -> int:
        def decoded_size(value: str) -> int:
            return max(0, len(value) // 4 * 3 - (2 if value.endswith("==") else int(value.endswith("="))))

        if path == "/api/encrypt/files":
            return sum(decoded_size(item["data"]) for item in body.get("items", []))
        if path == "/api/encrypt/message":
            return len(str(body.get("message", "")).encode("utf-8"))
        if path == "/api/decrypt":
            value = body.get("data", "")
            return len(str(value).encode("utf-8")) if body.get("encoding") == "text" else decoded_size(value)
        return 0

    def _dispatch(self, path: str, body: dict[str, Any], service: KelidService) -> dict[str, Any]:
        if path.startswith("/api/plugins/"):
            return service.plugin_request(path.removeprefix("/api/plugins/"), body)
        if path.startswith("/api/tools/"):
            return service.tools_request(path.removeprefix("/api/tools/"), body)
        if path == "/api/sessions/list":
            return {"sessions": self.server.manager.active_sessions(self.headers.get("X-Kelid-Session", ""))}
        if path == "/api/sessions/lock":
            target = body.get("session_id", "")
            return {"locked": self.server.lock_session(target)}
        if path == "/api/audit/event":
            self.server.audit.record(
                action=body.get("action", "ui.other"),
                section=body.get("section", "system"),
                account_uuid=service.state().get("account_uuid"),
                account_reminder=service.state().get("active_account_reminder"),
                session_id=self.headers.get("X-Kelid-Session", ""),
                control_id=body.get("control_id"),
            )
            return {"recorded": True}
        if path == "/api/accounts/create":
            state = service.create_account(
                body.get("reminder", ""), body.get("description", ""), body.get("password", ""),
                body.get("password_confirmation", ""), bool(body.get("read_reminder_guide")),
                bool(body.get("remembered_password")),
            )
            return {"state": state}
        if path == "/api/accounts/unlock":
            return {"state": service.unlock_account(body.get("reminder", ""), body.get("password", ""))}
        if path == "/api/accounts/lock":
            return {"state": service.lock()}
        if path == "/api/accounts/rename":
            return {"state": service.rename_account(body.get("reminder", ""))}
        if path == "/api/accounts/description":
            return {"state": service.update_account_description(body.get("description", ""))}
        if path == "/api/keysets/create":
            return {"state": service.add_keyset(body.get("reminder", ""), body.get("description", ""))}
        if path == "/api/keysets/rotate":
            return {"state": service.rotate_keyset(body.get("old_uuid", ""), body.get("reminder", ""), body.get("description", ""))}
        if path == "/api/keysets/select":
            return {"state": service.select_keyset(body.get("uuid", ""))}
        if path == "/api/keysets/rename":
            return {"state": service.update_keyset_reminder(body.get("uuid", ""), body.get("reminder", ""), body.get("description", ""))}
        if path == "/api/keysets/status":
            return {"state": service.set_keyset_status(body.get("uuid", ""), body.get("status", ""))}
        if path == "/api/contacts/key-status":
            return {"state": service.set_contact_key_status(body.get("uuid", ""), body.get("fingerprint", ""), body.get("status", ""))}
        if path == "/api/keysets/export-public":
            raw = service.export_public_key(body.get("uuid") or None)
            return {"filename": "public-key.kelid", "data": base64.b64encode(raw).decode("ascii")}
        if path == "/api/keysets/transition":
            raw = service.export_key_transition(body.get("old_uuid", ""), body.get("new_uuid", ""), body.get("reason", ""))
            return {"filename": "key-transition.kelid", "data": base64.b64encode(raw).decode("ascii")}
        if path == "/api/keysets/transition/verify":
            raw = base64.b64decode(body.get("data", ""), validate=True)
            return {"result": service.verify_key_transition(raw)}
        if path == "/api/keysets/transition/accept":
            raw = base64.b64decode(body.get("data", ""), validate=True)
            return {"state": service.accept_key_transition(body.get("contact_uuid", ""), raw)}
        if path == "/api/keysets/export-private":
            with service.confirm_export(body.get("account_password", "")):
                raw = service.export_keyset(body.get("uuid", ""), body.get("export_password", ""))
            return {"filename": "private-key.kelid", "data": base64.b64encode(raw).decode("ascii")}
        if path == "/api/keysets/import-private":
            raw = base64.b64decode(body.get("data", ""), validate=True)
            return {"state": service.import_keyset(raw, body.get("export_password", ""), body.get("reminder", ""))}
        if path == "/api/contacts/import":
            raw = base64.b64decode(body.get("data", ""), validate=True)
            return {"state": service.add_contact(body.get("reminder", ""), raw, body.get("description", ""))}
        if path == "/api/contacts/delete":
            return {"state": service.delete_contact(body.get("uuid", ""))}
        if path == "/api/groups/create":
            return {"state": service.create_group(body.get("name", ""), body.get("members", []))}
        if path == "/api/groups/delete":
            return {"state": service.delete_group(body.get("uuid", ""))}
        if path == "/api/encrypt/message":
            return service.encrypt_message(
                message=body.get("message", ""), mode=body.get("mode", "recipients"),
                recipients=body.get("recipients", []), password=body.get("password"),
                sign_message=bool(body.get("sign")), signer_keyset_uuid=body.get("signer_uuid"),
                include_self=bool(body.get("include_self")), public_note=body.get("public_note", ""),
                private_notes=body.get("private_notes", []),
                encoding=body.get("encoding", "persian"),
            )
        if path == "/api/encrypt/files":
            if len(body.get("items", [])) > 256:
                raise ValueError("حداکثر ۲۵۶ فایل مجاز است.")
            items = []
            for item in body.get("items", []):
                items.append({
                    "name": item.get("name", "file"),
                    "mime": item.get("mime", "application/octet-stream"),
                    "data": base64.b64decode(item.get("data", ""), validate=True),
                    "role": item.get("role", "file"),
                    "modified": item.get("modified", 0),
                })
            return service.encrypt_files(
                items=items, mode=body.get("mode", "recipients"), recipients=body.get("recipients", []),
                password=body.get("password"), sign_message=bool(body.get("sign")),
                signer_keyset_uuid=body.get("signer_uuid"), include_self=bool(body.get("include_self")),
                public_note=body.get("public_note", ""), private_notes=body.get("private_notes", []),
            )
        if path == "/api/decrypt":
            raw_text = body.get("data", "")
            if body.get("encoding") == "text":
                raw = raw_text.encode("utf-8")
            else:
                raw = base64.b64decode(raw_text, validate=True)
            return {"result": service.decrypt(raw, body.get("password"))}
        if path == "/api/inspect":
            raw = body.get("data", "").encode("utf-8") if body.get("encoding") == "text" else base64.b64decode(body.get("data", ""), validate=True)
            return {"result": service.inspect(raw)}
        if path == "/api/password/check":
            return service.password_check(body.get("password", ""))
        if path == "/api/backup/export":
            with service.confirm_export(body.get("account_password", "")):
                raw = service.export_backup(body.get("backup_password", ""))
            return {"filename": "account-backup.kelid", "data": base64.b64encode(raw).decode("ascii")}
        if path == "/api/backup/import":
            raw = base64.b64decode(body.get("data", ""), validate=True)
            state = service.import_backup(raw, body.get("backup_password", ""), body.get("reminder", ""), body.get("new_password", ""))
            return {"state": state}
        if path == "/api/password/change":
            return {"state": service.change_password(body.get("old_password", ""), body.get("new_password", ""), body.get("confirmation", ""))}
        raise ValueError("عملیات ناشناخته است.")


def run_server(data_dir: str | Path | None = None, port: int = 0, open_browser: bool = True,
               *, idle_seconds: int = DEFAULT_IDLE_SECONDS) -> None:
    service = KelidService(data_dir)
    token = secrets.token_urlsafe(32)
    token_path = service.store.root / "api.token"
    httpd: KelidHTTPServer | None = None
    try:
        _atomic_write(token_path, token.encode("ascii"), 0o600)
        httpd = KelidHTTPServer(("127.0.0.1", port), service, token, idle_seconds=idle_seconds)
        actual_port = httpd.server_address[1]
        url = f"http://127.0.0.1:{actual_port}/"
        print(f"اَبینوت کلید | رابط کاربری: {url}")
        print("سرویس‌گر روی همین دستگاه گوش می‌دهد؛ برای بهره‌گیری، این فرایند را باز نگه دارید.")
        if open_browser:
            threading.Timer(0.7, lambda: webbrowser.open(url)).start()
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        service.clear_session()
        if httpd is not None:
            httpd.server_close()
        try:
            if not token_path.is_symlink() and token_path.read_bytes() == token.encode("ascii"):
                token_path.unlink()
        except FileNotFoundError:
            pass
