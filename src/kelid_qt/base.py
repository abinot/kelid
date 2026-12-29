"""Shared page scaffolding and small reusable components for the Qt UI."""

from __future__ import annotations

import hashlib
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import accent_icon, icon
from .theme import TOKENS
from .widgets import Card, Divider, LayoutButton, PanelBox, button, clear_layout, label, scroll_page


def save_bytes_atomic(path: str | Path, data: bytes) -> Path:
    """Atomically write a user export and verify the persisted bytes."""
    destination = Path(path).expanduser().absolute()
    if destination.is_symlink():
        raise ValueError("پروندهٔ مقصد پیوند نمادین است و برای نوشتن پذیرفته نمی‌شود.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".abinot-kelid-", dir=destination.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        digest = hashlib.sha256(data).hexdigest()
        with temporary_path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("هش پروندهٔ ذخیره‌شده نادرست است.")
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, destination)
        with destination.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("هش پروندهٔ ذخیره‌شده پس از جابه‌جایی نادرست است.")
        return destination
    finally:
        temporary_path.unlink(missing_ok=True)


def format_timestamp(value: Any, tr) -> str:
    if not isinstance(value, str) or not value:
        return "—"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return tr.digits(dt.astimezone().strftime("%Y-%m-%d %H:%M:%S"))
    except (ValueError, OSError):
        return tr.digits(str(value))


def key_status_label(tr, value: str | None) -> str:
    mapping = {
        "active": "فعال", "new": "تازه", "historical": "قدیمی",
        "deprecated": "منسوخ", "revoked": "باطل‌شده",
    }
    return tr(mapping.get(value or "active", "وضعیت ناشناخته"))


OPERATION_LABELS = {
    "ui.navigate": "رفتن به بخش", "ui.account_switch": "جابه‌جایی حساب",
    "ui.account_create_open": "آغاز ساخت حساب", "ui.session_lock": "قفل نشست",
    "ui.key_advanced_open": "گشودن بخش پیشرفته", "ui.file_destination_select": "گزینش پوشهٔ برون‌داد",
    "ui.contact_open": "گشودن مخاطب", "ui.button_click": "فشردن دکمه", "ui.form_change": "تغییر درون‌داد",
    "api.sessions.expire": "قفل خودکار نشست", "api.sessions.lock": "خاتمهٔ نشست", "api.accounts.create": "ساخت حساب",
    "api.accounts.unlock": "گشودن حساب", "api.accounts.lock": "قفل حساب",
    "api.accounts.rename": "تغییر نام یادآور", "api.accounts.description": "ویرایش توضیحات حساب",
    "api.keysets.create": "ساخت دسته‌کلید", "api.keysets.rotate": "گذار نسل کلید",
    "api.keysets.select": "گزینش دسته‌کلید", "api.keysets.rename": "تغییر نام دسته‌کلید",
    "api.keysets.status": "تغییر وضعیت دسته‌کلید", "api.contacts.key-status": "تغییر وضعیت کلید مخاطب",
    "api.keysets.export-public": "برون‌بری کلید همگانی", "api.keysets.transition": "ساخت بیانیهٔ گذار",
    "api.keysets.transition.verify": "وارسی بیانیهٔ گذار", "api.keysets.transition.accept": "پذیرش بیانیهٔ گذار",
    "api.keysets.export-private": "برون‌بری کلید نهانی", "api.keysets.import-private": "درون‌بری کلید نهانی",
    "api.contacts.import": "افزودن مخاطب", "api.contacts.delete": "برداشتن مخاطب",
    "api.groups.create": "ساخت گروه", "api.groups.delete": "برداشتن گروه",
    "api.encrypt.message": "رمزنگاری پیام", "api.encrypt.files": "رمزنگاری پرونده",
    "api.large.start": "آغاز انتقال پروندهٔ بزرگ", "api.large.manifest": "بررسی فهرست پروندهٔ بزرگ",
    "api.large.part": "پردازش بخش پروندهٔ بزرگ", "api.large.finish": "پایان پردازش پروندهٔ بزرگ",
    "api.large.cancel": "لغو انتقال پروندهٔ بزرگ",
    "api.decrypt": "گشودن رمز و وارسی امضا", "api.inspect": "بررسی بسته",
    "api.backup.export": "ساخت پشتیبان", "api.backup.import": "بازیابی پشتیبان",
    "api.password.change": "تغییر گذرواژه",
    "api.plugins.list": "فهرست افزونه‌ها", "api.plugins.capabilities": "گام‌های مجاز افزونه",
    "api.plugins.install": "نصب افزونه", "api.plugins.install-local": "نصب افزونهٔ شخصی",
    "api.plugins.enable": "فعال‌سازی افزونه", "api.plugins.disable": "غیرفعال‌سازی افزونه",
    "api.plugins.disable-all": "غیرفعال‌سازی همهٔ افزونه‌ها", "api.plugins.update": "به‌روزرسانی افزونه",
    "api.plugins.preview": "پیش‌نمایش افزونه", "api.plugins.run": "اجرای افزونه",
    "api.plugins.remove": "حذف افزونه", "api.plugins.export": "خروجی افزونه",
    "api.tools.encode": "نویسه‌گردانی", "api.tools.decode": "بازگردانی نوشته",
    "api.tools.stats": "شمارش نوشته", "api.tools.hash": "اثرانگشت (SHA-256)",
    "api.tools.inspect-file": "وارسی پرونده", "api.tools.export": "نگهداری پیام با پسوند دلخواه",
}


