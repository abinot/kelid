# Knowledge System, Required Knowledge, and AI Skills

This document explains where project knowledge lives, what a human contributor or AI assistant must read before changing the project, and how project skills are organized and maintained.

## 1. Principle: knowledge in the repository, not hidden memory

Every important decision, format, security boundary, and test method must live in a searchable file in the repository. An AI assistant must not rely on prior-chat memory or general knowledge. It should:

1. Read `AGENTS.md` / `AGENTS.fa.md` and reference documents first.
2. Inspect the actual code and tests rather than trusting stale documentation.
3. Distinguish "implemented", "partial", and "planned".
4. Record every change with tests and synchronized documentation.

## 2. Knowledge layers

| Layer | Location | Question answered |
|---|---|---|
| Agent and contributor rules | `AGENTS.md`, `AGENTS.fa.md`, `CONTRIBUTING.md`, `CONTRIBUTING.fa.md` | What is allowed, forbidden, and the workflow? |
| Position and setup | `README.md`, `README.en.md`, `اسناد/راهنمای-نصب-و-بهره‌گیری.md`, `docs/en/install-and-usage.md` | How to install/run and fix common errors |
| Identity and philosophy | `اسناد/شناخت-پروژه.md`, `اسناد/فلسفه-و-نسخه‌بندی.md`, `docs/en/philosophy-and-versioning.md` | Why the project is designed this way and how versions change |
| Security and threat model | `SECURITY.fa.md`, `SECURITY.md`, `اسناد/راهنمای-امنیت-برای-انسان‌ها.md`, `docs/en/human-security-guide.md` | Trust boundaries, risks, and user guidance |
| Architecture and code | `اسناد/نمای-فنی.md`, `docs/en/technical-overview.md`, `src/` | How the code works and where to change it |
| Interfaces | `API.fa.md`, `API.md`, `اسناد/راهنمای-نسخه-Qt.md`, `docs/en/qt-desktop.md` | Local gateway, CLI, and Qt desktop edition |
| Formats and protocol | `protocol/klp-1.0/`, `اسناد/گذار-کلیدها.md`, `اسناد/راهنمای-قالب-پرونده.md` | Binary formats, test vectors, compatibility |
| Vocabulary and naming | `اسناد/پیمان-واژگان.md`, `اسناد/پیمان-نام‌گذاری.md` | Persian terms and stable technical identifiers |
| Testing and acceptance | `اسناد/آزمون-پذیرش.md`, `tests/`, `tests/test_qt.py` | What is tested and how |
| Roadmap and history | `اسناد/نقشه-راه.md`, `CHANGELOG.md`, `CHANGELOG.fa.md` | What is done and what is future |
| Agent skills | `.opencode/skills/<id>/SKILL.md` | Reusable specialized workflows for AI assistants |

If two documents conflict, trust in this order: **current code and tests > `SECURITY` and `AGENTS` > installation/Qt guides > roadmap and README > old history**. Fix the stale document instead of guessing.

## 3. Required knowledge

### Cryptography fundamentals

- Symmetric encryption (`AES-256-GCM`), key wrapping (`RSA-3072-OAEP-SHA256`), signatures (`Ed25519`), and key derivation (`Argon2id`).
- Confidentiality, integrity, authenticity, and identity are different properties; a valid signature does not prove a real name.
- Nonces, AAD, authentication tags, SHA-256 digests, and fingerprints; nonce reuse and message-rewriting risks.
- Never invent algorithms or change parameters without a plan.

### Formats and compatibility

- `.kelid` envelope version 2, inner packet versions 1 and 2, 70 MiB chunks, encrypted manifest, and key-transition statements v1/v2.
- Read old data by internal markers, not only by extension.
- Follow the versioning contract in `اسناد/فلسفه-و-نسخه‌بندی.md` / `docs/en/philosophy-and-versioning.md`.

### Python and packaging

- Python 3.11+, `venv`, `python` vs `python3`, PEP 668, and avoiding `sudo pip`.
- `pyproject.toml`: core dependencies, optional `qt` extra, `kelid` and `kelid-qt` scripts, package data.
- pytest, headless Qt with `QT_QPA_PLATFORM=offscreen`, `compileall`, and KLP vector checks.
- Atomic writes, `fsync`, hash read-back, and replacement.

### Qt and web interface

