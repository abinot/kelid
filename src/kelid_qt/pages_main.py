"""Welcome view and primary workflow pages: dashboard, message, files."""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import re
import uuid
from pathlib import Path
from typing import Any

from PySide6.QtCore import QElapsedTimer, QSize, Qt
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from kelid import large_file
from kelid.message_export import TEXT_FORMATS, render_message
from kelid.transfer import TransferError, cleanup_created, source_version, verify_saved

from .base import (
    OperationTile,
    PageBase,
    RecipientSelector,
    file_picker_row,
    format_timestamp,
    info_row,
    key_status_label,
    operation_label,
    save_bytes_atomic,
    section_intro,
)
from .dialogs import CreateAccountDialog, PasswordInput, RestoreBackupDialog
from .icons import accent_icon, icon
from .theme import TOKENS
from .widgets import (
    Card,
    Divider,
    LayoutButton,
    PanelBox,
    button,
    card_heading,
    check_row,
    clear_layout,
    encoding_picker,
    label,
    repolish,
)


def search_key(value: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKC", value).casefold()
    text = text.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
    text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    text = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text)
    return re.sub(r"[\u200C\u200D\s]+", " ", text).strip()


class WelcomeView(QWidget):
    def __init__(self, ctx) -> None:
        super().__init__()
        self.ctx = ctx
        self.tr = ctx.tr
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 16, 24, 12)
        outer.setSpacing(12)
        outer.addStretch(1)
        self.panel = Card(margins=(44, 42, 44, 42), spacing=10)
        self.panel.setMaximumWidth(760)
        outer.addWidget(self.panel, 0, Qt.AlignmentFlag.AlignHCenter)
        self.head = QVBoxLayout()
        self.head.setSpacing(5)
        self.eyebrow = label(self.tr("ابزار محلی رمزنگاری و هویت"), "eyebrow")
        self.title = label(self.tr("به کلید خوش آمدید"), "h1")
        self.hint = label("", "muted", wrap=True)
        self.head.addWidget(self.eyebrow)
        self.head.addWidget(self.title)
        self.head.addWidget(self.hint)
        self.panel.body.addLayout(self.head)
        self.form_box = QVBoxLayout()
        self.form_box.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.tr("جست‌وجوی نام حساب"))
        self.search.textChanged.connect(self._filter_accounts)
        self.form_box.addWidget(self.search)
        self.accounts_host = QWidget()
        self.accounts_layout = QVBoxLayout(self.accounts_host)
        self.accounts_layout.setContentsMargins(0, 0, 0, 0)
        self.accounts_layout.setSpacing(8)
        self.form_box.addWidget(self.accounts_host)
        self.no_match = label(self.tr("حسابی با این نام پیدا نشد."), "micro")
        self.no_match.hide()
        self.form_box.addWidget(self.no_match)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.create_button = button(self.tr("ساخت حساب جدید"), "primary", icon_name="i-plus")
        self.restore_button = button(self.tr("بازیابی از پشتیبان"), "outline", icon_name="i-restore")
        self.create_button.setMinimumHeight(42)
        self.restore_button.setMinimumHeight(42)
        self.create_button.clicked.connect(ctx.open_create_account)
        self.restore_button.clicked.connect(ctx.open_restore_dialog)
        actions.addWidget(self.create_button, 1)
        actions.addWidget(self.restore_button, 1)
        self.form_box.addLayout(actions)
        self.panel.body.addSpacing(8)
        self.panel.body.addLayout(self.form_box)
        self.facts = QFrame()
        facts_layout = QHBoxLayout(self.facts)
        facts_layout.setContentsMargins(0, 18, 0, 0)
        facts_layout.setSpacing(20)
        self.facts.setStyleSheet("QFrame { border-top: 1px solid #242929; }")
        for title, value, mono in (
            ("پردازش", "محلی، بدون سرور مرکزی", False),
            ("قالب بسته", ".kelid", True),
            ("الگوریتم‌ها", "AES-256-GCM · Ed25519 · Argon2id", True),
        ):
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(label(self.tr(title), "micro"))
            column.addWidget(label(self.tr(value), "mono" if mono else "strong", wrap=True))
            facts_layout.addLayout(column, 1)
        self.panel.body.addWidget(self.facts)
        footer = label(self.ctx.tr("ساخته‌شده توسط") + "  Abinot × FenroSys", "makers")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(footer, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addSpacing(8)

    def update_state(self, state: dict[str, Any]) -> None:
        accounts = state.get("accounts", [])
        returning = bool(accounts)
        self.title.setText(self.tr("ورود به کلید" if returning else "به کلید خوش آمدید"))
        self.hint.setText(self.tr(
            "برای ورود، حساب خود را انتخاب کنید." if returning
            else "پیام‌ها و پرونده‌ها را روی همین دستگاه رمزنگاری کنید."
        ))
        self.hint.setVisible(bool(self.hint.text()))
        if returning:
            self.create_button.setProperty("kind", "outline")
        else:
            self.create_button.setProperty("kind", "primary")
        repolish(self.create_button)
        self.search.setVisible(len(accounts) >= 4)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        clear_layout(self.accounts_layout)
        self.account_rows: list[tuple[QWidget, str]] = []
        for account in accounts:
            row = LayoutButton()
            row.setProperty("choice", True)
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setMinimumHeight(58)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 8, 14, 8)
            layout.setSpacing(12)
            initial = QLabel(account["reminder"][:1] if account["reminder"] else "؟")
            initial.setFixedSize(34, 34)
            initial.setAlignment(Qt.AlignmentFlag.AlignCenter)
            initial.setStyleSheet(
                "background-color: rgba(57, 255, 136, 0.10); color: #39ff88; "
                "border-radius: 8px; font-weight: 700;"
            )
            layout.addWidget(initial)
            text_box = QVBoxLayout()
            text_box.setSpacing(1)
            name = label(account["reminder"], "strong")
            status = label(self.tr("ادامهٔ نشست ←" if state.get("unlocked") and state.get("account_uuid") == account["uuid"] else "ورود ←"), "muted")
            text_box.addWidget(name)
            text_box.addWidget(status)
            layout.addLayout(text_box, 1)
            arrow = label("←" if self.tr.is_rtl else "→", "muted")
            layout.addWidget(arrow)
            for child in (initial, name, status, arrow):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            row.clicked.connect(lambda _checked=False, reminder=account["reminder"]: self.ctx.request_unlock(reminder))
            self.accounts_layout.addWidget(row)
            self.account_rows.append((row, account["reminder"]))
        self.accounts_host.setVisible(returning)
        self.no_match.hide()
        self._filter_accounts("")

    def _filter_accounts(self, query: str) -> None:
        needle = search_key(query)
        visible = 0
        for row, reminder in getattr(self, "account_rows", []):
            match = not needle or needle in search_key(reminder)
            row.setVisible(match)
            visible += int(match)
        self.no_match.setVisible(bool(needle) and visible == 0)


class DashboardPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.indicators: dict[str, tuple[QLabel, QLabel]] = {}
        self._build()

    def _indicator(self, grid: QGridLayout, row: int, col: int, key: str, title: str, *, col_span: int = 1) -> None:
        frame = QFrame()
        frame.setObjectName("Indicator")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        layout.addWidget(label(title, "micro"))
        value = label("نامشخص", "strong")
        value.setProperty("indicatorState", "unknown")
        detail = label("", "micro", wrap=True)
        layout.addWidget(value)
        layout.addWidget(detail)
        grid.addWidget(frame, row, col, 1, col_span)
        self.indicators[key] = (value, detail)

    def _section_head(self, letter: str, title: str, note: str = "", right: QWidget | None = None) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9)
        badge = label(letter, "blockLetter")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge)
        row.addWidget(label(title, "h2"))
        row.addStretch(1)
        if right is not None:
            row.addWidget(right)
        elif note:
            row.addWidget(label(note, "micro"))
        return row

    def _build(self) -> None:
        tr = self.tr
        # A. Security status
        card_a = Card()
        card_a.body.addLayout(self._section_head("A", tr("وضعیت امنیتی"), tr("فقط دادهٔ واقعی سرویس محلی")))
        grid = QGridLayout()
        grid.setSpacing(10)
        self._indicator(grid, 0, 0, "service", tr("سرویس محلی"))
        self._indicator(grid, 0, 1, "account", tr("حساب فعال"))
        self._indicator(grid, 0, 2, "vault", tr("دسترسی به خزانه و کلیدها"))
        self._indicator(grid, 0, 3, "sessions", tr("نشست‌های فعال"))
        self._indicator(grid, 1, 0, "alerts", tr("هشدارهای حل‌نشده"), col_span=4)
        card_a.body.addLayout(grid)
        self.body.addWidget(card_a)

        # B. Quick operations
        card_b = Card()
        card_b.body.addLayout(self._section_head("B", tr("عملیات سریع"), tr("همهٔ عملیات از سرویس محلی اجرا می‌شوند")))
        ops = QGridLayout()
        ops.setSpacing(10)
        tiles = [
            ("i-message", tr("رمزنگاری پیام"), tr("نوشتن و بستن متن در بستهٔ .kelid"), "message"),
            ("i-decrypt", tr("رمزگشایی پیام"), tr("باز کردن بستهٔ دریافتی"), "decrypt"),
            ("i-files", tr("رمزنگاری پرونده"), tr("یک یا چند پرونده و پوشه"), "files"),
            ("i-inspect", tr("رمزگشایی پرونده"), tr("بازگرداندن پرونده‌های بسته"), "decrypt"),
            ("i-keys", tr("امضای دیجیتال"), tr("امضا با کلید Ed25519"), "message"),
            ("i-audit", tr("بررسی امضا"), tr("بازبینی بسته و اثرانگشت امضا"), "decrypt"),
        ]
        for index, (icon_name, title, subtitle, target) in enumerate(tiles):
            tile = OperationTile(icon_name, title, subtitle, lambda target=target: self.ctx.go(target))
            ops.addWidget(tile, index // 3, index % 3)
        card_b.body.addLayout(ops)
        self.body.addWidget(card_b)

        # C. Recent activity
        card_c = Card()
        full_button = button(tr("گزارش کامل"), "quiet", small=True)
        full_button.clicked.connect(lambda: self.ctx.go("audit"))
        card_c.body.addLayout(self._section_head("C", tr("فعالیت‌های اخیر"), right=full_button))
        self.recent_table = QTableWidget(0, 3)
        self.recent_table.setHorizontalHeaderLabels([tr("زمان"), tr("عملیات"), tr("نتیجه")])
        self.recent_table.verticalHeader().setVisible(False)
        header = self.recent_table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.recent_table.setShowGrid(False)
        self.recent_table.setMinimumHeight(150)
        card_c.body.addWidget(self.recent_table)
        self.recent_status = label(tr("در حال خواندن رویدادهای واقعی…"), "muted")
        card_c.body.addWidget(self.recent_status)
        self.body.addWidget(card_c)

        # D. Identity management
        card_d = Card()
        card_d.body.addLayout(self._section_head("D", tr("مدیریت هویت"), tr("بدون نمایش محتوای کلید خصوصی")))
        identity_grid = QGridLayout()
        identity_grid.setSpacing(8)
        self.identity_values: dict[str, QLabel] = {}
        cells = [
            ("account", tr("حساب فعال"), "—"),
            ("keysets", tr("دسته‌کلیدها"), "۰"),
            ("contacts", tr("مخاطبان"), "۰"),
            ("groups", tr("گروه‌ها"), "۰"),
            ("locals", tr("حساب‌های هم‌دستگاه"), "۰"),
        ]
        for index, (key, title, initial) in enumerate(cells):
            frame = QFrame()
            frame.setObjectName("IdentityCell")
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(13, 10, 13, 10)
            layout.setSpacing(3)
            layout.addWidget(label(title, "micro"))
            value = label(initial, "strong", wrap=True)
            layout.addWidget(value)
            self.identity_values[key] = value
            if key == "keysets":
                self.keyset_note = label("—", "micro")
                layout.addWidget(self.keyset_note)
            identity_grid.addWidget(frame, 0, index)
        card_d.body.addLayout(identity_grid)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        for caption, page in (
            ("مدیریت دسته‌کلیدها", "keys"), ("مخاطبان", "contacts"), ("گروه‌ها", "groups"), ("پشتیبان حساب", "backup")
        ):
            btn = button(tr(caption), "outline", small=True)
            btn.clicked.connect(lambda _checked=False, page=page: self.ctx.go(page))
            actions.addWidget(btn)
        actions.addStretch(1)
        card_d.body.addLayout(actions)
        self.home_keysets = QWidget()
        self.home_keysets_layout = QVBoxLayout(self.home_keysets)
        self.home_keysets_layout.setContentsMargins(0, 0, 0, 0)
        self.home_keysets_layout.setSpacing(8)
        card_d.body.addWidget(self.home_keysets)
        self.body.addWidget(card_d)

        # E. System info
        card_e = Card()
        card_e.body.addLayout(self._section_head("E", tr("اطلاعات سیستم")))
        self.system_values: dict[str, QLabel] = {}
        for key, title in (
            ("version", "نسخهٔ برنامه"), ("service", "وضعیت سرویس محلی"), ("plugins", "افزونه‌ها"),
            ("vault", "خزانه و ذخیره‌سازی"), ("sessions", "نشست‌ها"),
        ):
            row = QFrame()
            row.setObjectName("InspectRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 9, 0, 9)
            layout.addWidget(label(tr(title), "muted"))
            layout.addStretch(1)
            value = label("—", "strong", selectable=True)
            layout.addWidget(value)
            self.system_values[key] = value
            card_e.body.addWidget(row)
        self.body.addWidget(card_e)
        self.body.addStretch(1)

    def refresh(self) -> None:
        state = self.ctx.state
        tr = self.tr
        unlocked = bool(state.get("unlocked"))
        sessions = 1 if unlocked else 0
        values = {
            "service": (tr("آنلاین"), tr("سرویس محلی در دسترس است."), "ok"),
            "account": (tr("باز") if unlocked else tr("قفل"), tr("حساب فعال این نشست") if unlocked else tr("حسابی باز نیست"), "ok" if unlocked else "unknown"),
            "vault": (tr("باز") if unlocked else tr("قفل"), tr("خزانه در حافظهٔ همین نشست باز است.") if unlocked else tr("در انتظار گشودن حساب"), "ok" if unlocked else "unknown"),
            "sessions": (tr.number(sessions), tr("نشست‌های باز قابل‌شناسایی در این برگه"), "info" if sessions else "unknown"),
            "alerts": (tr("نامشخص"), tr("رابط محلی سنجهٔ هشدار ارائه نمی‌دهد."), "unknown"),
        }
        for key, (value, detail, state_name) in values.items():
            value_label, detail_label = self.indicators[key]
            value_label.setText(value)
            detail_label.setText(detail)
            value_label.setProperty("indicatorState", state_name)
            repolish(value_label)
        account_name = state.get("active_account_reminder") or ""
        self.identity_values["account"].setText(account_name or "—")
        keysets = state.get("keysets") or []
        active_count = sum(1 for key in keysets if key.get("status") == "active")
        self.identity_values["keysets"].setText(tr.number(len(keysets)))
        self.keyset_note.setText(tr("نسل‌های فعال: {a} از {b}", a=tr.number(active_count), b=tr.number(len(keysets))))
        self.identity_values["contacts"].setText(tr.number(len(state.get("contacts") or [])))
        self.identity_values["groups"].setText(tr.number(len(state.get("groups") or [])))
        self.identity_values["locals"].setText(tr.number(len(state.get("local_accounts") or [])))
        self.system_values["version"].setText(str(state.get("version") or "—"))
        self.system_values["service"].setText(tr("آنلاین"))
        self.system_values["vault"].setText(tr("باز") if unlocked else tr("قفل"))
        self.system_values["sessions"].setText(tr.number(sessions))
        plugins_summary = self.ctx.plugin_summary()
        self.system_values["plugins"].setText(plugins_summary or tr("نامشخص"))
        # Home keyset list
        clear_layout(self.home_keysets_layout)
        if not keysets:
            self.home_keysets_layout.addWidget(label(tr("دسته‌کلیدی وجود ندارد."), "muted"))
        for key in keysets:
            row = QFrame()
            row.setObjectName("ListRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 10, 14, 10)
            layout.setSpacing(8)
            text_box = QVBoxLayout()
            text_box.setSpacing(2)
            text_box.addWidget(label(key["reminder"], "strong"))
            text_box.addWidget(label(
                tr("RSA-3072 · Ed25519 · نسل {g} · {s}",
                   g=tr.number(key.get("generation", 1)), s=key_status_label(tr, key.get("status"))),
                "micro",
            ))
            layout.addLayout(text_box, 1)
            if key.get("selected"):
                layout.addWidget(label(tr("فعال"), "tagGreen"))
            self.home_keysets_layout.addWidget(row)
        # Recent activity
        events = []
        if unlocked:
            try:
                events = self.ctx.audit.read(limit=5, account_uuid=state.get("account_uuid"))
            except Exception:
                events = []
        self.recent_table.setRowCount(len(events))
        for row_index, event in enumerate(events):
            time_item = QTableWidgetItem(format_timestamp(event.get("timestamp"), tr))
            action_item = QTableWidgetItem(operation_label(tr, str(event.get("operation", ""))))
            ok = event.get("result") == "success"
            result_item = QTableWidgetItem(tr("موفق" if ok else "ناموفق"))
            result_item.setForeground(QColor(TOKENS["success"] if ok else TOKENS["danger"]))
            self.recent_table.setItem(row_index, 0, time_item)
            self.recent_table.setItem(row_index, 1, action_item)
            self.recent_table.setItem(row_index, 2, result_item)
        if not unlocked:
            self.recent_status.setText(tr("حسابی باز نیست."))
            self.recent_status.show()
        elif events:
            self.recent_status.hide()
        else:
            self.recent_status.setText(tr("رویدادی برای نمایش نیست."))
            self.recent_status.show()


class BaseComposePage(PageBase):
    """Shared protection controls for message and file pages."""

    def __init__(self, ctx, prefix: str) -> None:
        super().__init__(ctx)
        self.prefix = prefix
        self.mode = "recipients"
        self._build_protection()

    def _build_protection(self) -> None:
        tr = self.tr
        self.protection_card = Card()
        self.protection_card.body.addLayout(card_heading(tr("روش محافظت"), tr("شیوهٔ رمزنگاری")))
        segmented = QFrame()
        seg_layout = QHBoxLayout(segmented)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(3)
        segmented.setStyleSheet(
            "QFrame { background-color: #0b0e0e; border: 1px solid #242929; border-radius: 9px; }"
        )
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for mode, caption in (("recipients", "کلید عمومی"), ("password", "گذرواژه")):
            btn = QPushButton(tr(caption))
            btn.setProperty("segment", True)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(mode == "recipients")
            btn.clicked.connect(lambda _checked=False, mode=mode: self.set_mode(mode))
            self.mode_group.addButton(btn)
            self.mode_buttons[mode] = btn
            seg_layout.addWidget(btn)
        segmented.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.protection_card.body.addWidget(segmented, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)

        self.recipient_container = QWidget()
        rec_layout = QVBoxLayout(self.recipient_container)
        rec_layout.setContentsMargins(0, 0, 0, 0)
        rec_layout.setSpacing(7)
        heading = QHBoxLayout()
        heading.addWidget(label(tr("گیرندگان"), "strong"))
        heading.addWidget(label(tr("تا ۷ نفر"), "micro"))
        heading.addStretch(1)
        add_contact = button(tr("افزودن مخاطب"), "quiet", small=True, icon_name="i-plus")
        add_contact.clicked.connect(lambda: self.ctx.go("contacts"))
        heading.addWidget(add_contact)
        rec_layout.addLayout(heading)
        self.selector = RecipientSelector(self, self.prefix)
        rec_layout.addWidget(self.selector)
        self.self_frame, self.self_check = check_row(tr("این حساب هم بتواند پیام را باز کند") if self.prefix == "message" else tr("این حساب هم بتواند بسته را باز کند"))
        self.self_check.toggled.connect(self._self_toggled)
        rec_layout.addWidget(self.self_frame)
        self.guide = label(tr("یک گیرنده یا همین حساب را انتخاب کنید."), "micro", wrap=True)
        rec_layout.addWidget(self.guide)
        self.protection_card.body.addWidget(self.recipient_container)

        self.password_container = QWidget()
        pw_layout = QVBoxLayout(self.password_container)
        pw_layout.setContentsMargins(0, 0, 0, 0)
        pw_layout.setSpacing(7)
        self.package_password = PasswordInput(tr=self.tr)
        self.package_password.edit.textChanged.connect(self._invalidate_output)
        self.package_password_confirm = PasswordInput(tr=self.tr)
        self.package_password_confirm.edit.textChanged.connect(self._invalidate_output)
        pw_layout.addWidget(label(tr("گذرواژهٔ مشترک بسته") if self.prefix == "message" else tr("گذرواژهٔ بسته"), "label"))
        pw_layout.addWidget(self.package_password)
        pw_layout.addWidget(label(tr("تکرار گذرواژه"), "label"))
        pw_layout.addWidget(self.package_password_confirm)
        if self.prefix == "message":
            pw_layout.addWidget(label(tr("گذرواژه را از راه دیگری به گیرنده برسانید."), "micro"))
        self.protection_card.body.addWidget(self.password_container)
        self.password_container.hide()
        self.protection_card.body.addWidget(Divider())

    def _add_sign_controls(self, caption: str, note: str) -> None:
        self.sign_frame, self.sign_check = check_row(self.tr(caption))
        self.sign_check.toggled.connect(self._invalidate_output)
        self.protection_card.body.addWidget(self.sign_frame)
        self.protection_card.body.addWidget(label(self.tr(note), "micro", wrap=True))

    def set_mode(self, mode: str) -> None:
        if mode not in {"recipients", "password"}:
            return
        if self.mode != mode:
            self._invalidate_output()
        self.mode = mode
        for name, btn in self.mode_buttons.items():
            btn.setChecked(name == mode)
        self.recipient_container.setVisible(mode == "recipients")
        self.password_container.setVisible(mode == "password")

    def _self_toggled(self, _checked: bool) -> None:
        self.update_guide()
        self._invalidate_output()

    def on_recipient_changed(self, prefix: str) -> None:
        self.update_guide()
        self._invalidate_output()

    def update_guide(self) -> None:
        count = self.selector.count()
        own = self.self_check.isChecked()
        tr = self.tr
        if count:
            text = tr("{count} انتخاب از فهرست", count=tr.number(count))
            if own:
                text = tr("{count} انتخاب از فهرست و این حساب", count=tr.number(count))
        else:
            text = tr("گیرندهٔ انتخابی شما همین حساب است." if own else "یک گیرنده یا همین حساب را انتخاب کنید.")
        self.guide.setText(text)
        missing = not count and not own and self.mode == "recipients"
        self.guide.setProperty("role", "warn" if missing else "micro")
        repolish(self.guide)

    def validate_encryption(self) -> str | None:
        if self.mode == "recipients" and not self.selector.count() and not self.self_check.isChecked():
            return self.tr("دست‌کم یک گیرنده یا همین حساب را انتخاب کنید.")
        if self.mode == "password":
            password = self.package_password.text()
            if not password:
                return self.tr("گذرواژهٔ بسته را وارد کنید.")
            if password != self.package_password_confirm.text():
                return self.tr("دو گذرواژهٔ بسته یکسان نیستند.")
        return None

    def _protection_options(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "recipients": self.selector.selected_ids() if self.mode == "recipients" else [],
            "password": self.package_password.text() if self.mode == "password" else None,
            "sign_message": self.sign_check.isChecked(),
            "include_self": self.self_check.isChecked() if self.mode == "recipients" else False,
        }

    def _clear_passwords(self) -> None:
        self.package_password.clear()
        self.package_password_confirm.clear()

    def _invalidate_output(self, *_args) -> None:
        pass

    def reset_account_state(self) -> None:
        self._invalidate_output()
        self._clear_passwords()
        self.selector.clear_selection()
        self.self_check.setChecked(False)


class MessagePage(BaseComposePage):
    def __init__(self, ctx) -> None:
        super().__init__(ctx, "message")
        self.last_armor = ""
        self.last_bytes: bytes | None = None
        self._build()

    def _build(self) -> None:
        tr = self.tr
        grid = QHBoxLayout()
        grid.setSpacing(16)
        # Message text card
        message_card = Card()
        top = QHBoxLayout()
        top.addWidget(label(tr("نوشتهٔ پیام"), "label"))
        self.count_label = label(f"{self.tr.number(0)} {self.tr('نویسه')}", "micro")
        top.addWidget(self.count_label)
        top.addStretch(1)
        self.clear_button = button(tr("پاک کردن"), "quiet", small=True)
        self.clear_button.hide()
        self.clear_button.clicked.connect(self._clear_message)
        top.addWidget(self.clear_button)
        message_card.body.addLayout(top)
        self.message_text = QPlainTextEdit()
        self.message_text.setPlaceholderText(tr("نوشتهٔ پیام را اینجا بنویسید…"))
        self.message_text.setMinimumHeight(190)
        self.message_text.textChanged.connect(self._message_changed)
        message_card.body.addWidget(self.message_text)
        message_card.body.addWidget(label(tr("شیوهٔ نویسه‌گردانی"), "label"))
        self.encoding = encoding_picker(tr)
        self.encoding.currentIndexChanged.connect(self._invalidate_output)
        message_card.body.addWidget(self.encoding)
        self.notes_toggle = button(tr("افزودن یادداشت (اختیاری)"), "link")
        self.notes_toggle.clicked.connect(self._toggle_notes)
        message_card.body.addWidget(self.notes_toggle, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.notes_box = QWidget()
        notes_layout = QVBoxLayout(self.notes_box)
        notes_layout.setContentsMargins(0, 4, 0, 0)
        notes_layout.setSpacing(5)
        notes_layout.addWidget(label(tr("یادداشت خصوصی همراه پیام"), "label"))
        self.private_note = QPlainTextEdit()
        self.private_note.setFixedHeight(62)
        self.private_note.setPlaceholderText(tr("فقط پس از رمزگشایی دیده می‌شود؛ برای چند پانوشت، بین متن‌ها --- بگذارید."))
        self.private_note.textChanged.connect(self._invalidate_output)
        notes_layout.addWidget(self.private_note)
        notes_layout.addWidget(label(tr("یادداشت همگانی پیش از رمزگشایی"), "label"))
        self.public_note = QLineEdit()
        self.public_note.setMaxLength(500)
        self.public_note.setPlaceholderText(tr("این متن عمداً برای همه قابل‌مشاهده خواهد بود (اختیاری)"))
        self.public_note.textChanged.connect(self._invalidate_output)
        notes_layout.addWidget(self.public_note)
        notes_layout.addWidget(PanelBox(tr("متن این کادر رمزنگاری نمی‌شود و پیش از بازکردن پیام قابل‌خواندن است."), kind="warning"))
        self.notes_box.hide()
        message_card.body.addWidget(self.notes_box)
        grid.addWidget(message_card, 6)
        # Protection card
        grid.addWidget(self.protection_card, 5)
        self._add_sign_controls("امضای دیجیتال اضافه شود", "با امضا، کلید عمومی امضاکننده هم در بسته قرار می‌گیرد.")
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.protection_card.body.addWidget(self.error)
        self.encrypt_button = button(tr("رمزنگاری و ساخت پیام"), "primary")
        self.encrypt_button.setMinimumHeight(42)
        self.encrypt_button.clicked.connect(self._encrypt)
        self.protection_card.body.addWidget(self.encrypt_button)
        self.body.addLayout(grid)
        # Output card
        self.output_card = Card(output=True)
        self.result_heading = label(tr("پیام رمزنگاری شد"), "h3", selectable=False)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_box.addWidget(label(tr("آمادهٔ جابه‌جایی"), "eyebrow"))
        title_box.addWidget(self.result_heading)
        header.addLayout(title_box)
        header.addStretch(1)
        header.addWidget(label(tr("رمز‌شده"), "tagGreen"))
        self.output_card.body.addLayout(header)
        formats = QHBoxLayout()
        formats.addWidget(label(tr("پسوند برون‌داد"), "label"))
        self.export_format = QComboBox()
        self.export_format.setAccessibleName(tr("پسوند برون‌داد"))
        self.export_format.addItem(tr("بستهٔ دودویی (.kelid)"), "kelid")
        for ext in TEXT_FORMATS:
            self.export_format.addItem("." + ext, ext)
        formats.addWidget(self.export_format)
        formats.addStretch(1)
        self.output_card.body.addLayout(formats)
        delivery = QHBoxLayout()
        delivery.setSpacing(8)
        self.copy_button = button(tr("رونوشت پیام"), "primary", icon_name="i-copy")
        self.save_button = button(tr("نگهداری پیام"), "outline")
        self.open_button = button(tr("باز کردن همین بسته"), "outline")
        self.copy_button.clicked.connect(self._copy)
        self.save_button.clicked.connect(self._save)
        self.open_button.clicked.connect(self._open_in_decrypt)
        delivery.addWidget(self.copy_button)
        delivery.addWidget(self.save_button)
        delivery.addWidget(self.open_button)
        delivery.addStretch(1)
        self.output_card.body.addLayout(delivery)
        self.show_armor_button = button(tr("نمایش نوشتهٔ رمزشده"), "link")
        self.show_armor_button.clicked.connect(self._toggle_armor)
        self.output_card.body.addWidget(self.show_armor_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.armor_view = QPlainTextEdit()
        self.armor_view.setReadOnly(True)
        self.armor_view.setProperty("mono", True)
        self.armor_view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.armor_view.setFixedHeight(110)
        self.armor_view.hide()
        self.output_card.body.addWidget(self.armor_view)
        self.output_card.hide()
        self.body.addWidget(self.output_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        self.selector.refresh(self.ctx.state)
        self.update_guide()

    def reset_account_state(self) -> None:
        super().reset_account_state()
        self.message_text.clear()
        self.private_note.clear()
        self.public_note.clear()
        self._invalidate_output()

    def select_recipient(self, contact_uuid: str) -> None:
        self.set_mode("recipients")
        box = self.selector.boxes.get(contact_uuid)
        if box is not None and box.isEnabled():
            box.setChecked(True)
            self.update_guide()

    def _toggle_notes(self) -> None:
        self.notes_box.setVisible(not self.notes_box.isVisible())
        self.notes_toggle.setText(self.tr("بستن یادداشت‌ها") if self.notes_box.isVisible() else self.tr("افزودن یادداشت (اختیاری)"))

    def _toggle_armor(self) -> None:
        self.armor_view.setVisible(not self.armor_view.isVisible())
        self.show_armor_button.setText(self.tr("بستن نوشتهٔ رمزشده") if self.armor_view.isVisible() else self.tr("نمایش نوشتهٔ رمزشده"))

    def _message_changed(self) -> None:
        text = self.message_text.toPlainText()
        count = self.tr.number(len(text))
        self.count_label.setText(f"{count} {self.tr('نویسه')}")
        self.clear_button.setVisible(bool(text))
        self._invalidate_output()

    def _clear_message(self) -> None:
        self.message_text.clear()
        self.message_text.setFocus()

    def _invalidate_output(self, *_args) -> None:
        if not hasattr(self, "output_card"):
            return
        self.last_armor = ""
        self.last_bytes = None
        self.show_armor_button.setText(self.tr("نمایش نوشتهٔ رمزشده"))
        self.output_card.hide()
        self.armor_view.clear()
        self.armor_view.hide()

    def _encrypt(self) -> None:
        self.error.hide()
        if not self.message_text.toPlainText().strip():
            self.error.setText(self.tr("نوشتهٔ پیام را بنویسید.")); self.error.show(); return
        validation = self.validate_encryption()
        if validation:
            self.error.setText(validation); self.error.show(); return
        private_text = self.private_note.toPlainText().strip()
        notes = [part.strip() for part in re.split(r"\n---\n", private_text) if part.strip()] if private_text else []
        options = self._protection_options()
        try:
            result = self.ctx.service.encrypt_message(
                message=self.message_text.toPlainText(),
                encoding=self.encoding.currentData(),
                mode=options["mode"],
                recipients=options["recipients"],
                password=options["password"],
                sign_message=options["sign_message"],
                include_self=options["include_self"],
                public_note=self.public_note.text(),
                private_notes=notes,
            )
            data = base64.b64decode(result["bytes"])
        except Exception as exc:
            self.ctx.record_failure("api.encrypt.message", "message", type(exc).__name__)
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.ctx.record_success("api.encrypt.message", "message")
        self._clear_passwords()
        self.last_armor = result["armor"]
        self.last_bytes = data
        self.armor_view.setLayoutDirection(Qt.LayoutDirection.RightToLeft if result["encoding"] == "persian" else Qt.LayoutDirection.LeftToRight)
        self.armor_view.setPlainText(self.last_armor)
        self.armor_view.hide()
        self.output_card.show()
        self.error.hide()
        self.output_card.setFocus()

    def _copy(self) -> None:
        if not self.last_armor:
            return
        QApplication.clipboard().setText(self.last_armor)
        self.ctx.toast(self.tr("پیام رمزنگاری‌شده کپی شد."), "success")

    def _save(self) -> None:
        if not self.last_bytes:
            self.error.setText(self.tr("ابتدا پیام را رمزنگاری کنید.")); self.error.show(); return
        ext = self.export_format.currentData()
        path, _ = QFileDialog.getSaveFileName(self, self.tr("نگهداری پیام"), f"message.{ext}", f"{ext.upper()} (*.{ext})")
        if not path:
            return
        try:
            if not path.lower().endswith("." + ext):
                path += "." + ext
                if Path(path).exists():
                    raise ValueError(self.tr("این نام از پیش به کار رفته است."))
            data = self.last_bytes if ext == "kelid" else render_message(self.last_armor, ext)
            saved = save_bytes_atomic(path, data)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.toast(self.tr("پیام رمزنگاری‌شده ذخیره و تأیید شد: {path}", path=str(saved)), "success")

    def _open_in_decrypt(self) -> None:
        if not self.last_armor:
            return
        self.ctx.open_in_decrypt(self.last_armor, self.mode)


class DropZone(QFrame):
    def __init__(self, ctx, on_paths) -> None:
        super().__init__()
        self.ctx = ctx
        self.on_paths = on_paths
        self.setProperty("empty", True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 22, 16, 22)
        layout.setSpacing(6)
        icon_label = QLabel()
        icon_label.setPixmap(accent_icon("i-backup", 20).pixmap(20, 20))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label)
        title = label(ctx.tr("پرونده‌ها را انتخاب کنید یا اینجا رها کنید"), "strong")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        subtitle = label(ctx.tr("تا ۲۵۶ پرونده در هر بسته"), "micro")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_paths(None)
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.on_paths(paths)
            event.acceptProposedAction()


class FilesPage(BaseComposePage):
    def __init__(self, ctx) -> None:
        super().__init__(ctx, "file")
        self.file_entries: list[dict[str, Any]] = []
        self.last_container: bytes | None = None
        self.output_dir: Path | None = None
        self.large_cancel = False
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            "", "", tr("یک یا چند پرونده یا یک پوشه انتخاب کنید. نام پرونده‌ها و مسیر پوشه‌ها داخل بستهٔ .kelid رمز می‌شوند."),
        ))
        grid = QHBoxLayout()
        grid.setSpacing(16)
        # File selection card
        file_card = Card()
        file_card.body.addWidget(label(tr("گزینش پرونده‌ها یا پوشه"), "label"))
        self.drop_zone = DropZone(self, self._choose_paths)
        file_card.body.addWidget(self.drop_zone)
        folder_button = button(tr("انتخاب پوشه"), "outline", icon_name="i-files")
        folder_button.clicked.connect(self._choose_folder)
        file_card.body.addWidget(folder_button)
        summary_row = QHBoxLayout()
        self.selection_status = label(tr("هنوز پرونده‌ای برگزیده نشده است."), "micro")
        summary_row.addWidget(self.selection_status)
        summary_row.addStretch(1)
        self.clear_files_button = button(tr("پاک‌کردن انتخاب"), "quiet", small=True)
        self.clear_files_button.clicked.connect(self._clear_files)
        self.clear_files_button.hide()
        summary_row.addWidget(self.clear_files_button)
        file_card.body.addLayout(summary_row)
        self.selected_host = QWidget()
        self.selected_layout = QVBoxLayout(self.selected_host)
        self.selected_layout.setContentsMargins(0, 0, 0, 0)
        self.selected_layout.setSpacing(6)
        self.selected_host.hide()
        file_card.body.addWidget(self.selected_host)
        self.notes_toggle = button(tr("افزودن یادداشت (اختیاری)"), "link")
        self.notes_toggle.clicked.connect(self._toggle_notes)
        file_card.body.addWidget(self.notes_toggle, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.notes_box = QWidget()
        notes_layout = QVBoxLayout(self.notes_box)
        notes_layout.setContentsMargins(0, 4, 0, 0)
        notes_layout.setSpacing(5)
        notes_layout.addWidget(label(tr("یادداشت خصوصی"), "label"))
        self.private_note = QPlainTextEdit()
        self.private_note.setFixedHeight(70)
        self.private_note.setPlaceholderText(tr("این یادداشت داخل بسته رمزنگاری می‌شود؛ برای چند پانوشت بین آن‌ها --- بگذارید."))
        self.private_note.textChanged.connect(self._invalidate_output)
        notes_layout.addWidget(self.private_note)
        notes_layout.addWidget(label(tr("یادداشت همگانی"), "label"))
        self.public_note = QPlainTextEdit()
        self.public_note.setFixedHeight(56)
        self.public_note.setPlaceholderText(tr("اختیاری؛ متن آزاد و قابل‌خواندن پیش از رمزگشایی."))
        self.public_note.textChanged.connect(self._invalidate_output)
        notes_layout.addWidget(self.public_note)
        notes_layout.addWidget(PanelBox(tr("این یادداشت عمداً رمزنگاری نمی‌شود. اطلاعات حساس، نام واقعی یا توضیح محرمانه در آن ننویسید."), kind="warning"))
        self.notes_box.hide()
        file_card.body.addWidget(self.notes_box)
        grid.addWidget(file_card, 6)

        # Protection card
        card = self.protection_card
        self._add_sign_controls("امضای دیجیتال پرونده", "اگر امضا را فعال کنید، کلید عمومی امضاکننده در بسته قرار می‌گیرد؛ نام و شناسهٔ محلی ارسال نمی‌شود.")
        self.error = label("", "error", wrap=True)
        self.error.hide()
        card.body.addWidget(self.error)
        self.encrypt_button = button(tr("ساخت بستهٔ رمزنگاری‌شده"), "primary")
        self.encrypt_button.clicked.connect(self._encrypt_files)
        card.body.addWidget(self.encrypt_button)
        self.large_button = button(tr("بخش‌بندی و رمزنگاری یک پروندهٔ بزرگ"), "outline")
        self.large_button.clicked.connect(self._encrypt_large)
        card.body.addWidget(self.large_button)
        card.body.addWidget(label(tr("برای یک پرونده بدون یادداشت، بخش‌هایی تا ۷۰ مِبی‌بایت در پوشه‌ای تازه می‌سازیم. پوشه را با همهٔ بخش‌ها و فهرست آن نگه دارید."), "micro", wrap=True))
        self.large_box = QFrame()
        self.large_box.setProperty("surface3", True)
        large_layout = QVBoxLayout(self.large_box)
        large_layout.setContentsMargins(12, 10, 12, 10)
        self.large_status = label("", "muted", wrap=True)
        self.large_progress = QProgressBar()
        self.large_progress.setRange(0, 100)
        self.large_progress.setTextVisible(False)
        self.large_progress.hide()
        self.large_cancel_button = button(tr("لغو انتقال"), "quiet", small=True)
        self.large_cancel_button.clicked.connect(self._cancel_large)
        self.large_cancel_button.hide()
        large_layout.addWidget(self.large_status)
        large_layout.addWidget(self.large_progress)
        large_layout.addWidget(self.large_cancel_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.large_box.hide()
        card.body.addWidget(self.large_box)
        grid.addWidget(card, 5)
        self.body.addLayout(grid)

        # Output card
        self.output_card = Card(output=True)
        out_head = QHBoxLayout()
        out_titles = QVBoxLayout()
        out_titles.setSpacing(1)
        out_titles.addWidget(label(tr("بستهٔ رمز‌شده"), "eyebrow"))
        out_titles.addWidget(label(tr("بسته آماده است"), "h3"))
        out_head.addLayout(out_titles)
        out_head.addStretch(1)
        out_head.addWidget(label("file.kelid", "tagGreen"))
        self.output_card.body.addLayout(out_head)
        self.output_details = label("", "muted", wrap=True)
        self.output_card.body.addWidget(self.output_details)
        self.output_name = QLineEdit("file.kelid")
        self.output_name.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.output_card.body.addWidget(label(tr("نام پروندهٔ برون‌داد"), "label"))
        self.output_card.body.addWidget(self.output_name)
        out_buttons = QHBoxLayout()
        self.choose_dir_button = button(tr("گزینش پوشهٔ مقصد"), "outline")
        self.choose_dir_button.clicked.connect(self._choose_output_dir)
        self.save_button = button(tr("ذخیرهٔ پروندهٔ رمز‌شده"), "primary")
        self.save_button.clicked.connect(self._save_container)
        out_buttons.addWidget(self.choose_dir_button)
        out_buttons.addWidget(self.save_button)
        out_buttons.addStretch(1)
        self.output_card.body.addLayout(out_buttons)
        self.output_location = label(tr("هنوز پرونده‌ای ذخیره نشده است."), "micro", wrap=True, selectable=True)
        self.output_card.body.addWidget(self.output_location)
        self.output_card.body.addWidget(label(tr("پس از نوشتن، اندازه و هش پرونده دوباره سنجیده می‌شود."), "micro", wrap=True))
        self.output_card.hide()
        self.body.addWidget(self.output_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        self.selector.refresh(self.ctx.state)
        self.update_guide()

    def reset_account_state(self) -> None:
        super().reset_account_state()
        self._clear_files()
        self.private_note.clear()
        self.public_note.clear()
        self._invalidate_output()

    def _toggle_notes(self) -> None:
        self.notes_box.setVisible(not self.notes_box.isVisible())
        self.notes_toggle.setText(self.tr("بستن یادداشت‌ها") if self.notes_box.isVisible() else self.tr("افزودن یادداشت (اختیاری)"))

    def _choose_paths(self, paths: list[Path] | None) -> None:
        if paths is None:
            picked, _ = QFileDialog.getOpenFileNames(self, self.tr("گزینش پرونده‌ها"))
            paths = [Path(item) for item in picked]
        self._set_paths(paths, None)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.tr("انتخاب پوشه"))
        if folder:
            self._set_paths([Path(folder)], Path(folder))

    def _set_paths(self, paths: list[Path], folder_root: Path | None) -> None:
        self._invalidate_output()
        entries: list[dict[str, Any]] = []
        if folder_root is not None and folder_root.is_dir():
            for path in sorted(folder_root.rglob("*")):
                if path.is_file():
                    relative = Path(folder_root.name) / path.relative_to(folder_root)
                    stat = path.stat()
                    entries.append({"path": path, "rel": relative.as_posix(), "size": stat.st_size, "modified": int(stat.st_mtime)})
        else:
            for path in paths:
                if path.is_dir():
                    for child in sorted(path.rglob("*")):
                        if child.is_file():
                            relative = Path(path.name) / child.relative_to(path)
                            stat = child.stat()
                            entries.append({"path": child, "rel": relative.as_posix(), "size": stat.st_size, "modified": int(stat.st_mtime)})
                elif path.is_file():
                    stat = path.stat()
                    entries.append({"path": path, "rel": path.name, "size": stat.st_size, "modified": int(stat.st_mtime)})
        self.file_entries = entries
        self._render_files()

    def _render_files(self) -> None:
        tr = self.tr
        clear_layout(self.selected_layout)
        count = len(self.file_entries)
        total_mb = sum(entry["size"] for entry in self.file_entries) / 1048576
        self.selection_status.setText(
            f"{tr.number(count)} {tr('پرونده')} · {tr.number(total_mb, 2)} {tr('مِبی‌بایت')}"
            if count else tr("هنوز پرونده‌ای برگزیده نشده است.")
        )
        self.clear_files_button.setVisible(bool(count))
        self.selected_host.setVisible(bool(count))
        for index, entry in enumerate(self.file_entries[:60]):
            row = QFrame()
            row.setObjectName("FileLine")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(12, 8, 12, 8)
            layout.addWidget(label(entry["rel"], "mono", wrap=True, selectable=True), 1)
            if index == 0:
                layout.addWidget(label(tr("پروندهٔ اصلی"), "tagGreen"))
            layout.addWidget(label(f"{tr.number(entry['size'] / 1024, 1)} {tr('کیبی‌بایت')}", "micro"))
            self.selected_layout.addWidget(row)
        if count > 60:
            self.selected_layout.addWidget(label(tr("و {n} پرونده دیگر…", n=tr.number(count - 60)), "micro"))

    def _clear_files(self) -> None:
        self.file_entries = []
        self._invalidate_output()
        self._render_files()

    def _invalidate_output(self, *_args) -> None:
        self.last_container = None
        if hasattr(self, "output_card"):
            self.output_card.hide()
        if hasattr(self, "large_box"):
            self.large_box.hide()

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.tr("گزینش پوشهٔ مقصد"))
        if folder:
            self.output_dir = Path(folder)
            self.output_location.setText(f"{self.tr('پوشهٔ مقصد')}: {folder}")

    def _private_notes(self) -> list[str]:
        text = self.private_note.toPlainText().strip()
        return [part.strip() for part in re.split(r"\n---\n", text) if part.strip()] if text else []

    def _encrypt_files(self) -> None:
        self.error.hide()
        if not self.file_entries:
            self.error.setText(self.tr("دست‌کم یک پرونده انتخاب کنید.")); self.error.show(); return
        validation = self.validate_encryption()
        if validation:
            self.error.setText(validation); self.error.show(); return
        if len(self.file_entries) > 256:
            self.error.setText(self.tr("حداکثر ۲۵۶ پرونده مجاز است.")); self.error.show(); return
        if sum(4 * ((entry["size"] + 2) // 3) for entry in self.file_entries) >= 600 * 1024 * 1024:
            self.error.setText(self.tr("اندازه یا شمار پرونده‌ها از سقف بستهٔ معمولی بیشتر است. برای یک پروندهٔ بزرگ، گزینهٔ بخش‌بندی را بزنید.")); self.error.show(); return
        options = self._protection_options()
        items = []
        try:
            for index, entry in enumerate(self.file_entries):
                data = entry["path"].read_bytes()
                items.append({
                    "name": entry["rel"],
                    "mime": mimetypes.guess_type(entry["rel"])[0] or "application/octet-stream",
                    "data": data,
                    "role": "primary" if index == 0 else "attachment",
                    "modified": entry["modified"],
                })
            result = self.ctx.service.encrypt_files_binary(
                items=items,
                mode=options["mode"],
                recipients=options["recipients"],
                password=options["password"],
                sign_message=options["sign_message"],
                include_self=options["include_self"],
                public_note=self.public_note.toPlainText(),
                private_notes=self._private_notes(),
            )
        except Exception as exc:
            self.ctx.record_failure("api.encrypt.files", "files", type(exc).__name__)
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.ctx.record_success("api.encrypt.files", "files")
        self._clear_passwords()
        self.last_container = result
        self.output_details.setText(
            self.tr("{n} پرونده در یک بستهٔ رمزنگاری‌شده؛ اندازهٔ خروجی {size} مِبی‌بایت.",
                    n=self.tr.number(len(self.file_entries)), size=self.tr.number(len(result) / 1048576, 2))
        )
        self.output_name.setText("file.kelid")
        self.output_location.setText(self.tr("هنوز پرونده‌ای ذخیره نشده است."))
        self.output_card.show()
        self.error.hide()

    def _save_container(self) -> None:
        if not self.last_container:
            self.error.setText(self.tr("ابتدا پرونده‌ها را رمزنگاری کنید.")); self.error.show(); return
        name = self.output_name.text().strip() or "file.kelid"
        if self.output_dir is not None:
            path = self.output_dir / Path(name).name
        else:
            picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ پروندهٔ رمز‌شده"), name, "Kelid (*.kelid);;All files (*)")
            if not picked:
                return
            path = Path(picked)
        try:
            saved = save_bytes_atomic(path, self.last_container)
        except Exception as exc:
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.output_location.setText(f"{self.tr('ذخیره شد')}: {saved} ({self.tr.number(len(self.last_container))} {self.tr('بایت')})")
        self.ctx.toast(self.tr("بستهٔ «{name}» ذخیره و تأیید شد: {path}", name=saved.name, path=str(saved)), "success")
        self.ctx.audit.record(action="ui.file_destination_select", section="files",
                              account_uuid=self.ctx.state.get("account_uuid"),
                              account_reminder=self.ctx.state.get("active_account_reminder"),
                              session_id=self.ctx.session_id)

    def _cancel_large(self) -> None:
        self.large_cancel = True

    def _write_part_verified(self, path: Path, raw: bytes, created: dict[Path, os.stat_result]) -> None:
        if len(raw) > large_file.CHUNK_SIZE:
            raise TransferError(self.tr("اندازهٔ بخش رمز‌شده از ۷۰ MiB بیشتر شد."))
        with path.open("xb") as target:
            created[path] = os.fstat(target.fileno())
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
        os.chmod(path, 0o600)
        verify_saved(path, hashlib.sha256(raw).hexdigest())

    def _encrypt_large(self) -> None:
        self.error.hide()
        self.large_box.show()
        self.large_progress.hide()
        self.large_cancel_button.show()
        self.large_cancel = False
        if len(self.file_entries) != 1 or "/" in self.file_entries[0]["rel"]:
            self.large_status.setText(self.tr("فقط یک پرونده انتخاب کنید."))
            self.large_cancel_button.hide()
            return
        if self.public_note.toPlainText().strip() or self.private_note.toPlainText().strip():
            self.large_status.setText(self.tr("برای بخش‌بندی، یادداشت‌ها را پاک کنید."))
            self.large_cancel_button.hide()
            return
        validation = self.validate_encryption()
        if validation:
            self.large_status.setText(validation)
            self.large_cancel_button.hide()
            return
        source = self.file_entries[0]["path"]
        parent = QFileDialog.getExistingDirectory(self, self.tr("گزینش پوشهٔ مقصد"))
        if not parent:
            self.large_box.hide()
            return
        options = self._protection_options()
        output_dir = Path(parent) / ("Kelid-" + uuid.uuid4().hex)
        created: dict[Path, os.stat_result] = {}
        timer = QElapsedTimer()
        timer.start()
        try:
            initial = source_version(source)
            writer = large_file.LargeWriter(source.name, initial[2], self.ctx.service.encryption_options(
                options["mode"], options["recipients"], options["password"],
                options["sign_message"], None, options["include_self"],
            ))
            output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
            self.large_progress.setRange(0, 100)
            self.large_progress.show()
            self.ctx.record_success("api.large.start", "files")
            with source.open("rb") as stream:
                for number in range(1, writer.count + 1):
                    QApplication.processEvents()
                    if self.large_cancel:
                        raise TransferError(self.tr("انتقال لغو شد."))
                    self.large_status.setText(self.tr("در حال رمزنگاری بخش {n} از {total}", n=number, total=writer.count))
                    self.large_progress.setValue(int((number - 1) * 100 / max(1, writer.count)))
                    raw = writer.add(self.ctx.service, number, stream.read(large_file.PART_PLAINTEXT_SIZE))
                    self._write_part_verified(output_dir / large_file.part_name(number), raw, created)
                    self.ctx.record_success("api.large.part", "files")
                    del raw
                if stream.read(1) or source_version(source) != initial:
                    raise TransferError(self.tr("پروندهٔ ورودی هنگام رمزنگاری تغییر کرد."))
            self.large_status.setText(self.tr("وارسی فهرست"))
            manifest = writer.finish(self.ctx.service)
            self._write_part_verified(output_dir / large_file.MANIFEST_NAME, manifest, created)
            self.ctx.record_success("api.large.finish", "files")
            self.large_progress.setValue(100)
            elapsed = timer.elapsed() / 1000
            self.large_status.setText(
                self.tr("{count} بخش و فهرست آن‌ها ذخیره و بازخوانی شد. پوشهٔ {folder}",
                        count=self.tr.number(writer.count), folder=output_dir.name)
                + f" ({self.tr.number(elapsed, 2)} {self.tr('ثانیه')})"
            )
            self.ctx.toast(self.tr("بخش‌ها و فهرست رمزنگاری‌شده ذخیره و بازخوانی شد."), "success")
        except Exception as exc:
            cleanup_created(created)
            try:
                output_dir.rmdir()
            except OSError:
                pass
            self.large_status.setText(self.tr(str(exc)))
            self.ctx.record_failure("api.large.cancel" if self.large_cancel else "api.large.finish", "files", type(exc).__name__)
        finally:
            self.large_cancel_button.hide()
            self._clear_passwords()