def operation_label(tr, value: str) -> str:
    return tr(OPERATION_LABELS.get(value, "کنش فنی"))


def section_intro(eyebrow: str, title: str, copy: str = "", warning: str = "") -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    if eyebrow:
        layout.addWidget(label(eyebrow, "eyebrow"))
    if title:
        layout.addWidget(label(title, "h2", wrap=True))
    if copy:
        layout.addWidget(label(copy, "muted", wrap=True))
    if warning:
        box = PanelBox(warning, kind="warning")
        layout.addSpacing(4)
        layout.addWidget(box)
    return layout


def info_row(name: str, value: str, *, mono: bool = False, selectable: bool = False) -> QFrame:
    row = QFrame()
    row.setObjectName("InspectRow")
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 7, 0, 7)
    layout.setSpacing(14)
    left = label(name, "muted")
    left.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
    right = label(value, "mono" if mono else "strong", wrap=True, selectable=selectable or mono)
    right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(left)
    layout.addStretch(1)
    layout.addWidget(right, 1)
    return row


def file_picker_row(
    *,
    caption: str = "گزینش پرونده",
    filters: str = "All files (*)",
    directory: bool = False,
    on_selected: Callable[[Path | None], None] | None = None,
    tr=None,
) -> tuple[QWidget, QLineEdit, Callable[[], None]]:
    """Styled file picker row with choose/clear controls (web file-picker)."""
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    path_edit = QLineEdit()
    path_edit.setReadOnly(True)
    path_edit.setPlaceholderText(tr("پرونده‌ای برگزیده نشده است") if tr else "No file selected")
    path_edit.setProperty("mono", True)
    path_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    choose = button(tr("گزینش پرونده") if tr else "Choose file", "outline", small=True)
    clear = button(tr("حذف انتخاب") if tr else "Clear", "quiet", small=True)
    layout.addWidget(choose)
    layout.addWidget(path_edit, 1)
    layout.addWidget(clear)

    def do_choose() -> None:
        if directory:
            selected = QFileDialog.getExistingDirectory(widget, caption)
        else:
            selected, _ = QFileDialog.getOpenFileName(widget, caption, "", filters)
        if not selected:
            return
        path_edit.setText(selected)
        if on_selected:
            on_selected(Path(selected))

    def do_clear() -> None:
        path_edit.clear()
        if on_selected:
            on_selected(None)

    choose.clicked.connect(do_choose)
    clear.clicked.connect(do_clear)
    return widget, path_edit, do_choose


class PageBase(QWidget):
    """Scrollable page with the same padding and width rhythm as the web main area."""

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.tr = ctx.tr
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll, self.content, self.body = scroll_page()
        outer.addWidget(self.scroll)
        self.body.setContentsMargins(32, 22, 32, 48)
        self.body.setSpacing(18)

    def on_recipient_changed(self, prefix: str) -> None:
        """Called when a recipient checkbox changes; pages override as needed."""

    def clear_content(self) -> None:
        clear_layout(self.body)

    def refresh(self) -> None:  # overridden by pages
        pass