- PySide6/Qt 6 widgets, layouts, QSS, frameless dialogs, `QSettings`, `QShortcut`, events, and `QApplication.processEvents()` during long operations.
- `src/kelid/web/style.css`, `index.html`, `app.js`, `large.js`, and `i18n.js` as visual/behavioral source of truth.
- Difference between Qt and web: no local gateway in Qt, idle lock inside the window, no mobile layout, native file dialogs.
- RTL/LTR, Persian digits, number formatting, and inline SVG icons.

### Threat model and user behavior

- Read `SECURITY.md` and the human security guide.
- Account/session isolation, no secret logging, public-note risk, public keys as linkable identity data, and social engineering.
- Distinguish application event reports from OS-level monitoring.

### Writing and terminology

- Clear Persian RTL prose with ZWNJ and discreet technical equivalents.
- Bilingual synchronisation for every behavioral change.
- Stable identifiers and `اسناد/` vs `docs/en/` file conventions.

## 4. AI skills (`.opencode/skills/`)

OpenCode V2 automatically discovers project skills under `.opencode/skills/`. Each skill is a directory with a `SKILL.md` and optional supporting files in that directory. The skill ID comes from the directory name (lowercase Latin kebab-case); frontmatter `name` and `description` explain the skill. Supporting files are not loaded automatically; the agent reads them on demand. Set `metadata.opencode/autoinvoke: false` to hide a skill from the automatic list while keeping it loadable explicitly.

Current project skills:

| ID | When to load | Expected outcome |
|---|---|---|
| `kelid-security-review` | Changes to cryptography, vault, formats, sessions, reports, exports, or any sensitive path | Design, security tests, no gratuitous algorithm changes, actual test report |
| `kelid-qt-parity` | Adding/changing Qt pages, dialogs, or styles | Web parity, no local gateway calls, offscreen tests, visual review |
| `kelid-docs-release` | Editing docs, versioning, changelog, or release material | Persian/English sync, updated tables, honest roadmap |
| `kelid-install-support` | Installation/runtime failure reports on Linux/Windows/macOS | Correct diagnosis, venv-based commands, no `sudo pip`, post-fix check |

Skill maintenance rules:

1. Every recurring or sensitive workflow with clear steps should have a skill; no hidden chat-only knowledge.
2. Write a short, clear `description` so the model knows when to load it.
3. Commands must match the repository's real state; update skills in the same change when paths/tests move.
4. Never put passwords, tokens, keys, or real account data in skills.
5. Skills do not replace `AGENTS.md` or official docs; they summarize specialized workflows and point to them.
6. For each new skill, add a row to this table and a reference in `AGENTS.md` / `AGENTS.fa.md`.

## 5. Recommended workflow for an AI assistant

1. **Scope the request:** cryptography/format/security? Qt? docs/version? installation?
2. **Load the relevant skill** and read `AGENTS` plus the relevant documentation.
3. **Run baseline tests before editing** and record actual results.
4. **Read existing code;** never assume a feature exists or does not.
5. **Make a focused change;** for formats/crypto, write the design and compatibility tests first.
6. **Test after the change:** targeted tests, full suite, `compileall`, and headless Qt when relevant.
7. **Synchronize docs:** code, tests, Persian/English changelog and roadmap, guides, and doc tables.
8. **Report honestly:** changed files, risks, tests run/not run, and manual steps left.

## 6. Knowledge update matrix

| Change type | Required documents |
|---|---|
| New user feature | Persian/English READMEs, relevant guide, Persian/English changelog, roadmap, tests |
| Crypto or format change | Persian/English `SECURITY`, technical overview, format/KLP doc, test vectors, versioning doc if versions change |
| Qt change | Qt guide (fa/en), `AGENTS`, changelog, `tests/test_qt.py`, parity check against `style.css` |
| Install/dependency change | Installation guides (fa/en), READMEs, `scripts/`, contributor guides |
| User-facing security behavior | Human security guides (fa/en), `SECURITY` files |
| Release | All of the above + changelogs + matching tag/version |

## 7. Knowledge debt and periodic review

- Every six months or before a major release, check broken `docs/en/` links and complete missing translations.
- After any security review or major change, review AI context and this document.
- Update test counts and commands in docs when tests move.
- If the license discrepancy (`pyproject.toml` vs `LICENSE`) is resolved, update ownership/license docs and READMEs at the same time.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
