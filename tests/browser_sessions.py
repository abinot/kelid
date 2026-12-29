"""Optional Chromium test for account switching and automatic local locking."""

import secrets
import shutil
import threading
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from kelid.server import KelidHTTPServer
from kelid.service import KelidService


def exercise(browser, url, password, server):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.click("#first-skip")
    page.locator(".account-choice").filter(has_text="درخت").click()

    def login(name):
        page.fill("#unlock-password", password)
        page.click("#unlock-submit")
        expect(page.locator("#account-switcher option:checked")).to_have_text(name)

    login("درخت")
    page.select_option("#account-switcher", label="ابر")
    login("ابر")
    page.select_option("#account-switcher", label="درخت [باز]")
    expect(page.locator("#account-switcher option:checked")).to_have_text("درخت")
    assert len(server.active_sessions()) == 2

    separate = browser.new_page()
    separate.goto(url)
    expect(separate.locator("#first-run")).to_be_hidden()
    separate.locator(".account-choice").filter(has_text="درخت").click()
    expect(separate.locator("#unlock-dialog")).to_be_visible()
    separate.close()
    page.bring_to_front()
    page.click('[data-page="message"]')
    page.fill("#message-text", "متن موقت آزمایش")
    expect(page.locator("#welcome-view")).to_be_visible(timeout=12000)
    expect(page.locator("#message-text")).to_have_value("")
    assert not server.active_sessions()
    assert not errors, errors


def main():
    with TemporaryDirectory() as root, sync_playwright() as playwright:
        service = KelidService(root)
        password = secrets.token_urlsafe(32)
        for name in ("درخت", "ابر"):
            service.create_account(name, "", password, password, True, True)
        service.clear_session()
        with KelidHTTPServer(("127.0.0.1", 0), service, secrets.token_urlsafe(32), idle_seconds=5) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with playwright.chromium.launch(executable_path=shutil.which("chromium")) as browser:
                    exercise(browser, f"http://127.0.0.1:{server.server_port}/", password, server)
            finally:
                server.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
