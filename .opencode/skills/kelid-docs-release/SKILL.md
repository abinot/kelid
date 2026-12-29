---
name: Abinot Kelid Docs and Release
description: Workflow for editing documentation, installation guides, roadmap, versioning, changelog, README files, and release preparation.
---

# Abinot Kelid Docs and Release

Use this skill for documentation changes, release notes, version bumps, roadmap updates, README edits, and localization sync.

## Documentation rules

- Keep Persian and English counterparts in sync: root `.fa.md` pairs, `اسناد/*.md` paired with `docs/en/*.md`.
- UI language remains Persian; docs must be readable in both languages.
- Use **اَبینوت کلید** in Persian and `Abinot` with capital `A` in Latin text.
- Keep stable identifiers unchanged: `kelid`, `kelid.cli`, `kelid-qt`, `AES-256-GCM`, `Ed25519`, API paths, dependency names.
- Introduce Persian terms with a discreet technical equivalent; add Persian and English notes for new Persian identifiers.
- Distinguish implemented, partial, and planned work. Never mark roadmap items done without code and tests.
- Commit only confirmed changes in `CHANGELOG.md` / `CHANGELOG.fa.md`.
- Never put secrets, real account data, or tokens in docs or examples.

## Versioning rules

Follow `اسناد/فلسفه-و-نسخه‌بندی.md` and `docs/en/philosophy-and-versioning.md`:

- `MAJOR.MINOR.PATCH`; localhost web/CLI version `1.1.0` lives in `src/kelid/__init__.py`, Qt version `1.1.0` lives in `src/kelid_qt/__init__.py`, and `pyproject.toml` / latest release is `1.1.0`. Both editions are developed on `main`.
- Pre-1.0 breaking changes require explicit changelog, migration guidance, compatibility tests, and README warning.
- Formats/protocols have independent versions; do not conflate them with the app version.
- `kelid` reports `kelid.__version__` (`1.1.0`); `kelid-qt` reports `kelid_qt.__version__` (`1.1.0`).

## Installation documentation checklist

- Linux: `python3` (not bare `python`), `python3-venv`, `python3-pip`, venv creation/activation, PEP 668 warning, Qt `xcb` libraries, Wayland/offscreen notes.
- Windows: `py -3 -m venv`, PowerShell activation and execution policy, `cmd.exe` activation, `.venv\Scripts\kelid-qt.exe` fallback.
- Troubleshoot `kelid-qt: command not found`, missing PySide6, old pip, and data-directory confusion.
- Keep `scripts/install-linux.sh`, `scripts/install-windows.ps1`, README quick starts, and install guides consistent.

## Workflow

1. Read `README.md`, `AGENTS.md`/`AGENTS.fa.md`, and the docs being changed.
2. Check all links and counterparts; fill missing English counterparts where practical.
   - Keep both sets of bundled Markdown guides in sync. Each level-two heading in `start.md` starts a tour step in both editions.
   - Check the built wheel for `GPL-3.0-only`, both licenses, the bundled font, and both languages of the guide before updating checksums.
3. Update tables and indexes in READMEs (`docs/en/` links must exist).
4. Run Markdown/link sanity checks (file existence, script syntax with `bash -n`).
5. For releases: run all tests and KLP vectors, record actual results, update changelogs/roadmap, check version consistency.
6. Report changed files and any unresolved doc debt honestly.
