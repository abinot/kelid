"""Headless smoke tests for the native Qt desktop interface."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from kelid.fileformat import MAGIC  # noqa: E402
from kelid.text_codec import BEGIN_MARKER  # noqa: E402
from kelid_qt.guide import GuideDialog  # noqa: E402
from kelid_qt.main_window import MainWindow  # noqa: E402

PASSWORD = "Correct-Horse-Battery-9876!"


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr("kelid_qt.main_window.QSettings", lambda *args: QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat))


def _process(app) -> None:
    for _ in range(3):
        app.processEvents()


def test_first_run_and_native_guide(tmp_path, qt_app):
    window = MainWindow(data_dir=tmp_path / "data")
    window.show()
    _process(qt_app)
    try:
        assert window.first_run.isVisible() and window.tr.language == "fa"
        assert window.layoutDirection() == Qt.LayoutDirection.RightToLeft
        window.first_run.select("en")
        _process(qt_app)
        assert window.layoutDirection() == Qt.LayoutDirection.LeftToRight
        window.first_run.tour.click()
        _process(qt_app)
        guide = window.findChild(GuideDialog)
        assert guide.isVisible() and guide.index == 0
        assert guide.reader.verticalScrollBar().value() == 0
        assert "Create an account" in guide.reader.toPlainText()
        guide.next.click()
        assert "Base58" in guide.reader.toPlainText()
        guide.previous.click()
        assert guide.index == 0
        guide.show_topic("backup.md")
        assert "backup" in guide.reader.toPlainText().lower()
        guide.contents.click()
        assert "User Guide" in guide.reader.toPlainText()
        guide.reject()
        window.settings.sync()
    finally:
        window.close()
        window.deleteLater()
        _process(qt_app)
    reopened = MainWindow(data_dir=tmp_path / "data")
    try:
        assert reopened.tr.language == "en"
        assert reopened.stack.currentWidget() is reopened.welcome_view
    finally:
        reopened.close()
        reopened.deleteLater()
        _process(qt_app)


def test_qt_desktop_roundtrip_and_navigation(tmp_path: Path, qt_app, monkeypatch) -> None:
    window = MainWindow(data_dir=tmp_path / "data", language="fa")
    window.show()
    _process(qt_app)
    try:
        assert window._current_screen == "welcome"
        window.first_run.skip.click()
        state = window.service.create_account("باران", "", PASSWORD, PASSWORD, True, True)
        window.apply_state(state)
        window.record_success("api.accounts.create", "home")
        _process(qt_app)
        assert window._current_screen == "workspace"
        assert window.service.unlocked

        # Every page renders and refreshes with an unlocked account.
        for page_id, page in window.pages.items():
            window.go(page_id)
            _process(qt_app)
            page.refresh()
        _process(qt_app)

        # Message encrypt -> inspect/decrypt roundtrip through the UI pages.
        window.go("message")
        message_page = window.pages["message"]
        message_page.message_text.setPlainText("سلام دنیا")
        message_page.public_note.setText("یادداشت عمومی")
        message_page.self_check.setChecked(True)
        message_page.sign_check.setChecked(True)
        message_page._encrypt()
        _process(qt_app)
        assert message_page.last_armor.startswith(BEGIN_MARKER)
        assert message_page.output_card.isVisibleTo(message_page)
        message_page._copy()
        assert qt_app.clipboard().text() == message_page.last_armor
        for ext in ("kelid", "txt", "md", "html", "pdf"):
            message_page.export_format.setCurrentIndex(message_page.export_format.findData(ext))
            target = tmp_path / f"copy.{ext}"
            monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
            message_page._save()
            data = target.read_bytes()
            assert data.startswith(MAGIC) == (ext == "kelid")
            assert window.service.decrypt(data)["message"] == "سلام دنیا"

        window.go("decrypt")
        decrypt_page = window.pages["decrypt"]
        decrypt_page.armor_text.setPlainText(message_page.last_armor)
        decrypt_page._decrypt()
        _process(qt_app)
        assert decrypt_page.message_view.toPlainText() == "سلام دنیا"
        assert decrypt_page.last_result["signature"]["signed"] is True

        # File container encryption works from the files page.
        source = tmp_path / "sample.txt"
        source.write_text("hello file", encoding="utf-8")
        window.go("files")
        files_page = window.pages["files"]
        files_page._set_paths([source], None)
        files_page.self_check.setChecked(True)
        files_page._encrypt_files()
        _process(qt_app)
        assert files_page.last_container.startswith(MAGIC)
        assert files_page.output_card.isVisibleTo(files_page)

        # A second keyset can be created without touching the first one.
        window.go("keys")
        keys_page = window.pages["keys"]
        keys_page.new_key_reminder.setText("کلید دوم")
        keys_page._create_keyset()
        _process(qt_app)
        assert len(window.state["keysets"]) == 2

        # English UI rebuilds all pages and labels cleanly.
        previous_language = window.settings.value("language")
        window.toggle_language()
        _process(qt_app)
        assert window.tr.language == "en"
        assert window.pages["message"].encoding.currentData() == "persian"
        window.go("tools")
        tools = window.pages["tools"]
        tools.input.setPlainText("سلام")
        tools.run("encode")
        encoded = tools.output.toPlainText()
        assert " " in encoded
        tools.reuse.click()
        assert tools.input.toPlainText() == encoded
        assert not tools.output.toPlainText() and not tools.copy.isEnabled()
        tools.run("decode")
        assert tools.output.toPlainText() == "سلام"
        window.go("home")
        _process(qt_app)
        assert window.page_title.text() == "Overview"
        for page_id, page in window.pages.items():
            window.go(page_id)
            _process(qt_app)
            page.refresh()
        _process(qt_app)
        window.toggle_language()
        _process(qt_app)
        if previous_language is None:
            window.settings.remove("language")
        else:
            window.settings.setValue("language", previous_language)
        assert window.tr.language == "fa"

        # Locking clears the workspace and refreshing every page stays safe.
        window.lock_account()
        _process(qt_app)
        assert not window.service.unlocked
        assert window._current_screen == "welcome"
        for page in window.pages.values():
            page.refresh()
        _process(qt_app)
    finally:
        window.close()
        window.deleteLater()
        _process(qt_app)


def test_qt_large_file_roundtrip(tmp_path: Path, qt_app, monkeypatch) -> None:
    window = MainWindow(data_dir=tmp_path / "data", language="fa")
    window.show()
    _process(qt_app)
    try:
        state = window.service.create_account("باران", "", PASSWORD, PASSWORD, True, True)
        window.apply_state(state)
        _process(qt_app)

        source = tmp_path / "large.bin"
        payload = bytes(range(256)) * 1024  # 256 KiB
        source.write_bytes(payload)
        output_dir = tmp_path / "out"
        output_dir.mkdir()
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(output_dir))
        window.go("files")
        files_page = window.pages["files"]
        files_page._set_paths([source], None)
        files_page.self_check.setChecked(True)
        files_page._encrypt_large()
        _process(qt_app)
        folders = list(output_dir.glob("Kelid-*"))
        assert folders, files_page.large_status.text()
        assert (folders[0] / "manifest.kelid").is_file()

        restored = tmp_path / "restored.bin"
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(folders[0]))
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(restored), ""))
        window.go("decrypt")
        decrypt_page = window.pages["decrypt"]
        decrypt_page._decrypt_large()
        _process(qt_app)
        assert restored.exists()
        assert restored.read_bytes() == payload
    finally:
        window.close()
        window.deleteLater()
        _process(qt_app)
