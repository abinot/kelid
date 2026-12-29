---
name: Abinot Kelid Security Review
description: Workflow for changes touching cryptography, vaults, sessions, packets, key transitions, exports, audit logs, or any security-sensitive path.
---

# Abinot Kelid Security Review

Use this skill before changing cryptography, vault storage, sessions, `.kelid` containers, key transitions, backups/exports, audit logging, or plugin execution boundaries.

## Read first

- `AGENTS.md` / `AGENTS.fa.md`
- `SECURITY.md` / `SECURITY.fa.md`
- `اسناد/فلسفه-و-نسخه‌بندی.md` / `docs/en/philosophy-and-versioning.md`
- `اسناد/نمای-فنی.md` / `docs/en/technical-overview.md`
- Relevant tests under `tests/` and `protocol/klp-1.0/`

## Non-negotiables

- Never invent cryptography or weaken parameters, nonces, AAD, signature checks, or password rules for UI convenience.
- Use existing libraries: `cryptography`, `argon2-cffi`.
- Keep each account's vault, keys, session ID, and address book isolated.
- Never log passwords, private keys, plaintext messages, decrypted data, or gateway tokens.
- Keep old keys and generations; transitions are deliberate and manually accepted.
- A valid signature does not prove real identity.
- Write exports atomically: temporary file, `fsync`, read-back verification, then atomic replacement. Report success only after verification.
- Do not show a percentage without a real measurement.
- Preserve backward compatibility; read old formats via internal markers, not only extension.
- Keep message encodings in `text_codec.py` and document wrappers in `message_export.py`. Check the same signed packet through all three encodings and every export. Files stay binary `.kelid`; preserve the reference KLP armor and vectors.
- Keep core text and hash tools separate from `text.apply` plugins. Previously stored `sha256` steps must remain disabled without changing their definitions.

## Workflow

1. Run baseline tests before editing:
   ```bash
   PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest
   PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -I protocol/klp-1.0/check_vectors.py
   ```
2. For format/crypto changes, write a short design note and compatibility plan before code.
3. Add tests for success, failure, tampering, truncation, and old-version compatibility as relevant.
4. Run `python -m compileall -q src` and the full test suite; include Qt tests if available (`QT_QPA_PLATFORM=offscreen`).
5. Update Persian and English docs (`SECURITY*`, technical overview, format docs, changelog) when behavior changes.
6. Report exact test output and any tests that could not run.
