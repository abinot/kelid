# Abinot Kelid

![Abinot Kelid — offline encryption for messages and files](assets/abinot-kelid-banner.svg)

**🇺🇸 American English (current)** · [🇮🇷 فارسی](README.md)

**Abinot Kelid** (Persian: **اَبینوت کلید**) is a local-first tool for managing encrypted identities and exchanging encrypted messages and files. It is designed for people who want to keep their cryptographic identity on their own device and make deliberate decisions about who receives their data.

- **Creators:** **اَبینوت و fenrosys**
- **Persian product name:** اَبینوت کلید
- **Latin brand:** `Abinot` (always written with a capital `A`)
- **Full Latin name:** `Abinot Kelid`
- **Repository:** <https://github.com/Abinot/Kelid>
- **License:** GNU General Public License v3.0 — see [`LICENSE`](LICENSE)
- This project is not a commercial product or hosted service.
- There is **no central server and no cloud sync**. `kelid serve` opens only a local web gateway on the same device.

> **Status:** The localhost web/CLI edition `1.1.0` and the Qt desktop edition `1.1.0` remain early implementations. They have **not** undergone an independent cryptographic or security audit. Treat them as a work in progress and review the trust boundaries in [`SECURITY.md`](SECURITY.md) before relying on it for high-value data.

## Key Exchange Protocol (KLP)

The [KLP 1.0 draft](protocol/klp-1.0/README.md) documents the exchange format implemented in the current codebase together with binary test vectors. To check the vectors without starting the application, install the project dependencies and run this from the repository root:

```bash
python -I protocol/klp-1.0/check_vectors.py
```

See [protocol test scope and review notes](protocol/klp-1.0/REVIEW.md). KLP 1.0 is still a **draft**; public review and formal ratification have not happened yet.

To integrate KLP into a Python application, read the [Python SDK guide](docs/en/sdk-guide.md) and the [runnable example](examples/klp_sdk.py). The SDK passes data through the application's cryptographic primitives and format code; it keeps a packet in memory.

## Before upgrading to 0.4.0

- Create a backup with the previous release and keep it separately. Version 0.3 does not understand the active plugin permission fields stored in 0.4 backups.
- Re-select plugin permissions for each account. See the [plugin permissions guide](docs/en/plugin-permissions.md).
- For private-key export and backups in the web interface, enter the account's current password. If you built a local client, include the `account_password` field in both requests. See the [export confirmation guide](docs/en/export-confirmation.md).

## Persian interface guide

On first launch, choose Persian or English (United States), then start the step-by-step tour or continue to the app. Persian is the default. Open [Help](src/kelid/web/help/en/start.md) again from the top bar. The web and desktop editions share the same local Markdown guides.

For a secure message, choose spaced Persian (the default in both languages), Base58, or Base64. After encryption, copy the entire message including both markers or save it as `.txt`, `.md`, `.html`, or `.pdf`. Paste the text or open the document under Decrypt. Choose binary `.kelid` for older recipients. File encryption always produces binary packets, regardless of file size.

On mobile, **خانه** (Home), **پیام** (Message), **پرونده** (File), **رمزگشایی** (Decrypt), and **افزونه‌ها** (Plugins) are available from the bottom bar. The interface uses a fixed dark theme in this release; there is no theme toggle and the browser only displays the dark theme. On narrow screens, the sidebar becomes a mobile drawer.

In **کلید عمومی** (Public key) mode, select at least one recipient from the list. To open the packet with the current account as well, enable the option to add this account. To send to someone else, use **افزودن مخاطب** (Add contact), enter their public key, and verify the fingerprint separately. If you change the message text, recipients, or settings after creating a packet, the previous output is hidden and you must encrypt again.

## Current state

The localhost web interface and CLI are at version `1.1.0`, and the Qt desktop edition is at version `1.1.0`; both are developed on the `main` branch and are base releases for further development. Each open account in the web interface locks separately after **15 minutes of inactivity**. You can see the remaining time on the **گزارش و نشست‌ها** (Reports and sessions) page. Unsaved text is cleared from the page when the session locks. You can change the timeout for a single run with `kelid serve --idle-minutes 5`; the accepted range is **1–240 minutes**.

Changes to accounts, contacts, groups, and keys enter the active session after being saved. If deleting a contact fails to write to disk, a later edit does not record that deletion. If the application reports an unknown save state, reopen the account and verify the recipient's name and key fingerprint before sending a message. See [crash recovery and save-failure boundaries](SECURITY.md#save-error-recovery).

### What is in the current base

