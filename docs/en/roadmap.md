# Abinot Kelid Roadmap

This document describes future direction. A future item is not "done" until code, tests, and documentation exist. See the [philosophy and versioning](philosophy-and-versioning.md) contract.

## Current state (web `1.1.0`, Qt `1.1.0`, on `main`)

### Done and tested

- Separate vault per account, `registry.json`, `AES-256-GCM`, `RSA-3072-OAEP-SHA256`, `Ed25519`, and `Argon2id`.
- Concurrent session handling in `sessions.py`, configurable 1–240 minute idle auto-lock, session lock/end, and session data isolation.
- Safe, searchable per-account event log that never records passwords, private keys, message text, or file contents.
- Dark web redesign with explicit tokens, user help, responsive pages, and Persian digits.
- Measured process-load and timing chart in web and Qt; percentages only from real measurements.
- `.kelid` envelope v2, reading v1 and un-enveloped files, and chunked large-file path (70 MiB chunks) in CLI, web, and Qt.
- Local plugins with per-operation grants, step editor, preview, export/import, and disable-all.
- Key-transition statement v2 with old-key signature and new-key proof of possession, manual acceptance, retained historical generation, and signer identification by fingerprint.
- **Native Qt desktop edition (PySide6), version `1.1.0`, on `main`:** same pages, dialogs, appearance, plugins, large files, backup, report, and `Ctrl+K`, calling `KelidService` directly with no `127.0.0.1` gateway.
- Linux/Windows/macOS installation docs, helper scripts, human security guide, philosophy/versioning, knowledge system, and AI skills under `.opencode/skills/`.
- Bilingual welcome, seven-step tour, shared Persian/English in-app Markdown guides and direction-aware sidebar labels.
- Three short-message encodings, copy and five save formats, core text and hash tools, and reading legacy armor.
- Tests: 207 passing (`pytest`, including headless `tests/test_qt.py`) and KLP draft.1 vectors 7/7 OK.

### Not done or partial

- Independent cryptographic/security audit, penetration tests, and fuzz testing.
- Signed native packaging/installers for Linux, Windows, and macOS (AppImage/DEB/Flatpak, MSI, DMG) and secure automatic updates.
- Graphical installers and application-menu shortcuts; installation currently uses `.venv` and helper scripts.
- Complete automatic same-device account/address-book integration and cross-device revocation/notification workflow.
- Final unification of all transportable file kinds under `.kelid` and gradual retirement of legacy extensions.
- Formal KLP 1.0 ratification and interoperability tests with independent implementations.
- Systematic accessibility review and visual testing of Qt/web on real operating systems.

## Short term — hardening and security

### Measurement, review, and release
- Record baseline test results and add test vectors for every format/key change.
- Test truncated, tampered, unknown-field, and oversized data.
- Test atomic writes and sudden-power-loss recovery across filesystems.
- Independent review of cryptography, threat model, and dependencies; publish reports only after coordination.
- Reproducible builds, dependency manifests, and signed release artifacts.

### Isolation and data boundaries
- Keep cross-account isolation tests across all new Qt/web/CLI paths.
- Review Qt session behavior: idle lock in the window and no multi-window editing of one data directory.
- Improve deliberate cleanup of memory and temporary files where Python/Qt allow, and document guarantee limits.

## Medium term — user experience and platforms

### Qt desktop
- More integration tests for dialogs, plugins, large files, backup/restore, and event reports.
- Automated visual testing or a manual visual-review checklist on Linux/Windows/macOS.
- Accessibility: focus order, shortcuts, screen readers, contrast.
- Final packaging and installers per platform with code signing and update guidance.
- Desktop integration (application menu, icon, opening `.kelid` files with the app).

### Web and mobile
- Visual review in real browsers and Playwright tests in supported environments.
- Preserve responsive layout from 320 px width and keyboard accessibility.
- Keep web and Qt dictionaries in sync and test translation keys automatically.

### Address book and identity
- Complete same-device account display and management without copying private data.
- Key statuses (including a "new" state if needed) and a clear deprecation/revocation notification flow.
- Step-by-step fingerprint verification and transition acceptance guides in both interfaces.

## Long term — sustainability and ecosystem

- Ratify KLP 1.0, add vectors, and test interoperability with independent implementations.
- Complete `.kelid` unification and migration guidance for legacy kinds.
- New cryptographic methods only after a migration plan, test vectors, and independent review.
- Long-term support for stable versions, rollback paths from incompatible changes, and a clear support policy.
- Expand bilingual documentation, user security education, and knowledge/skill maintenance.

## Dependency order

1. Baseline security testing/review and release signing.
2. Platform experience and packaging for Qt/web.
3. Complete identity, key transition, and signer identification.
4. Format unification and KLP ratification.
5. Long-term stability and independent implementations.
