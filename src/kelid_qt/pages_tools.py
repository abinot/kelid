"""Plugins, backup/account management and audit pages."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from kelid.tools import MAX_BINARY
from kelid.transfer import read_bounded

from .base import (
    PageBase,
    format_timestamp,
    key_status_label,
    operation_label,
    save_bytes_atomic,
    section_intro,
)
from .dialogs import (
    ExportConfirmDialog,
    PasswordInput,
    PluginConsentDialog,
    PluginEditorDialog,
    PluginPreviewDialog,
    PluginRunnerDialog,
)
from .icons import accent_icon, icon
from .pages_crypto import confirm_dialog
from .theme import TOKENS
from .widgets import (
    Card,
    Divider,
    PanelBox,
    button,
    card_heading,
    clear_layout,
    encoding_picker,
    label,
)


class ToolsPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        tr = self.tr
        card = Card()
        card.body.addWidget(label(tr("نویسه‌گردانی جای رمزنگاری را نمی‌گیرد."), "muted", wrap=True))
        self.input = QPlainTextEdit()
        self.input.setProperty("mono", True)
        self.input.setPlaceholderText(tr("نوشته را اینجا بگذارید…"))
        card.body.addWidget(self.input)
        row = QHBoxLayout()
        self.encoding = encoding_picker(tr)
        row.addWidget(self.encoding)
        for action, name in (("encode", "نویسه‌گردانی"), ("decode", "بازگردانی نوشته"),
                             ("stats", "شمارش نوشته"), ("hash", "اثرانگشت (SHA-256)")):
            run = button(tr(name), "primary" if action == "encode" else "outline")
            run.clicked.connect(lambda _, op=action: self.run(op))
            row.addWidget(run)
        row.addStretch(1)
        card.body.addLayout(row)
        inspect = button(tr("وارسی پرونده و اثرانگشت (تا ۲ مِبی‌بایت)"), "outline", icon_name="i-inspect")
        inspect.clicked.connect(lambda: self.run("inspect-file"))
        card.body.addWidget(inspect)
        self.output = QPlainTextEdit()
        self.output.setProperty("mono", True)
        self.output.setReadOnly(True)
        card.body.addWidget(self.output)
        self.copy = button(tr("رونوشت"), "outline", icon_name="i-copy")
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.output.toPlainText()))
        actions = QHBoxLayout()
        actions.addWidget(self.copy)
        self.reuse = button(tr("انتقال به ورودی"), "outline")
        self.reuse.clicked.connect(self._use_output)
        actions.addWidget(self.reuse)
        card.body.addLayout(actions)
        self.input.textChanged.connect(self.output.clear)
        self.encoding.currentIndexChanged.connect(lambda: self.output.clear())
        self.output.textChanged.connect(self._update_actions)
        self.reuse.setEnabled(False)
        self.copy.setEnabled(False)
        self.body.addWidget(card)
        self.body.addStretch(1)

    def _update_actions(self) -> None:
        enabled = not self.output.document().isEmpty()
        self.copy.setEnabled(enabled)
        self.reuse.setEnabled(enabled)

    def _use_output(self) -> None:
        self.input.setPlainText(self.output.toPlainText())
        self.input.setFocus()

    def reset_account_state(self) -> None:
        self.input.clear()
        self.output.clear()

    def run(self, action: str) -> None:
        self.output.clear()
        try:
            body = {"text": self.input.toPlainText()}
            if action in ("encode", "decode"):
                body["encoding"] = self.encoding.currentData()
            elif action == "inspect-file":
                path, _ = QFileDialog.getOpenFileName(self, self.tr("گزینش پرونده"))
                if not path:
                    return
                body = {"data": base64.b64encode(read_bounded(Path(path), MAX_BINARY)).decode("ascii")}
            result = self.ctx.service.tools_request(action, body)
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error")
            return
        if action == "stats":
            fields = {"characters": "نویسه", "words": "واژه", "lines": "سطر", "bytes": "بایت"}
            text = "\n".join(f"{self.tr.number(result[key])} {self.tr(unit)}" for key, unit in fields.items())
        elif "sha256" in result:
            text = f"{result['sha256']}\n{self.tr.number(result['size'])} {self.tr('بایت')}"
            info = result.get("kelid")
            if info:
                text += f"\n{self.tr(info['label'])} · {self.tr('نسخه')} {self.tr.number(info['version'])}"
        else:
            text = result["text"]
        self.output.setPlainText(text)


class PluginsPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.capabilities: dict[str, Any] = {}
        self.catalog: list[dict[str, Any]] = []
        self._build()

    def _build(self) -> None:
        tr = self.tr
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("جست‌وجوی افزونه…"))
        self.search.textChanged.connect(self._render)
        toolbar.addWidget(self.search, 1)
        self.filter = QComboBox()
        for value, caption in (
            ("all", "همه"), ("enabled", "فعال"), ("disabled", "غیرفعال"),
        ):
            self.filter.addItem(tr(caption), value)
        self.filter.currentIndexChanged.connect(self._render)
        toolbar.addWidget(self.filter)
        self.import_button = button(tr("نصب از پرونده"), "outline")
        self.import_button.clicked.connect(self._import_file)
        toolbar.addWidget(self.import_button)
        self.build_button = button(tr("ساخت افزونه"), "primary", icon_name="i-plus")
        self.build_button.clicked.connect(lambda: self._edit_plugin(None))
        toolbar.addWidget(self.build_button)
        self.body.addLayout(toolbar)
        meta = QHBoxLayout()
        self.summary = label(tr("در حال دریافت افزونه‌ها…"), "muted")
        meta.addWidget(self.summary)
        meta.addStretch(1)
        self.disable_all_button = button(tr("غیرفعال‌سازی همه"), "quiet", small=True)
        self.disable_all_button.setEnabled(False)
        self.disable_all_button.clicked.connect(self._disable_all)
        meta.addWidget(self.disable_all_button)
        self.body.addLayout(meta)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.list_host = QWidget()
        self.list_layout = QGridLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setHorizontalSpacing(14)
        self.list_layout.setVerticalSpacing(14)
        self.body.addWidget(self.list_host)
        self.body.addWidget(label(tr("افزونه‌ها فقط با انتخاب شما روی همین دستگاه اجرا می‌شوند. تنظیمات هر حساب جداست."), "micro", wrap=True))
        self.save_status = label("", "micro", wrap=True)
        self.body.addWidget(self.save_status)
        self.body.addStretch(1)

    def refresh(self) -> None:
        self.error.hide()
        if not self.ctx.state.get("unlocked"):
            self.catalog = []
            self.summary.setText(tr := self.tr("نامشخص"))
            clear_layout(self.list_layout)
            self.import_button.setEnabled(False)
            self.build_button.setEnabled(False)
            self.disable_all_button.setEnabled(False)
            return
        try:
            self.capabilities = self.ctx.service.plugin_request("capabilities", {})
            result = self.ctx.service.plugin_request("list", {})
            self.catalog = result.get("plugins", [])
        except Exception as exc:
            self.summary.setText("")
            self.error.setText(self.tr(str(exc)))
            self.error.show()
            return
        self.import_button.setEnabled(True)
        self.build_button.setEnabled(True)
        self._render()

    def _plugin_request(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            result = self.ctx.service.plugin_request(action, body)
        except Exception as exc:
            self.ctx.record_failure("api.plugins." + action, "plugins", type(exc).__name__)
            raise
        self.ctx.record_success("api.plugins." + action, "plugins")
        return result

    def _permitted(self, plugin: dict[str, Any]) -> list[str]:
        permissions = self.capabilities.get("permissions", {})
        return [op for op in plugin.get("operations", []) if permissions.get(op, {}).get("id") in plugin.get("grants", [])]

    def _describe_steps(self, steps: list[str]) -> str:
        labels = self.capabilities.get("steps", {})
        return " ← ".join(self.tr(labels.get(step, step)) for step in steps)

    def _render(self) -> None:
        tr = self.tr
        needle = self.search.text().strip().casefold()
        filter_value = self.filter.currentData() or "all"
        visible = []
        for plugin in self.catalog:
            if filter_value != "all" and plugin["enabled"] != (filter_value == "enabled"):
                continue
            if needle and needle not in plugin.get("id", "").casefold() and needle not in plugin.get("name", "").casefold():
                continue
            visible.append(plugin)
        enabled_count = sum(1 for plugin in self.catalog if plugin.get("enabled"))
        self.summary.setText(
            f"{tr.number(len(visible))} {tr('افزونه در فهرست')} · {tr.number(enabled_count)} {tr('فعال در حساب')}"
        )
        self.disable_all_button.setEnabled(enabled_count > 0)
        clear_layout(self.list_layout)
        if not visible:
            self.list_layout.addWidget(label(tr("افزونه‌ای با این مشخصات پیدا نشد."), "muted"), 0, 0, 1, 2)
            return
        for index, plugin in enumerate(visible):
            card = Card(margins=(20, 16, 20, 16), spacing=6)
            header = QHBoxLayout()
            quick = QLabel()
            quick.setFixedSize(26, 26)
            quick.setAlignment(Qt.AlignmentFlag.AlignCenter)
            quick.setStyleSheet("background-color: #161a1a; border-radius: 6px;")
            quick.setPixmap(accent_icon("i-plugins", 15).pixmap(15, 15))
            header.addWidget(quick)
            status_text = tr("فعال") if plugin["enabled"] else tr("غیرفعال")
            header.addWidget(label(status_text, "ok" if plugin.get("enabled") else "muted"))
            header.addStretch(1)
            header.addWidget(label(tr("شخصی"), "tag"))
            card.body.addLayout(header)
            card.body.addWidget(label(plugin.get("name", plugin.get("id", "")), "h3", wrap=True))
            source = label(
                f"{tr('نسخهٔ {v}', v=tr.number(plugin['version']))} · {plugin['id']}",
                "micro",
            )
            source.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            card.body.addWidget(source)
            description = self._describe_steps(plugin["steps"])
            card.body.addWidget(label(description, "micro", wrap=True))
            permissions = self.capabilities["permissions"]
            permitted = [tr(permissions[op]["label"]) for op in self._permitted(plugin)]
            scope_text = f"{tr('مجوز فعال')} · {'، '.join(permitted)}" if permitted else tr("بدون مجوز فعال")
            card.body.addWidget(label(scope_text, "muted", wrap=True))
            actions = QHBoxLayout()
            actions.setSpacing(6)
            buttons = []
            if plugin["retired"]:
                card.body.addWidget(label(tr("این گام کنار گذاشته شده است. از ابزار اثرانگشت بهره بگیرید."), "muted", wrap=True))
            elif plugin["enabled"]:
                buttons.append(("اجرا", self._run_plugin))
                buttons.append(("غیرفعال‌سازی", lambda p: self._simple_action("disable", p, "افزونه غیرفعال شد.")))
            else:
                buttons.append(("فعال‌سازی", self._enable_plugin))
            if not plugin["retired"]:
                buttons.append(("ویرایش", self._edit_plugin))
            buttons.extend([("خروجی", self._export_plugin), ("حذف", self._remove_plugin)])
            for i, (title, callback) in enumerate(buttons):
                btn = button(tr(title), "quiet" if i else "primary", small=True)
                btn.clicked.connect(lambda _c=False, p=plugin, action=callback: action(p))
                actions.addWidget(btn)
            actions.addStretch(1)
            card.body.addLayout(actions)
            self.list_layout.addWidget(card, index // 2, index % 2)

    def _simple_action(self, action: str, plugin: dict[str, Any], success_message: str) -> None:
        try:
            self._plugin_request(action, {"id": plugin["id"]})
        except Exception as exc:
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.error.hide()
        self.ctx.refresh_state()
        self.ctx.toast(self.tr(success_message), "success")

    def _enable_plugin(self, plugin: dict[str, Any]) -> None:
        def submit(grant: str) -> None:
            self._plugin_request("enable", {"id": plugin["id"], "version": str(plugin["version"]), "grant": grant})
            self.ctx.refresh_state()
            self.ctx.toast(self.tr("افزونه فعال شد."), "success")

        dialog = PluginConsentDialog(self, plugin, self.capabilities, self.tr, submit)
        dialog.exec()

    def _run_plugin(self, plugin: dict[str, Any]) -> None:
        def run_operation(action: str, body: dict[str, Any]) -> dict[str, Any]:
            return self._plugin_request(action, body)

        dialog = PluginRunnerDialog(self, plugin, self.capabilities, self.tr, run_operation)
        dialog.exec()

    def _remove_plugin(self, plugin: dict[str, Any]) -> None:
        if not confirm_dialog(self, "حذف افزونه", f"«{plugin.get('name', plugin['id'])}» از این حساب حذف شود؟"):
            return
        self._simple_action("remove", plugin, "افزونه از این حساب حذف شد.")

    def _disable_all(self) -> None:
        if not confirm_dialog(self, "غیرفعال‌سازی همه", "مجوزهای همهٔ افزونه‌های این حساب لغو شوند؟ تعریف آن‌ها حفظ می‌شود."):
            return
        try:
            self._plugin_request("disable-all", {})
        except Exception as exc:
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.ctx.refresh_state()
        self.ctx.toast(self.tr("همهٔ افزونه‌های حساب غیرفعال شدند."), "success")

    def _export_plugin(self, plugin: dict[str, Any]) -> None:
        try:
            result = self._plugin_request("export", {"id": plugin["id"]})
        except Exception as exc:
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        manifest = result.get("manifest", "")
        picked, _ = QFileDialog.getSaveFileName(self, self.tr("ذخیرهٔ پرونده"), plugin["id"] + ".kelidplugin", "Kelid Plugin (*.kelidplugin);;JSON (*.json);;All files (*)")
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, manifest.encode("utf-8"))
        except Exception as exc:
            self.save_status.setText(self.tr(str(exc))); return
        self.save_status.setText(f"{self.tr('ذخیره شد')}: {saved}")

    def _preview_manifest(self, raw: str, preview: dict[str, Any]) -> None:
        manifest = preview.get("manifest", {})
        installed_version = preview.get("installed_version")
        if installed_version is not None and int(installed_version) >= int(manifest.get("version", 0)):
            self.error.setText(self.tr("این شناسه نصب است. نگارش بالاتر یا شناسهٔ دیگری انتخاب کنید."))
            self.error.show()
            return

        def submit() -> None:
            action = "install-local" if installed_version is None else "update"
            self._plugin_request(action, {"manifest": raw})
            self.ctx.refresh_state()
            self.ctx.toast(
                self.tr("افزونهٔ شخصی نصب شد." if action == "install-local" else "نسخهٔ جدید نصب شد. برای اجرا دوباره فعال کنید."),
                "success",
            )

        dialog = PluginPreviewDialog(
            self, manifest, installed_version, self.capabilities.get("steps", {}), self.tr, submit,
        )
        dialog.exec()

    def _import_file(self) -> None:
        picked, _ = QFileDialog.getOpenFileName(self, self.tr("نصب از پرونده"), "", "Kelid Plugin (*.kelidplugin);;JSON (*.json);;All files (*)")
        if not picked:
            return
        try:
            raw_bytes = Path(picked).read_bytes()
            limit = int(self.capabilities.get("limits", {}).get("manifest", 8192))
            if len(raw_bytes) > limit:
                raise ValueError(self.tr("پروندهٔ شناسه و گام‌های افزونه بیش از حد بزرگ است."))
            try:
                raw = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raise ValueError(self.tr("پرونده باید متن UTF-8 معتبر باشد.")) from None
            preview = self._plugin_request("preview", {"manifest": raw})
        except Exception as exc:
            self.error.setText(self.tr(str(exc))); self.error.show(); return
        self.error.hide()
        self._preview_manifest(raw, preview)

    def _edit_plugin(self, existing: dict[str, Any] | None) -> None:
        if not self.capabilities:
            try:
                self.capabilities = self._plugin_request("capabilities", {})
            except Exception as exc:
                self.error.setText(self.tr(str(exc))); self.error.show(); return

        def preview_callback(raw: str, preview: dict[str, Any]) -> None:
            self._preview_manifest(raw, preview)

        dialog = PluginEditorDialog(self, self.ctx.service, self.capabilities, self.tr, existing, preview_callback)
        dialog.exec()


class BackupPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            tr("پشتیبان‌گیری و جابه‌جایی"), tr("پشتیبان‌گیری و انتقال حساب"),
            tr("خروجی‌ها با گذرواژهٔ مستقل رمزنگاری می‌شوند. برای بازیابی حساب، گذرواژهٔ پشتیبان و یک گذرواژهٔ تازه برای خزانه انتخاب می‌کنی."),
            tr("از دست‌دادن گذرواژهٔ پشتیبان ممکن است بازیابی اطلاعات را ناممکن کند. نسخهٔ پشتیبان را در محلی امن و جداگانه نگه دارید."),
        ))
        grid = QHBoxLayout()
        grid.setSpacing(16)
        export_card = Card()
        export_card.body.addLayout(card_heading(tr("پشتیبان کامل حساب"), tr("برون‌بری حساب")))
        self.export_button = button(tr("ذخیرهٔ پشتیبان رمزنگاری‌شده"), "primary")
        self.export_button.clicked.connect(self._export_backup)
        export_card.body.addWidget(self.export_button)
        export_card.body.addWidget(label(tr("شامل دسته‌کلیدها، مخاطبان و گروه‌ها؛ همهٔ داده‌ها رمزنگاری‌شده هستند."), "micro", wrap=True))
        grid.addWidget(export_card, 1)
        restore_card = Card()
        restore_card.body.addWidget(label(tr("بازیابی حساب"), "h3"))
        restore_card.body.addWidget(label(tr("با پروندهٔ پشتیبان و گذرواژهٔ آن، حساب را با نامی تازه روی این دستگاه بازیابی کنید."), "muted", wrap=True))
        self.restore_button = button(tr("بازیابی از پشتیبان"), "outline", icon_name="i-restore")
        self.restore_button.clicked.connect(self.ctx.open_restore_dialog)
        restore_card.body.addWidget(self.restore_button)
        grid.addWidget(restore_card, 1)
        self.body.addLayout(grid)

        account_card = Card()
        account_card.body.addLayout(card_heading(tr("ویرایش نام و توضیحات حساب"), tr("نام یادآور محلی")))
        edit_grid = QHBoxLayout()
        edit_grid.setSpacing(16)
        rename_col = QVBoxLayout()
        rename_col.setSpacing(6)
        self.reminder_edit = QLineEdit()
        self.reminder_edit.setMaxLength(40)
        rename_col.addWidget(label(tr("نام یادآور جدید"), "label"))
        rename_col.addWidget(self.reminder_edit)
        rename_button = button(tr("ذخیرهٔ نام یادآور"), "outline")
        rename_button.clicked.connect(self._rename_account)
        rename_col.addWidget(rename_button)
        edit_grid.addLayout(rename_col, 1)
        desc_col = QVBoxLayout()
        desc_col.setSpacing(6)
        self.description_edit = QPlainTextEdit()
        self.description_edit.setFixedHeight(70)
        self.description_edit.setPlaceholderText(tr("توضیحات غیرتوصیفی؛ درون خزانه رمزنگاری می‌شود."))
        desc_col.addWidget(label(tr("توضیحات خصوصی"), "label"))
        desc_col.addWidget(self.description_edit)
        desc_button = button(tr("ذخیرهٔ توضیحات"), "outline")
        desc_button.clicked.connect(self._save_description)
        desc_col.addWidget(desc_button)
        edit_grid.addLayout(desc_col, 1)
        account_card.body.addLayout(edit_grid)
        account_card.body.addWidget(PanelBox(tr("نام یادآور در فهرست محلی قابل‌خواندن است؛ توضیحات در خزانه رمزنگاری می‌شوند. در هیچ‌کدام کاربرد واقعی را ننویسید."), kind="warning"))
        self.body.addWidget(account_card)

        password_card = Card()
        password_card.body.addLayout(card_heading(tr("تغییر گذرواژهٔ حساب"), tr("مدیریت گذرواژه")))
        pw_row = QHBoxLayout()
        pw_row.setSpacing(12)
        self.old_password = PasswordInput(tr=self.tr)
        self.new_password = PasswordInput(tr=self.tr)
        self.confirm_password = PasswordInput(tr=self.tr)
        for caption, widget in (
            ("گذرواژهٔ فعلی", self.old_password), ("گذرواژهٔ جدید", self.new_password), ("تکرار گذرواژهٔ جدید", self.confirm_password),
        ):
            col = QVBoxLayout()
            col.setSpacing(5)
            col.addWidget(label(tr(caption), "label"))
            col.addWidget(widget)
            pw_row.addLayout(col, 1)
        password_card.body.addLayout(pw_row)
        change_button = button(tr("به‌روزرسانی گذرواژه"), "outline")
        change_button.clicked.connect(self._change_password)
        password_card.body.addWidget(change_button, 0, Qt.AlignmentFlag.AlignLeft if not tr.is_rtl else Qt.AlignmentFlag.AlignRight)
        password_card.body.addWidget(label(tr("هر از گاهی وضعیت گذرواژه را بازبینی کنید؛ تغییر اجباری و بی‌دلیل لازم نیست، اما در صورت احتمال افشا فوراً آن را عوض کنید."), "micro", wrap=True))
        self.body.addWidget(password_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        state = self.ctx.state
        if state.get("unlocked"):
            self.reminder_edit.setText(state.get("active_account_reminder") or "")
            self.description_edit.setPlainText(state.get("account_description") or "")

    def _export_backup(self) -> None:
        state = self.ctx.state
        result_data: dict[str, Any] = {}

        def submit(account_password: str, file_password: str) -> None:
            with self.ctx.service.confirm_export(account_password):
                result_data["bytes"] = self.ctx.service.export_backup(file_password)

        dialog = ExportConfirmDialog(
            self, self.tr("پشتیبان کامل حساب"),
            f"{self.tr('حساب')} «{state.get('active_account_reminder', '')}» · {self.tr('همهٔ دسته‌کلیدها، مخاطبان و گروه‌ها')}",
            self.tr, submit,
        )
        if dialog.exec() != dialog.DialogCode.Accepted or "bytes" not in result_data:
            return
        picked, _ = QFileDialog.getSaveFileName(
            self, self.tr("ذخیرهٔ پرونده"), f"{state.get('active_account_reminder', 'account')}-backup.kelid",
            "Kelid (*.kelid);;All files (*)",
        )
        if not picked:
            return
        try:
            saved = save_bytes_atomic(picked, result_data["bytes"])
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.backup.export", "backup")
        self.ctx.toast(self.tr("پشتیبان رمزنگاری‌شده ذخیره و بازبینی شد: {path}", path=str(saved)), "success")

    def _rename_account(self) -> None:
        try:
            state = self.ctx.service.rename_account(self.reminder_edit.text())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.accounts.rename", "backup")
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("نام یادآور حساب تغییر کرد."), "success")

    def _save_description(self) -> None:
        try:
            state = self.ctx.service.update_account_description(self.description_edit.toPlainText())
        except Exception as exc:
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.accounts.description", "backup")
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("توضیحات در خزانهٔ رمزنگاری‌شده ذخیره شد."), "success")

    def _change_password(self) -> None:
        try:
            state = self.ctx.service.change_password(
                self.old_password.text(), self.new_password.text(), self.confirm_password.text(),
            )
        except Exception as exc:
            self.ctx.record_failure("api.password.change", "backup", type(exc).__name__)
            self.ctx.toast(self.tr(str(exc)), "error"); return
        self.ctx.record_success("api.password.change", "backup")
        self.old_password.clear(); self.new_password.clear(); self.confirm_password.clear()
        self.ctx.apply_state(state)
        self.ctx.toast(self.tr("گذرواژهٔ خزانه تغییر کرد."), "success")


class AuditPage(PageBase):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._build()

    def _build(self) -> None:
        tr = self.tr
        self.body.addLayout(section_intro(
            tr("گزارش امنیتی"), tr("رویدادها و نشست‌های باز"),
            tr("این گزارش تنها فرادادهٔ رویدادها را نگه می‌دارد. گذرواژه، کلید خصوصی، نوشتهٔ پیام، نام پرونده و دادهٔ محرمانه در آن نوشته نمی‌شود."),
        ))
        sessions_card = Card()
        refresh_sessions = button(tr("نوسازی"), "outline", small=True)
        refresh_sessions.clicked.connect(self.refresh)
        sessions_card.body.addLayout(card_heading(tr("نشست‌های باز"), right=refresh_sessions))
        self.idle_policy = label("", "muted", wrap=True)
        sessions_card.body.addWidget(self.idle_policy)
        self.sessions_host = QWidget()
        self.sessions_layout = QVBoxLayout(self.sessions_host)
        self.sessions_layout.setContentsMargins(0, 0, 0, 0)
        self.sessions_layout.setSpacing(8)
        sessions_card.body.addWidget(self.sessions_host)
        self.body.addWidget(sessions_card)

        audit_card = Card()
        refresh_audit = button(tr("نوسازی گزارش"), "outline", small=True)
        refresh_audit.clicked.connect(self._load_audit)
        audit_card.body.addLayout(card_heading(tr("گزارش رویدادها"), right=refresh_audit))
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("جست‌وجو در رویدادها"))
        self.search.returnPressed.connect(self._load_audit)
        search_row.addWidget(self.search, 1)
        search_button = button(tr("جست‌وجو"), "outline")
        search_button.clicked.connect(self._load_audit)
        search_row.addWidget(search_button)
        audit_card.body.addLayout(search_row)
        self.audit_host = QWidget()
        self.audit_layout = QVBoxLayout(self.audit_host)
        self.audit_layout.setContentsMargins(0, 0, 0, 0)
        self.audit_layout.setSpacing(7)
        audit_card.body.addWidget(self.audit_host)
        self.body.addWidget(audit_card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        tr = self.tr
        state = self.ctx.state
        minutes = self.ctx.idle_seconds // 60
        self.idle_policy.setText(
            tr("نشست‌های این برگه پس از {minutes} دقیقه بی‌کاری جداگانه قفل می‌شوند. متن ذخیره‌نشده پاک می‌شود.",
               minutes=tr.number(minutes))
        )
        clear_layout(self.sessions_layout)
        if not state.get("unlocked"):
            self.sessions_layout.addWidget(label(tr("نشست بازی وجود ندارد."), "muted"))
        else:
            row = QFrame()
            row.setObjectName("ListRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 11, 14, 11)
            main = QVBoxLayout()
            main.setSpacing(2)
            main.addWidget(label(state.get("active_account_reminder") or tr("حساب بدون نام"), "strong"))
            remaining = max(0, int(self.ctx.idle_remaining()))
            main.addWidget(label(
                f"{tr('نشست فعلی')} · {tr('نشست دسکتاپ')} · {tr('زمان باقی‌مانده')}: {tr.number(remaining)} {tr('ثانیه')}",
                "muted",
            ))
            layout.addLayout(main, 1)
            lock = button(tr("خاتمهٔ نشست"), "quiet", small=True)
            lock.clicked.connect(self._lock_session)
            layout.addWidget(lock)
            self.sessions_layout.addWidget(row)
        self._load_audit()

    def _lock_session(self) -> None:
        account = self.ctx.state.get("active_account_reminder", "")
        if not confirm_dialog(self, "خاتمهٔ نشست", f"نشست حساب «{account}» قفل شود؟"):
            return
        self.ctx.lock_account()
        self.ctx.toast(self.tr("نشست انتخاب‌شده قفل شد."), "success")

    def _load_audit(self) -> None:
        tr = self.tr
        state = self.ctx.state
        query = self.search.text()
        events = []
        if state.get("unlocked"):
            try:
                events = self.ctx.audit.read(limit=500, query=query, account_uuid=state.get("account_uuid"))
            except Exception as exc:
                self.ctx.toast(self.tr(str(exc)), "error")
                return
        clear_layout(self.audit_layout)
        if not events:
            self.audit_layout.addWidget(label(tr("رویدادی برای نمایش نیست."), "muted"))
            return
        for event in events:
            row = QFrame()
            row.setObjectName("ListRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 9, 14, 9)
            layout.setSpacing(12)
            time = label(format_timestamp(event.get("timestamp"), tr), "fingerprint")
            layout.addWidget(time)
            main = QHBoxLayout()
            main.setSpacing(6)
            main.addWidget(label(operation_label(tr, str(event.get("operation", ""))), "strong"))
            main.addWidget(label(f"({event.get('section', 'system')})", "micro"))
            main.addStretch(1)
            layout.addLayout(main, 1)
            ok = event.get("result") == "success"
            layout.addWidget(label(tr("موفق" if ok else "ناموفق"), "ok" if ok else "bad"))
            self.audit_layout.addWidget(row)