- Multiple separate accounts, each with its own vault stored in its own file.
- Reminder names and random account identifiers kept in `registry.json`.
- Per-account data stored encrypted in `account_<uuid>.kvlt`.
- RSA-3072 and Ed25519 keysets.
- AES-256-GCM encryption and password-based key derivation with Argon2id.
- Message encryption with either a password or a recipient's public key.
- Optional Ed25519 message signatures and signature verification.
- Multiple files packed into a `.kelid` container; the format ceiling is 4 GiB and large data is encrypted in 70 MiB chunks. Current paths still construct payloads in memory.
- Manual public-key import and address book of contacts.
- Small groups of up to 7 recipients.
- Encrypted backups and private keyset export protected by a separate password.
- Key-transition statements with proof of possession of the new key and a signature by the previous key.
- A searchable per-account event report, lockable sessions, and a measured process-load chart.
- **Native Qt desktop edition (PySide6, version `1.1.0`)** with the same look and features as the web interface and no local web gateway (optional, on `main`).
- A local HTTP API and command-line tool.

### What is not implemented yet

- Automatic inclusion of other same-device accounts in an account's address book.
- Automatic linking of a signer's fingerprint to a contact name.
- A global, searchable event log.
- A live, verifiable activity graph in the web interface and CLI.
- Explicit folder and file-name choices across every storage path.
- Unifying all file kinds under the `.kelid` extension.
- A key-transition statement carrying richer data and verified contact identity.
- Independent security review and fuzz testing of input parsers.

## Quick start

Requires **Python 3.11 or newer**. Always install inside a `.venv`; on Linux use `python3` and never run `pip install` with `sudo`.

**Linux (Debian/Ubuntu):**

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip git
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[qt]"
kelid-qt
```

If `python3 -m venv` fails with an `ensurepip` error, install `python3-venv` (or `python3-full`). `externally-managed-environment` means PEP 668 blocks system pip; use the virtual environment instead.

**Windows (PowerShell):**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[qt]"
kelid-qt
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` for that window. If `kelid-qt` is not recognized, run `.\.venv\Scripts\kelid-qt.exe` or `.\.venv\Scripts\python.exe -m kelid_qt`.

For the web edition and tests: `python -m pip install -e ".[test]"`, then `pytest` and `kelid serve`. The web interface opens on `127.0.0.1`. Helper installers: `scripts/install-linux.sh` and `scripts/install-windows.ps1`. Full Linux/Windows steps, troubleshooting, macOS, updates, and removal are in the [install and usage guide](docs/en/install-and-usage.md) and its Persian counterpart [اسناد/راهنمای-نصب-و-بهره‌گیری.md](اسناد/راهنمای-نصب-و-بهره‌گیری.md).

## Qt desktop edition

The Qt desktop edition uses the same cryptographic core and the same `~/.kelid` data directly, without starting the local web gateway (`127.0.0.1` or `api.token`). Pages, dialogs, plugins, large-file handling, backups, event reports, and the `Ctrl+K` palette mirror the web interface and need no browser.

```bash
# after activating .venv
python -m pip install -e ".[qt]"
kelid-qt
# without activation: .venv/bin/kelid-qt  (Windows: .\.venv\Scripts\kelid-qt.exe)
```

Options: `--data-dir`, `--idle-minutes` (1–240 minutes, default 15), and `--lang fa|en`. If PySide6 is not installed, the web and command-line interfaces continue to work unchanged. See the [Qt desktop guide](docs/en/qt-desktop.md) and its Persian counterpart [اسناد/راهنمای-نسخه-Qt.md](اسناد/راهنمای-نسخه-Qt.md) for architecture, pages, tests, and limitations.

## Local plugins

After signing in, open **Plugins** and create or import a local plugin. Review the steps before granting `text.apply`. **Run** works only on the text you enter in that window. **Disable all** revokes grants while keeping the definitions.

To build a plugin without programming, use **ساخت افزونه** (Create plugin). Choose a name and a short identifier such as `fa-tools`. Reorder steps with the up/down buttons and read the preview. Each edit creates a new version and it does not run until enabled again. To move a definition to another account, use **خروجی** (Export) and **نصب از پرونده** (Install from file). Inspect the steps and identifier before installing a definition you received.

### Command line

Run these commands from the project root with an existing account. Replace `Baram` with your account's reminder name. Each command prompts for the password interactively. Reopen the account's session after changing plugins.

```bash
kelid plugin --account Baram list
kelid plugin --account Baram preview examples/persian-cleanup.kelidplugin
kelid plugin --account Baram install-local examples/persian-cleanup.kelidplugin
kelid plugin --account Baram enable local.persian-cleanup --grant text.apply
printf '  كي 123  ' | kelid plugin --account Baram run local.persian-cleanup apply
kelid plugin --account Baram export local.persian-cleanup --output share.kelidplugin
```

