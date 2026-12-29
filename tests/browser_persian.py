"""Exercise Persian workflows in an English Chromium profile."""

import secrets
import shutil
import threading
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from kelid.server import KelidHTTPServer
from kelid.service import KelidService
from kelid.klp import read_envelope
from kelid.text_codec import encode_text_armor


def exercise(browser, url, password):
    page = browser.new_page(locale="en-US", viewport={"width": 390, "height": 820})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    assert page.evaluate("document.documentElement.translate") is False
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.locator("#first-title")).to_have_text("به سامانه کلید ابینوت خوش آمدید")
    page.click('[data-language="en"]')
    expect(page.locator("html")).to_have_attribute("dir", "ltr")
    expect(page.locator("#first-tour")).to_have_text("Step-by-step tour")
    page.click("#first-tour")
    expect(page.locator("#guide-title")).to_contain_text("Step-by-step tour")
    page.click("#guide-next")
    expect(page.locator("#guide-previous")).to_be_visible()
    page.click("#guide-contents")
    page.click('#guide-reader a[href="/help/backup.md"]')
    expect(page.locator("#guide-reader h1")).to_contain_text("Backup")
    page.click("#guide-close")
    expect(page.locator("#message-encoding")).to_have_value("persian")
    page.click("#lang-toggle")
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    page.click("#start-restore")
    page.set_input_files("#backup-import-file", {"name": "آزمایش.kelid", "mimeType": "text/plain", "buffer": b"x"})
    expect(page.locator("#backup-import-file-name")).to_have_text("آزمایش.kelid")
    page.keyboard.press("Escape")
    page.click("#start-restore")
    expect(page.locator("#backup-import-file-name")).to_have_text("پرونده‌ای برگزیده نشده است")
    page.keyboard.press("Escape")
    page.locator(".account-choice").filter(has_text="کاج").click()
    page.fill("#unlock-password", password)
    page.click("#unlock-submit")
    expect(page.locator("#account-switcher option:checked")).to_have_text("کاج")

    page.click('.mobile-workflows [data-go="decrypt"]')
    page.set_input_files("#decrypt-file", {"name": "سند 2.kelid", "mimeType": "text/plain", "buffer": b"x"})
    expect(page.locator("#decrypt-file-name")).to_have_text("سند 2.kelid")
    page.click("#page-decrypt .file-picker-clear")
    assert page.locator("#decrypt-file").evaluate("e => e.files.length") == 0
    page.fill("#decrypt-text", "این متن رمز نشده است")
    page.click("#inspect-container")
    expect(page.locator("#decrypt-text-error")).to_contain_text("معتبر نیست")
    page.fill("#decrypt-text", "")

    page.click('.mobile-workflows [data-go="message"]')
    message = "می‌روم، كيان ۱۲۳ و PDF 4.2\nEnglish version 7."
    page.fill("#message-text", message)
    page.click("#page-message .message-notes summary")
    page.fill("#message-private-note", "راهنما")
    page.check("#message-include-self")
    page.click("#encrypt-message")
    page.evaluate("window.showSaveFilePicker = undefined")
    page.wait_for_selector("#download-message")
    raw = read_envelope(page.input_value("#message-output-text").encode())[0]
    assert page.input_value("#message-output-text") == encode_text_armor(raw)
    for ext in ("kelid", "txt", "md", "html", "pdf"):
        page.select_option("#message-format", ext)
        with page.expect_download() as pending:
            page.click("#download-message")
        file = pending.value
        assert file.suggested_filename == f"message.{ext}"
        assert read_envelope(file.path().read_bytes())[0] == raw
    page.click("#open-message")
    page.click("#decrypt-container")
    expect(page.locator("#decrypted-message")).to_have_value(message)
    page.click("#lang-toggle")
    expect(page.locator("#decrypt-private-notes h3")).to_have_text("Private footnotes")
    expect(page.locator("#decrypt-private-notes .public-note-output")).to_have_text("راهنما")
    page.click("#lang-toggle")

    page.click('.mobile-workflows [data-go="message"]')
    for mode in ("base58", "base64"):
        page.select_option("#message-encoding", mode)
        expect(page.locator("#message-output")).to_be_hidden()
        page.click("#encrypt-message")
        expect(page.locator("#download-message")).to_be_visible()
        armor = page.input_value("#message-output-text")
        assert armor == encode_text_armor(read_envelope(armor.encode())[0], mode)

    page.click('.mobile-workflows [data-go="plugins"]')
    page.fill("#plugin-search", "فارسي")
    expect(page.locator('[data-plugin="persian-encoder"]')).to_have_count(0)
    page.click("#plugin-build")
    page.fill("#plugin-name", "")
    page.click("#plugin-preview")
    expect(page.locator("#plugin-name-error")).to_have_text("این کادر را پر کنید.")
    page.keyboard.press("Escape")
    for width in [320, 390, 820, 1280]:
        page.set_viewport_size({"width": width, "height": 800})
        for item in page.locator("[data-page]").all():
            item.evaluate("button => button.click()")
            section = (width, item.get_attribute("data-page"))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), section
            assert page.locator("#page-title").evaluate("e => e.scrollWidth <= e.clientWidth"), section
    for lang, title in (("fa", "پرونده و پوشه"), ("en", "Files and folders")):
        if lang == "en":
            page.click("#lang-toggle")
        expect(page.locator('[data-page="files"] span')).to_have_text(title)
        for label in page.locator(".nav-item span").all():
            assert label.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert not errors, errors


def main():
    with TemporaryDirectory() as root, sync_playwright() as playwright:
        service = KelidService(root)
        password = secrets.token_urlsafe(32)
        service.create_account("کاج", "", password, password, True, True)
        service.clear_session()
        with KelidHTTPServer(("127.0.0.1", 0), service, secrets.token_urlsafe(32)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with playwright.chromium.launch(executable_path=shutil.which("chromium")) as browser:
                    exercise(browser, f"http://127.0.0.1:{server.server_port}/", password)
            finally:
                server.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
