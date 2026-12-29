# Changelog

All notable **confirmed** changes to Abinot Kelid are recorded here. Planned work and ideas live in the roadmap (`docs/en/roadmap.md` / [`اسناد/نقشه-راه.md`](اسناد/نقشه-راه.md)); a roadmap item must not be treated as implemented.

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))

🇺🇸 American English (current) · [🇮🇷 فارسی](CHANGELOG.fa.md)

## Commit timeline — from the first commit to 1.1.0

This timeline records the project's actual commit sequence so the staged history stays readable alongside the versioned sections below. Early prototype commits are listed as historical stages; current compatibility and security guarantees apply to the published 1.x line.

| Date | Commit | Stage |
|---|---|---|
| 2025-02-24 | `46189b7` | Initial commit: GPLv3 license and initial README. |
| 2025-02-24 | `cf322bc` | First upload: initial Python core and GUI prototype. |
| 2025-02-27 | `0d43f77` | `core2`: second core experiment, sample key files, and a speed script. |
| 2025-02-27 | `aad7fe2` | `core2`: removed accidentally committed private keys, cache files, and the speed script. |
| 2025-03-01 | `bdc1639` | `core2`: restored sample key files and adjusted the second core. |
| 2025-03-13 | `3a60e9a` | `v3`: rewrote the core and added main/wrapping helpers plus sample encoded output. |
| 2026-01-05 | `045270e` | Returned to the Abinot encryption system: rewrote the core, added CLI/tests/development GUI, and removed the previous core2/main/gui/wrg files. |
| 2026-01-05 | `e4ecaf8` | License changed from GPLv3 to AGPLv3 during the prototype period. |
| 2026-12-21 | `3a28be7` | Full rewrite into the `src/kelid` package: vault, local web UI, CLI, tests, KLP draft vectors, docs, and 0.4.1 wheel; the license was changed to Apache 2.0 in this stage. |
| 2026-12-21 | `6ff8a92` | Bilingual GPLv3 release documentation: restored GPLv3, added bilingual root docs, banner, and checksums. |
| 2026-12-21 | `52063a1` | Made Persian the default README; English moved to `README.en.md`. |
| 2026-12-25 | `85b1ea3` | Added the native Qt desktop interface and `tests/test_qt.py`. |
| 2026-12-25 | `f6dabf7` | Expanded installation, Qt, security, versioning, and AI-skill documentation. |
| 2026-12-27 | `908dee0` | Published localhost web 0.5.0 and Qt desktop 0.6.0 on `main`. |
| 2026-12-29 | this release | Published 1.1.0 with bilingual onboarding, Markdown guides, core encodings/exports/tools, GPLv3 metadata, and unified versions. |

## Version 1.1.0 — 2026-12-29

- Unify the localhost web/CLI, Qt desktop, and Python package at version `1.1.0`; `kelid version`, `kelid-qt --version`, and package metadata now report the same release.
- Add a bilingual Persian/English first-run welcome, language selector, and seven-step tour. Persian remains the default with right-to-left layout; English uses left-to-right layout, and the localhost web language preference persists in `web-language`.
- Add 18 shared in-app guides (9 Persian + 9 English) under `src/kelid/web/help/` as Markdown. The Qt edition reads them with a native Markdown viewer and needs no browser engine.
- Add three short-message display encodings: Persian (default, with spaces between symbols), Base58, and Base64. The Persian armor markers are now `-----آغاز نوشته های رمزنگاری شده | سامانه کلید ابینوت -----` and `-----پایان نوشته های رمزنگاری شده | سامانه کلید ابینوت -----`; legacy English armor remains readable.
- Add copy and five save formats for encrypted messages: `.kelid` (binary envelope), `.txt`, `.md`, `.html`, and `.pdf`. PDF output embeds the bundled DejaVu subset font and a copyable plain-text armor; text limits are 32 KiB for Base58 and 128 KiB for PDF. Encrypted files of any supported size still use the raw binary `.kelid` envelope.
- Move text encoding/decoding, text statistics, SHA-256 hashing, and file inspection into core tools available through the web UI, API, CLI, and Qt. Remove the three old built-in plugin implementations; stored local `sha256` definitions remain available for export or removal with execution disabled, and plugin permissions are reduced to `text.apply`.
- Align package metadata, wheel contents, and documentation with GNU GPL v3 (`GPL-3.0-only`); the wheel includes `LICENSE` and `src/kelid/fonts/LICENSE-DejaVu.txt`.
- **Compatibility:** no cryptographic algorithm, key format, binary packet, KLP vector, or `.kelid` envelope changed. Existing accounts, backups, legacy armor, Base42 text, and KLP packets remain readable or compatible. Persian is the default for new secure messages; send binary `.kelid` to recipients running older versions.
- **Migration:** replace the removed built-in Persian encoder and file-size/SHA-256 plugins and `plugin install` with Text and hashes or `/api/tools/`; re-approve plugin permissions if prompted.
- **Verification:** 207 `pytest` tests passed (including headless Qt), KLP draft.1 vectors passed 7/7, all 5 Playwright browser scenarios passed, and the GPLv3 wheel was installed and checked for guides, font assets, and PDF round trips.

