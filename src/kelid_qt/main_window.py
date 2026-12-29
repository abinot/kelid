"""Main Qt window that replaces the localhost web interface with native widgets."""

from __future__ import annotations

import os
import resource
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPointF, QRectF, QSettings, QTimer, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from kelid.audit import AuditTrail
from kelid.service import KelidService
from kelid.vault import VaultError

from .base import PageBase, format_timestamp
from .dialogs import CommandPaletteDialog, CreateAccountDialog, RestoreBackupDialog, UnlockDialog
from .i18n import Translator
from .guide import FirstRun, GuideDialog
from .icons import accent_icon, icon, logo_icon
from .pages_crypto import ContactsPage, DecryptPage, GroupsPage, KeysPage
from .pages_main import DashboardPage, FilesPage, MessagePage, WelcomeView
from .pages_tools import AuditPage, BackupPage, PluginsPage, ToolsPage
from .theme import TOKENS, apply_theme, build_qss
from .widgets import ToastManager, button, label, repolish, set_prop

PAGE_DEFINITIONS = [
    ("home", "i-home", "نمای کلی", "خانه dashboard"),
    ("message", "i-message", "پیام امن", "ساخت پیام امن متن رمزنگاری message encrypt"),
    ("files", "i-files", "پرونده و پوشه", "رمزنگاری پرونده و پوشه پرونده پیوست file folder"),
    ("decrypt", "i-decrypt", "رمزگشایی و بررسی", "بازکردن بسته رمزگشایی بررسی امضا decrypt open"),
    ("keys", "i-keys", "دسته‌کلیدها", "هویت کلید key identity"),
    ("contacts", "i-contacts", "مخاطبان", "گیرنده contacts"),
    ("groups", "i-groups", "گروه‌ها", "گیرندگان groups"),
    ("tools", "i-inspect", "نوشته و اثرانگشت", "نویسه‌گردانی شمارش هش hash sha256 tools base58 base64"),
    ("plugins", "i-plugins", "افزونه‌ها", "plugin افزونه"),
    ("backup", "i-backup", "پشتیبان‌گیری و انتقال", "بازیابی backup restore"),
    ("audit", "i-audit", "گزارش و نشست‌ها", "رویداد activity sessions log"),
]
PAGE_ICONS = {page_id: icon_id for page_id, icon_id, _title, _aliases in PAGE_DEFINITIONS}
PAGE_TITLES = {page_id: title for page_id, _icon_id, title, _aliases in PAGE_DEFINITIONS}
NAV_GROUPS = [
    ("عملیات", ["home", "message", "files", "decrypt"]),
    ("هویت", ["keys", "contacts", "groups"]),
    ("ابزارها", ["tools", "plugins", "backup", "audit"]),
]


