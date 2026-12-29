# Qt Desktop Edition Guide

The Abinot Kelid desktop edition (version `1.1.0`) is a native **PySide6 (Qt 6)** interface that replaces the local `127.0.0.1` web gateway on a personal device. Since version `1.1.0` it is developed on the `main` branch and mirrors the features and visual language of `src/kelid/web`.

## Architecture

```text
User ← MainWindow (Qt/PySide6)
            │ direct Python calls
            ▼
      KelidService (src/kelid/service.py)
            │
            ├── encrypted vaults in ~/.kelid
            ├── .kelid / backup / key-transition files
            └── local plugins
```

- **No web gateway:** `MainWindow` and the pages call `KelidService` directly. No local HTTP server, `api.token`, or browser is needed.
- **Same data:** the default data directory is `~/.kelid` (`%USERPROFILE%\.kelid` on Windows) and can be overridden with `--data-dir`. Accounts, vaults, contacts, groups, plugins, and event reports are shared with the CLI and web edition, but two processes should not edit the same vault concurrently.
- **Same security core:** all cryptographic operations, signatures, key transitions, backups, plugins, and reports go through the tested `KelidService` paths. Qt adds no new cryptography or file formats.
- **Atomic outputs:** user exports (messages, containers, public keys, backups, private exports, transition statements, plugins) use a temporary file, `fsync`, hash read-back, and atomic replacement.
- **Idle lock:** window input events refresh the last-activity time. After `--idle-minutes` (1–240, default 15), the account locks and an `api.sessions.expire` event is recorded.

## Appearance and language

- Colours, spacing, radii, and fonts from `src/kelid/web/style.css` are mirrored in `src/kelid_qt/theme.py` and turned into QSS: background `#08090a`, surfaces `#0f1212`, `#161a1a`, and `#0b0e0e`, ink `#c7cecc` and `#f1f5f3`, accent `#39ff88`, danger `#e35d5d`, warning `#e8b55a`, and info `#66a3ff`.
- Icons are rendered from the same inline SVG paths as `index.html` via `icons_data.py` and `icons.py`.
- Interface strings come from the web dictionary in `phrases.py` and `i18n.py`. The UI defaults to Persian RTL; the language toggle or `--lang en` switches to English LTR. Persian digits and locale-aware number formatting are supported.
- Shell layout: top bar (brand, service status, help, GitHub, language toggle), grouped sidebar (Operations, Identity, Tools), page header with `Ctrl+K` search, account switcher, new account, and lock account.
- `Ctrl+K` opens the page palette with Persian/English titles and aliases; use `↑`/`↓`/`Enter`/`Esc`.

## Features by page

| Page | Implemented features |
|---|---|
| First run | Bilingual welcome, language choice and seven-step tour; `QSettings` stores language and welcome completion |
| Welcome and unlock | Local account list with search, three-step account creation with password meter and guidance, restore from backup |
| Overview | Main operation cards, local keysets with select/edit, quick links to message, files, decrypt, backup, account, and keys |
| Secure message | Public-key or password mode, recipient selection (contacts/local accounts/self), private and public notes, signing, spaced Persian / Base58 / Base64 copy, binary `.kelid` or `.txt`, `.md`, `.html`, `.pdf` save, open directly in decrypt |
| File and folder | Drag and drop or pick files/folders, multi-file container, notes, signing, destination folder and name, atomic save, chunked large-file encryption (70 MiB chunks) with measured progress |
| Decrypt and verify | Inspect, decrypt message/file, signature and registered identity display, private notes, save file or ZIP, restore large-file folders, clear stale results when input changes |
| Key sets | Create independent keyset, rotate generation while retaining historical generation, edit name/description, export public and private keys with account-password confirmation, import private keys, deprecate/revoke, create/verify/accept key-transition statements |
| Contacts | Import public keys, store name and description, view fingerprints, select for message, export public key, change contact-key status, delete with confirmation |
| Groups | Create groups with up to 7 contacts, member count, delete groups |
| Text and hashes | Encode/decode, counts, file inspection and SHA-256 |
| Plugins | Build and edit steps, preview and import, export, grant/revoke `text.apply`, and run on explicit text input |
| Backup and transfer | Full encrypted backup with account-password confirmation, restore, rename reminder and description, change password |
| Report and sessions | Active session and remaining time, end session with confirmation, search the current account's event log, refresh |

Frameless dialogs styled like the web UI: unlock, confirm, create account, restore backup, export confirmation, keyset rename, plugin consent, plugin preview, plugin editor, plugin runner, and command palette. Every password field has a show/hide button.

## Qt source layout

| File | Purpose |
|---|---|
| `src/kelid_qt/app.py` | `kelid-qt` entry point, CLI options, missing-PySide6 message |
| `src/kelid_qt/main_window.py` | Window shell, navigation, account switching, idle lock, process-load chart, toasts |
| `src/kelid_qt/theme.py` | Web CSS tokens and Persian/English QSS generation |
| `src/kelid_qt/icons_data.py` / `icons.py` | SVG paths and icon rendering |
| `src/kelid_qt/phrases.py` / `i18n.py` | Bilingual dictionary, Persian digits, formatting |
| `src/kelid_qt/widgets.py` | Cards, panels, buttons, labels, scroll area, toasts |
| `src/kelid_qt/base.py` | Shared page helpers, atomic save, file picker, recipient selector |
| `src/kelid_qt/dialogs.py` | All modal dialogs and `Ctrl+K` palette |
| `src/kelid_qt/guide.py` | Welcome and native Markdown help in `QTextBrowser` without a browser engine |
| `src/kelid_qt/pages_main.py` | Welcome, overview, message, files |
| `src/kelid_qt/pages_crypto.py` | Decrypt, key sets, contacts, groups |
| `src/kelid_qt/pages_tools.py` | Text and hashes, plugins, backup, report |
| `tests/test_qt.py` | Headless smoke tests (skipped if PySide6 is unavailable) |

## Running and testing

```bash
python -m pip install -e ".[qt,test]"
kelid-qt
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_qt.py
```

The tests create the window with `offscreen` and cover account creation, visiting and refreshing every page, message/signature roundtrip, file container creation, a second keyset, page palette search, large-file encrypt/decrypt, language toggle and UI rebuild, account lock, and safe page refresh while locked.

## Known boundaries

- The Qt edition targets desktop Linux (X11/Wayland), Windows, and macOS; it does not reproduce the web mobile layout.
- Idle lock is enforced inside the window, not on a local server; closing the window ends the application. Lock explicitly with **Lock account**.
- Running multiple Qt windows against one data directory is not supported; switch accounts inside one window instead.
- File pickers use native platform dialogs; headless tests mock them.
- Like the web edition, the desktop app has not undergone an independent security audit. Read the [human security guide](human-security-guide.md) and [security policy](../../SECURITY.md).

## Troubleshooting

See the [installation guide](install-and-usage.md). Common issues:

- `PySide6 نصب نیست`: run `python -m pip install -e ".[qt]"` inside the same virtual environment.
- `xcb` plugin error: install Qt runtime libraries or try `QT_QPA_PLATFORM=wayland`.
- Headless server: `QT_QPA_PLATFORM=offscreen` is for tests only.
- `kelid-qt: command not found`: activate `.venv` or run `.venv/bin/kelid-qt` (Windows: `.venv\Scripts\kelid-qt.exe`).

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