## Version 0.6.0 — 2026-12-27 (Qt desktop edition)

- Add the optional native PySide6/Qt desktop interface (`src/kelid_qt/`, entry point `kelid-qt`, extra `qt`) that calls `KelidService` directly and does not open the local `127.0.0.1` web gateway or use `api.token`.
- Qt desktop reports its own version `0.6.0` (`kelid_qt.__version__`); the Qt edition now lives on the `main` branch rather than a separate branch.
- Port the web dark theme tokens, inline SVG icons, Persian/English phrases, pages, dialogs, plugin workflow, large-file chunking, backup/restore, audit/session views, command palette (`Ctrl+K`), and idle auto-lock to Qt.
- Add headless Qt smoke tests (`tests/test_qt.py`); full suite passes 194 tests and KLP draft.1 vectors 7/7.
- Add project AI agent skills under `.opencode/skills/` for security review, Qt parity, docs/release, and installation support; update `AGENTS`, `CONTRIBUTING`, READMEs, roadmap, technical overview, AI context, and acceptance tests.
- No cryptographic algorithm, key, or packet format was changed.

## Version 0.5.0 — 2026-12-27 (localhost web edition)

- Localhost web interface and CLI (`kelid serve`, `kelid`) report version `0.5.0` (`kelid.__version__`); the web edition is published from the `main` branch.
- Rewrite installation documentation for Linux and Windows with virtual environments, PEP 668 guidance, Qt runtime library troubleshooting, `kelid-qt` command fallback, macOS, update/removal, and helper scripts `scripts/install-linux.sh` and `scripts/install-windows.ps1`.
- Add the Qt desktop guide, human security guide, philosophy/versioning contract, knowledge-system/AI-skills guide, and matching English documentation under `docs/en/`.
- No cryptographic algorithm, key, or packet format was changed.

## Version 0.4.1 — 2026-12-20

- Set Persian language and text direction, and disable automatic page translation in supported browsers.
- Localize the file picker, form validation messages, and common browser errors. Allow the selected file to be removed before running an operation.
- Fix login layout, mixed-direction text display, and the decryption page on small screens.
- Normalize Persian/Arabic digits and Arabic/Persian yeh and kaf **only inside search** for accounts, recipients, plugins, and shortcuts.

## Version 0.4.0 — 2026-12-20

- Process large files in compatible browsers with directory access support, sharing the CLI chunk format; report progress by chunk count, with cancel and re-read of output.
- Add a standalone Python SDK for KLP packets and align password policy with the application.
- Require the account password again for backup export and private export in the web UI and local API. Both paths require the `account_password` field.
- Add per-operation plugin permissions in the web UI, API, and CLI. Previously enabled plugins require re-approval; backups from 0.3 with active plugins lack permission fields.
- KLP packet format, large-file transfer format, and first-draft vectors are unchanged.

## Version 0.3.0 — 2026-12-19

- Automatically recover two-file changes after interruption (account registration, backup restore, account rename, public-key publication).
- Move path access policy and session lifecycle into `sessions.py`, including configurable idle auto-lock.
- Restrict the actual session ID and account report to the requesting client, and preserve account switching in the same browser tab.
- Isolate KLP reading, verification, and packing in `klp.py` while preserving service paths and the binary format.

## Version 0.2.10

- Fix unintended recording of contact/group deletion on the next edit after a failed save.
- Isolate vault edits and active keyset selection until save, with a version check.
- Coordinate account rename and public-key publication with the account index; re-read temporary files and roll back when the index update fails.
- Make account registration and backup restore atomic together with public metadata; clean up the new vault on failure.
- Add write, replace, restore, concurrency, and HTTP tests. KLP formats are unchanged.

