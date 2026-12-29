---
name: Abinot Kelid Qt Parity
description: Workflow for changing or adding pages, dialogs, styles, icons, translations, or behavior in the PySide6/Qt desktop edition.
---

# Abinot Kelid Qt Parity

Use this skill for changes under `src/kelid_qt/`, `tests/test_qt.py`, Qt packaging, or Qt documentation.

## Source of truth

- Visual tokens and layout: `src/kelid/web/style.css`
- DOM, labels, inline SVG icons: `src/kelid/web/index.html`
- Behavior: `src/kelid/web/app.js`, `src/kelid/web/large.js`
- Strings: `src/kelid/web/i18n.js` and `src/kelid_qt/phrases.py`
- Qt code: `src/kelid_qt/theme.py`, `widgets.py`, `dialogs.py`, `base.py`, `pages_*.py`, `main_window.py`

## Architecture rules

- Qt talks directly to `KelidService`; never start or depend on the localhost HTTP server or `api.token`.
- Reuse service security paths; do not reimplement cryptographic operations in Qt.
- Shared data directory is `~/.kelid` (or `--data-dir`); keep parity with web/CLI formats.
- Keep the dark theme tokens, Persian RTL default, English LTR toggle, and existing Persian strings.
- Use `src/kelid/web/help/` and `en/` for both the tour and native Markdown reader. Test the first run with isolated settings and check sidebar alignment in each direction.
- Keep Persian as the default short-message encoding in both languages. Reuse the core tools and document exporter, including copy and binary `.kelid` round trips.
- Preserve atomic writes (`save_bytes_atomic`), idle auto-lock, account isolation, and confirmation dialogs for destructive/sensitive actions.
- Never log secrets or show fake progress percentages.

## Workflow

1. Read the relevant web source and current Qt page before editing.
2. Update `theme.py` QSS/tokens, `icons_data.py`, `phrases.py`, or page widgets as needed; keep layout consistent with web CSS.
3. Verify both Persian and English builds (language rebuild re-creates pages).
4. Run:
   ```bash
   python -m compileall -q src/kelid_qt
   QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest tests/test_qt.py
   ```
5. Where possible, capture offscreen screenshots and compare spacing, alignment, fonts, colours, disabled states, RTL, tables, and dialogs with the web reference.
6. Update `اسناد/راهنمای-نسخه-Qt.md`, `docs/en/qt-desktop.md`, and changelogs when behavior or usage changes.
7. Run the full test suite and report actual results.
