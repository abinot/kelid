"""First-run language choice and native reader for the shared Markdown guides."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QHBoxLayout, QTextBrowser, QVBoxLayout, QWidget

from .dialogs import FramelessDialog
from .widgets import Card, button, label


class FirstRun(QWidget):
    def __init__(self, ctx) -> None:
        super().__init__()
        self.ctx = ctx
        layout = QVBoxLayout(self)
        card = Card(margins=(42, 36, 42, 36), spacing=18)
        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)
        for text, role in (("به سامانه کلید ابینوت خوش آمدید", "h1"),
                           ("Welcome to Abinot Kelid", "h2"), ("زبان / Language", "muted")):
            heading = label(text, role)
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.body.addWidget(heading)
        languages = QHBoxLayout()
        for code, name in (("fa", "فارسی"), ("en", "English (United States)")):
            choice = button(name, "primary" if code == ctx.tr.language else "outline")
            choice.setCheckable(True)
            choice.setChecked(code == ctx.tr.language)
            choice.clicked.connect(lambda _, lang=code: self.select(lang))
            languages.addWidget(choice, 1)
        card.body.addLayout(languages)
        self.tour = button(ctx.tr("راهنمای گام‌به‌گام"), "outline", icon_name="i-help")
        self.tour.clicked.connect(lambda: self.finish(True))
        card.body.addWidget(self.tour)
        self.skip = button(ctx.tr("رفتن به برنامه"), "quiet")
        self.skip.clicked.connect(lambda: self.finish(False))
        card.body.addWidget(self.skip)

    def select(self, language: str) -> None:
        if self.ctx.tr.language != language:
            self.ctx.toggle_language()
        else:
            self.sender().setChecked(True)

    def finish(self, tour: bool) -> None:
        self.ctx.settings.setValue("language", self.ctx.tr.language)
        self.ctx.settings.setValue("welcomeSeen", True)
        self.ctx.apply_state(self.ctx.state)
        if tour:
            self.ctx._open_help(tour=True)


class GuideDialog(FramelessDialog):
    def __init__(self, ctx, *, tour: bool = False) -> None:
        super().__init__(ctx, ctx.tr("راهنما"), width=740)
        self.translate = ctx.tr
        root = Path(__file__).resolve().parents[1] / "kelid" / "web" / "help"
        if not ctx.tr.is_rtl:
            root /= "en"
        self.guides = {p.name: p.read_text(encoding="utf-8") for p in root.glob("*.md")}
        self.steps = self.guides["start.md"].split("\n## ")[1:]
        self.reader = QTextBrowser()
        self.reader.setOpenLinks(False)
        self.reader.setOpenExternalLinks(False)
        self.reader.anchorClicked.connect(lambda url: self.show_topic(url.toString()))
        self.body.addWidget(self.reader)
        actions = QHBoxLayout()
        self.contents = button(ctx.tr("همهٔ راهنما"), "outline")
        self.contents.clicked.connect(lambda: self.show_topic("start.md"))
        self.previous = button(ctx.tr("گام پیشین"), "outline")
        self.previous.clicked.connect(lambda: self.show_step(self.index - 1))
        self.next = button("", "primary")
        self.next.clicked.connect(lambda: self.show_step(self.index + 1))
        close = button(ctx.tr("بستن"), "quiet")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        actions.addStretch(1)
        for action in (self.contents, self.previous, self.next):
            actions.addWidget(action)
        self.body.addLayout(actions)
        if tour:
            self.show_step(0)
        else:
            self.show_topic("start.md")

    def _render(self, text: str) -> None:
        self.reader.document().setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownNoHTML)
        self.reader.moveCursor(QTextCursor.MoveOperation.Start)
        self.reader.verticalScrollBar().setValue(0)

    def show_topic(self, topic: str) -> None:
        if topic not in self.guides:
            return
        self.index = -1
        self.set_title(self.translate("راهنما"))
        self._render(self.guides[topic])
        self.previous.hide()
        self.contents.setVisible(topic != "start.md")
        self.next.setText(self.translate("راهنمای گام‌به‌گام"))

    def show_step(self, index: int) -> None:
        if index >= len(self.steps):
            self.accept()
            return
        self.index = index
        tr = self.translate
        self.set_title(f"{tr('راهنمای گام‌به‌گام')}  ·  {tr.number(index + 1)} / {tr.number(len(self.steps))}")
        self._render("# " + self.steps[index])
        self.contents.show()
        self.previous.setVisible(index > 0)
        self.next.setText(tr("پایان" if index + 1 == len(self.steps) else "گام بعدی"))
