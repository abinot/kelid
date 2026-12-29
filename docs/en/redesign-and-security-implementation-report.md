# Redesign and Security Implementation Report

**Project:** Abinot Kelid · **Creators:** اَبینوت و fenrosys · **Repository:** `https://github.com/Abinot/Kelid`
**Status:** implementation report, not an independent security audit.

## Scope

This package extends the base client while preserving prior data compatibility; existing algorithms and parameters were deliberately left unchanged. The Qt desktop edition (PySide6) and expanded documentation were integrated onto `main` (released as web `0.5.0` and Qt `0.6.0`) without changing cryptography or packet formats.

## Completed changes

### 1. Web and Qt interface

- Web dark theme rebuilt with fixed tokens: background `#08090a`, surfaces `#0f1212`/`#161a1a`/`#0b0e0e`, ink `#c7cecc`/`#f1f5f3`, muted `#8b9693`, borders `#242929`/`#394140`, accent `#39ff88`, danger `#e35d5d`, warning `#e8b55a`, info `#66a3ff`, news `#3acbd0`.
- 10/16 px radii, layered surfaces, short functional ~150 ms transitions, no gradients/glow/decorative animation, reduced-motion support, monospace Latin/code font and readable Persian type.
- Responsive web breakpoints (1020/900/860/600/380 px), mobile sidebar/bottom nav, inline errors, show/hide buttons for password fields, inline validation and accessible focus.
- Native Qt edition (`src/kelid_qt/`) mirrors these tokens, inline SVG icons, Persian/English dictionary, pages, dialogs, plugin workflow, large-file chunking, backup/restore, audit/session views, `Ctrl+K` palette, and in-window idle lock; it calls `KelidService` directly with no localhost gateway.

### 2. Accounts and sessions

- Each server session has its own service instance and lock; switching accounts preserves other open sessions; locking one session does not lock others.
- Same-device listing exposes only reminder, ID, and public key data/historical public keys; private data is never copied between accounts.
- Session state is in process memory and does not persist across server restarts.
- Qt uses one window/account switcher; concurrent Qt windows on one data directory are unsupported and documented.

### 3. Address book and recipients

- Active account appears labelled **خودم** (myself); other same-device accounts are separated and selectable for encryption; external contacts stay separate.

### 4. Event reporting

- Navigation, button actions, input changes, and important operations are recorded with UTC time, account ID, hashed session label, operation, section, result, and error class only on failure.
- Operation/section/input names come from allowlists; request bodies, passwords, private keys, message text, file names, and paths are never logged. Reports rotate with restricted permissions.
- Scope: application events, not OS-wide monitoring or every browser click.

### 5. Live activity metrics

- Large operations measure elapsed time, input size, and process-load samples in web/CLI/Qt; percentage is omitted until the library reports remaining work.
- Process load is whole-process, average rate comes from input size/elapsed time, not internal cipher speed.

### 6. File storage

- CLI transfer outputs use `.kelid`; writes use temporary file, fsync, and atomic replacement; overwrite is avoided by default.
- Web and Qt choose destination/name where supported and verify size/hash after writing.
- Browser limitations around absolute paths/downloads are disclosed to the user.

### 7. Unified `.kelid` envelope

- v2 envelope carries ID, kind, usage, method, app version, and creation time; v1 and un-enveloped legacy files remain readable. No secrets in the header; all metadata decisions are authenticated/signed as appropriate.
- Kinds: public key, encrypted private key, transition statement, encrypted packet, account backup. New exports use `.kelid`; legacy extensions remain accepted for import.

### 8. Key transition and signer identification

- Transition v2 signs old/new generation and structure versions, reason, creation time, old-key authorization, and new-key proof of possession; recipient acceptance is manual.
- Old key becomes historical and remains for verifying old signatures; only accepted new keys become preferred.
- Signer fingerprint is matched against own keys, contacts, and same-device accounts; unknown keys remain unknown with full fingerprint/public key shown.
- Users can manually deprecate/revoke keys; revoked/deprecated contact keys are refused for new encryption but retained for historical verification. Revocation of the last active own keyset is refused. Revocation/deprecation status is local and not automatically broadcast.

## Compatibility and security

- Algorithms, key wrapping, password derivation, and inner packet format semantics are unchanged; the envelope wraps current payloads, and old files remain readable.
- Package/API/crypto identifiers remain compatible. The package license field has since been aligned with `LICENSE` (`GPL-3.0-only`).
- These changes do not replace independent review, penetration testing, or cross-version evaluation.

## Verification

- Automated suite: 194 passing tests (`pytest`, including two headless Qt smoke tests; 97.60 s in the Qt branch run).
- KLP draft.1 vectors: `7/7 OK`.
- Python compilation (`compileall`) and Qt QSS/offline smoke checks passed; screenshots reviewed for Persian/English layouts.
- Browser Playwright tests were not run in this environment; no claim of real-browser visual/cross-browser testing is made.

## Suggested next steps

1. Independent security and cryptographic review.
2. Signed packaging/installers for Linux/Windows/macOS.
3. Real-browser and cross-platform Qt visual/accessibility testing.
4. Complete notification/distribution for key revocation/deprecation.
5. Fuzz testing of input parsers and crash-recovery on real filesystems.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