The sample output is `کی ۱۲۳`. A shared `.kelidplugin` definition file contains the plugin definition in plain text. To remove it from an account, run `kelid plugin --account Baram remove local.persian-cleanup`.

**Upgrading:** Use **Text and hashes** for encoding, statistics and SHA-256. The three built-in plugins and `plugin install` are retired. Local definitions containing `sha256` remain disabled and can be exported or removed. See [migration and permissions](docs/en/plugin-permissions.md) and the [local API](API.md).

## Usage examples

```bash
kelid encrypt-file ./document.pdf --account sender --to recipient --sign --output document.kelid
kelid inspect document.kelid
kelid decrypt document.kelid --account recipient --output-dir ./restored
kelid verify-transition key-transition.kelid
kelid encode-persian < message.txt > message-persian.txt
kelid decode-persian < message-persian.txt > message-restored.txt
kelid split-file document.kelid --output-dir ./parts
kelid join-file ./parts/document.kelid.parts.json --output ./restored.kelid
kelid encrypt-large-file ./movie.bin --password-mode --output-dir ./encrypted-parts
kelid decrypt-large-file ./encrypted-parts/manifest.kelid --output ./movie-restored.bin
```

For text files, pass the same `--encoding` option to both commands. The default is UTF-8, and the text bytes, including line endings, are preserved.

`encode-persian` separates symbols with spaces; `decode-persian` accepts both old and new spacing. For other encodings, use `encode-text` and `decode-text` with `--mode base58` or `--mode base64`. Encoding alone is **not encryption**. `text-stats`, `hash-file`, and `inspect-file` are also standalone commands.

`split-file` splits an existing `.kelid` file into parts of at most 70 MiB. The JSON index records the size and SHA-256 of every part and the whole file; `join-file` verifies all of them before writing the output. These parts are intended for transport.

For true encryption of a large file under limited memory, use `encrypt-large-file` and `decrypt-large-file`. Each part is an independent `.kelid` packet of at most 70 MiB; an encrypted `manifest.kelid` records the name, order, size, and hashes of all parts. Recipient mode also works with `--account`, `--to`, and optional `--sign`. This path processes only one part at a time; keep all part files and the manifest together. Choose a new output directory. The regular **ساخت بسته** (Create packet) button and the `encrypt-file` command process the entire file in memory.

### Large files in the browser

1. In desktop Chromium, sign in and open **پرونده و پوشه** (File and folder). Select a single file without a note, choose the protection method, and click **بخش‌بندی و رمزنگاری یک پروندهٔ بزرگ** (Split and encrypt a large file).
2. Choose the destination folder. After confirming the read-back, send the whole new subfolder to the recipient.
3. In **رمزگشایی** (Decrypt), enter the packet password if it has one. Click **باز کردن پوشهٔ پروندهٔ بزرگ** (Open large-file folder). Verify the name, size, and, when signed, the fingerprint. Choose a destination outside the parts folder.
4. After the success message, open the file. If the operation stops, start again; an incomplete folder or empty file may remain. In browsers without folder access, use the two commands above.

To run the heavy HTTP test with a 138 MiB + 1 byte random input, run from the project root:

```bash
KELID_STRESS=1 python -m pytest tests/test_web_transfer.py
```

The browser stress test requires Playwright and Chromium and simulates folder access with browser local storage:

```bash
KELID_STRESS=1 python tests/browser_large.py
```

For encrypting a message on the command line, provide the text on standard input; do not put private text in command-line arguments:

```bash
kelid encrypt-message --password-mode --output message.kelid < message.txt
kelid encrypt-message --password-mode --encoding base58 --output message.md < message.txt
kelid encrypt-file document.pdf --password-mode --note-file private-note.txt
```

Since version `0.1.1`, message text and private notes are no longer accepted as command-line arguments. The packet password is prompted interactively. If you stage text in a temporary file, protect that file and remove it when done.

Check the version you are running with `kelid --help`.

## Project documentation

All primary documentation is available in English and Persian. Root project files use English as the default language with a `.fa.md` Persian counterpart; the Persian documentation set in `اسناد/` is paired with English counterparts under `docs/en/`.

