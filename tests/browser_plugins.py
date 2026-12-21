"""Optional Chromium smoke test. Uses only a temporary account and loopback server."""

import secrets
import shutil
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from kelid.server import KelidHTTPServer
from kelid.service import KelidService


def exercise(page, url):
    def grant(card, *scopes):
        card.locator('[data-action="enable"]').click()
        accept = page.locator("#plugin-accept")
        expect(accept).to_be_disabled()
        for scope in scopes:
            page.locator(f'#plugin-review-details input[value="{scope}"]').check()
        accept.click()
        expect(card.locator('[data-action="run"]')).to_be_visible()

    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.locator(".account-choice").first.click()
    page.fill("#unlock-password", "Temporary browser fixture password! 2026")
    page.click("#unlock-submit")
    page.click('[data-page="plugins"]')
    page.click("#plugin-build")
    page.fill("#plugin-name", "آزمون ویرایش فارسی")
    page.fill("#plugin-slug", "demo")
    page.click("#plugin-add-step")
    page.locator(".plugin-step select").last.select_option("persian-digits")
    page.click("#plugin-preview")
    page.click("#plugin-accept")
    card = page.locator('[data-plugin="local.demo"]')
    card.locator('[data-action="enable"]').click()
    expect(page.locator("#plugin-accept")).to_be_disabled()
    page.locator('#plugin-review-details input[value="text.apply"]').check()
    page.locator("#plugin-review [data-dismiss]").click()
    expect(card).to_contain_text("بدون مجوز فعال")
    grant(card, "text.apply")
    card.locator('[data-action="run"]').click()
    page.fill("#plugin-text", "  123  ")
    page.click("#plugin-run")
    expect(page.locator("#plugin-output")).to_have_value("۱۲۳")
    page.fill("#plugin-text", "456")
    expect(page.locator("#plugin-result")).to_be_hidden()
    page.keyboard.press("Escape")
    card.locator('[data-action="edit"]').click()
    page.click("#plugin-add-step")
    page.click("#plugin-preview")
    page.click("#plugin-accept")
    expect(card.locator('[data-action="enable"]')).to_be_visible()

    # Start another preview immediately to cover queued dialog close events.
    example = Path(__file__).parents[1] / "examples" / "persian-cleanup.kelidplugin"
    page.set_input_files("#plugin-upload", example)
    page.click("#plugin-accept")
    imported = page.locator('[data-plugin="local.persian-cleanup"]')
    grant(imported, "text.apply")
    page.click("#plugin-disable-all")
    page.click("#confirm-yes")
    expect(imported.locator('[data-action="enable"]')).to_be_visible()
    encoder = page.locator('[data-plugin="persian-encoder"]')
    encoder.locator('[data-action="install"]').click()
    grant(encoder, "text.encode")
    expect(encoder).to_contain_text("مجوز فعال · کدگذاری متن واردشده")
    encoder.locator('[data-action="run"]').click()
    expect(page.locator("#plugin-operation option")).to_have_count(1)
    page.fill("#plugin-text", "یک")
    page.click("#plugin-run")
    expect(page.locator("#plugin-result")).to_be_visible()
    expect(page.locator("#plugin-reuse")).to_be_hidden()
    page.keyboard.press("Escape")
    encoder.locator('[data-action="disable"]').click()
    expect(encoder).to_contain_text("بدون مجوز فعال")
    grant(encoder, "text.encode", "text.decode")
    encoder.locator('[data-action="run"]').click()
    page.fill("#plugin-text", "متن آزمایشی ۰۱")
    page.click("#plugin-run")
    page.click("#plugin-reuse")
    expect(page.locator("#plugin-operation")).to_have_value("decode")
    expect(page.locator("#plugin-result")).to_be_hidden()
    page.click("#plugin-run")
    expect(page.locator("#plugin-output")).to_have_value("متن آزمایشی ۰۱")
    page.keyboard.press("Escape")
    page.click("#theme-toggle")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator("#workspace")).to_be_visible()
    for width in (320, 390, 768, 1280):
        page.set_viewport_size({"width": width, "height": 800})
        for name in ("plugins", "message", "home"):
            selector = f'[data-current-page="{name}"]' if width <= 800 else f'[data-page="{name}"]'
            page.click(selector)
            expect(page.locator(f"#page-{name}")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('[data-page="message"]')
    page.fill("#message-text", "متن موقت")
    page.click("#clear-message")
    page.click("#confirm-cancel")
    expect(page.locator("#message-text")).to_have_value("متن موقت")
    page.click("#clear-message")
    page.click("#confirm-yes")
    expect(page.locator("#message-text")).to_have_value("")
    assert not errors, errors


def main():
    with TemporaryDirectory() as root, sync_playwright() as playwright:
        service = KelidService(root)
        password = "Temporary browser fixture password! 2026"
        service.create_account("درخت", "", password, password, True, True)
        service.lock()
        with KelidHTTPServer(("127.0.0.1", 0), service, secrets.token_urlsafe(32)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with playwright.chromium.launch(executable_path=shutil.which("chromium")) as browser:
                    exercise(browser.new_page(), f"http://127.0.0.1:{server.server_port}/")
            finally:
                server.shutdown()
                thread.join(timeout=3)


if __name__ == "__main__":
    main()
