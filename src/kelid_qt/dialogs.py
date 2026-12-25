"""Frameless modal dialogs mirroring the web interface dialogs."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .theme import TOKENS
from .widgets import (
    Divider,
    PanelBox,
    button,
    clear_layout,
    field,
    label,
    set_prop,
)


class FramelessDialog(QDialog):
    """Rounded dark modal card with the same chrome as web dialogs."""

    def __init__(self, parent: QWidget | None, title: str = "", *, width: int = 640) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        self.content = QFrame()
        self.content.setObjectName("ModalContent")
        self.content.setFixedWidth(width)
        self.content.setMaximumHeight(760)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(42)
        shadow.setOffset(0, 14)
        shadow.setColor(QColor(0, 0, 0, 155))
        self.content.setGraphicsEffect(shadow)
        outer.addWidget(self.content)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(24, 22, 24, 22)
        self.body.setSpacing(8)
        self.title_label: QLabel | None = None
        if title:
            self.title_label = label(title, "h2")
            self.title_label.setWordWrap(True)
            self.body.addWidget(self.title_label)

    def set_title(self, title: str) -> None:
        if self.title_label is None:
            self.title_label = label(title, "h2")
            self.title_label.setWordWrap(True)
            self.body.insertWidget(0, self.title_label)
        else:
            self.title_label.setText(title)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            geo = self.frameGeometry()
            geo.moveCenter(parent.window().frameGeometry().center())
            self.move(geo.topLeft())

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)


def action_row(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    row.addStretch(1)
    for widget in widgets:
        row.addWidget(widget)
    return row


class PasswordInput(QWidget):
    def __init__(self, placeholder: str = "", parent: QWidget | None = None, tr=None) -> None:
        super().__init__(parent)
        self.tr_fn = tr
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        if placeholder:
            self.edit.setPlaceholderText(placeholder)
        self.toggle = button(tr("نمایش") if tr else "نمایش", "quiet", small=True)
        self.toggle.setCheckable(True)
        self.toggle.setFixedWidth(64)
        self.toggle.toggled.connect(self._toggle)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.toggle)

    def _toggle(self, checked: bool) -> None:
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)
        self.toggle.setText(self.tr_fn("پنهان") if self.tr_fn and checked else self.tr_fn("نمایش") if self.tr_fn else ("Hide" if checked else "Show"))

    def text(self) -> str:
        return self.edit.text()

    def setText(self, value: str) -> None:
        self.edit.setText(value)

    def clear(self) -> None:
        self.edit.clear()

    def focus(self) -> None:
        self.edit.setFocus()


class ConfirmDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, title: str, copy: str) -> None:
        super().__init__(parent, title, width=440)
        body_label = label(copy, "muted", wrap=True)
        self.body.addWidget(body_label)
        self.body.addSpacing(12)
        self.cancel_button = button("انصراف", "quiet")
        self.yes_button = button("تأیید", "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.yes_button.clicked.connect(self.accept)
        self.body.addLayout(action_row(self.cancel_button, self.yes_button))
        self.yes_button.setDefault(True)


class UnlockDialog(FramelessDialog):
    def __init__(
        self,
        parent: QWidget | None,
        reminder: str,
        submit: Callable[[str], Any],
        tr: Callable[..., str],
    ) -> None:
        super().__init__(parent, tr("ورود به حساب"), width=440)
        self.submit_callback = submit
        self.tr_fn = tr
        self.body.addWidget(label(tr("حساب «{name}»", name=reminder), "muted"))
        self.password = PasswordInput(tr=tr)
        self.password.edit.setPlaceholderText(tr("گذرواژه"))
        self.password.edit.returnPressed.connect(self._submit)
        self.body.addLayout(field(tr("گذرواژه"), self.password))
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.submit_button = button(tr("ورود به حساب"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.submit_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.submit_button))
        self.submit_button.setDefault(True)

    def _submit(self) -> None:
        try:
            self.submit_callback(self.password.text())
        except Exception as exc:  # domain error is shown inline like web
            self.error.setText(self.tr_fn(str(exc)))
            self.error.show()
            self.password.clear()
            self.password.focus()
            return
        self.accept()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.password.focus()


class CreateAccountDialog(FramelessDialog):
    def __init__(
        self,
        parent: QWidget | None,
        service,
        tr: Callable[..., str],
        on_created: Callable[[dict[str, Any]], Any],
    ) -> None:
        super().__init__(parent, "", width=640)
        self.service = service
        self.tr_fn = tr
        self.on_created = on_created
        self.step = 1
        self.set_title(tr("ساخت حساب"))
        top = QHBoxLayout()
        top.addWidget(label(tr("راه‌اندازی حساب"), "tagGreen"))
        top.addStretch(1)
        self.step_label = label("", "micro")
        top.addWidget(self.step_label)
        self.body.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.body.addWidget(self.progress)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self._build_step1()
        self._build_step2()
        self._build_step3()
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.back_button = button(tr("بازگشت"), "outline")
        self.next_button = button(tr("ادامه"), "primary")
        self.create_button = button(tr("تولید کلیدها و ساخت حساب"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.back_button.clicked.connect(lambda: self._go(self.step - 1))
        self.next_button.clicked.connect(self._next)
        self.create_button.clicked.connect(self._create)
        right = QHBoxLayout()
        right.setSpacing(8)
        right.addWidget(self.back_button)
        right.addWidget(self.next_button)
        right.addWidget(self.create_button)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 12, 0, 0)
        actions.addWidget(self.cancel_button)
        actions.addStretch(1)
        actions.addLayout(right)
        self.body.addLayout(actions)
        self._go(1)

    def _build_step1(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(label(self.tr_fn("انتخاب نام حساب"), "h2"))
        layout.addWidget(label(self.tr_fn("برای پیدا کردن حساب، یک واژه مثل «باران» انتخاب کنید."), "muted", wrap=True))
        self.reminder = QLineEdit()
        self.reminder.setMaxLength(40)
        suggest = button(self.tr_fn("واژهٔ تصادفی"), "outline", small=True)
        suggest.clicked.connect(self._suggest)
        row = QHBoxLayout()
        row.addWidget(self.reminder, 1)
        row.addWidget(suggest)
        layout.addWidget(label(self.tr_fn("نام یادآور"), "label"))
        layout.addLayout(row)
        self.description = QPlainTextEdit()
        self.description.setFixedHeight(64)
        self.description.setPlaceholderText(self.tr_fn("از توضیح‌های غیرمرتبط با کاربرد واقعی استفاده کنید."))
        layout.addWidget(label(self.tr_fn("توضیحات یادآور (اختیاری)"), "label"))
        layout.addWidget(self.description)
        layout.addWidget(PanelBox(
            self.tr_fn("برنامه‌های دیگر ممکن است این نام را ببینند. از نام واقعی یا واژه‌ای که کاربرد حساب را مشخص می‌کند استفاده نکنید."),
            kind="warning",
        ))
        guide_frame, self.guide_check = self._check_row(self.tr_fn("راهنمای نام‌گذاری را خواندم و نام غیرتوصیفی انتخاب کردم."), strong=True)
        layout.addWidget(guide_frame)
        layout.addStretch(1)
        self.stack.addWidget(page)
        self._suggest()

    def _build_step2(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(label(self.tr_fn("انتخاب گذرواژه"), "h2"))
        layout.addWidget(label(self.tr_fn("این گذرواژه کلید رمزنگاری خزانه را می‌سازد. خود گذرواژه ذخیره نمی‌شود."), "muted", wrap=True))
        self.password = PasswordInput(tr=self.tr_fn)
        self.password.edit.textChanged.connect(self._password_feedback)
        self.password_confirm = PasswordInput(tr=self.tr_fn)
        layout.addLayout(field(self.tr_fn("گذرواژه"), self.password))
        self.strength = QProgressBar()
        self.strength.setRange(0, 100)
        self.strength.setTextVisible(False)
        self.strength.setFixedHeight(6)
        layout.addWidget(self.strength)
        self.strength_text = label(self.tr_fn("حداقل ۱۲ نویسه"), "micro")
        layout.addWidget(self.strength_text)
        layout.addLayout(field(self.tr_fn("تکرار گذرواژه"), self.password_confirm))
        layout.addWidget(PanelBox(
            self.tr_fn("فقط فهرست محلی گذرواژه‌های رایج بررسی می‌شود. از یک گذرواژهٔ تازه و منحصربه‌فرد استفاده کنید."),
            kind="warning",
        ))
        remembered_frame, self.remembered_check = self._check_row(self.tr_fn("گذرواژه را حفظ کرده‌ام و نسخهٔ پشتیبان امنی از آن دارم."), strong=True)
        layout.addWidget(remembered_frame)
        layout.addStretch(1)
        self.stack.addWidget(page)

    def _build_step3(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(label(self.tr_fn("تأیید و ساخت حساب"), "h2"))
        layout.addWidget(label(self.tr_fn("در این مرحله یک جفت کلید RSA-3072 برای رمزنگاری و یک جفت Ed25519 برای امضای دیجیتال روی همین دستگاه تولید می‌شود."), "muted", wrap=True))
        summary = QFrame()
        summary.setProperty("surface3", True)
        summary_layout = QFormLayout(summary)
        summary_layout.setContentsMargins(14, 12, 14, 12)
        self.summary_reminder = label("—", "strong")
        summary_layout.addRow(label(self.tr_fn("نام یادآور"), "micro"), self.summary_reminder)
        summary_layout.addRow(label(self.tr_fn("خزانه"), "micro"), label(self.tr_fn("رمزنگاری‌شده با Argon2id + AES-256-GCM"), "strong"))
        summary_layout.addRow(label(self.tr_fn("کلیدها"), "micro"), label("RSA-3072 + Ed25519", "mono"))
        summary_layout.addRow(label(self.tr_fn("محل تولید"), "micro"), label(self.tr_fn("همین دستگاه؛ بدون ارسال به شبکه"), "muted"))
        layout.addWidget(summary)
        layout.addWidget(PanelBox(
            self.tr_fn("از پرونده‌های خزانه محافظت کنید. اگر هم دستگاه و هم گذرواژه را از دست بدهید و نسخهٔ پشتیبان نداشته باشید، بازیابی کلیدها ممکن نیست."),
            kind="warning",
        ))
        layout.addStretch(1)
        self.stack.addWidget(page)

    @staticmethod
    def _check_row(text: str, *, strong: bool = False) -> tuple[QFrame, QCheckBox]:
        frame = QFrame()
        frame.setProperty("row", True)
        if strong:
            frame.setProperty("warn", True)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 8, 12, 8)
        box = QCheckBox(text)
        layout.addWidget(box)
        layout.addStretch(1)
        return frame, box

    def _suggest(self) -> None:
        try:
            self.reminder.setText(self.service.reminder_suggestion())
        except Exception:
            pass

    def _password_feedback(self, value: str) -> None:
        try:
            feedback = self.service.password_check(value)
        except Exception:
            return
        score = int(feedback.get("score", 0)) if isinstance(feedback, dict) else 0
        strength = max(0, min(100, score * 20))
        self.strength.setValue(strength)
        if not value:
            self.strength_text.setText(self.tr_fn("حداقل ۱۲ نویسه"))
            return
        feedback_label = feedback.get("label") if isinstance(feedback, dict) else None
        if feedback_label:
            self.strength_text.setText(self.tr_fn(str(feedback_label)))

    def _go(self, step: int) -> None:
        self.step = max(1, min(3, step))
        self.error.hide()
        self.stack.setCurrentIndex(self.step - 1)
        self.step_label.setText(self.tr_fn("گام {step} از ۳", step=self.tr_fn.number(self.step)))
        self.progress.setValue(int(self.step * 100 / 3))
        self.back_button.setVisible(self.step > 1)
        self.next_button.setVisible(self.step < 3)
        self.create_button.setVisible(self.step == 3)
        if self.step == 3:
            self.summary_reminder.setText(self.reminder.text().strip() or "—")

    def _next(self) -> None:
        self.error.hide()
        if self.step == 1:
            if not self.reminder.text().strip():
                self._fail(self.tr_fn("نام یادآور را وارد کنید."))
                return
            if not self.guide_check.isChecked():
                self._fail(self.tr_fn("برای ادامه باید مطالعهٔ راهنمای نام یادآور را تأیید کنید."))
                return
            self._go(2)
        elif self.step == 2:
            if len(self.password.text()) < 12:
                self._fail(self.tr_fn("گذرواژه باید دست‌کم ۱۲ نویسه باشد."))
                return
            if self.password.text() != self.password_confirm.text():
                self._fail(self.tr_fn("دو گذرواژه یکسان نیستند."))
                return
            if not self.remembered_check.isChecked():
                self._fail(self.tr_fn("برای ادامه باید تأیید کنید که گذرواژه را به خاطر سپرده‌اید."))
                return
            self._go(3)

    def _fail(self, message: str) -> None:
        self.error.setText(message)
        self.error.show()

    def _create(self) -> None:
        self.error.hide()
        try:
            state = self.service.create_account(
                self.reminder.text().strip(),
                self.description.toPlainText(),
                self.password.text(),
                self.password_confirm.text(),
                True,
                True,
            )
        except Exception as exc:
            self._fail(self.tr_fn(str(exc)))
            return
        self.on_created(state)
        self.accept()


class RestoreBackupDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, service, tr: Callable[..., str], on_restored: Callable[[dict[str, Any]], Any]) -> None:
        super().__init__(parent, tr("بازیابی از پشتیبان"), width=480)
        self.service = service
        self.tr_fn = tr
        self.on_restored = on_restored
        self.body.addWidget(label(tr("برای حساب بازیابی‌شده یک نام و گذرواژهٔ تازه انتخاب کنید. حساب‌های فعلی حفظ می‌شوند."), "muted", wrap=True))
        self.file_path = QLineEdit()
        self.file_path.setReadOnly(True)
        choose = button(tr("انتخاب فایل"), "outline", small=True)
        choose.clicked.connect(self._choose)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_path, 1)
        file_row.addWidget(choose)
        self.body.addWidget(label(tr("فایل .kelid یا نسخهٔ پشتیبان قدیمی"), "label"))
        self.body.addLayout(file_row)
        self.backup_password = PasswordInput(tr=tr)
        self.body.addLayout(field(tr("گذرواژهٔ پشتیبان"), self.backup_password))
        self.new_reminder = QLineEdit()
        self.new_reminder.setPlaceholderText(tr("واژهٔ غیرتوصیفی تازه"))
        self.body.addLayout(field(tr("نام یادآور در این دستگاه"), self.new_reminder))
        self.new_password = PasswordInput(tr=tr)
        self.body.addLayout(field(tr("گذرواژهٔ تازهٔ خزانه"), self.new_password))
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.submit_button = button(tr("بازیابی حساب"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.submit_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.submit_button))

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.tr_fn("انتخاب فایل"), "", "Kelid (*.kelid *.kbackup);;All files (*)")
        if path:
            self.file_path.setText(path)

    def _submit(self) -> None:
        self.error.hide()
        if not self.file_path.text():
            self.error.setText(self.tr_fn("فایل پشتیبان را انتخاب کنید.")); self.error.show(); return
        if not self.backup_password.text():
            self.error.setText(self.tr_fn("گذرواژهٔ پشتیبان را وارد کنید.")); self.error.show(); return
        if not self.new_reminder.text().strip():
            self.error.setText(self.tr_fn("نام تازه‌ای برای حساب وارد کنید.")); self.error.show(); return
        if not self.new_password.text():
            self.error.setText(self.tr_fn("گذرواژهٔ تازه را وارد کنید.")); self.error.show(); return
        try:
            raw = Path(self.file_path.text()).read_bytes()
            state = self.service.import_backup(raw, self.backup_password.text(), self.new_reminder.text().strip(), self.new_password.text())
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc))); self.error.show(); return
        self.on_restored(state)
        self.accept()


class ExportConfirmDialog(FramelessDialog):
    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        target: str,
        tr: Callable[..., str],
        submit: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent, title, width=480)
        self.tr_fn = tr
        self.submit_callback = submit
        self.body.addWidget(label(target, "muted", wrap=True))
        self.account_password = PasswordInput(tr=tr)
        self.body.addLayout(field(tr("گذرواژهٔ فعلی حساب"), self.account_password))
        self.file_password = PasswordInput(tr("حداقل ۱۲ نویسه"), tr=tr)
        self.body.addLayout(field(tr("گذرواژهٔ فایل خروجی"), self.file_password))
        self.body.addWidget(label(tr("برای فایل گذرواژه‌ای جدا انتخاب کنید. هنگام بازیابی به آن نیاز دارید."), "micro", wrap=True))
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.submit_button = button(tr("تأیید و ذخیره"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.submit_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.submit_button))

    def _submit(self) -> None:
        self.error.hide()
        try:
            self.submit_callback(self.account_password.text(), self.file_password.text())
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc)))
            self.error.show()
            return
        self.accept()


class RenameKeysetDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, tr: Callable[..., str], reminder: str, description: str, submit: Callable[[str, str], None]) -> None:
        super().__init__(parent, tr("ویرایش نام دسته‌کلید"), width=440)
        self.tr_fn = tr
        self.submit_callback = submit
        self.reminder = QLineEdit(reminder)
        self.reminder.setMaxLength(40)
        self.description = QPlainTextEdit(description)
        self.description.setFixedHeight(84)
        self.body.addLayout(field(tr("نام یادآور"), self.reminder))
        self.body.addLayout(field(tr("توضیحات خصوصی"), self.description))
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.submit_button = button(tr("ذخیره"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.submit_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.submit_button))

    def _submit(self) -> None:
        self.error.hide()
        try:
            self.submit_callback(self.reminder.text().strip(), self.description.toPlainText())
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc)))
            self.error.show()
            return
        self.accept()


class PluginConsentDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, plugin: dict[str, Any], capabilities: dict[str, Any], tr: Callable[..., str], submit: Callable[[str], None]) -> None:
        super().__init__(parent, tr("انتخاب مجوزهای افزونه"), width=560)
        self.tr_fn = tr
        self.plugin = plugin
        self.submit_callback = submit
        self.body.addWidget(label(plugin.get("name", plugin.get("id", "")), "strong"))
        self.body.addWidget(label(plugin.get("id", ""), "mono", selectable=True))
        self.body.addWidget(label(tr("نسخهٔ {n}", n=tr.number(plugin.get("version", 1))), "muted"))
        description = plugin.get("description") or tr("گام‌های این افزونه روی ورودی انتخابی شما اجرا می‌شوند.")
        self.body.addWidget(label(description, "micro", wrap=True))
        self.body.addWidget(PanelBox(tr("فقط ورودی انتخابی شما پردازش می‌شود. با غیرفعال‌سازی یا تغییر نسخه، مجوزها لغو می‌شوند."), kind="warning"))
        self.boxes: dict[str, QCheckBox] = {}
        permissions = capabilities.get("permissions", {})
        for operation in plugin.get("operations", []):
            spec = permissions.get(operation)
            if not spec:
                continue
            box = QCheckBox(tr(spec.get("label", spec.get("id", operation))))
            box.toggled.connect(self._sync)
            self.boxes[spec["id"]] = box
            self.body.addWidget(box)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.accept_button = button(tr("اجازه و فعال‌سازی"), "primary")
        self.accept_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.reject)
        self.accept_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.accept_button))

    def _sync(self) -> None:
        self.accept_button.setEnabled(any(box.isChecked() for box in self.boxes.values()))

    def _submit(self) -> None:
        grant = ",".join(scope for scope, box in self.boxes.items() if box.isChecked())
        if not grant:
            self.error.setText(self.tr_fn("دست‌کم یک مجوز انتخاب کنید.")); self.error.show(); return
        try:
            self.submit_callback(grant)
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc))); self.error.show(); return
        self.accept()


class PluginPreviewDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, manifest: dict[str, Any], installed_version: int | None, steps: dict[str, str], tr: Callable[..., str], submit: Callable[[], None]) -> None:
        super().__init__(parent, tr("بررسی افزونه"), width=440)
        self.tr_fn = tr
        self.submit_callback = submit
        self.body.addWidget(label(manifest.get("name", ""), "strong"))
        self.body.addWidget(label(manifest.get("id", ""), "mono", selectable=True))
        label_version = tr.number(manifest.get("version", 1))
        if installed_version is not None:
            label_version = f"{tr.number(installed_version)} ← {label_version}"
        self.body.addWidget(label(tr("نسخهٔ {v}", v=label_version), "muted"))
        steps_box = QVBoxLayout()
        steps_box.setSpacing(5)
        for index, step in enumerate(manifest.get("steps", []), 1):
            steps_box.addWidget(label(f"{tr.number(index)}. {tr(steps.get(step, step))}", "muted"))
        self.body.addLayout(steps_box)
        self.body.addWidget(PanelBox(tr("این تعریف شخصی است و ناشر آن تأیید نشده است. پس از نصب یا به‌روزرسانی، افزونه غیرفعال می‌ماند."), kind="warning"))
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("بازگشت"), "quiet")
        action = tr("نصب") if installed_version is None else tr("به‌روزرسانی")
        self.accept_button = button(action, "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.accept_button.clicked.connect(self._submit)
        self.body.addLayout(action_row(self.cancel_button, self.accept_button))

    def _submit(self) -> None:
        try:
            self.submit_callback()
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc))); self.error.show(); return
        self.accept()


class PluginEditorDialog(FramelessDialog):
    def __init__(
        self,
        parent: QWidget | None,
        service,
        capabilities: dict[str, Any],
        tr: Callable[..., str],
        existing: dict[str, Any] | None = None,
        on_preview: Callable[[str, dict[str, Any]], Any] | None = None,
    ) -> None:
        super().__init__(parent, tr("ویرایش افزونه") if existing else tr("ساخت افزونه"), width=640)
        self.service = service
        self.capabilities = capabilities
        self.tr_fn = tr
        self.existing = existing
        self.on_preview = on_preview
        self.draft = {
            "version": (int(existing.get("version", 0)) + 1) if existing else 1,
            "steps": list(existing.get("steps", ["trim"])) if existing else ["trim"],
        }
        self.name = QLineEdit(existing.get("name", "") if existing else "")
        self.name.setMaxLength(64)
        self.name.setPlaceholderText(tr("مثلاً ویرایش فارسی"))
        self.body.addLayout(field(tr("نام نمایشی"), self.name))
        slug = QLineEdit(existing.get("id", "").removeprefix("local.") if existing else "")
        slug.setMaxLength(48)
        slug.setPlaceholderText("persian-tools")
        slug.setEnabled(not existing)
        slug.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        prefix = QLabel("local.")
        prefix.setProperty("role", "mono")
        slug_row = QHBoxLayout()
        slug_row.addWidget(prefix)
        slug_row.addWidget(slug, 1)
        self.slug = slug
        self.body.addWidget(label(tr("شناسهٔ کوتاه انگلیسی"), "label"))
        self.body.addLayout(slug_row)
        add_button = button(tr("+ افزودن گام"), "outline", small=True)
        add_button.clicked.connect(self._add_step)
        self.add_button = add_button
        header = QHBoxLayout()
        header.addWidget(label(tr("ترتیب اجرا"), "strong"))
        header.addStretch(1)
        header.addWidget(add_button)
        self.body.addLayout(header)
        self.steps_host = QWidget()
        self.steps_layout = QVBoxLayout(self.steps_host)
        self.steps_layout.setContentsMargins(0, 0, 0, 0)
        self.steps_layout.setSpacing(6)
        self.body.addWidget(self.steps_host)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.cancel_button = button(tr("انصراف"), "quiet")
        self.preview_button = button(tr("پیش‌نمایش"), "primary")
        self.cancel_button.clicked.connect(self.reject)
        self.preview_button.clicked.connect(self._preview)
        self.body.addLayout(action_row(self.cancel_button, self.preview_button))
        self._render_steps()

    def _render_steps(self) -> None:
        clear_layout(self.steps_layout)
        step_labels = self.capabilities.get("steps", {})
        for index, value in enumerate(self.draft["steps"]):
            row = QFrame()
            row.setProperty("row", True)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(10, 8, 10, 8)
            combo = QComboBox()
            for key, caption in step_labels.items():
                combo.addItem(self.tr_fn(caption), key)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.currentIndexChanged.connect(lambda _i, combo=combo, index=index: self._set_step(index, combo.currentData()))
            layout.addWidget(combo, 1)
            for symbol, offset, title in (("↑", -1, "بالا"), ("↓", 1, "پایین"), ("×", 0, "حذف")):
                btn = button(symbol, "outline", small=True)
                btn.setFixedWidth(34)
                target = index + offset
                btn.setEnabled(
                    (target >= 0 and target < len(self.draft["steps"])) if offset else len(self.draft["steps"]) > 1
                )
                btn.clicked.connect(lambda _checked=False, index=index, offset=offset: self._move_step(index, offset))
                btn.setToolTip(self.tr_fn(title))
                layout.addWidget(btn)
            self.steps_layout.addWidget(row)
        self.add_button.setEnabled(len(self.draft["steps"]) < int(self.capabilities.get("limits", {}).get("steps", 8)))

    def _set_step(self, index: int, value: str) -> None:
        if 0 <= index < len(self.draft["steps"]):
            self.draft["steps"][index] = value

    def _move_step(self, index: int, offset: int) -> None:
        steps = self.draft["steps"]
        if offset == 0:
            if len(steps) > 1:
                steps.pop(index)
        else:
            target = index + offset
            if 0 <= target < len(steps):
                steps.insert(target, steps.pop(index))
        self._render_steps()

    def _add_step(self) -> None:
        steps = self.draft["steps"]
        if len(steps) >= int(self.capabilities.get("limits", {}).get("steps", 8)):
            return
        keys = list(self.capabilities.get("steps", {}).keys())
        chosen = next((key for key in keys if key not in steps), keys[0] if keys else "trim")
        steps.append(chosen)
        self._render_steps()

    def _preview(self) -> None:
        self.error.hide()
        manifest = {
            "schema": int(self.capabilities.get("schema", 1)),
            "id": "local." + self.slug.text().strip(),
            "name": self.name.text().strip(),
            "version": self.draft["version"],
            "steps": list(self.draft["steps"]),
        }
        try:
            raw = self._to_manifest(manifest)
            preview = self.service.plugin_request("preview", {"manifest": raw})
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc)))
            self.error.show()
            return
        if self.on_preview is not None:
            self.on_preview(raw, preview)
            self.accept()

    @staticmethod
    def _to_manifest(manifest: dict[str, Any]) -> str:
        import json
        return json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class PluginRunnerDialog(FramelessDialog):
    def __init__(
        self,
        parent: QWidget | None,
        plugin: dict[str, Any],
        capabilities: dict[str, Any],
        tr: Callable[..., str],
        run_callback: Callable[[str, dict[str, Any]], dict[str, Any]],
    ) -> None:
        super().__init__(parent, plugin.get("name", ""), width=640)
        self.tr_fn = tr
        self.plugin = plugin
        self.capabilities = capabilities
        self.run_callback = run_callback
        self.last_result: dict[str, Any] | None = None
        self.description = label(plugin.get("description", ""), "micro", wrap=True)
        self.body.addWidget(self.description)
        self.operation = QComboBox()
        self.operation_labels = {"encode": "کدگذاری", "decode": "بازگردانی", "inspect": "بررسی", "apply": "تبدیل", "count": "شمارش"}
        permitted = [op for op in plugin.get("operations", []) if self._granted(plugin, op)]
        for op in permitted:
            self.operation.addItem(tr(self.operation_labels.get(op, op)), op)
        self.operation.setVisible(len(permitted) > 1)
        self.operation.currentIndexChanged.connect(self._update_inputs)
        self.body.addWidget(self.operation)
        self.input_label = label("", "label")
        self.file_path = QLineEdit()
        self.file_path.setReadOnly(True)
        self.choose_file = button(tr("انتخاب فایل"), "outline", small=True)
        self.choose_file.clicked.connect(self._choose_file)
        self.file_row_widget = QWidget()
        file_row = QHBoxLayout(self.file_row_widget)
        file_row.setContentsMargins(0, 0, 0, 0)
        file_row.addWidget(self.file_path, 1)
        file_row.addWidget(self.choose_file)
        self.text_input = QPlainTextEdit()
        self.text_input.setFixedHeight(130)
        self.text_input.textChanged.connect(self._clear_result)
        self.body.addWidget(self.input_label)
        self.body.addWidget(self.file_row_widget)
        self.body.addWidget(self.text_input)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.close_button = button(tr("بستن"), "quiet")
        self.run_button = button(tr("اجرا"), "primary")
        self.close_button.clicked.connect(self.reject)
        self.run_button.clicked.connect(self._run)
        self.body.addLayout(action_row(self.close_button, self.run_button))
        self.result_box = QFrame()
        self.result_box.setProperty("surface3", True)
        result_layout = QVBoxLayout(self.result_box)
        result_layout.setContentsMargins(12, 10, 12, 10)
        result_header = QHBoxLayout()
        result_header.addWidget(label(tr("نتیجه"), "label"))
        result_header.addStretch(1)
        self.copy_result = button(tr("کپی"), "outline", small=True)
        self.copy_result.clicked.connect(self._copy)
        self.reuse_result = button(tr("آماده‌سازی برای بازگردانی"), "outline", small=True)
        self.reuse_result.clicked.connect(self._reuse)
        result_header.addWidget(self.copy_result)
        result_header.addWidget(self.reuse_result)
        result_layout.addLayout(result_header)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFixedHeight(100)
        result_layout.addWidget(self.output)
        self.copy_status = label("", "micro")
        result_layout.addWidget(self.copy_status)
        self.body.addWidget(self.result_box)
        self.result_box.hide()
        self._update_inputs()

    @staticmethod
    def _granted(plugin: dict[str, Any], operation: str) -> bool:
        permission = {"encode": "text.encode", "decode": "text.decode", "apply": "text.apply", "inspect": "file.inspect", "count": "text.count"}.get(operation, operation)
        return permission in plugin.get("grants", [])

    def _update_inputs(self) -> None:
        operation = self.operation.currentData() or "apply"
        inspect = operation == "inspect"
        limits = self.capabilities.get("limits", {})
        limit = int(limits.get("binary", 0) if inspect else limits.get("encoded", 0) if operation == "decode" else limits.get("text", 0))
        noun = self.tr_fn("فایل") if inspect else self.tr_fn("متن")
        self.input_label.setText(f"{noun} · {self.tr_fn('حداکثر {v} بایت', v=self.tr_fn.number(limit))}")
        self.file_row_widget.setVisible(inspect)
        self.text_input.setVisible(not inspect)
        self._clear_result()

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.tr_fn("انتخاب فایل"))
        if path:
            self.file_path.setText(path)
            self._clear_result()

    def _clear_result(self) -> None:
        self.last_result = None
        self.result_box.hide()
        self.output.clear()
        self.copy_status.clear()
        self.error.hide()

    def _run(self) -> None:
        self.error.hide()
        operation = self.operation.currentData() or "apply"
        body: dict[str, Any] = {"id": self.plugin["id"], "operation": operation}
        limits = self.capabilities.get("limits", {})
        try:
            if operation == "inspect":
                if not self.file_path.text():
                    raise ValueError(self.tr_fn("یک فایل انتخاب کنید."))
                raw = Path(self.file_path.text()).read_bytes()
                if len(raw) > int(limits.get("binary", 0)):
                    raise ValueError(self.tr_fn("حجم فایل از سقف افزونه بیشتر است."))
                import base64
                body["data"] = base64.b64encode(raw).decode("ascii")
            else:
                body["text"] = self.text_input.toPlainText()
                limit_key = "encoded" if operation == "decode" else "text"
                if len(body["text"].encode("utf-8")) > int(limits.get(limit_key, 0)):
                    raise ValueError(self.tr_fn("متن از سقف این عملیات بلندتر است."))
            result = self.run_callback("run", body)
        except Exception as exc:
            self.error.setText(self.tr_fn(str(exc)))
            self.error.show()
            return
        self.last_result = result
        self.output.setPlainText(self._format_result(result))
        self.reuse_result.setVisible(
            self.plugin.get("id") == "persian-encoder" and len([op for op in self.plugin.get("operations", []) if self._granted(self.plugin, op)]) == 2
        )
        self.reuse_result.setText(self.tr_fn("آماده‌سازی برای بازگردانی") if operation == "encode" else self.tr_fn("آماده‌سازی برای کدگذاری"))
        self.result_box.show()

    def _format_result(self, result: dict[str, Any]) -> str:
        if "text" in result:
            return str(result["text"])
        if "sha256" in result:
            return f"{self.tr_fn.number(result.get('size', 0))} {self.tr_fn('بایت')}\n{result['sha256']}"
        units = {"characters": "نویسه", "words": "واژه", "lines": "سطر", "bytes": "بایت"}
        return "\n".join(f"{self.tr_fn.number(result.get(field, 0))} {self.tr_fn(caption)}" for field, caption in units.items())

    def _copy(self) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.output.toPlainText())
        self.copy_status.setText(self.tr_fn("نتیجه کپی شد."))

    def _reuse(self) -> None:
        if not self.output.toPlainText():
            return
        self.text_input.setPlainText(self.output.toPlainText())
        index = self.operation.findData("decode" if self.operation.currentData() == "encode" else "encode")
        if index >= 0:
            self.operation.setCurrentIndex(index)
        self.result_box.hide()


class CommandPaletteDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None, pages: list[tuple[str, str, str]], tr: Callable[..., str], on_select: Callable[[str], None]) -> None:
        super().__init__(parent, "", width=560)
        self.tr_fn = tr
        self.pages = pages
        self.on_select = on_select
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.addWidget(label(tr("کلید"), "eyebrow"))
        titles.addWidget(label(tr("رفتن به بخش‌ها"), "h2"))
        header.addLayout(titles)
        header.addStretch(1)
        close = button("×", "quiet")
        close.setFixedWidth(32)
        close.clicked.connect(self.reject)
        header.addWidget(close)
        self.body.addLayout(header)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("مثلاً: فایل، پیام یا پشتیبان"))
        self.search.textChanged.connect(self._render)
        self.search.returnPressed.connect(self._activate_current)
        self.body.addWidget(label(tr("نام بخش یا کار را بنویس"), "label"))
        self.body.addWidget(self.search)
        self.count_label = label("", "micro")
        self.body.addWidget(self.count_label)
        self.results = QListWidget()
        self.results.setStyleSheet("QListWidget { background: transparent; border: none; } QListWidget::item { padding: 8px 10px; border-radius: 6px; color: #c7cecc; } QListWidget::item:selected { background: rgba(57, 255, 136, 0.10); color: #f1f5f3; }")
        self.results.setFixedHeight(280)
        self.results.itemActivated.connect(lambda _item: self._activate_current())
        self.body.addWidget(self.results)
        self.body.addWidget(label("↑ ↓ جابه‌جایی · Enter بازکردن · Esc بستن", "micro"))
        self._render()
        self.search.setFocus()

    def _render(self) -> None:
        query = self.search.text().strip().casefold()
        self.results.clear()
        visible = []
        for page_id, icon_name, title in self.pages:
            if not query or query in title.casefold() or query in page_id.casefold():
                visible.append((page_id, icon_name, title))
                item = QListWidgetItem(icon(icon_name, TOKENS["accent"], 16), self.tr_fn(title))
                item.setData(Qt.ItemDataRole.UserRole, page_id)
                self.results.addItem(item)
        if visible:
            self.results.setCurrentRow(0)
        self.count_label.setText(self.tr_fn("بخش پیدا شد.") if visible else self.tr_fn("بخشی با این نام پیدا نشد."))
        self.count_label.setText(
            self.tr_fn("{n} بخش پیدا شد.", n=self.tr_fn.number(len(visible))) if visible else self.tr_fn("بخشی با این نام پیدا نشد.")
        )

    def _activate_current(self) -> None:
        item = self.results.currentItem()
        if item is None:
            return
        page_id = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        self.on_select(page_id)
