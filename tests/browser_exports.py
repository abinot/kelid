"""Optional Chromium smoke test using only a temporary account and test data."""

import secrets
import shutil
import threading
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from kelid.fileformat import unpack_file
from kelid.server import KelidHTTPServer
from kelid.service import KelidService


def exercise(browser, url, password):
    page = browser.new_page(accept_downloads=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("window.showSaveFilePicker = undefined;")
    page.goto(url)
    page.click("#first-skip")
    page.locator(".account-choice").filter(has_text="کاج").click()
    page.fill("#unlock-password", password)
    page.click("#unlock-submit")
    expect(page.locator("#account-switcher option:checked")).to_have_text("کاج")

    account = page.locator("#export-account-password")
    file = page.locator("#export-file-password")
    dialog = page.locator("#export-dialog")
    independent = secrets.token_urlsafe(32)
    for section, button, kind in [
        ("keys", "#export-private-key", "PRIVATE_KEY"),
        ("backup", "#export-backup", "ACCOUNT_BACKUP"),
    ]:
        page.click(f'[data-page="{section}"]')
        page.click(button)
        expect(page.locator("#export-target")).to_contain_text("کاج")
        account.fill(independent)
        file.fill(independent)
        dialog.locator(".password-toggle").first.click()
        page.click("#export-submit")
        expect(page.locator("#export-error")).to_contain_text("گذرواژه")
        expect(account).to_have_attribute("type", "password")
        expect(account).to_have_value("")
        expect(file).to_have_value("")

        account.fill(password)
        file.fill(independent)
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        page.click(button)
        expect(account).to_have_value("")
        expect(file).to_have_value("")
        account.fill(password)
        file.fill(independent)
        with page.expect_download() as download:
            page.click("#export-submit")
        expect(dialog).to_be_hidden()
        data = download.value.path().read_bytes()
        _, metadata = unpack_file(data, expected_type=kind)
        assert not metadata["legacy"]
        expect(account).to_have_value("")
        expect(file).to_have_value("")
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
