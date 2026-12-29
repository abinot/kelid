"""Decrypt/inspect, identity keys, contacts and groups pages."""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QElapsedTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kelid import large_file
from kelid.transfer import TransferError, read_bounded, verify_saved

from .base import (
    PageBase,
    file_picker_row,
    format_timestamp,
    info_row,
    key_status_label,
    save_bytes_atomic,
    section_intro,
)
from .dialogs import ExportConfirmDialog, PasswordInput, RenameKeysetDialog
from .icons import accent_icon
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
    label,
    repolish,
)


def confirm_dialog(ctx, title: str, copy: str) -> bool:
    from PySide6.QtWidgets import QDialog
    dialog = ConfirmDialog(ctx, ctx.tr(title), ctx.tr(copy))
    return dialog.exec() == QDialog.DialogCode.Accepted


class DecryptPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.selected_file: Path | None = None
        self.last_result: dict[str, Any] | None = None
        self.large_cancel = False
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            "", "", tr("یک پرونده انتخاب کنید یا نوشتهٔ پیام را بچسبانید. پیش از رمزگشایی می‌توانید امضا را بررسی کنید."),
        ))
        card = Card()
        card.body.addWidget(label(tr("پروندهٔ رمزشده"), "label"))
        picker, self.file_path_edit, _ = file_picker_row(
            caption=tr("گزینش پرونده"),
            filters="Kelid (*.kelid *.txt *.md *.html *.pdf *.asc *.kbackup *.kkey *.kpub *.kstatement);;All files (*)",
            on_selected=self._file_selected,
            tr=tr,
        )
        card.body.addWidget(picker)
        divider_row = QHBoxLayout()
        divider_row.addWidget(Divider(), 1)
        divider_row.addWidget(label(tr("یا"), "muted"))
        divider_row.addWidget(Divider(), 1)
        card.body.addLayout(divider_row)
        card.body.addWidget(label(tr("نوشتهٔ رمزشده"), "label"))
        self.armor_text = QPlainTextEdit()
        self.armor_text.setPlaceholderText(tr("پیام رمزنگاری‌شده را اینجا بچسبانید…"))
        self.armor_text.setProperty("mono", True)
        self.armor_text.setFixedHeight(108)
        self.armor_text.textChanged.connect(self._text_changed)
        card.body.addWidget(self.armor_text)
        self.inspect_button = button(tr("بررسی امضا و اطلاعات بسته"), "outline")
        self.inspect_button.clicked.connect(self._inspect)
        card.body.addWidget(self.inspect_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.inspect_box = QFrame()
        self.inspect_layout = QVBoxLayout(self.inspect_box)
        self.inspect_layout.setContentsMargins(14, 10, 14, 10)
        self.inspect_layout.setSpacing(0)
        self.inspect_box.setObjectName("ListRow")
        self.inspect_box.hide()
        card.body.addWidget(self.inspect_box)
        card.body.addWidget(Divider())
        card.body.addWidget(label(tr("گذرواژه (فقط برای بسته‌های گذرواژه‌ای)"), "label"))
        self.password = PasswordInput(tr("در حالت کلید عمومی لازم نیست"), tr=self.tr)
        self.password.edit.textChanged.connect(self.clear_results)
        card.body.addWidget(self.password)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        card.body.addWidget(self.error)
        self.decrypt_button = button(tr("رمزگشایی"), "primary")
        self.decrypt_button.setMinimumHeight(42)
        self.decrypt_button.clicked.connect(self._decrypt)
        card.body.addWidget(self.decrypt_button)
        self.body.addWidget(card)

        # Large folder restore
        large_card = Card()
        self.large_button = button(tr("باز کردن پوشهٔ پروندهٔ بزرگ"), "outline")
        self.large_button.clicked.connect(self._decrypt_large)
        large_card.body.addWidget(self.large_button)
        large_card.body.addWidget(label(
            tr("پوشهٔ حاوی manifest.kelid و همهٔ بخش‌ها را انتخاب کنید. اگر بسته گذرواژه دارد، ابتدا آن را در کادر بالا وارد کنید."),
            "micro", wrap=True,
        ))
        self.large_box = QFrame()
        self.large_box.setProperty("surface3", True)
        large_layout = QVBoxLayout(self.large_box)
        large_layout.setContentsMargins(12, 10, 12, 10)
        self.large_status = label("", "muted", wrap=True)
        self.large_progress = QProgressBar()
        self.large_progress.setTextVisible(False)
        self.large_progress.hide()
        self.large_cancel_button = button(tr("لغو انتقال"), "quiet", small=True)
        self.large_cancel_button.clicked.connect(self._cancel_large)
        self.large_cancel_button.hide()
        large_layout.addWidget(self.large_status)
        large_layout.addWidget(self.large_progress)
        large_layout.addWidget(self.large_cancel_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.large_box.hide()
        large_card.body.addWidget(self.large_box)
        self.body.addWidget(large_card)

        # Output card
        self.output_card = Card(output=True)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.addWidget(label(tr("برآیند گشودن رمز"), "eyebrow"))
        titles.addWidget(label(tr("محتوا بازیابی و یکپارچگی آن بررسی شد"), "h3"))
        header.addLayout(titles)
        header.addStretch(1)
        self.sig_tag = label("—", "tag")
        header.addWidget(self.sig_tag)
        self.output_card.body.addLayout(header)
        self.public_note_frame = PanelBox("", kind="info")
        self.public_note_frame.hide()
        self.output_card.body.addWidget(self.public_note_frame)
        self.signature_box = QFrame()
        self.signature_box.setObjectName("SignatureBox")
        self.signature_layout = QVBoxLayout(self.signature_box)
        self.signature_layout.setContentsMargins(14, 12, 14, 12)
        self.signature_layout.setSpacing(4)
        self.signature_box.hide()
        self.output_card.body.addWidget(self.signature_box)
        self.message_box = QWidget()
        message_layout = QVBoxLayout(self.message_box)
        message_layout.setContentsMargins(0, 0, 0, 0)
        message_layout.setSpacing(5)
        message_header = QHBoxLayout()
        message_header.addWidget(label(tr("نوشتهٔ پیام"), "label"))
        message_header.addStretch(1)
        self.copy_message_button = button(tr("رونوشت نوشته"), "outline", small=True, icon_name="i-copy")
        self.copy_message_button.clicked.connect(self._copy_decrypted)
        message_header.addWidget(self.copy_message_button)
        message_layout.addLayout(message_header)
        self.message_view = QPlainTextEdit()
        self.message_view.setReadOnly(True)
        self.message_view.setMinimumHeight(150)
        message_layout.addWidget(self.message_view)
        self.message_box.hide()
        self.output_card.body.addWidget(self.message_box)
        self.notes_host = QWidget()
        self.notes_layout = QVBoxLayout(self.notes_host)
        self.notes_layout.setContentsMargins(0, 0, 0, 0)
        self.notes_layout.setSpacing(6)
        self.notes_host.hide()
        self.output_card.body.addWidget(self.notes_host)
        self.files_host = QWidget()
        self.files_layout = QVBoxLayout(self.files_host)
        self.files_layout.setContentsMargins(0, 0, 0, 0)
        self.files_layout.setSpacing(8)
        self.output_card.body.addWidget(self.files_host)
        self.save_zip_button = button(tr("بازیابی همهٔ پرونده‌ها و پوشه‌ها در یک پرونده زیپ"), "outline")
        self.save_zip_button.clicked.connect(self._save_zip)
        self.save_zip_button.hide()
        self.output_card.body.addWidget(self.save_zip_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        self.output_card.hide()
        self.body.addWidget(self.output_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        pass

    def reset_account_state(self) -> None:
        self.clear_results()
        self.password.clear()
        self.armor_text.clear()
        self.selected_file = None
        self.file_path_edit.clear()

    def _cancel_large(self) -> None:
        self.large_cancel = True

    def _file_selected(self, path: Path | None) -> None:
        self.selected_file = path if path is not None else None
        if self.selected_file is not None:
            self.armor_text.blockSignals(True)
            self.armor_text.clear()
            self.armor_text.blockSignals(False)
        self.clear_results()

    def _text_changed(self) -> None:
        if self.selected_file is not None:
            self.selected_file = None
            self.file_path_edit.clear()
        self.clear_results()

    def clear_results(self, *_args) -> None:
        self.last_result = None
        self.error.hide()
        self.inspect_box.hide()
        clear_layout(self.inspect_layout)
        if hasattr(self, "output_card"):
            self.output_card.hide()
            clear_layout(self.signature_layout)
            clear_layout(self.notes_layout)
            clear_layout(self.files_layout)
            self.message_view.clear()
            self.message_box.hide()
            self.notes_host.hide()
            self.files_host.hide()
            self.save_zip_button.hide()
            self.public_note_frame.hide()

    def _current_bytes(self) -> bytes:
        if self.selected_file is not None:
            size = self.selected_file.stat().st_size
            if size > 600 * 1024 * 1024:
                raise ValueError(self.tr("حجم بسته از سقف وب بیشتر است. برای بازکردن آن از خط فرمان استفاده کنید."))
            return self.selected_file.read_bytes()
        text = self.armor_text.toPlainText().strip()
        if not text:
            raise ValueError(self.tr("پرونده یا نوشتهٔ رمزشده را انتخاب کنید."))
        if text.startswith("-----") or text.endswith("-----"):
            return text.encode("utf-8")
        compact = re.sub(r"\s+", "", text)
        try:
            return base64.b64decode(compact, validate=True)
        except Exception:
            raise ValueError(self.tr("نوشتهٔ رمزشده معتبر نیست. پیام کامل را دوباره بچسبانید.")) from None

    def _inspect(self) -> None:
        self.error.hide()
        try:
            raw = self._current_bytes()
            result = self.ctx.service.inspect(raw)
        except Exception as exc:
            self.ctx.record_failure("api.inspect", "decrypt", type(exc).__name__)
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.ctx.record_success("api.inspect", "decrypt")
        clear_layout(self.inspect_layout)
        self.inspect_box.show()
        rows = [
            (self.tr("قالب"), str(result.get("format", "—"))),
            (self.tr("روش رمزنگاری"), str(result.get("mode", "—"))),
            (self.tr("اندازهٔ بسته"), f"{self.tr.number(result.get('file_size', 0))} {self.tr('بایت')}"),
            (self.tr("امضا"), self.tr("معتبر") if result.get("signed") and result.get("signature_valid") else self.tr("نامعتبر") if result.get("signed") else self.tr("بدون امضا")),
            (self.tr("اثر انگشت کلید امضا"), str(result.get("signer_fingerprint") or "—")),
            (self.tr("فرادادهٔ خصوصی"), self.tr("پنهان؛ بدون رمزگشایی قابل‌خواندن نیست")),
        ]
        for name, value in rows:
            if name == self.tr("امضا") and result.get("signed"):
                value_label = info_row(name, value)
                # Recolor the value side; simple and readable.
            self.inspect_layout.addWidget(info_row(name, value, mono=(name == self.tr("اثر انگشت کلید امضا") or name == self.tr("قالب"))))
        if result.get("public_note"):
            self.inspect_layout.addWidget(PanelBox(f"{self.tr('یادداشت همگانی')}: {result['public_note']}", kind="info"))

    def _decrypt(self) -> None:
        self.error.hide()
        self.clear_results()
        try:
            raw = self._current_bytes()
            result = self.ctx.service.decrypt(raw, self.password.text() or None, binary_files=True)
        except Exception as exc:
            self.ctx.record_failure("api.decrypt", "decrypt", type(exc).__name__)
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.ctx.record_success("api.decrypt", "decrypt")
        self.last_result = result
        self.render_decryption(result)
        self.password.clear()
        self.output_card.show()

    def render_decryption(self, result: dict[str, Any]) -> None:
        tr = self.tr
        clear_layout(self.signature_layout)
        clear_layout(self.notes_layout)
        clear_layout(self.files_layout)
        signature = result.get("signature") or {}
        signed = bool(signature.get("signed"))
        valid = bool(signature.get("valid"))
        if signed and valid:
            self.sig_tag.setText(tr("امضای معتبر"))
            self.sig_tag.setProperty("role", "tagGreen")
        elif signed:
            self.sig_tag.setText(tr("امضای نامعتبر"))
            self.sig_tag.setProperty("role", "tagDanger")
        else:
            self.sig_tag.setText(tr("بدون امضا"))
            self.sig_tag.setProperty("role", "tag")
        repolish(self.sig_tag)
        # Public note
        if result.get("public_note"):
            self.public_note_frame.label.setText(f"{tr('یادداشت همگانی (پیش از رمزگشایی قابل‌خواندن بود)')}: {result['public_note']}")
            self.public_note_frame.show()
        else:
            self.public_note_frame.hide()
        # Signature identity box
        self.signature_box.show()
        if signed and not valid:
            self.signature_box.setProperty("signature", "bad")
            self.signature_layout.addWidget(label(tr("امضای دیجیتال نامعتبر است"), "bad"))
            self.signature_layout.addWidget(label(tr("این پیام نباید به‌عنوان پیام دارای امضای معتبر پذیرفته شود."), "muted", wrap=True))
        elif signed and valid and signature.get("sender"):
            sender = signature["sender"]
            self.signature_box.setProperty("signature", "ok")
            self.signature_layout.addWidget(label(tr("فرستندهٔ ثبت‌شده: {name}", name=sender.get("name", "—")), "ok"))
            kind_label = {"local-account": "حساب هم‌دستگاه", "self-key": "کلید همین حساب", "contact": "مخاطب دفترچه"}.get(sender.get("kind"), "—")
            line = (
                f"{tr('هویت')}: {tr(kind_label)} · {tr('وضعیت کلید')}: {key_status_label(tr, sender.get('key_status'))}"
                f" · {tr('نسل')}: {tr.number(sender.get('generation') or 0)}"
            )
            self.signature_layout.addWidget(label(line, "muted", wrap=True))
            self.signature_layout.addWidget(label(f"{tr('اثر انگشت هویت ثبت‌شده')}: {sender.get('identity_fingerprint') or '—'}", "fingerprint", wrap=True, selectable=True))
            self.signature_layout.addWidget(label(f"{tr('اثر انگشت کلید امضا (Ed25519)')}: {signature.get('fingerprint') or '—'}", "fingerprint", wrap=True, selectable=True))
            self.signature_layout.addWidget(label(tr("امضا معتبر است و کلید امضاکننده با یک هویت ثبت‌شده تطبیق دارد."), "muted", wrap=True))
        elif signed and valid:
            self.signature_box.setProperty("signature", "unknown")
            self.signature_layout.addWidget(label(tr("امضا معتبر است؛ هویت فرستنده ناشناس است"), "warn"))
            self.signature_layout.addWidget(label(tr("امضای دیجیتال با موفقیت بررسی شد، اما این کلید به هیچ‌یک از مخاطبین ثبت‌شده یا حساب‌های این دستگاه تعلق داده نشده است. اعتبار امضا به‌تنهایی هویت واقعی فرستنده را تأیید نمی‌کند. پیش از اعتماد، اثر انگشت را از یک کانال مستقل بررسی کنید."), "muted", wrap=True))
            self.signature_layout.addWidget(label(f"{tr('اثر انگشت کلید امضا (Ed25519)')}: {signature.get('fingerprint') or '—'}", "fingerprint", wrap=True, selectable=True))
            self.signature_layout.addWidget(label(f"{tr('کلید عمومی امضاکننده')}: {signature.get('sender_public_key') or tr('در دسترس نیست')}", "fingerprint", wrap=True, selectable=True))
            add = button(tr("رفتن به افزودن مخاطب"), "outline", small=True)
            add.clicked.connect(lambda: self.ctx.go("contacts"))
            self.signature_layout.addWidget(add, 0, Qt.AlignmentFlag.AlignRight if tr.is_rtl else Qt.AlignmentFlag.AlignLeft)
        else:
            self.signature_box.setProperty("signature", "unknown")
            self.signature_layout.addWidget(label(tr("این پیام امضای دیجیتال ندارد"), "warn"))
            self.signature_layout.addWidget(label(tr("محتوای رمزگشایی‌شده بررسی شده است، اما اصالت فرستنده با امضا اثبات نشده است."), "muted", wrap=True))
        repolish(self.signature_box)
        # Message
        if result.get("kind") == "message":
            self.message_view.setPlainText(result.get("message") or "")
            self.message_box.show()
        else:
            self.message_box.hide()
        # Private notes
        notes = result.get("private_notes") or []
        if notes:
            self.notes_layout.addWidget(label(tr("پانوشت‌های خصوصی"), "h3"))
            for note in notes:
                self.notes_layout.addWidget(PanelBox(str(note), kind="info"))
            self.notes_host.show()
        else:
            self.notes_host.hide()
        # Files
        files = result.get("files") or []
        for index, item in enumerate(files):
            row = QFrame()
            row.setObjectName("ListRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(12, 9, 12, 9)
            layout.setSpacing(10)
            info = QVBoxLayout()
            info.setSpacing(2)
            info.addWidget(label(item["name"], "mono", wrap=True, selectable=True))
            info.addWidget(label(
                f"{item.get('mime', 'application/octet-stream')} · {tr.number(item.get('size', 0))} {tr('بایت')} · SHA-256 {str(item.get('sha256', ''))[:16]}…",
                "micro", wrap=True,
            ))
            layout.addLayout(info, 1)
            save = button(tr("ذخیره"), "outline", small=True)
            save.clicked.connect(lambda _checked=False, item=item: self._save_file(item))
            layout.addWidget(save)
            self.files_layout.addWidget(row)
        self.files_host.setVisible(bool(files))
        self.save_zip_button.setVisible(len(files) > 1 or any("/" in item["name"] for item in files))

    def _copy_decrypted(self) -> None:
        text = self.message_view.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.ctx.toast(self.tr("نوشتهٔ پیام کپی شد."), "success")

    def _save_file(self, item: dict[str, Any]) -> None:
        data = item.get("data")
        if isinstance(data, str):
            data = base64.b64decode(data)
        name = Path(str(item.get("name", "restored-file"))).name or "restored-file"
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیره"), name)
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, data)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.toast(self.tr("پروندهٔ بازیابی‌شده ذخیره و بازبینی شد: {path}", path=str(saved)), "success")

    def _save_zip(self) -> None:
        if not self.last_result:
            return
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ بایگانی"), "restored-files.zip", "Zip (*.zip);;All files (*)")
        if not picked:
            return
        try:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for item in self.last_result.get("files", []):
                    data = item.get("data")
                    if isinstance(data, str):
                        data = base64.b64decode(data)
                    archive.writestr(item["name"], data)
            saved = save_bytes_atomic(picked, buffer.getvalue())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.toast(self.tr("بایگانی بازیابی‌شده ذخیره و بازبینی شد: {path}", path=str(saved)), "success")

    def _decrypt_large(self) -> None:
        self.large_box.show()
        self.large_progress.show()
        self.large_cancel_button.show()
        self.large_cancel = False
        folder = QFileDialog.getExistingDirectory(self, self.tr("باز کردن پوشهٔ پروندهٔ بزرگ"))
        if not folder:
            self.large_box.hide()
            return
        folder_path = Path(folder)
        manifest_path = folder_path / large_file.MANIFEST_NAME
        timer = QElapsedTimer()
        timer.start()
        temp_path: Path | None = None
        try:
            if not manifest_path.is_file():
                raise TransferError(self.tr("نام فهرست رمز‌شده باید manifest.kelid باشد."))
            reader = large_file.LargeReader(self.ctx.service, read_bounded(manifest_path, large_file.CHUNK_SIZE), self.password.text() or None)
            self.ctx.record_success("api.large.manifest", "decrypt")
            self.large_progress.setRange(0, 100)
            sig_line = (
                self.tr("امضای معتبر با اثرانگشت {fp} ـ هویت فرستنده را جداگانه بررسی کنید.",
                        fp=reader.signature.get("fingerprint", "—"))
                if reader.signature.get("signed") else self.tr("بدون امضا")
            )
            self.large_status.setText(
                f"⁨{reader.filename}⁩ · {self.tr.number(reader.size)} {self.tr('بایت')} · {self.tr.number(reader.count)} {self.tr('بخش')}\n"
                f"{sig_line}\n{self.tr('مقصد را بیرون از پوشهٔ بخش‌ها انتخاب کنید.')}"
            )
            picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیره"), reader.filename)
            if not picked:
                raise TransferError(self.tr("عملیات لغو شد."))
            output = Path(picked).expanduser().absolute()
            if output.parent == folder_path.absolute() or folder_path.absolute() in output.parents:
                raise TransferError(self.tr("مقصد را بیرون از پوشهٔ بخش‌ها انتخاب کنید."))
            if output.exists() or output.is_symlink():
                raise TransferError(self.tr("پروندهٔ خروجی از پیش وجود دارد."))
            output.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".kelid-large-", dir=output.parent)
            temp_path = Path(temporary)
            with os.fdopen(fd, "wb") as target:
                for number in range(1, reader.count + 1):
                    QApplication.processEvents()
                    if self.large_cancel:
                        raise TransferError(self.tr("انتقال لغو شد."))
                    self.large_status.setText(self.tr("در حال بازیابی بخش {n} از {total}", n=number, total=reader.count))
                    self.large_progress.setValue(int((number - 1) * 100 / max(1, reader.count)))
                    raw = read_bounded(folder_path / large_file.part_name(number), large_file.CHUNK_SIZE)
                    target.write(reader.add(self.ctx.service, number, raw))
                    self.ctx.record_success("api.large.part", "decrypt")
                    del raw
                reader.finish()
                target.flush()
                os.fsync(target.fileno())
            verify_saved(temp_path, reader.digest)
            os.chmod(temp_path, 0o600)
            try:
                os.link(temp_path, output)
            except FileExistsError as exc:
                raise TransferError(self.tr("پروندهٔ خروجی از پیش وجود دارد.")) from exc
            temp_path.unlink(missing_ok=True)
            temp_path = None
            self.ctx.record_success("api.large.finish", "decrypt")
            self.large_progress.setValue(100)
            elapsed = timer.elapsed() / 1000
            self.large_status.setText(
                self.tr("پرونده ⁨{name}⁩ بازیابی و بازخوانی شد. {bytes} بایت",
                        name=output.name, bytes=self.tr.number(reader.size))
                + f" ({self.tr.number(elapsed, 2)} {self.tr('ثانیه')})"
            )
            self.password.clear()
            self.ctx.toast(self.tr("پروندهٔ بزرگ بازیابی و بازخوانی شد."), "success")
        except Exception as exc:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            self.large_status.setText(self.tr(str(exc)))
            self.ctx.record_failure("api.large.cancel" if self.large_cancel else "api.large.finish", "decrypt", type(exc).__name__)
        finally:
            self.large_cancel_button.hide()


class KeysPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._build()

    def _collapsible(self, eyebrow: str, title: str, content_builder) -> Card:
        card = Card(margins=(0, 0, 0, 0), spacing=0)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = LayoutButton()
        header.setProperty("kind", "quiet")
        header.setCursor(Qt.CursorShape.PointingHandCursor)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(20, 14, 20, 14)
        header_layout.setSpacing(3)
        header_layout.addWidget(label(self.tr(eyebrow), "eyebrow"))
        header_layout.addWidget(label(self.tr(title), "strong"))
        header.setMinimumHeight(72)
        layout.addWidget(header)
        body_widget = QWidget()
        body_layout = QVBoxLayout(body_widget)
        body_layout.setContentsMargins(20, 4, 20, 20)
        body_layout.setSpacing(7)
        content_builder(body_layout)
        body_widget.hide()
        layout.addWidget(body_widget)
        header.clicked.connect(lambda: body_widget.setVisible(not body_widget.isVisible()))
        card.body.addWidget(inner)
        card.body.setContentsMargins(0, 0, 0, 0)
        return card

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            tr("هویت و خزانهٔ کلید"), tr("هر دسته‌کلید، یک هویت مستقل."),
            tr("حساب به‌صورت پیش‌فرض یک جفت RSA و یک جفت Ed25519 دارد. برای کاربردی که نباید به این هویت مرتبط شود، دسته‌کلید مستقل بسازید."),
            tr("نام یادآور نباید کاربرد، شغل یا هویت واقعی را نشان دهد؛ حتی کلید عمومی ممکن است پیام‌ها را به هم پیوند دهد."),
        ))
        keyset_card = Card()
        keyset_card.body.addLayout(card_heading(tr("دسته‌کلیدهای موجود"), tr("دسته‌کلیدهای محلی")))
        self.keyset_host = QWidget()
        self.keyset_layout = QVBoxLayout(self.keyset_host)
        self.keyset_layout.setContentsMargins(0, 0, 0, 0)
        self.keyset_layout.setSpacing(8)
        keyset_card.body.addWidget(self.keyset_host)
        self.body.addWidget(keyset_card)

        grid = QHBoxLayout()
        grid.setSpacing(16)

        def build_create(layout: QVBoxLayout) -> None:
            layout.addWidget(PanelBox(tr("این کار برای کاربر روزمره پیشنهاد نمی‌شود؛ تنها هنگام نیاز آگاهانه به هویت رمزنگاری‌شدهٔ جداگانه یا آزمون سازگاری آن را انجام دهید. برای گذار یک هویت موجود، از روند «گذار به نسل تازه» و بیانیهٔ دوسرامضا بهره ببرید."), kind="warning"))
            layout.addWidget(label(tr("نام یادآور"), "label"))
            row = QHBoxLayout()
            self.new_key_reminder = QLineEdit()
            self.new_key_reminder.setMaxLength(40)
            suggest = button(tr("واژهٔ تصادفی"), "outline", small=True)
            suggest.clicked.connect(self._suggest_reminder)
            row.addWidget(self.new_key_reminder, 1)
            row.addWidget(suggest)
            layout.addLayout(row)
            layout.addWidget(label(tr("توضیحات خصوصی"), "label"))
            self.new_key_description = QPlainTextEdit()
            self.new_key_description.setFixedHeight(60)
            self.new_key_description.setPlaceholderText(tr("توضیح را فقط با واژه‌های بی‌ربط بنویسید."))
            layout.addWidget(self.new_key_description)
            layout.addWidget(PanelBox(tr("توضیحات یادآور نیز نباید کاربرد واقعی کلید را افشا کند."), kind="warning"))
            create = button(tr("تولید دسته‌کلید مستقل"), "primary")
            create.clicked.connect(self._create_keyset)
            layout.addWidget(create)

        def build_rotate(layout: QVBoxLayout) -> None:
            layout.addWidget(label(tr("دسته‌کلید فعال قدیمی"), "label"))
            self.rotate_old = QComboBox()
            layout.addWidget(self.rotate_old)
            layout.addWidget(label(tr("نام یادآور نسل تازه"), "label"))
            row = QHBoxLayout()
            self.rotate_reminder = QLineEdit()
            self.rotate_reminder.setMaxLength(40)
            suggest = button(tr("واژهٔ تصادفی"), "outline", small=True)
            suggest.clicked.connect(self._suggest_reminder)
            row.addWidget(self.rotate_reminder, 1)
            row.addWidget(suggest)
            layout.addLayout(row)
            layout.addWidget(label(tr("توضیحات غیرتوصیفی"), "label"))
            self.rotate_description = QPlainTextEdit()
            self.rotate_description.setFixedHeight(56)
            layout.addWidget(self.rotate_description)
            layout.addWidget(PanelBox(tr("نسل پیشین نگهداری می‌شود. برای پیوند دادن نسل تازه به هویت پیشین باید جداگانه بیانیهٔ دوسرامضا بسازید؛ دریافت‌کننده نیز باید آن را بررسی و دستی بپذیرد."), kind="warning"))
            rotate = button(tr("ساخت نسل تازه و نگهداری نسل پیشین"), "primary")
            rotate.clicked.connect(self._rotate_keyset)
            layout.addWidget(rotate)

        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._collapsible("پیشرفته", "ساخت دسته‌کلید مستقل (برای کاربران آگاه)", build_create))
        left.addWidget(self._collapsible("پیشرفته", "گذار به نسل تازهٔ کلید (ویژهٔ نگهداری و سازگاری)", build_rotate))
        left.addStretch(1)
        grid.addLayout(left, 1)

        transfer_card = Card()
        transfer_card.body.addLayout(card_heading(tr("خروجی و انتقال"), tr("کارهای کلید")))
        self.export_private_button = button(tr("خروجی دسته‌کلید رمزنگاری‌شده"), "outline")
        self.export_private_button.clicked.connect(lambda: self._export_with_confirm(True))
        transfer_card.body.addWidget(self.export_private_button)
        transfer_card.body.addWidget(Divider())
        transfer_card.body.addWidget(label(tr("کلید عمومی"), "label"))
        transfer_card.body.addWidget(label(tr("فقط هنگام اشتراک‌گذاری، کلید عمومی به‌صورت پرونده خوانا صادر می‌شود. در خزانهٔ محلی نیز کلید عمومی رمزنگاری‌شده باقی می‌ماند."), "micro", wrap=True))
        self.export_public_button = button(tr("خروجی کلید عمومی"), "outline")
        self.export_public_button.clicked.connect(self._export_public_selected)
        transfer_card.body.addWidget(self.export_public_button)
        transfer_card.body.addWidget(Divider())
        transfer_card.body.addWidget(label(tr("بیانیهٔ انتقال هویت به کلید تازه"), "label"))
        transfer_card.body.addWidget(PanelBox(tr("این پرونده عمداً دو کلید عمومی را به یک هویت پیوند می‌دهد. فقط وقتی صادرش کنید که واقعاً می‌خواهید دیگران بدانند کلید جدید ادامهٔ همان هویت قبلی است."), kind="warning"))
        transfer_card.body.addWidget(label(tr("کلید قدیمی"), "label"))
        self.transition_old = QComboBox()
        transfer_card.body.addWidget(self.transition_old)
        transfer_card.body.addWidget(label(tr("کلید جدید"), "label"))
        self.transition_new = QComboBox()
        transfer_card.body.addWidget(self.transition_new)
        transfer_card.body.addWidget(label(tr("دلیل گذار (در بیانیه آشکار است)"), "label"))
        self.transition_reason = QLineEdit("به‌روزرسانی ساختار یا نسل کلید")
        self.transition_reason.setMaxLength(256)
        transfer_card.body.addWidget(self.transition_reason)
        transfer_card.body.addWidget(label(tr("این دلیل با دو کلید امضا می‌شود و در پروندهٔ عمومی دیده خواهد شد؛ دادهٔ محرمانه ننویسید."), "micro", wrap=True))
        self.export_transition_button = button(tr("ساخت بیانیهٔ امضاشده"), "outline")
        self.export_transition_button.clicked.connect(self._export_transition)
        transfer_card.body.addWidget(self.export_transition_button)
        transfer_card.body.addWidget(Divider())
        transfer_card.body.addWidget(label(tr("بررسی بیانیهٔ انتقال دریافتی"), "label"))
        verify_picker, self.transition_file_edit, _ = file_picker_row(
            caption=tr("گزینش پرونده"),
            filters="Kelid (*.kelid *.kstatement);;JSON (*.json);;All files (*)",
            tr=tr,
        )
        transfer_card.body.addWidget(verify_picker)
        self.verify_transition_button = button(tr("اعتبارسنجی بیانیه"), "outline")
        self.verify_transition_button.clicked.connect(self._verify_transition)
        transfer_card.body.addWidget(self.verify_transition_button)
        self.transition_result = QFrame()
        self.transition_result.setObjectName("ListRow")
        self.transition_result_layout = QVBoxLayout(self.transition_result)
        self.transition_result_layout.setContentsMargins(14, 10, 14, 10)
        self.transition_result_layout.setSpacing(6)
        self.transition_result.hide()
        transfer_card.body.addWidget(self.transition_result)
        transfer_card.body.addWidget(Divider())
        transfer_card.body.addWidget(label(tr("واردکردن دسته‌کلید رمزنگاری‌شده"), "label"))
        transfer_card.body.addWidget(PanelBox(tr("واردکردن پرونده دسته‌کلید خصوصی کلیدهای قبلی را حفظ می‌کند و هویت رمزنگاری‌شدهٔ تازه نمی‌سازد؛ شناسهٔ یکتا جدید فقط شناسهٔ محلی است. برای هویت کاملاً مستقل، دسته‌کلید تازه تولید کنید."), kind="warning"))
        import_picker, self.import_file_edit, _ = file_picker_row(
            caption=tr("گزینش پرونده"),
            filters="Kelid (*.kelid *.kkey);;All files (*)",
            tr=tr,
        )
        transfer_card.body.addWidget(import_picker)
        transfer_card.body.addWidget(label(tr("گذرواژهٔ پروندهٔ کلید"), "label"))
        self.import_password = PasswordInput(tr=self.tr)
        transfer_card.body.addWidget(self.import_password)
        transfer_card.body.addWidget(label(tr("نام یادآور تازه"), "label"))
        self.import_reminder = QLineEdit()
        self.import_reminder.setPlaceholderText(tr("مثلاً باران"))
        transfer_card.body.addWidget(self.import_reminder)
        self.import_button = button(tr("واردکردن کلید"), "outline")
        self.import_button.clicked.connect(self._import_keyset)
        transfer_card.body.addWidget(self.import_button)
        grid.addWidget(transfer_card, 1)
        self.body.addLayout(grid)
        self.body.addStretch(1)

    def _suggest_reminder(self) -> None:
        try:
            suggestion = self.ctx.service.reminder_suggestion()
        except Exception:
            return
        for field in (self.new_key_reminder, self.rotate_reminder):
            if not field.text().strip():
                field.setText(suggestion)
                break

    def refresh(self) -> None:
        state = self.ctx.state
        tr = self.tr
        clear_layout(self.keyset_layout)
        keysets = state.get("keysets") or []
        if not keysets:
            self.keyset_layout.addWidget(label(tr("دسته‌کلیدی وجود ندارد."), "muted"))
        for key in keysets:
            row = QFrame()
            row.setObjectName("ListRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 11, 14, 11)
            row_layout.setSpacing(10)
            main = QVBoxLayout()
            main.setSpacing(2)
            main.addWidget(label(key["reminder"], "strong", wrap=True, selectable=True))
            main.addWidget(label(key["fingerprint"], "fingerprint", wrap=True, selectable=True))
            created = format_timestamp(key.get("created_at"), tr)
            used = format_timestamp(key.get("last_used"), tr)
            main.addWidget(label(
                f"{tr('ساخت')}: {created} · {tr('آخرین استفاده')}: {used} · {tr('نسخهٔ نرم‌افزار')}: {key.get('application_version') or '—'}",
                "micro", wrap=True,
            ))
            row_layout.addLayout(main, 1)
            actions = QHBoxLayout()
            actions.setSpacing(4)
            selected = bool(key.get("selected"))
            active = key.get("status") == "active"
            select_text = tr("فعال") if selected else tr("انتخاب") if active else key_status_label(tr, key.get("status"))
            select_button = button(select_text, "outline", small=True)
            select_button.setEnabled(active and not selected)
            select_button.clicked.connect(lambda _c=False, key=key: self._select(key))
            actions.addWidget(select_button)
            public = button(tr("کلید عمومی"), "quiet", small=True)
            public.clicked.connect(lambda _c=False, key=key: self._export_public(key))
            actions.addWidget(public)
            rename = button(tr("ویرایش یادآور"), "quiet", small=True)
            rename.clicked.connect(lambda _c=False, key=key: self._rename(key))
            actions.addWidget(rename)
            if key.get("status") != "revoked":
                deprecate = button(tr("منسوخ‌کردن"), "quiet", small=True)
                deprecate.setEnabled(key.get("status") != "deprecated")
                deprecate.clicked.connect(lambda _c=False, key=key: self._set_status(key, "deprecated"))
                actions.addWidget(deprecate)
                revoke = button(tr("باطل‌سازی"), "quiet", small=True)
                revoke.clicked.connect(lambda _c=False, key=key: self._set_status(key, "revoked"))
                actions.addWidget(revoke)
            row_layout.addLayout(actions)
            self.keyset_layout.addWidget(row)
        # Combos
        selected_id = state.get("selected_keyset_uuid")
        for combo, predicate in (
            (self.rotate_old, lambda k: k.get("status") == "active"),
            (self.transition_old, lambda k: k.get("status") == "historical"),
            (self.transition_new, lambda k: k.get("status") == "active"),
        ):
            combo.blockSignals(True)
            combo.clear()
            for key in keysets:
                if predicate(key):
                    combo.addItem(key["reminder"], key["uuid"])
            if combo is self.rotate_old and selected_id:
                index = combo.findData(selected_id)
                if index >= 0:
                    combo.setCurrentIndex(index)
            if combo is self.transition_new and selected_id:
                index = combo.findData(selected_id)
                if index >= 0:
                    combo.setCurrentIndex(index)
            combo.blockSignals(False)

    def _apply(self, state: dict[str, Any]) -> None:
        self.ctx.apply_state(state)

    def _select(self, key: dict[str, Any]) -> None:
        try:
            state = self.ctx.service.select_keyset(key["uuid"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.select", "keys")
        self._apply(state)
        self.ctx.toast(self.tr("دسته‌کلید فعال تغییر کرد."), "success")

    def _export_public(self, key: dict[str, Any]) -> None:
        try:
            data = self.ctx.service.export_public_key(key["uuid"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ کلید عمومی"), f"{key['reminder']}-public.kelid", "Kelid (*.kelid);;All files (*)")
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, data)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.export-public", "keys")
        self.ctx.toast(self.tr("کلید عمومی شما ذخیره شد: {path}", path=str(saved)), "success")

    def _export_public_selected(self) -> None:
        selected = self.ctx.state.get("selected_keyset_uuid")
        key = next((item for item in self.ctx.state.get("keysets", []) if item["uuid"] == selected), None)
        if key is None:
            self.ctx.toast(self.tr("ابتدا دسته‌کلید را انتخاب کنید."), "error"); return
        self._export_public(key)

    def _rename(self, key: dict[str, Any]) -> None:
        def submit(reminder: str, description: str) -> None:
            state = self.ctx.service.update_keyset_reminder(key["uuid"], reminder, description)
            self.ctx.record_success("api.keysets.rename", "keys")
            self._apply(state)
            self.ctx.toast(self.tr("نام دسته‌کلید تغییر کرد."), "success")

        dialog = RenameKeysetDialog(self, self.tr, key.get("reminder", ""), key.get("description", ""), submit)
        dialog.exec()

    def _set_status(self, key: dict[str, Any], status: str) -> None:
        if status == "deprecated":
            title = "منسوخ‌کردن دسته‌کلید"
            copy = f"دسته‌کلید «{key['reminder']}» برای رمزنگاری و امضای تازه کنار گذاشته شود؟ کلید و داده‌های تاریخی نگه داشته می‌شوند."
        else:
            title = "باطل‌سازی دسته‌کلید"
            copy = f"دسته‌کلید «{key['reminder']}» باطل شود؟ این کار مانع استفادهٔ تازه می‌شود، اما کلید برای وارسی داده‌های تاریخی نگه داشته خواهد شد."
        if not confirm_dialog(self, title, copy):
            return
        try:
            state = self.ctx.service.set_keyset_status(key["uuid"], status)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.status", "keys")
        self._apply(state)
        self.ctx.toast(
            self.tr("وضعیت دسته‌کلید به «منسوخ» تغییر کرد؛ داده‌های آن نگه داشته شد." if status == "deprecated"
                    else "دسته‌کلید باطل شد و برای وارسی تاریخی نگه داشته شد."),
            "success",
        )

    def _create_keyset(self) -> None:
        try:
            state = self.ctx.service.add_keyset(self.new_key_reminder.text().strip(), self.new_key_description.toPlainText())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.create", "keys")
        self._apply(state)
        self.new_key_reminder.clear()
        self.new_key_description.clear()
        self.ctx.toast(self.tr("دسته‌کلید مستقل ساخته شد."), "success")

    def _rotate_keyset(self) -> None:
        old_id = self.rotate_old.currentData()
        reminder = self.rotate_reminder.text().strip()
        if not old_id or not reminder:
            self.ctx.toast(self.tr("دسته‌کلید قدیمی و نام یادآور نسل تازه را مشخص کنید."), "error"); return
        if not confirm_dialog(
            self, "به‌روزرسانی نسل کلید",
            "نسل قبلی حفظ و برای عملیات جدید بازنشسته می‌شود. کلید تازه مستقل است و ارتباط عمومی با کلید قبلی فقط با بیانیهٔ جداگانه ایجاد خواهد شد.",
        ):
            return
        try:
            state = self.ctx.service.rotate_keyset(old_id, reminder, self.rotate_description.toPlainText())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.rotate", "keys")
        self._apply(state)
        self.rotate_reminder.clear()
        self.rotate_description.clear()
        self.ctx.toast(self.tr("نسل تازه ساخته شد؛ نسل قبلی برای رمزگشایی و بررسی امضا حفظ شد."), "success")

    def _export_with_confirm(self, private_key: bool) -> None:
        state = self.ctx.state
        key = next((item for item in state.get("keysets", []) if item["uuid"] == state.get("selected_keyset_uuid")), None)
        if private_key and key is None:
            self.ctx.toast(self.tr("ابتدا دسته‌کلید را انتخاب کنید."), "error"); return
        result_data: dict[str, Any] = {}

        def submit(account_password: str, file_password: str) -> None:
            with self.ctx.service.confirm_export(account_password):
                if private_key:
                    result_data["bytes"] = self.ctx.service.export_keyset(key["uuid"], file_password)
                else:
                    result_data["bytes"] = self.ctx.service.export_backup(file_password)

        title = self.tr("خروجی کلید خصوصی" if private_key else "پشتیبان کامل حساب")
        target = (
            f"{self.tr('حساب')} «{state.get('active_account_reminder', '')}»"
            + (f" · {self.tr('دسته‌کلید')} «{key['reminder']}»" if private_key else f" · {self.tr('همهٔ دسته‌کلیدها، مخاطبان و گروه‌ها')}")
        )
        dialog = ExportConfirmDialog(self, title, target, self.tr, submit)
        if dialog.exec() != dialog.DialogCode.Accepted or "bytes" not in result_data:
            return
        default_name = f"{key['reminder']}-private.kelid" if private_key else f"{state.get('active_account_reminder', 'account')}-backup.kelid"
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ پرونده"), default_name, "Kelid (*.kelid);;All files (*)")
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, result_data["bytes"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        action = "api.keysets.export-private" if private_key else "api.backup.export"
        self.ctx.record_success(action, "keys" if private_key else "backup")
        self.ctx.toast(
            self.tr("دسته‌کلید رمزنگاری‌شده ذخیره و بازبینی شد: {path}" if private_key
                    else "پشتیبان رمزنگاری‌شده ذخیره و بازبینی شد: {path}", path=str(saved)),
            "success",
        )

    def _export_transition(self) -> None:
        old_id = self.transition_old.currentData()
        new_id = self.transition_new.currentData()
        if not old_id or not new_id or old_id == new_id:
            self.ctx.toast(self.tr("دو دسته‌کلید متفاوت انتخاب کنید."), "error"); return
        if not confirm_dialog(self, "پیوند هویت‌ها", "این بیانیه به‌طور عمومی ثابت می‌کند دو کلید به یک هویت تعلق دارند. فقط در صورت قصد آگاهانه ادامه دهید."):
            return
        try:
            data = self.ctx.service.export_key_transition(old_id, new_id, self.transition_reason.text())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ پرونده"), "key-transition.kelid", "Kelid (*.kelid);;All files (*)")
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, data)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.transition", "keys")
        self.ctx.toast(self.tr("بیانیهٔ انتقال ذخیره و بازبینی شد: {path}", path=str(saved)), "success")

    def _verify_transition(self) -> None:
        clear_layout(self.transition_result_layout)
        self.transition_result.show()
        path_text = self.transition_file_edit.text().strip()
        if not path_text:
            self.transition_result_layout.addWidget(label(self.tr("پروندهٔ بیانیهٔ مهاجرت را انتخاب کنید."), "bad", wrap=True))
            return
        try:
            raw = Path(path_text).read_bytes()
            details = self.ctx.service.verify_key_transition(raw)
        except Exception as exc:
            self.ctx.record_failure("api.keysets.transition.verify", "keys", type(exc).__name__)
            self.transition_result_layout.addWidget(label(self.tr(str(exc)), "bad", wrap=True))
            return
        self.ctx.record_success("api.keysets.transition.verify", "keys")
        tr = self.tr
        self.transition_result_layout.addWidget(label(tr("امضای کلید پیشین و اثبات مالکیت کلید تازه معتبر است."), "ok", wrap=True))
        self.transition_result_layout.addWidget(label(
            f"{tr('زمان')}: {details.get('created_at') or '—'} · {tr('اثر انگشت پیشین')}: {details.get('old_fingerprint')} · {tr('اثر انگشت تازه')}: {details.get('new_fingerprint')}",
            "fingerprint", wrap=True, selectable=True,
        ))
        self.transition_result_layout.addWidget(label(
            f"{tr('دلیل گذار')}: {details.get('migration_reason') or tr('بیان نشده')} · {tr('نسل')} {tr.number(details.get('old_generation') or 0)} ← {tr.number(details.get('new_generation') or 0)}"
            f" · {tr('ساختار')} {tr.number(details.get('old_key_structure_version') or 0)} ← {tr.number(details.get('new_key_structure_version') or 0)}",
            "muted", wrap=True,
        ))
        self.transition_result_layout.addWidget(label(tr("مخاطبی که این کلید پیشین به او تعلق دارد"), "label"))
        select = QComboBox()
        for contact in self.ctx.state.get("contacts", []):
            select.addItem(contact["reminder"], contact["uuid"])
        self.transition_result_layout.addWidget(select)
        accept = button(tr("پذیرش دستی کلید تازه"), "primary", small=True)
        accept.setEnabled(bool(self.ctx.state.get("contacts")))
        def do_accept() -> None:
            if select.currentData() is None:
                return
            if not confirm_dialog(self, "پذیرش کلید تازه", "این کار پس از تطبیق اثر انگشت کلید پیشین، کلید تازه را به همان مخاطب می‌افزاید. نسل‌های قبلی نگهداری می‌شوند و برای پیام‌های تازه به‌طور پیش‌فرض از کلید تازه استفاده می‌شود. ادامه می‌دهید؟"):
                return
            try:
                state = self.ctx.service.accept_key_transition(select.currentData(), raw)
            except Exception as exc:
                self.ctx.toast(self.tr(str(exc)), "error"); return
            self.ctx.record_success("api.keysets.transition.accept", "keys")
            self._apply(state)
            self.ctx.toast(self.tr("کلید تازه به مخاطب افزوده شد؛ نسل‌های پیشین نگهداری شدند."), "success")
            accept.setEnabled(False)
        accept.clicked.connect(do_accept)
        self.transition_result_layout.addWidget(accept, 0, Qt.AlignmentFlag.AlignRight if tr.is_rtl else Qt.AlignmentFlag.AlignLeft)

    def _import_keyset(self) -> None:
        path_text = self.import_file_edit.text().strip()
        if not path_text:
            self.ctx.toast(self.tr("پروندهٔ کلید رمز‌شده را انتخاب کنید."), "error"); return
        try:
            raw = Path(path_text).read_bytes()
            state = self.ctx.service.import_keyset(raw, self.import_password.text(), self.import_reminder.text().strip())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.import-private", "keys")
        self._apply(state)
        self.import_file_edit.clear()
        self.import_password.clear()
        self.import_reminder.clear()
        self.ctx.toast(self.tr("دسته‌کلید وارد شد و UUID محلی تازه گرفت."), "success")


class ContactsPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            tr("کلیدهای همگانی مخاطبان"), tr("کلید عمومی مخاطب را وارد کنید."),
            tr("برای ارتباط یک‌به‌یک یا گروهی، هر فرد پرونده .kelid خود را از راهی امن به دیگران می‌دهد. پرونده عمومی شامل نام، شناسهٔ یکتا یا یادآور نیست."),
        ))
        grid = QHBoxLayout()
        grid.setSpacing(16)
        add_card = Card()
        add_card.body.addLayout(card_heading(tr("افزودن مخاطب"), tr("درون‌بری کلید همگانی")))
        self.contact_reminder = QLineEdit()
        self.contact_reminder.setPlaceholderText(tr("یک واژهٔ غیرتوصیفی"))
        add_card.body.addWidget(label(tr("نام یادآور محلی"), "label"))
        add_card.body.addWidget(self.contact_reminder)
        self.contact_description = QLineEdit()
        self.contact_description.setPlaceholderText(tr("اختیاری؛ چیزی درباره هویت واقعی ننویسید"))
        add_card.body.addWidget(label(tr("توضیحات محلی"), "label"))
        add_card.body.addWidget(self.contact_description)
        add_card.body.addWidget(label(tr("پروندهٔ کلید عمومی"), "label"))
        picker, self.contact_file_edit, _ = file_picker_row(
            caption=tr("گزینش پرونده"), filters="Kelid (*.kelid *.kpub);;JSON (*.json);;All files (*)", tr=tr,
        )
        add_card.body.addWidget(picker)
        add_card.body.addWidget(PanelBox(tr("نام محلی فقط در این حساب نمایش داده می‌شود. در پیام رمزنگاری‌شده به مخاطب یا سرور منتقل نمی‌شود."), kind="warning"))
        self.import_contact_button = button(tr("واردکردن کلید عمومی"), "primary")
        self.import_contact_button.clicked.connect(self._import_contact)
        add_card.body.addWidget(self.import_contact_button)
        grid.addWidget(add_card, 1)
        share_card = Card()
        share_card.body.addLayout(card_heading(tr("اشتراک کلید عمومی شما"), tr("هم‌رسانی کلید همگانی")))
        share_card.body.addWidget(label(tr("یک دسته‌کلید را انتخاب کنید و پرونده .kelid را برای مخاطب بفرستید. این پرونده عمداً عمومی است و شامل کلید خصوصی یا نام یادآور نیست."), "muted", wrap=True))
        share_card.body.addWidget(label(tr("دسته‌کلید"), "label"))
        self.share_select = QComboBox()
        share_card.body.addWidget(self.share_select)
        self.share_button = button(tr("ذخیرهٔ کلید عمومی"), "outline")
        self.share_button.clicked.connect(self._share_public)
        share_card.body.addWidget(self.share_button)
        grid.addWidget(share_card, 1)
        self.body.addLayout(grid)
        list_card = Card()
        list_card.body.addLayout(card_heading(tr("مخاطبان محلی"), tr("دفترچهٔ مخاطبان")))
        self.contact_host = QWidget()
        self.contact_layout = QVBoxLayout(self.contact_host)
        self.contact_layout.setContentsMargins(0, 0, 0, 0)
        self.contact_layout.setSpacing(8)
        list_card.body.addWidget(self.contact_host)
        self.body.addWidget(list_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        state = self.ctx.state
        tr = self.tr
        keysets = state.get("keysets") or []
        selected_id = state.get("selected_keyset_uuid")
        self.share_select.blockSignals(True)
        self.share_select.clear()
        for key in keysets:
            self.share_select.addItem(key["reminder"], key["uuid"])
        if selected_id:
            index = self.share_select.findData(selected_id)
            if index >= 0:
                self.share_select.setCurrentIndex(index)
        self.share_select.blockSignals(False)
        clear_layout(self.contact_layout)
        # Self
        self_row = QFrame()
        self_row.setObjectName("ListRow")
        self_row.setProperty("accent", True)
        layout = QHBoxLayout(self_row)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.addWidget(label(state.get("active_account_reminder") or tr("حساب فعال"), "strong"))
        layout.addWidget(label(tr("خودم"), "tagGreen"))
        layout.addStretch(1)
        self.contact_layout.addWidget(self_row)
        for account in state.get("local_accounts") or []:
            row = QFrame()
            row.setObjectName("ListRow")
            row.setProperty("info", True)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 11, 14, 11)
            row_layout.setSpacing(8)
            main = QVBoxLayout()
            main.setSpacing(2)
            main.addWidget(label(account["reminder"], "strong"))
            main.addWidget(label(tr("حساب هم‌دستگاه"), "tagInfo"))
            if account.get("fingerprint"):
                main.addWidget(label(account["fingerprint"], "fingerprint", wrap=True, selectable=True))
            row_layout.addLayout(main, 1)
            pick = button(tr("گزینش برای پیام"), "outline", small=True)
            pick.clicked.connect(lambda _c=False, account=account: self._pick_for_message(account["uuid"]))
            row_layout.addWidget(pick)
            self.contact_layout.addWidget(row)
        for contact in state.get("contacts") or []:
            row = QFrame()
            row.setObjectName("ListRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 11, 14, 11)
            row_layout.setSpacing(8)
            main = QVBoxLayout()
            main.setSpacing(3)
            main.addWidget(label(contact["reminder"], "strong", wrap=True))
            main.addWidget(label(contact["fingerprint"], "fingerprint", wrap=True, selectable=True))
            main.addWidget(label(
                f"{tr('وضعیت کلید کنونی')}: {key_status_label(tr, contact.get('status') or 'active')}",
                "muted",
            ))
            versions = contact.get("key_versions") or [{
                "fingerprint": contact.get("fingerprint"), "status": contact.get("status") or "active",
                "generation": contact.get("generation", 1),
            }]
            for original in versions:
                version = dict(original)
                if version.get("fingerprint") == contact.get("fingerprint"):
                    version["status"] = contact.get("status") or "active"
                line = QHBoxLayout()
                line.setSpacing(4)
                line.addWidget(label(
                    f"{tr('نسل')} {tr.number(version.get('generation') or 0)} · {key_status_label(tr, version.get('status'))} · {version.get('fingerprint') or tr('اثر انگشت در دسترس نیست')}",
                    "micro",
                ), 1)
                if version.get("fingerprint") and version.get("status") != "revoked":
                    deprecate = button(tr("منسوخ"), "quiet", small=True)
                    deprecate.setEnabled(version.get("status") != "deprecated")
                    deprecate.clicked.connect(lambda _c=False, contact=contact, version=version: self._set_contact_key_status(contact, version, "deprecated"))
                    revoke = button(tr("باطل"), "quiet", small=True)
                    revoke.clicked.connect(lambda _c=False, contact=contact, version=version: self._set_contact_key_status(contact, version, "revoked"))
                    line.addWidget(deprecate)
                    line.addWidget(revoke)
                main_widget = QWidget()
                main_widget.setLayout(line)
                main.addWidget(main_widget)
            if contact.get("description"):
                main.addWidget(label(contact["description"], "muted", wrap=True))
            row_layout.addLayout(main, 1)
            delete = button(tr("حذف مخاطب"), "quiet", small=True)
            delete.clicked.connect(lambda _c=False, contact=contact: self._delete_contact(contact))
            row_layout.addWidget(delete, 0, Qt.AlignmentFlag.AlignTop)
            self.contact_layout.addWidget(row)

    def _pick_for_message(self, account_uuid: str) -> None:
        self.ctx.go("message")
        page = self.ctx.pages.get("message")
        if page is not None:
            page.select_recipient(account_uuid)

    def _import_contact(self) -> None:
        path_text = self.contact_file_edit.text().strip()
        if not path_text:
            self.ctx.toast(self.tr("پروندهٔ کلید عمومی را انتخاب کنید."), "error"); return
        try:
            raw = Path(path_text).read_bytes()
            state = self.ctx.service.add_contact(self.contact_reminder.text(), raw, self.contact_description.text())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.contacts.import", "contacts")
        self.ctx.apply_state(state)
        self.contact_reminder.clear()
        self.contact_description.clear()
        self.contact_file_edit.clear()
        self.ctx.toast(self.tr("کلید عمومی مخاطب در خزانهٔ رمزنگاری‌شده ذخیره شد."), "success")

    def _share_public(self) -> None:
        uuid_value = self.share_select.currentData()
        if not uuid_value:
            self.ctx.toast(self.tr("ابتدا دسته‌کلید را انتخاب کنید."), "error"); return
        try:
            data = self.ctx.service.export_public_key(uuid_value)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ کلید عمومی"), "public-key.kelid", "Kelid (*.kelid);;All files (*)")
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, data)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.keysets.export-public", "contacts")
        self.ctx.toast(self.tr("کلید عمومی مخاطب ذخیره شد: {path}", path=str(saved)), "success")

    def _set_contact_key_status(self, contact: dict[str, Any], version: dict[str, Any], status: str) -> None:
        fp = version.get("fingerprint", "")
        if status == "deprecated":
            title = "منسوخ‌کردن کلید مخاطب"
            copy = f"کلید {fp} دیگر برای پیام تازه پذیرفته نشود؟ تاریخچه برای وارسی امضا باقی می‌ماند."
        else:
            title = "باطل‌سازی کلید مخاطب"
            copy = f"کلید {fp} باطل شود؟ این کلید حذف نمی‌شود و تنها برای وارسی پیام‌های تاریخی می‌ماند."
        if not confirm_dialog(self, title, copy):
            return
        try:
            state = self.ctx.service.set_contact_key_status(contact["uuid"], fp, status)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.contacts.key-status", "contacts")
        self.ctx.apply_state(state)
        self.ctx.toast(
            self.tr("کلید مخاطب منسوخ شد و در تاریخچه باقی ماند." if status == "deprecated"
                    else "کلید مخاطب باطل شد؛ تاریخچهٔ آن نگه داشته شد."),
            "success",
        )

    def _delete_contact(self, contact: dict[str, Any]) -> None:
        if not confirm_dialog(self, "حذف مخاطب", f"کلید عمومی {contact['reminder']} از این خزانه برداشته شود؟ این کار فقط با تأیید دستی انجام می‌شود."):
            return
        try:
            state = self.ctx.service.delete_contact(contact["uuid"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.contacts.delete", "contacts")
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("مخاطب از دفترچهٔ این حساب حذف شد."), "success")


class GroupsPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.member_boxes: dict[str, QCheckBox] = {}
        self.selected_members: set[str] = set()
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            tr("رمزنگاری چندگیرنده‌ای (MULTI-RECIPIENT ENCRYPTION)"), tr("یک بسته برای چند گیرنده."),
            tr("هر عضو گروه با کلید خصوصی خودش همان بسته را باز می‌کند. نام، شناسه و تعداد گیرندگان از هدر بیرونی قابل‌استخراج نیست."),
            tr("تعداد جایگاه‌های رمزنگاری‌شده ثابت است، اما اندازهٔ پرونده و الگوی ارسال ممکن است همچنان اطلاعات جانبی افشا کند."),
        ))
        grid = QHBoxLayout()
        grid.setSpacing(16)
        create_card = Card()
        create_card.body.addLayout(card_heading(tr("گروه محلی بساز"), tr("ساخت گروه")))
        self.group_name = QLineEdit()
        self.group_name.setPlaceholderText(tr("نام غیرتوصیفی"))
        create_card.body.addWidget(label(tr("نام یادآور گروه"), "label"))
        create_card.body.addWidget(self.group_name)
        create_card.body.addWidget(label(tr("اعضای گروه (حداکثر ۷ نفر)"), "label"))
        self.members_host = QWidget()
        self.members_layout = QVBoxLayout(self.members_host)
        self.members_layout.setContentsMargins(0, 0, 0, 0)
        self.members_layout.setSpacing(6)
        create_card.body.addWidget(self.members_host)
        self.create_button = button(tr("ساخت گروه"), "primary")
        self.create_button.clicked.connect(self._create_group)
        create_card.body.addWidget(self.create_button)
        grid.addWidget(create_card, 1)
        info_card = Card()
        info_card.body.addLayout(card_heading(tr("محرمانگی گیرندگان"), tr("روش کار")))
        info_card.body.addWidget(label(tr("در قالب فعلی، هفت جایگاه هم‌اندازه برای کلیدهای RSA وجود دارد. جایگاه‌های خالی با دادهٔ تصادفی پر می‌شوند؛ گیرنده‌ها شناسه یا نام یکدیگر را در پرونده نمی‌بینند."), "muted", wrap=True))
        info_card.body.addWidget(label(tr("برای رمزگشایی گروهی، بسته را هر عضو دریافت می‌کند و با خزانهٔ خودش باز می‌کند. این نسخه هماهنگ‌سازی، مدیریت عضویت یا پیام‌رسان داخلی ندارد."), "muted", wrap=True))
        grid.addWidget(info_card, 1)
        self.body.addLayout(grid)
        list_card = Card()
        list_card.body.addLayout(card_heading(tr("گروه‌های ساخته‌شده"), tr("گروه‌های همین دستگاه")))
        self.group_host = QWidget()
        self.group_layout = QVBoxLayout(self.group_host)
        self.group_layout.setContentsMargins(0, 0, 0, 0)
        self.group_layout.setSpacing(8)
        list_card.body.addWidget(self.group_host)
        self.body.addWidget(list_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        state = self.ctx.state
        tr = self.tr
        contacts = state.get("contacts") or []
        self.selected_members = {member for member in self.selected_members if any(contact["uuid"] == member for contact in contacts)}
        clear_layout(self.members_layout)
        self.member_boxes = {}
        if not contacts:
            empty = label(tr("ابتدا حداقل یک مخاطب وارد کنید."), "micro")
            empty.setObjectName("EmptyHint")
            self.members_layout.addWidget(empty)
        else:
            for contact in contacts:
                frame = QFrame()
                frame.setObjectName("SelectionRow")
                layout = QHBoxLayout(frame)
                layout.setContentsMargins(11, 8, 11, 8)
                box = QCheckBox(contact["reminder"])
                box.setChecked(contact["uuid"] in self.selected_members)
                box.toggled.connect(lambda checked, uuid=contact["uuid"]: self._member_toggled(uuid, checked))
                layout.addWidget(box)
                self.member_boxes[contact["uuid"]] = box
                self.members_layout.addWidget(frame)
        clear_layout(self.group_layout)
        groups = state.get("groups") or []
        if not groups:
            self.group_layout.addWidget(label(tr("هنوز گروهی ساخته نشده است."), "muted"))
        for group in groups:
            row = QFrame()
            row.setObjectName("ListRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 11, 14, 11)
            main = QVBoxLayout()
            main.setSpacing(2)
            main.addWidget(label(group["name"], "strong"))
            main.addWidget(label(f"{tr.number(group.get('members', 0))} {tr('عضو')} · {tr('اطلاعات گروه فقط در خزانهٔ همین دستگاه نگهداری می‌شود.')}", "micro", wrap=True))
            layout.addLayout(main, 1)
            delete = button(tr("حذف"), "quiet", small=True)
            delete.clicked.connect(lambda _c=False, group=group: self._delete_group(group))
            layout.addWidget(delete)
            self.group_layout.addWidget(row)

    def _member_toggled(self, uuid_value: str, checked: bool) -> None:
        if checked:
            self.selected_members.add(uuid_value)
        else:
            self.selected_members.discard(uuid_value)

    def _create_group(self) -> None:
        members = [uuid_value for uuid_value, box in self.member_boxes.items() if box.isChecked()]
        try:
            state = self.ctx.service.create_group(self.group_name.text(), members)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.groups.create", "groups")
        self.group_name.clear()
        self.selected_members.clear()
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("گروه محلی ساخته شد."), "success")

    def _delete_group(self, group: dict[str, Any]) -> None:
        if not confirm_dialog(self, "حذف گروه", f"گروه {group['name']} حذف شود؟"):
            return
        try:
            state = self.ctx.service.delete_group(group["uuid"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.groups.delete", "groups")
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("گروه حذف شد."), "success")
