---
name: Abinot Kelid Install Support
description: Diagnose and fix installation or startup failures on Linux, Windows, and macOS, including venv, PEP 668, PySide6/Qt runtime, and missing console scripts.
---

# Abinot Kelid Install Support

Use this skill when a user reports installation, dependency, virtual-environment, Qt startup, or command-not-found problems.

## Key facts

- Bare `python` is often absent on Linux; use `python3` outside a venv. Inside an activated venv, `python` works.
- Debian/Ubuntu block system-wide pip with PEP 668 (`externally-managed-environment`). Never recommend `sudo pip install` or `--break-system-packages`; create `.venv` instead.
- Missing `venv`/`ensurepip`: install `python3-venv` (or `python3-full`) on Debian/Ubuntu, then recreate `.venv`.
- `kelid-qt: command not found`: venv is not active or the `qt` extra was not installed. Run `.venv/bin/kelid-qt`, `.venv/bin/python -m kelid_qt`, or Windows `.venv\Scripts\kelid-qt.exe`.
- PySide6 missing: `python -m pip install -e ".[qt]"` in the active environment.
- Linux Qt plugin failures: install `libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1` (Debian/Ubuntu); try `QT_QPA_PLATFORM=xcb` or `wayland`. Use `QT_QPA_PLATFORM=offscreen` only for headless tests.
- Windows: `py -3 -m venv .venv`; PowerShell execution policy fix is scoped to the process: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
- Default data directory: `~/.kelid` (`%USERPROFILE%\.kelid` on Windows); `--data-dir` overrides it. Never tell users to delete it without a backup.

## Workflow

1. Identify OS, exact command, and full error; ask for `python --version` / `python3 --version` and `pip --version` output if needed.
2. Reproduce or reason against the project's `pyproject.toml` and `scripts/install-*`.
3. Give the smallest correct fix using an isolated `.venv`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -e ".[qt]"
   kelid-qt
   ```
4. Point to `اسناد/راهنمای-نصب-و-بهره‌گیری.md` and `docs/en/install-and-usage.md`; update those docs if a new failure mode is discovered.
5. Warn users not to share passwords, private keys, tokens, or message contents in diagnostic reports.
6. Verify the fix with `kelid-qt --version` and, when a display is unavailable, `QT_QPA_PLATFORM=offscreen`.
