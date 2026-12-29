"""Reusable Qt widgets matching the web interface components."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kelid.text_codec import ENCODINGS

from .icons import accent_icon, icon
from .theme import TOKENS


def encoding_picker(tr) -> QComboBox:
    picker = QComboBox()
    picker.setProperty("mono", True)
    picker.setAccessibleName(tr("شیوهٔ نویسه‌گردانی"))
    for mode, name in zip(ENCODINGS, ("فارسی", "پایهٔ ۵۸ (Base58)", "پایهٔ ۶۴ (Base64)"), strict=True):
        picker.addItem(tr(name), mode)
    return picker


class LayoutButton(QPushButton):
    """Push button whose size hint follows an embedded layout (for rich buttons)."""

    def sizeHint(self) -> QSize:  # noqa: N802
        layout = self.layout()
        if layout is not None:
            hint = layout.sizeHint()
            base = super().sizeHint()
            return QSize(max(hint.width(), base.width()), max(hint.height(), base.height()))
        return super().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        layout = self.layout()
        if layout is not None:
            base = super().minimumSizeHint()
            hint = layout.minimumSize()
            return QSize(max(hint.width(), base.width()), max(hint.height(), base.height()))
        return super().minimumSizeHint()


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def set_prop(widget: QWidget, name: str, value) -> None:
    widget.setProperty(name, value)
    repolish(widget)


def label(
    text: str = "",
    role: str = "",
    *,
    wrap: bool = False,
    selectable: bool = False,
    parent: QWidget | None = None,
) -> QLabel:
    widget = QLabel(text, parent)
    if role:
        widget.setProperty("role", role)
    if wrap:
        widget.setWordWrap(True)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    return widget


def button(
    text: str = "",
    kind: str = "",
    *,
    small: bool = False,
    icon_name: str | None = None,
    header: bool = False,
    nav: bool = False,
    link: bool = False,
    parent: QWidget | None = None,
) -> QPushButton:
    widget = QPushButton(text, parent)
    if kind:
        widget.setProperty("kind", kind)
    if small:
        widget.setProperty("small", True)
    if header:
        widget.setProperty("header", True)
    if nav:
        widget.setProperty("nav", True)
    if link:
        widget.setProperty("link", True)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        if kind == "primary":
            color = "#04140a"
        elif nav:
            color = TOKENS["ink_muted"]
        else:
            color = TOKENS["ink_strong"]
        widget.setIcon(icon(icon_name, color, 16, 1.8))
        widget.setIconSize(QSize(16, 16))
    return widget


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        child = item.layout()
        if child is not None:
            clear_layout(child)


class Card(QFrame):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        output: bool = False,
        margins: tuple[int, int, int, int] = (22, 20, 22, 20),
        spacing: int = 10,
        object_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        if output:
            self.setProperty("output", True)
        if object_name:
            self.setObjectName(object_name)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)


class PanelBox(QFrame):
    def __init__(self, text: str = "", *, kind: str = "warning", parent: QWidget | None = None, wrap_label: bool = True) -> None:
        super().__init__(parent)
        self.setProperty(kind, True)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(14, 11, 14, 11)
        self.layout_.setSpacing(4)
        self.label = label(text, "warning" if kind == "warning" else "", wrap=wrap_label)
        self.layout_.addWidget(self.label)


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("divider", True)
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


def heading_row(title_widget: QWidget, right_widget: QWidget | None = None) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(10)
    row.addWidget(title_widget)
    row.addStretch(1)
    if right_widget is not None:
        row.addWidget(right_widget)
    return row


def card_heading(title: str, eyebrow: str = "", right: QWidget | None = None) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(10)
    box = QVBoxLayout()
    box.setSpacing(1)
    if eyebrow:
        box.addWidget(label(eyebrow, "eyebrow"))
    box.addWidget(label(title, "h3"))
    row.addLayout(box)
    row.addStretch(1)
    if right is not None:
        row.addWidget(right, 0, Qt.AlignmentFlag.AlignTop)
    return row


def scroll_page(parent: QWidget | None = None) -> tuple[QScrollArea, QWidget, QVBoxLayout]:
    scroll = QScrollArea(parent)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(30, 22, 30, 42)
    layout.setSpacing(18)
    scroll.setWidget(content)
    return scroll, content, layout


def check_row(text: str, *, strong: bool = False, parent: QWidget | None = None) -> tuple[QFrame, QCheckBox]:
    frame = QFrame(parent)
    frame.setProperty("row", True)
    if strong:
        frame.setProperty("warn", True)
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(12, 8, 12, 8)
    layout.setSpacing(9)
    box = QCheckBox(text)
    layout.addWidget(box)
    layout.addStretch(1)
    return frame, box


class Toast(QFrame):
    def __init__(self, parent: QWidget, text: str, kind: str = "success") -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setProperty("toastKind", kind)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(8)
        icon_name = {"success": "i-check", "error": "i-alert", "warn": "i-alert", "info": "i-info"}.get(kind, "i-info")
        color = {"success": TOKENS["accent"], "error": TOKENS["danger"], "warn": TOKENS["warning"]}.get(kind, TOKENS["info"])
        icon_label = QLabel()
        icon_label.setPixmap(icon(icon_name, color, 16).pixmap(16, 16))
        layout.addWidget(icon_label)
        self.message = QLabel(text)
        self.message.setObjectName("ToastLabel")
        self.message.setWordWrap(True)
        self.message.setMaximumWidth(520)
        layout.addWidget(self.message)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)


class ToastManager:
    def __init__(self, window: QWidget) -> None:
        self.window = window
        self.toasts: list[tuple[Toast, QTimer]] = []

    def show(self, text: str, kind: str = "success", duration: int = 3600) -> None:
        toast = Toast(self.window, text, kind)
        toast.adjustSize()
        self.toasts.append((toast, QTimer()))
        timer = self.toasts[-1][1]
        timer.setSingleShot(True)
        timer.timeout.connect(lambda t=toast: self.remove(t))
        toast.show()
        toast.raise_()
        self.reposition()
        timer.start(duration)

    def remove(self, toast: Toast) -> None:
        self.toasts = [(t, timer) for t, timer in self.toasts if t is not toast]
        toast.deleteLater()
        self.reposition()

    def reposition(self) -> None:
        if not self.window or not self.window.isVisible():
            return
        y = self.window.height() - 38
        for toast, _ in reversed(self.toasts):
            toast.adjustSize()
            width = min(toast.sizeHint().width(), 560)
            toast.resize(width, toast.sizeHint().height())
            x = (self.window.width() - toast.width()) // 2
            y -= toast.height() + 8
            toast.move(QPoint(max(0, x), max(0, y)))


def field(label_text: str, widget: QWidget, *, error: QLabel | None = None) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    layout.addWidget(label(label_text, "label"))
    layout.addWidget(widget)
    if error is not None:
        error.setProperty("role", "error")
        error.setWordWrap(True)
        error.hide()
        layout.addWidget(error)
    return layout
