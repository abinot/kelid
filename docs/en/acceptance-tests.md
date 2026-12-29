# Acceptance Criteria and Tests

A feature is not accepted merely because it appears in the UI. Every criterion needs an automated test or a reproducible manual procedure.

## Version 1.1.0 (web/CLI) and 1.1.0 (Qt) tests

Install the project and test dependencies in a virtual environment (`python -m pip install -e ".[qt,test]"`). On Linux use `python3` outside the venv; on headless servers set `QT_QPA_PLATFORM=offscreen`. Browser tests need Playwright and Chromium and always use temporary accounts/directories — never personal data.

```sh
python -m pytest
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_qt.py
python -I protocol/klp-1.0/check_vectors.py
PYTHONPATH=src python examples/klp_sdk.py
python tests/browser_sessions.py
python tests/browser_plugins.py
python tests/browser_exports.py
KELID_STRESS=1 python -m pytest tests/test_web_transfer.py
TMPDIR="$HOME" KELID_STRESS=gib python tests/browser_large.py
```

Baseline at the time of writing: 207 passing `pytest` tests (including three headless Qt tests) and `KLP draft.1 | 7/7 | OK`. Browser tests require Playwright/Chromium; report honestly if they cannot run.

### Qt acceptance criteria

- Creating the window headlessly (`offscreen`) succeeds without errors.
- Cover account creation, visiting/refreshing all pages, message/signature/public-note roundtrip, file container creation, second keyset, `Ctrl+K` page search, large-file encrypt/decrypt, Persian/English language toggle and rebuild, account lock, and safe page refresh while locked.
- The Qt edition must not open any local HTTP socket/server or create `api.token`.
- `kelid version` reports `1.1.0` and `kelid-qt --version` reports `1.1.0`; `pyproject.toml` carries release version `1.1.0`.
- Qt exports must be atomic with hash read-back; success appears only after write verification.
- Confirmation dialogs appear for sensitive operations (contact/group deletion, private/backup export, key status changes, transition acceptance).
- Installation failures (bare `python`, PEP 668, missing PySide6, `kelid-qt: command not found`) are covered in the install guide; `scripts/` pass `bash -n` / PowerShell syntax checks.

### Web/large-file and plugins checks

- Heavy HTTP test compares a 138 MiB + 1 byte random file in both directions; SHA-256 and 70 MiB chunk response cap are checked.
- Browser `gib` mode produces 1035 MiB + 1 byte; enough disk/temporary space is needed.
- Manual browser check: cancel once in both picker windows; verify signed/chunked restore with `cmp`; test plugin permissions (`text.apply` before and after consent) and disable-all; test backup/private export with wrong and correct account password and check fields clear.
- Check both welcome choices, tour navigation and persistence. Check the Persian default in both languages. Read back all three encodings via copy and all five save formats, and verify that encrypted files stay binary.

## Accounts and sessions

- Create at least three accounts with distinct passwords and keys.
- Open two accounts and switch between them without re-opening.
- Lock one account without locking another.
- End a selected session.
- Test cross-account access on every gateway path.
- Verify signing key and sender ID come from the active account.

## Same-device address book

- Active account appears first labelled **خودم** (myself) with no self-encryption row.
- Other same-device accounts appear separately (e.g. `LOCAL ACCOUNT`).
- External contacts follow them.
- Private data of one account never appears in another.
- Removing a local row does not delete that account's vault.

## UI and passwords

- Fixed dark theme; no light mode/theme toggle.
- One accent colour for primary action/positive state; red, yellow, blue have distinct meanings.
- Monospace Latin/code font and readable Persian font with generous line height.
- 10–16 px radii, subtle borders, layered surfaces; shadows only for cards/dialogs/toasts.
- Short functional transitions (~150 ms) only on interactive controls; no gradients/glow/decorative animation; respect reduced motion.
- No horizontal overflow at 320/390/820/1280 px; mobile sidebar drawer/bottom nav on narrow widths.
- Show/hide button in every password field; errors beside the relevant field; secrets never leak into text, URLs, logs, or errors.

## Audit log and chart

- Event has timestamp, account, session, kind, section, and result.
- Never store passwords, private keys, plaintext messages, or file contents.
- Filtering by time/account/session/kind works.
- Web/Qt and CLI chart read from the same metric source; time/size/rate are measured; no percentage without known total; skip charts for small quick tasks.

## Files and storage

- Output folder and name shown before writing; final `.kelid`; overwrite warning.
- Atomic write and simulated failure tests; no partial file treated as valid; success only after verification; old files read by internal marker and migrated deliberately.

## Key transition and sender identity

- Statement includes identity, old/new fingerprints, kind/version, time, reason.
- Verify old-key signature and new-key proof of possession; tampering any signed byte fails.
- Previous key remains for history; recipient sees and accepts the statement manually; revoked key unusable for new messages.
- Known fingerprint shows correct contact/name; historical key shows the same contact with historical marker; unknown key never gets a name; unknown-sender warning shows full fingerprint and manual add route; valid signature stays distinct from known identity.

## Current base

The suite has grown to 207 automated tests including headless Qt tests. It still does not replace an independent security audit, penetration tests, fuzzing, or visual testing on real operating systems.
