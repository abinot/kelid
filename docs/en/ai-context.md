# AI Assistant Context

## Purpose

This file gives coding assistants stable project context so they do not mix the current implementation with future wishes or invent features/history. Read it with `AGENTS.md`, `SECURITY.md`, and the paired docs in `اسناد/` and `docs/en/`.

## Identity

- Persian product name: **اَبینوت کلید**
- Latin brand: **Abinot** (always capital `A`)
- Full Latin name: **Abinot Kelid**
- Creator and copyright holder: **اَبینوت**
- Repository: `https://github.com/Abinot/Kelid`
- Not a commercial product or hosted service; no central server, social network, or cloud sync.

## Primary references

1. `README.md` / `README.en.md`: position, installation, usage.
2. `SECURITY.md` / `SECURITY.fa.md`: threat model and trust boundaries.
3. `AGENTS.md` / `AGENTS.fa.md`: mandatory assistant rules.
4. `docs/en/technical-overview.md` / `اسناد/نمای-فنی.md`: code and data storage.
5. `docs/en/philosophy-and-versioning.md` / `اسناد/فلسفه-و-نسخه‌بندی.md`: principles and versioning.
6. `docs/en/knowledge-system-and-skills.md` / `اسناد/سیستم-دانش-و-مهارت‌ها.md`: knowledge map and skills.
7. `docs/en/install-and-usage.md` / `اسناد/راهنمای-نصب-و-بهره‌گیری.md`: Linux/Windows/macOS install and troubleshooting.
8. `docs/en/qt-desktop.md` / `اسناد/راهنمای-نسخه-Qt.md`: Qt architecture and pages.
9. `docs/en/human-security-guide.md` / `اسناد/راهنمای-امنیت-برای-انسان‌ها.md`: user guidance.
10. `docs/en/roadmap.md` / `اسناد/نقشه-راه.md`: future work and status.
11. `docs/en/acceptance-tests.md` / `اسناد/آزمون-پذیرش.md` and `tests/`: acceptance tests.
12. `CHANGELOG.md` / `CHANGELOG.fa.md`: confirmed changes only.
13. `.opencode/skills/`: specialized agent workflows.

## Current implementation (web `1.1.0`, Qt `1.1.0`, on `main`)

- The localhost web/CLI version is `1.1.0` (`src/kelid/__init__.py`) and the Qt desktop version is `1.1.0` (`src/kelid_qt/__init__.py`); `pyproject.toml` and the latest release are `1.1.0`. Both editions are developed on `main`.
- Multiple accounts live in `registry.json` with separate vaults. Each `KelidService` has one open account; concurrent sessions are managed in `sessions.py` and the web layer.
- Algorithms: `RSA-3072-OAEP-SHA256`, `AES-256-GCM`, `Ed25519`, `Argon2id`, and `SHA-256`.
- Message/file packets use `KELIDC01` with inner v1/v2 and `.kelid` envelope v2; old formats remain readable.
- Key rotation keeps the previous generation as `historical`; transition statements v1/v2 are read and v2 is created; acceptance is manual.
- Signatures/verification, signer identification by fingerprint, key statuses (active/historical/deprecated/revoked), backups, private export with account-password confirmation, groups up to 7 recipients, local plugins with per-operation grants, safe audit log, idle auto-lock, and measured process-load chart are implemented.
- **Qt desktop edition** (`src/kelid_qt/`, PySide6) calls `KelidService` directly; it does not open `127.0.0.1` or `api.token`, shares `~/.kelid`, mirrors web appearance/strings, and is optional (`[qt]`).
- Installation uses `.venv` and helper scripts `scripts/install-linux.sh` / `scripts/install-windows.ps1`; `python3` on Linux and no `sudo pip`/`--break-system-packages`.
- Bilingual welcome, seven-step tour, shared Persian/English in-app Markdown guides and direction-aware sidebar labels.
- Three short-message encodings, copy and five save formats, core text and hash tools, and reading legacy armor.
- Baseline tests: 207 passing (`pytest`, including headless `tests/test_qt.py` with `QT_QPA_PLATFORM=offscreen`) and `KLP draft.1 | 7/7 | OK`.
- New/updated docs cover installation, Qt, human security, philosophy/versioning, knowledge/skills, and English counterparts under `docs/en/`; four project skills live in `.opencode/skills/`.

## Future work (not done)

Independent security review; signed native packages/installers for Linux/Windows/macOS; more Qt integration/visual tests; complete cross-device identity/transition flow; final unification of all file kinds under `.kelid`; formal KLP 1.0 ratification and interoperability tests. Do not describe these as completed until code, tests, and docs exist.

## Safety directives

- Never invent cryptography or change algorithm parameters without review.
- Never share data between accounts; never delete historical keys automatically.
- Never equate a valid signature with real identity.
- Never log passwords, private keys, tokens, plaintext messages, or file contents.
- Never invent progress percentages.
- Write files atomically and report success only after verification.
- Read old files by internal markers, not extension alone.
- In Qt use `KelidService` directly, never the local HTTP gateway; compare appearance with `src/kelid/web/style.css`.
- Write install instructions with virtual environments and `python3`/`py -3`; never recommend `sudo pip` or bypassing PEP 668.
- Write clear Persian UI text with discreet technical equivalents; keep English counterparts synchronized.
- Synchronize code, tests, changelog, roadmap status, and relevant skills; report actual test results honestly.

## Conversation history

This file is based on repository code, tests, and documentation; no unseen short- or long-term decision is attributed to prior conversations.