| Topic | English | Persian |
| --- | --- | --- |
| Project overview | [Project overview](docs/en/project-overview.md) | [شناخت پروژه](اسناد/شناخت-پروژه.md) |
| Technical overview | [Technical overview](docs/en/technical-overview.md) | [نمای فنی](اسناد/نمای-فنی.md) |
| Roadmap | [Roadmap](docs/en/roadmap.md) | [نقشهٔ راه](اسناد/نقشه-راه.md) |
| Install and usage | [Install and usage](docs/en/install-and-usage.md) | [راهنمای نصب و بهره‌گیری](اسناد/راهنمای-نصب-و-بهره‌گیری.md) |
| Qt desktop edition | [Qt desktop edition](docs/en/qt-desktop.md) | [راهنمای نسخهٔ Qt](اسناد/راهنمای-نسخه-Qt.md) |
| Human security guide | [Human security guide](docs/en/human-security-guide.md) | [راهنمای امنیت برای انسان‌ها](اسناد/راهنمای-امنیت-برای-انسان‌ها.md) |
| Philosophy and versioning | [Philosophy and versioning](docs/en/philosophy-and-versioning.md) | [فلسفه و نسخه‌بندی](اسناد/فلسفه-و-نسخه‌بندی.md) |
| Knowledge system and skills | [Knowledge system and skills](docs/en/knowledge-system-and-skills.md) | [سیستم دانش و مهارت‌ها](اسناد/سیستم-دانش-و-مهارت‌ها.md) |
| File-format proposal (historical) | [File-format proposal](docs/en/file-format-proposal.md) | [راهنمای قالب پرونده](اسناد/راهنمای-قالب-پرونده.md) |
| Key transition | [Key transition](docs/en/key-transition.md) | [گذار کلیدها](اسناد/گذار-کلیدها.md) |
| Human contributors | [Contributors guide](docs/en/contributors.md) | [برای همکاران](اسناد/برای-همکاران.md) |
| AI assistant context | [AI context](docs/en/ai-context.md) | [شناخت برای هوش مصنوعی](اسناد/شناخت-برای-هوش-مصنوعی.md) |
| Glossary | [Glossary](docs/en/glossary.md) | [پیمان واژگان](اسناد/پیمان-واژگان.md) |
| Naming and language | [Naming and language](docs/en/naming-and-language.md) | [پیمان نام‌گذاری](اسناد/پیمان-نام‌گذاری.md) |
| Acceptance tests | [Acceptance tests](docs/en/acceptance-tests.md) | [آزمون پذیرش](اسناد/آزمون-پذیرش.md) |
| Ownership and license | [Ownership and license](docs/en/ownership-and-license.md) | [مالکیت و پروانه](اسناد/مالکیت-و-پروانه.md) |
| Plugin permissions | [Plugin permissions](docs/en/plugin-permissions.md) | [مجوز افزونه](اسناد/مجوز-افزونه.md) |
| Export confirmation | [Export confirmation](docs/en/export-confirmation.md) | [تأیید خروجی](اسناد/تایید-خروجی.md) |
| SDK guide | [SDK guide](docs/en/sdk-guide.md) | [راهنمای SDK](اسناد/راهنمای-SDK.md) |
| Redesign and security report | [Redesign and security report](docs/en/redesign-and-security-implementation-report.md) | [گزارش بازطراحی و امنیت](اسناد/گزارش-پیاده‌سازی-بازطراحی-و-امنیت.md) |

Root documents:

- [`SECURITY.md`](SECURITY.md) — trust boundaries and security model ([فارسی](SECURITY.fa.md))
- [`API.md`](API.md) — local HTTP API ([فارسی](API.fa.md))
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — contribution workflow ([فارسی](CONTRIBUTING.fa.md))
- [`CHANGELOG.md`](CHANGELOG.md) — change history ([فارسی](CHANGELOG.fa.md))
- [`AGENTS.md`](AGENTS.md) — rules for coding assistants ([فارسی](AGENTS.fa.md))
- [`SECURITY_FIX_REPORT.md`](SECURITY_FIX_REPORT.md) — historical 0.1.1 fix report ([فارسی](SECURITY_FIX_REPORT.fa.md))
- [`.opencode/skills/`](.opencode/skills/) — AI agent skills for security, Qt parity, docs/release, and install support ([guide](docs/en/knowledge-system-and-skills.md))
- [`protocol/klp-1.0/README.md`](protocol/klp-1.0/README.md) — KLP 1.0 draft ([فارسی](protocol/klp-1.0/README.fa.md))
- [`protocol/klp-1.0/REVIEW.md`](protocol/klp-1.0/REVIEW.md) — KLP review guide ([فارسی](protocol/klp-1.0/REVIEW.fa.md))

## Ownership and license

**Creators:** **اَبینوت و fenrosys**. Copyright and brand ownership: **Abinot** (اَبینوت).

The project is released under the **GNU General Public License v3.0**; the full legal text is in [`LICENSE`](LICENSE). The software is provided **without any warranty**, including without implied warranties of merchantability or fitness for a particular purpose. See the [ownership and license notes](docs/en/ownership-and-license.md) for details.