class OperationChart(QWidget):
    """Small live process-load line chart matching the web canvas styling."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.samples: list[float] = []
        self.setMinimumHeight(88)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        painter.fillRect(rect, QColor(TOKENS["surface_3"]))
        painter.setPen(QPen(QColor(TOKENS["border"]), 1))
        painter.drawRoundedRect(QRectF(0.5, 0.5, rect.width() - 1, rect.height() - 1), 8, 8)
        baseline_y = rect.height() - 8
        painter.drawLine(0, baseline_y, rect.width(), baseline_y)
        if len(self.samples) < 2:
            return
        maximum = max(max(self.samples), 1.0)
        pen = QPen(QColor(TOKENS["accent"]), 1.5)
        painter.setPen(pen)
        previous = QPointF(0, baseline_y)
        for index, value in enumerate(self.samples[-70:]):
            x = index / max(1, len(self.samples[-70:]) - 1) * rect.width()
            y = baseline_y - 1 - (value / maximum) * (rect.height() - 22)
            current = QPointF(x, y)
            if index:
                painter.drawLine(previous, current)
            previous = current


class OperationMonitor(QFrame):
    def __init__(self, ctx) -> None:
        super().__init__()
        self.ctx = ctx
        self.setObjectName("OperationMonitor")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        heading = QHBoxLayout()
        self.stage = label(ctx.tr("پردازش رمزنگاری"), "strong")
        self.elapsed = label("", "micro")
        heading.addWidget(self.stage)
        heading.addStretch(1)
        heading.addWidget(self.elapsed)
        layout.addLayout(heading)
        self.chart = OperationChart()
        layout.addWidget(self.chart)
        foot = QHBoxLayout()
        self.data = label(ctx.tr("داده: —"), "micro")
        self.throughput = label(ctx.tr("سرعت: —"), "micro")
        foot.addWidget(self.data)
        foot.addStretch(1)
        foot.addWidget(self.throughput)
        layout.addLayout(foot)
        self.detail = label(ctx.tr("در این مرحله درصد پیشرفت قابل محاسبه نیست؛ زمان و اندازهٔ واقعی داده نمایش داده می‌شود."), "micro", wrap=True)
        layout.addWidget(self.detail)
        self.active = False
        self.started = 0.0
        self.input_bytes = 0
        self.last_cpu = 0.0
        self.last_wall = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.tick)

    def start(self, stage: str, input_bytes: int = 0) -> None:
        self.active = True
        self.started = time.perf_counter()
        self.input_bytes = max(0, int(input_bytes or 0))
        self.stage.setText(stage)
        self.data.setText(self.ctx.tr("دادهٔ ورودی: {value} بایت", value=self.ctx.tr.number(self.input_bytes)))
        self.throughput.setText(self.ctx.tr("بار پردازه: در حال سنجش"))
        self.elapsed.setText("0.0 " + self.ctx.tr("ثانیه"))
        usage = resource.getrusage(resource.RUSAGE_SELF)
        self.last_cpu = usage.ru_utime + usage.ru_stime
        self.last_wall = time.perf_counter()
        self.chart.samples = []
        self.chart.update()
        self.show()
        self.timer.start()

    def tick(self) -> None:
        if not self.active:
            return
        now = time.perf_counter()
        elapsed = now - self.started
        self.elapsed.setText(f"{self.ctx.tr.number(elapsed, 1)} {self.ctx.tr('ثانیه')}")
        usage = resource.getrusage(resource.RUSAGE_SELF)
        cpu = usage.ru_utime + usage.ru_stime
        delta_wall = max(0.001, now - self.last_wall)
        delta_cpu = max(0.0, cpu - self.last_cpu)
        load = delta_cpu / delta_wall * 100
        self.last_cpu, self.last_wall = cpu, now
        self.chart.samples.append(load)
        self.chart.update()
        self.throughput.setText(
            f"{self.ctx.tr('بار پردازه')}: {self.ctx.tr.number(load, 1)}٪ · "
            f"{self.ctx.tr('زمان پردازنده')}: {self.ctx.tr.number(cpu, 2)} {self.ctx.tr('ثانیه')}"
        )

    def stop(self, output_bytes: int = 0) -> None:
        if not self.active:
            self.hide()
            return
        self.active = False
        self.timer.stop()
        elapsed = max(0.001, time.perf_counter() - self.started)
        rate = self.input_bytes / elapsed
        self.elapsed.setText(f"{self.ctx.tr.number(elapsed, 2)} {self.ctx.tr('ثانیه')}")
        self.data.setText(
            self.ctx.tr("ورودی: {inp} بایت · خروجی: {out} بایت",
                        inp=self.ctx.tr.number(self.input_bytes), out=self.ctx.tr.number(output_bytes))
        )
        self.throughput.setText(
            f"{self.ctx.tr('میانگین دادهٔ ورودی')}: {self.ctx.tr.number(rate / 1048576, 2)} {self.ctx.tr('مِبی‌بایت بر ثانیه')}"
        )
        self.stage.setText(self.ctx.tr("عملیات پایان یافت؛ درصد پیشرفت محاسبه‌پذیر نبود."))


class MainWindow(QMainWindow):
    def __init__(self, data_dir: str | Path | None = None, idle_minutes: int = 15, language: str | None = None) -> None:
        super().__init__()
        self.settings = QSettings("Abinot", "KelidQt")
        saved_language = language or str(self.settings.value("language", "fa"))
        self.tr = Translator(saved_language)
        self.service = KelidService(data_dir)
        self.audit = AuditTrail(self.service.store.root)
        self.session_id = secrets.token_urlsafe(24)
        self.idle_seconds = max(1, int(idle_minutes)) * 60
        self.last_activity = time.monotonic()
        self.state: dict[str, Any] = self.service.state()
        self.current_page = "home"
        self.pages: dict[str, PageBase] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self._updating_switcher = False
        self._current_screen = "welcome"
        self.setWindowTitle("Abinot Kelid | اَبینوت کلید")
        self.resize(1340, 880)
        self.setMinimumSize(1000, 640)
        self._build_ui()
        self._apply_language()
        self.apply_state(self.state)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._idle_tick)
        self.timer.start()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut.activated.connect(self.open_palette)

    # ---------------------------------------------------------------- UI build

    def _build_ui(self) -> None:
        if getattr(self, "operation_monitor", None) is not None:
            self.operation_monitor.timer.stop()
        old = self.centralWidget()
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        self.pages = {}
        self.nav_buttons = {}
        self.operation_monitor = None
        self.toast_manager = ToastManager(self)
        root = QWidget()
        root.setObjectName("RootWindow")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = QScrollArea()
        self.sidebar.setWidgetResizable(True)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar.setFixedWidth(244)
        self.sidebar.setWidget(self._build_sidebar())
        body.addWidget(self.sidebar)
        main_area = QWidget()
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.page_header = self._build_page_header()
        main_layout.addWidget(self.page_header)
        self.stack = QStackedWidget()
        self.first_run = FirstRun(self)
        self.stack.addWidget(self.first_run)
        self.welcome_view = WelcomeView(self)
        self.stack.addWidget(self.welcome_view)
        self.workspace = QWidget()
        workspace_layout = QVBoxLayout(self.workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        self.operation_monitor = OperationMonitor(self)
        self.operation_monitor.hide()
        workspace_layout.addWidget(self.operation_monitor, 0, Qt.AlignmentFlag.AlignTop)
        self.workspace_stack = QStackedWidget()
        self._create_pages()
        workspace_layout.addWidget(self.workspace_stack, 1)
        self.stack.addWidget(self.workspace)
        main_layout.addWidget(self.stack, 1)
        body.addWidget(main_area, 1)
        layout.addLayout(body, 1)
        self._update_nav_icons()
        self._select_page_ui(self.current_page)
        self.updateGeometry()

    def _build_header(self) -> QFrame:
        tr = self.tr
        header = QFrame()
        header.setObjectName("AppHeader")
        header.setFixedHeight(60)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(14)
        brand = QFrame()
        brand.setObjectName("HeaderBrand")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(logo_icon(34).pixmap(34, 34))
        logo.setFixedSize(34, 34)
        brand_layout.addWidget(logo)
        text_box = QVBoxLayout()
        text_box.setSpacing(0)
        text_box.addWidget(label("Abinot Kelid", "brand"))
        if tr.is_rtl:
            text_box.addWidget(label("اَبینوت کلید", "muted"))
        brand_layout.addLayout(text_box)
        layout.addWidget(brand)
        layout.addStretch(1)
        status_box = QHBoxLayout()
        status_box.setSpacing(6)
        dot = label("●", "ok")
        status_box.addWidget(dot)
        self.service_status = label(tr("وضعیت سرویس: آنلاین"), "statusOnline")
        status_box.addWidget(self.service_status)
        layout.addLayout(status_box)
        version_label = label(
            f"{tr('نسخه')} {tr.digits(__version__)}", "version"
        )
        layout.addWidget(version_label)
        self.help_button = button(tr("راهنما"), header=True, icon_name="i-help")
        self.help_button.clicked.connect(self._open_help)
        layout.addWidget(self.help_button)
        github_button = button("GitHub", header=True, icon_name="i-github")
        github_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/Abinot/Kelid")))
        layout.addWidget(github_button)
        self.lang_button = QPushButton("EN" if tr.is_rtl else "فارسی")
        self.lang_button.setProperty("lang", True)
        self.lang_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lang_button.clicked.connect(self.toggle_language)
        layout.addWidget(self.lang_button)
        return header

    def _build_sidebar(self) -> QFrame:
        tr = self.tr
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        self.nav_icons = {}
        self.nav_captions = {}
        align = Qt.AlignmentFlag.AlignRight if tr.is_rtl else Qt.AlignmentFlag.AlignLeft
        align |= Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(3)
        group = QButtonGroupLike(self)
        first = True
        for group_caption, page_ids in NAV_GROUPS:
            group_label = label(tr(group_caption), "navGroup")
            group_label.setAlignment(align)
            if not first:
                layout.addSpacing(12)
            layout.addWidget(group_label)
            first = False
            for page_id in page_ids:
                title = tr(PAGE_TITLES[page_id])
                btn = button(nav=True)
                btn.setAccessibleName(title)
                row = QHBoxLayout(btn)
                row.setContentsMargins(12, 0, 12, 0)
                row.setSpacing(10)
                glyph = QLabel()
                glyph.setFixedSize(18, 18)
                self.nav_icons[page_id] = glyph
                caption = label(title, "navCaption")
                self.nav_captions[page_id] = caption
                caption.setAlignment(align)
                for child in (glyph, caption):
                    child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                row.addWidget(glyph)
                row.addWidget(caption, 1)
                btn.setCheckable(True)
                btn.setFixedHeight(38)
                btn.clicked.connect(lambda _checked=False, page_id=page_id: self.go(page_id))
                group.add(btn, page_id)
                layout.addWidget(btn)
                self.nav_buttons[page_id] = btn
        layout.addStretch(1)
        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(0, 12, 0, 0)
        makers = label(f"{tr('ساخته‌شده توسط')}  Abinot × FenroSys", "makers")
        makers.setAlignment(Qt.AlignmentFlag.AlignCenter)
        makers.setWordWrap(True)
        footer_layout.addWidget(makers)
        layout.addWidget(footer)
        return sidebar

    def _build_page_header(self) -> QFrame:
        tr = self.tr
        header = QFrame()
        header.setObjectName("PageHeader")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(32, 16, 32, 14)
        layout.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(1)
        heading.addWidget(label("Abinot Kelid", "pageEyebrow"))
        self.page_title = label(tr(PAGE_TITLES["home"]), "h1")
        heading.addWidget(self.page_title)
        layout.addLayout(heading)
        layout.addStretch(1)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.palette_button = button("Ctrl K", "outline", small=True, icon_name="i-search")
        self.palette_button.clicked.connect(self.open_palette)
        actions.addWidget(self.palette_button)
        self.account_switch_label = label(tr("حساب فعال"), "micro")
        actions.addWidget(self.account_switch_label)
        self.account_switcher = QComboBox()
        self.account_switcher.setMinimumWidth(150)
        self.account_switcher.currentIndexChanged.connect(self._account_switcher_changed)
        actions.addWidget(self.account_switcher)
        self.new_account_button = button(tr("حساب تازه"), "outline", small=True, icon_name="i-plus")
        self.new_account_button.clicked.connect(self.open_create_account)
        actions.addWidget(self.new_account_button)
        self.lock_button = button(tr("قفل حساب"), "quiet", small=True, icon_name="i-lock")
        self.lock_button.clicked.connect(lambda: self.lock_account(expire=False))
        actions.addWidget(self.lock_button)
        layout.addLayout(actions)
        return header

    def _create_pages(self) -> None:
        classes = {
            "home": DashboardPage,
            "message": MessagePage,
            "files": FilesPage,
            "decrypt": DecryptPage,
            "keys": KeysPage,
            "contacts": ContactsPage,
            "groups": GroupsPage,
            "tools": ToolsPage,
            "plugins": PluginsPage,
            "backup": BackupPage,
            "audit": AuditPage,
        }
        for page_id, page_class in classes.items():
            page = page_class(self)
            self.pages[page_id] = page
            self.workspace_stack.addWidget(page)

    def _apply_language(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.tr.is_rtl else Qt.LayoutDirection.LeftToRight)
        app.setStyleSheet(build_qss(self.tr.language))
        families = set(QFontDatabase.families())
        if self.tr.is_rtl:
            family = next((name for name in ("Vazirmatn", "Vazir", "Noto Sans Arabic", "Tahoma") if name in families), "Tahoma")
        else:
            family = next((name for name in ("Hack", "DejaVu Sans Mono", "Liberation Mono") if name in families), "monospace")
        app.setFont(QFont(family, 10))

    def _update_nav_icons(self) -> None:
        for page_id, glyph in self.nav_icons.items():
            set_prop(self.nav_captions[page_id], "active", page_id == self.current_page)
            color = TOKENS["accent"] if page_id == self.current_page else TOKENS["ink_muted"]
            glyph.setPixmap(icon(PAGE_ICONS[page_id], color, 18).pixmap(18, 18))

    def _select_page_ui(self, page_id: str) -> None:
        if page_id not in self.pages:
            page_id = "home"
        self.current_page = page_id
        page = self.pages[page_id]
        self.workspace_stack.setCurrentWidget(page)
        for name, btn in self.nav_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(name == page_id)
            btn.blockSignals(False)
        self._update_nav_icons()
        self.page_title.setText(self.tr(PAGE_TITLES.get(page_id, "کلید")))

    # -------------------------------------------------------------- state flow

    def plugin_summary(self) -> str:
        if not self.service.unlocked:
            return ""
        try:
            result = self.service.plugin_request("list", {})
            plugins = result.get("plugins", [])
            installed = sum(1 for item in plugins if item.get("installed"))
            enabled = sum(1 for item in plugins if item.get("enabled"))
            return f"{self.tr.number(installed)} {self.tr('نصب‌شده')} · {self.tr.number(enabled)} {self.tr('فعال')}"
        except Exception:
            return self.tr("نامشخص")

    def record_success(self, action: str, section: str = "system") -> None:
        self.audit.record(
            action=action, section=section,
            account_uuid=self.state.get("account_uuid"),
            account_reminder=self.state.get("active_account_reminder"),
            session_id=self.session_id,
        )
        self.last_activity = time.monotonic()

    def record_failure(self, action: str, section: str, error_class: str | None = None) -> None:
        self.audit.record(
            action=action, section=section, result="failure",
            account_uuid=self.state.get("account_uuid"),
            account_reminder=self.state.get("active_account_reminder"),
            session_id=self.session_id,
            error_class=error_class if error_class in {"VaultError", "ValueError", "TimeoutError"} else None,
        )
        self.last_activity = time.monotonic()

    def apply_state(self, state: dict[str, Any] | None = None) -> None:
        new_state = state if state is not None else self.service.state()
        previous = self.state
        previous_unlocked = bool(previous.get("unlocked"))
        previous_uuid = previous.get("account_uuid")
        self.state = new_state
        unlocked = bool(new_state.get("unlocked"))
        first_run = not unlocked and not self.settings.value("welcomeSeen", False, type=bool)
        self.sidebar.setVisible(unlocked)
        self.page_header.setVisible(not first_run)
        account_changed = previous_unlocked and (not unlocked or new_state.get("account_uuid") != previous_uuid)
        if account_changed:
            for page in self.pages.values():
                reset = getattr(page, "reset_account_state", None)
                if callable(reset):
                    reset()
        # Header account switcher
        self._updating_switcher = True
        self.account_switcher.clear()
        empty_label = self.tr("انتخاب حساب" if unlocked else "حسابی فعال نیست")
        self.account_switcher.addItem(empty_label, "")
        for account in new_state.get("accounts", []):
            self.account_switcher.addItem(account["reminder"], account["uuid"])
        if unlocked and new_state.get("account_uuid"):
            index = self.account_switcher.findData(new_state["account_uuid"])
            if index >= 0:
                self.account_switcher.setCurrentIndex(index)
        else:
            self.account_switcher.setCurrentIndex(0)
        self._updating_switcher = False
        self.lock_button.setVisible(unlocked)
        self.palette_button.setVisible(unlocked)
        if unlocked:
            self.stack.setCurrentWidget(self.workspace)
            self._current_screen = "workspace"
            self.welcome_view.update_state(new_state)
            if previous_unlocked is False or account_changed:
                self._select_page_ui("home")
            for page in self.pages.values():
                try:
                    page.refresh()
                except Exception as exc:
                    print(f"Page refresh failed: {exc}", file=sys.stderr)
        else:
            self.stack.setCurrentWidget(self.first_run if first_run else self.welcome_view)
            self._current_screen = "welcome"
            self.welcome_view.update_state(new_state)
            self.page_title.setText(self.tr(PAGE_TITLES["home"]))
            # Clear page data while locked.
            for page in self.pages.values():
                reset = getattr(page, "reset_account_state", None)
                if callable(reset):
                    reset()
                try:
                    page.refresh()
                except Exception:
                    pass
        self.last_activity = time.monotonic()

    def refresh_state(self) -> None:
        try:
            self.apply_state(self.service.state())
        except Exception as exc:
            self.toast(self.tr(str(exc)), "error")

    def _account_switcher_changed(self, index: int) -> None:
        if self._updating_switcher or index < 0:
            return
        uuid_value = self.account_switcher.itemData(index)
        if not uuid_value:
            # Restore the active selection instead of locking implicitly.
            self._updating_switcher = True
            current_uuid = self.state.get("account_uuid")
            restore_index = self.account_switcher.findData(current_uuid) if current_uuid else 0
            self.account_switcher.setCurrentIndex(max(0, restore_index))
            self._updating_switcher = False
            return
        account = next((item for item in self.state.get("accounts", []) if item["uuid"] == uuid_value), None)
        if account is None:
            return
        if self.service.unlocked and self.state.get("account_uuid") == uuid_value:
            return
        self.request_unlock(account["reminder"])

    def request_unlock(self, reminder: str) -> None:
        if self.service.unlocked and self.state.get("active_account_reminder") == reminder:
            self.apply_state(self.service.state())
            return
        def submit(password: str) -> None:
            before_uuid = self.state.get("account_uuid")
            before_reminder = self.state.get("active_account_reminder")
            before_unlocked = self.service.unlocked
            try:
                state = self.service.unlock_account(reminder, password)
            except Exception as exc:
                self.record_failure("api.accounts.unlock", "home", type(exc).__name__)
                raise
            if before_unlocked:
                self.audit.record(action="api.accounts.lock", section="home",
                                  account_uuid=before_uuid, account_reminder=before_reminder,
                                  session_id=self.session_id)
            self.apply_state(state)
            self.record_success("api.accounts.unlock", "home")
            self.go("home")
        dialog = UnlockDialog(self, reminder, submit, self.tr)
        dialog.exec()
        # Restore the switcher and screen after cancel or a failed attempt.
        self.apply_state(self.service.state())

    def open_create_account(self) -> None:
        def created(state: dict[str, Any]) -> None:
            self.record_success("api.accounts.create", "home")
            self.apply_state(state)
            self.go("home")
            reminder = state.get("active_account_reminder", "")
            self.toast(self.tr("حساب «{name}» ساخته شد.", name=reminder), "success")
        dialog = CreateAccountDialog(self, self.service, self.tr, created)
        dialog.exec()

    def open_restore_dialog(self) -> None:
        def restored(state: dict[str, Any]) -> None:
            self.record_success("api.backup.import", "backup")
            self.apply_state(state)
            self.go("home")
            self.toast(self.tr("حساب از پشتیبان بازیابی شد."), "success")
        dialog = RestoreBackupDialog(self, self.service, self.tr, restored)
        dialog.exec()

    def lock_account(self, expire: bool = False) -> None:
        if not self.service.unlocked:
            return
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not self and hasattr(modal, "reject"):
            try:
                modal.reject()
            except Exception:
                pass
        account_uuid = self.state.get("account_uuid")
        reminder = self.state.get("active_account_reminder")
        action = "api.sessions.expire" if expire else "api.accounts.lock"
        try:
            state = self.service.lock()
        except Exception as exc:
            self.toast(self.tr(str(exc)), "error")
            return
        self.audit.record(action=action, section="home", account_uuid=account_uuid,
                          account_reminder=reminder, session_id=self.session_id)
        self.apply_state(state)
        if expire:
            self.toast(self.tr("نشست به دلیل بی‌کاری قفل شد."), "warn")

    def idle_remaining(self) -> float:
        if not self.service.unlocked:
            return 0.0
        return max(0.0, self.idle_seconds - (time.monotonic() - self.last_activity))

    def _idle_tick(self) -> None:
        if self.service.unlocked and self.idle_remaining() <= 0:
            self.lock_account(expire=True)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel):
            if self.service.unlocked:
                self.last_activity = time.monotonic()
        return super().eventFilter(watched, event)

    # --------------------------------------------------------------- navigation

    def go(self, page_id: str) -> None:
        if page_id not in self.pages:
            return
        if page_id != "home" and not self.service.unlocked:
            self.toast(self.tr("ابتدا حساب را باز کنید."), "error")
            return
        self._select_page_ui(page_id)
        try:
            self.pages[page_id].refresh()
        except Exception as exc:
            self.toast(self.tr(str(exc)), "error")
        if page_id == "plugins":
            self.pages["plugins"].refresh()
        self.record_success("ui.navigate", page_id)
        self.last_activity = time.monotonic()

    def open_in_decrypt(self, armor: str, mode: str) -> None:
        page: DecryptPage = self.pages["decrypt"]  # type: ignore[assignment]
        page.armor_text.blockSignals(True)
        page.armor_text.setPlainText(armor)
        page.armor_text.blockSignals(False)
        page.selected_file = None
        page.file_path_edit.clear()
        page.clear_results()
        page.password.clear()
        self.go("decrypt")
        if mode == "password":
            page.password.focus()
        else:
            page.decrypt_button.setFocus()

    def open_palette(self) -> None:
        if not self.service.unlocked:
            return
        pages = [(page_id, icon_id, self.tr(title)) for page_id, icon_id, title, _aliases in PAGE_DEFINITIONS]
        dialog = CommandPaletteDialog(self, pages, self.tr, self.go)
        dialog.exec()

    def _open_help(self, *, tour: bool = False) -> None:
        dialog = GuideDialog(self, tour=tour)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def toggle_language(self) -> None:
        previous_page = self.current_page
        self.tr.toggle()
        try:
            self.settings.setValue("language", self.tr.language)
        except Exception:
            pass
        self._build_ui()
        self._apply_language()
        self.apply_state(self.state)
        if self.service.unlocked:
            self._select_page_ui(previous_page)
            try:
                self.pages[previous_page].refresh()
            except Exception:
                pass
        self.toast(self.tr("زبان تغییر کرد."), "info")

    def toast(self, message: str, kind: str = "success") -> None:
        if self.toast_manager is not None:
            self.toast_manager.show(message, kind)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.toast_manager is not None:
            self.toast_manager.reposition()


class QButtonGroupLike:
    """Tiny exclusive nav group without importing QButtonGroup side effects."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self.buttons: dict[str, QPushButton] = {}

    def add(self, button_widget: QPushButton, page_id: str) -> None:
        self.buttons[page_id] = button_widget

    def _exclude(self, keep: str) -> None:
        for page_id, btn in self.buttons.items():
            if page_id != keep:
                btn.setChecked(False)
