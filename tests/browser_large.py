"""Optional Chromium test for multi-part transfers with real browser storage and simulated pickers."""

import hashlib
import os
from pathlib import Path
import secrets
import shutil
import threading
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from kelid import large_file
from kelid.server import KelidHTTPServer
from kelid.service import KelidService


def exercise(browser, url, password, server):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script("""
        window.showDirectoryPicker = async (options) => {
          const root = await navigator.storage.getDirectory();
          if (options?.mode === 'readwrite') return root;
          for await (const child of root.values()) {
            if (child.kind === 'directory') return child;
          }
          throw new Error('پوشهٔ خروجی پیدا نشد.');
        };
        window.showSaveFilePicker = async ({suggestedName}) =>
          (await navigator.storage.getDirectory()).getFileHandle(suggestedName, {create:true});
    """)
    page.goto(url)
    page.click("#first-skip")
    if os.environ.get("KELID_STRESS") == "gib":
        print("Browser storage quota", page.evaluate("async () => (await navigator.storage.estimate()).quota"),
              flush=True)
    page.locator(".account-choice").filter(has_text="درخت").click()
    page.fill("#unlock-password", password)
    page.click("#unlock-submit")
    expect(page.locator("#account-switcher option:checked")).to_have_text("درخت")
    page.click('[data-page="files"]')
    part_size = large_file.PART_PLAINTEXT_SIZE
    full_parts = 15 if os.environ.get("KELID_STRESS") == "gib" else 2
    source = Path(server.service.store.root) / "sample.bin"
    expected = []
    with source.open("wb") as stream:
        for size in [part_size] * full_parts + [1]:
            part = os.urandom(size)
            expected.append(hashlib.sha256(part).hexdigest())
            stream.write(part)
    page.set_input_files("#file-input", source)
    page.check("#file-include-self")
    page.check("#file-sign")
    page.click("#encrypt-large")
    expect(page.locator("#encrypt-large")).to_be_enabled(timeout=180000)
    expect(page.locator("#large-encrypt")).to_contain_text("بازخوانی شد")
    page.click('[data-page="decrypt"]')

    def open_folder():
        page.click("#decrypt-large")
        expect(page.locator("#save-large")).to_be_visible(timeout=7000)
        expect(page.locator("#large-decrypt")).to_contain_text("امضای معتبر")

    def saved_hashes():
        return page.evaluate("""async step => {
          const file = await (await window.showSaveFilePicker({suggestedName:'sample.bin'})).getFile();
          const hashes = [];
          for (let offset = 0; offset < file.size; offset += step) {
            const chunk = await file.slice(offset, offset + step).arrayBuffer();
            const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', chunk));
            hashes.push(Array.from(digest, b => b.toString(16).padStart(2, '0')).join(''));
          }
          return hashes;
        }""", part_size)

    open_folder()
    page.click("#large-decrypt .button-quiet")
    expect(page.locator("#large-decrypt")).to_contain_text("لغو شد")
    open_folder()
    page.click("#save-large")
    expect(page.locator("#decrypt-large")).to_be_enabled(timeout=180000)
    expect(page.locator("#large-decrypt")).to_contain_text("بازیابی و بازخوانی شد")
    assert saved_hashes() == expected
    page.evaluate("""async last => {
      const folder = await window.showDirectoryPicker();
      await folder.removeEntry(last);
      const output = await window.showSaveFilePicker({suggestedName:'sample.bin'});
      const stream = await output.createWritable();
      await stream.write('unchanged');
      await stream.close();
    }""", large_file.part_name(full_parts + 1))
    open_folder()
    page.click("#save-large")
    expect(page.locator("#decrypt-large")).to_be_enabled(timeout=180000)
    expect(page.locator("#large-decrypt")).to_contain_text("پیدا نشد")
    assert saved_hashes() == [hashlib.sha256(b"unchanged").hexdigest()]
    assert not errors, errors


def main():
    if os.environ.get("KELID_STRESS") not in {"1", "gib"}:
        large_file.PART_PLAINTEXT_SIZE = 4096
    with TemporaryDirectory() as root, sync_playwright() as playwright:
        service = KelidService(root)
        password = secrets.token_urlsafe(32)
        service.create_account("درخت", "", password, password, True, True)
        service.clear_session()
        with KelidHTTPServer(("127.0.0.1", 0), service, secrets.token_urlsafe(32), idle_seconds=120) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                # Use an isolated, disk-backed profile so a multi-GiB test can write
                # parts and restored output without the private context's quota.
                with playwright.chromium.launch_persistent_context(
                    user_data_dir=str(Path(root) / "chromium"),
                    executable_path=shutil.which("chromium"),
                ) as browser:
                    exercise(browser, f"http://127.0.0.1:{server.server_port}/", password, server)
            finally:
                server.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