class OperationTile(LayoutButton):
    def __init__(self, icon_name: str, title: str, subtitle: str, on_click: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("opTile", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)
        icon_label = QLabel()
        icon_label.setPixmap(icon(icon_name, TOKENS["ink_muted"], 20).pixmap(20, 20))
        icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        title_label = label(title, "strong")
        subtitle_label = label(subtitle, "micro", wrap=True)
        title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_box.addWidget(title_label)
        text_box.addWidget(subtitle_label)
        layout.addWidget(icon_label)
        layout.addLayout(text_box, 1)
        self.clicked.connect(on_click)
        self.setMinimumHeight(62)


class RecipientSelector(QWidget):
    """Checkbox list for local accounts, contacts and groups."""

    def __init__(self, ctx, prefix: str) -> None:
        super().__init__()
        self.ctx = ctx
        self.prefix = prefix
        self.selected: set[str] = set()
        self.entries: dict[str, dict[str, Any]] = {}
        self.boxes: dict[str, QCheckBox] = {}
        self.rows: list[tuple[QWidget, str]] = []
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(ctx.tr("جست‌وجو در حساب‌ها، مخاطبان و گروه‌ها"))
        self.search.textChanged.connect(self._filter)
        self.search.setVisible(False)
        self.empty = label(ctx.tr("حساب‌های همین دستگاه و مخاطبان ثبت‌شده در این فهرست‌اند."), "micro", wrap=True)
        self.empty.setObjectName("EmptyHint")
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(6)
        self.no_matches = label(ctx.tr("گیرنده‌ای با این نام پیدا نشد."), "warn", wrap=True)
        self.no_matches.hide()
        self.layout.addWidget(self.search)
        self.layout.addWidget(self.empty)
        self.layout.addWidget(self.list_host)
        self.layout.addWidget(self.no_matches)

    def refresh(self, state: dict[str, Any]) -> None:
        self.entries = {}
        for account in state.get("local_accounts", []):
            self.entries[account["uuid"]] = {
                "kind": "local", "name": account["reminder"], "detail": self.ctx.tr("حساب هم‌دستگاه"),
                "status": account.get("key_status", "active"), "fingerprint": account.get("fingerprint", ""),
            }
        for contact in state.get("contacts", []):
            unavailable = (contact.get("status") or "active") != "active"
            detail = (self.ctx.tr("کلید {status}", status=key_status_label(self.ctx.tr, contact.get("status")))
                      if unavailable else (contact.get("fingerprint", "")[:19] + "…"))
            self.entries[contact["uuid"]] = {
                "kind": "contact", "name": contact["reminder"], "detail": detail,
                "status": contact.get("status") or "active", "fingerprint": contact.get("fingerprint", ""),
            }
        for group in state.get("groups", []):
            self.entries[group["uuid"]] = {
                "kind": "group", "name": self.ctx.tr("گروه: {name}", name=group["name"]),
                "detail": self.ctx.tr("{n} عضو", n=self.ctx.tr.number(group.get("members", 0))),
                "status": "active",
            }
        # Keep only still-valid selections.
        self.selected.intersection_update(self.boxes.keys() & self.entries.keys())
        clear_layout(self.list_layout)
        self.boxes = {}
        self.rows = []
        if not self.entries:
            self.empty.show()
            self.list_host.hide()
            self.search.hide()
            return
        self.empty.hide()
        self.list_host.show()
        for item_id, entry in self.entries.items():
            row = QFrame()
            row.setObjectName("SelectionRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(11, 8, 11, 8)
            layout.setSpacing(9)
            box = QCheckBox()
            box.setChecked(item_id in self.selected)
            enabled = entry.get("status", "active") == "active"
            box.setEnabled(enabled)
            box.toggled.connect(lambda checked, item_id=item_id: self._toggle(item_id, checked))
            name_label = label(entry["name"], "strong" if enabled else "muted")
            detail = label(entry["detail"], "muted" if enabled else "warn", selectable=False)
            detail.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(box)
            layout.addWidget(name_label)
            layout.addStretch(1)
            layout.addWidget(detail)
            self.list_layout.addWidget(row)
            self.boxes[item_id] = box
            self.rows.append((row, item_id))
        self.search.setVisible(len(self.entries) >= 4)
        self._filter(self.search.text())

    def _toggle(self, item_id: str, checked: bool) -> None:
        if checked:
            self.selected.add(item_id)
        else:
            self.selected.discard(item_id)
        self.ctx.on_recipient_changed(self.prefix)

    def _filter(self, query: str) -> None:
        needle = query.strip().casefold()
        visible = 0
        for row, item_id in self.rows:
            entry = self.entries.get(item_id, {})
            match = not needle or needle in entry.get("name", "").casefold() or needle in entry.get("detail", "").casefold()
            # A filter must never conceal who will receive the package.
            row.setVisible(match or self.boxes.get(item_id, QCheckBox()).isChecked())
            if match:
                visible += 1
        self.no_matches.setVisible(bool(needle) and visible == 0)

    def selected_ids(self) -> list[str]:
        return [item_id for item_id, box in self.boxes.items() if box.isChecked() and box.isEnabled()]

    def count(self) -> int:
        return len(self.selected_ids())

    def clear_selection(self) -> None:
        self.selected.clear()
        for box in self.boxes.values():
            box.blockSignals(True)
            box.setChecked(False)
            box.blockSignals(False)