## First KLP 1.0 draft — 2026-12-19

- Record the 0.2.9 formats in 12 sections with fixed test vectors, a standalone checker, and compatibility tests.
- No software or binary-format change.

## Version 0.2.9

- Redesign the home page, mobile bottom bar, light/dark appearance, and guides.
- Add search to lists of four or more accounts or recipients, and always show selected recipients.
- Ask for confirmation before clearing a message or copying decrypted text.
- Add direct transfer of Persian-encoding output to reverse conversion.

## Version 0.2.8

- Add personal plugin management, search, filtering, running, creation, and preview before install/update.
- Add text statistics and `capabilities` / `disable-all` in the API and CLI.
- Split manifest, runtime, and manager into `plugin_manifest.py`, `plugin_runtime.py`, and `plugins.py`; vault persistence remains in the service.

## Version 0.2.7

- Show Abinot and FenroSys as creators in login, workspace, and guides.
- Simplify login, provide direct access to the three main tasks, and make account details collapsible.
- Improve responsive UI.

## Version 0.2.6

- List, search, install, enable, disable, run, and delete plugins per account in the API and CLI.
- Preview, update, and share custom plugin definitions, including the Persian cleanup example.
- Include two built-in plugins: Persian Base42 and a file size/SHA-256 inspector.
- Validate plugins on backup restore, disable them after restore, and block execution in a stale session.

## Version 0.2.5

- Recheck the on-disk hash, detect input changes, support empty files, and protect other files on error.
- Keep recipient keys fixed across parts and reduce copies in the binary path.
- Prevent ambiguous recipient selection, input overwrite, and reactivation of an inactive key on login.
- Validate keys and backups before commit; fix contact key rotation and isolate the account-restore session.
- Avoid stale results after form changes and preserve text bytes in CLI Base42 conversion.

## Version 0.2.4

- Add chunked `encrypt-large-file` / `decrypt-large-file` with independent outputs of at most 70 MiB each.
- Encrypt `manifest.kelid` containing original names, order, sizes, and per-chunk SHA-256, and reconstruct atomically after all chunks verify.
- Support password/recipient encryption and optional signing; do not leak the original filename in the default folder.
- Web and legacy `encrypt-file` remain memory-bound.

## Version 0.2.3

- Add `split-file` / `join-file` transfer parts of at most 70 MiB with SHA-256 for each part and the whole file.
- Reconstruct atomically after verification and reject unsafe names.
- Encryption CLI/web paths remain memory-bound.

## Version 0.2.2

- Add a reversible Persian Base42 display alphabet and reject bad length, block, or padding.
- Add `encode-persian` / `decode-persian` stdin commands; explicitly not encryption.
- Add round-trip and corruption tests before adding the encoder to the package.

## Version 0.2.1

- Add internal v2 format for chunked encryption up to 4 GiB, with each chunk (at most 70 MiB) individually authenticated by AES-256-GCM.
- Read v1 packets; use a strict UTF-8 encoder without normalization.
- Verify packet structure and signature before reporting success; write output bytes before CLI success.
- Web/service paths remain in-memory; API body cap is 600 MiB.

## Version 0.2.0

- Improve RTL Persian UI, terminal look, login, message path, mobile navigation, and guide readability.
- Add a recipient guide and inline form errors; hide previous output after content/settings changes.
- Add first-message and mobile-readability guides. Formats and algorithms unchanged.

## Version 0.1.1

- Prevent stale-session overwrite using an interprocess lock and version check; close other sessions after a password change in the web UI.
- Make `encrypt-message` read message text from stdin, with private notes from `--note-file`.
- Restrict HTTP requests to the local host, exact origin, and actual port.
- Write `api.token` atomically with mode 0600.
- Persist typed keyset selection and public metadata; add regression tests.

## Documentation baseline 1.0 — 2026-12-07

- Add brand identity and creator attribution for Abinot, plus installation, usage, contributing, and AI-assistant documentation.
- Add technical overview, roadmap, unified `.kelid` proposal, key-transition proposal, acceptance criteria, and Persian glossary.
- `LICENSE` was left untouched at that time.

## Base 0.1.0

- Account and vault creation; message and file encryption decryptable with RSA-3072 and Ed25519.
- Backup and key import/export; signature and dual-signed key-transition verification.
- Local web API and CLI.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
