# Coding Assistant Rules for Abinot Kelid

**Creators:** اَبینوت و fenrosys · **Current versions:** localhost web/CLI `1.1.0`, Qt desktop `1.1.0`

🇺🇸 American English (current) · [🇮🇷 فارسی](AGENTS.fa.md)

Before making any change, read `README.md`, `SECURITY.md`, and the documents in `اسناد/` (and their English counterparts under `docs/en/`). For specialized work, load the matching project skill under `.opencode/skills/`.

## Fundamental rules

1. The Persian software name is **اَبینوت کلید** and the Latin brand name is always `Abinot` with a capital `A`.
2. Do not build a central server or cloud service unless the maintainer separately approves it.
3. Read existing code before changing it; do not infer from requests that a feature is already implemented.
4. Never weaken any cryptographic part for UI convenience.
5. Do not invent new cryptographic algorithms; use well-known libraries and versioned schemes.
6. Keep each account's data, session identifier, keys, and address book separate.
7. Never log passwords, secret keys, raw message text, decrypted data, or gateway tokens.
8. Key transition must be deliberate; do not automatically delete previous keys.
9. Signature verification checks only signature validity; by itself it does not prove the sender's real name or identity.
10. Show progress percentages only from real measurements; never invent a percentage when no measurement exists.
11. File writes must be atomic; show a success message only after writing and verification succeed.
12. Run all baseline tests before and after a change and report the actual results.
13. Synchronize code, tests, and documentation (Persian and English), including changelog, roadmap status, installation/Qt guides, and relevant skills, in the same change.
14. Installation instructions and scripts must use an isolated virtual environment (`.venv`) and Python 3.11+; never instruct users to run `sudo pip install` or bypass PEP 668. Use `python3` on Linux outside a venv, and explain both Linux and Windows paths.

## Current state

- Current versions: localhost web/CLI `1.1.0` (`src/kelid/__init__.py`) and Qt desktop `1.1.0` (`src/kelid_qt/__init__.py`); `pyproject.toml` / latest release is `1.1.0`. Both editions live on `main`. Versioning contract: `اسناد/فلسفه-و-نسخه‌بندی.md` / `docs/en/philosophy-and-versioning.md`.
- Web gateway (`kelid serve`) runs on `127.0.0.1`; CLI `kelid`; optional native Qt desktop edition `kelid-qt` (PySide6) talks directly to `KelidService` and does not open the local HTTP server.
- Each service instance/session has one open account; concurrent sessions live in `sessions.py`. Vault edits, exports, and account changes use atomic writes and crash-recovery notes.
- Key rotation keeps the previous generation with the `historical` marker. The base transition statement uses version 1; readers accept v1/v2.
- Message and file packets use `.kelid`; other kinds still have separate extensions/legacy compatibility.
- Searchable per-account event report, session lock/expiry, measured process-load chart, plugin runtime with per-operation grants, and large-file chunking are implemented as documented in `اسناد/نمای-فنی.md`.
- Bilingual welcome, seven-step tour, shared Persian/English in-app Markdown guides and direction-aware sidebar labels.
- Three short-message encodings, copy and five save formats, core text and hash tools, and reading legacy armor.
- Tests currently include 207 automated tests (`tests/`, including headless `tests/test_qt.py`) and KLP draft.1 vectors 7/7 OK; see `اسناد/آزمون-پذیرش.md`.
- Remaining future work: independent security audit, platform installers/packaging, richer cross-device identity/transition workflow, and roadmap items marked planned.

## Qt desktop rules

- Qt code lives under `src/kelid_qt/`; it must use `KelidService` directly and must not start or depend on the localhost HTTP gateway or `api.token`.
- Parity source of truth is `src/kelid/web/` (`style.css`, `index.html`, `app.js`, `large.js`, `i18n.js`). Reuse the CSS tokens, SVG icons, and Persian/English phrases.
- Qt tests must remain headless-safe (`QT_QPA_PLATFORM=offscreen`) and skippable when PySide6 is absent.
- Qt reports its own version from `kelid_qt.__version__` (`1.1.0`) and shares `~/.kelid` or `--data-dir`; web/CLI report `kelid.__version__` (`1.1.0`).
- If PySide6 is not installed, web and CLI functionality must remain unaffected.

## Language and identifiers

The software UI remains Persian (English toggle available in Qt/web); project documentation is maintained in both Persian and English. Stable identifiers such as `kelid`, `kelid.cli`, `kelid-qt`, `AES-256-GCM`, `Ed25519`, gateway paths, and dependency names must not be changed without a compatibility plan. For every new Persian identifier, write a Persian note and an English note explaining its meaning. Root English files use `.fa.md` Persian counterparts; `اسناد/` files pair with `docs/en/`.

## Project skills

- `.opencode/skills/kelid-security-review/SKILL.md` — cryptography, vault, formats, sessions, exports, audit
- `.opencode/skills/kelid-qt-parity/SKILL.md` — Qt UI parity and headless tests
- `.opencode/skills/kelid-docs-release/SKILL.md` — bilingual docs, versioning, changelog, release
- `.opencode/skills/kelid-install-support/SKILL.md` — Linux/Windows/macOS installation troubleshooting

## References

- Install and usage: `docs/en/install-and-usage.md` / `اسناد/راهنمای-نصب-و-بهره‌گیری.md`
- Qt desktop: `docs/en/qt-desktop.md` / `اسناد/راهنمای-نسخه-Qt.md`
- Human security guide: `docs/en/human-security-guide.md` / `اسناد/راهنمای-امنیت-برای-انسان‌ها.md`
- Philosophy and versioning: `docs/en/philosophy-and-versioning.md` / `اسناد/فلسفه-و-نسخه‌بندی.md`
- Knowledge system and skills: `docs/en/knowledge-system-and-skills.md` / `اسناد/سیستم-دانش-و-مهارت‌ها.md`
- Roadmap: `docs/en/roadmap.md` / `اسناد/نقشه-راه.md`
- Technical overview: `docs/en/technical-overview.md` / `اسناد/نمای-فنی.md`
- AI assistant context: `docs/en/ai-context.md` / `اسناد/شناخت-برای-هوش-مصنوعی.md`
- Acceptance criteria: `docs/en/acceptance-tests.md` / `اسناد/آزمون-پذیرش.md`
- Security policy: `SECURITY.md` / `SECURITY.fa.md`

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
