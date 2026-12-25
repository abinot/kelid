"""Headless smoke tests for the native Qt desktop interface."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from kelid_qt.main_window import MainWindow  # noqa: E402

PASSWORD = "Correct-Horse-Battery-9876!"


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


def _process(app) -> None:
    for _ in range(3):
        app.processEvents()


def test_qt_desktop_roundtrip_and_navigation(tmp_path: Path, qt_app) -> None:
    window = MainWindow(data_dir=tmp_path / "data", language="fa")
    window.show()
    _process(qt_app)
    try:
        assert window._current_screen == "welcome"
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
        assert message_page.last_armor
        assert message_page.output_card.isVisibleTo(message_page)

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
        assert files_page.last_container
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
    from PySide6.QtWidgets import QFileDialog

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
