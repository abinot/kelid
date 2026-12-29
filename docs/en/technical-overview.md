# Technical Overview

## Short text and compatibility

The application wraps the encrypted inner KLP packet in Persian start/end lines for copying. It uses space-separated Persian Base42 by default in both languages, or Base58 (Bitcoin alphabet) or Base64. Decoding checks the packet identifier before the usual parser and signature checks. The SDK's draft.1 armor, old English markers and binary envelopes stay readable. The internal name `faradadeh` means descriptive data (فراداده); the published `faradade` field and existing API keys keep their spelling. No file workflow uses text armor. Text documents contain only the encoded envelope; PDFs include that same UTF-8 text as an attachment for lossless reading.

`text_codec.py` handles presentation, `message_export.py` writes and reads documents, and `tools.py` handles counts and hashing. `guide.js` and `kelid_qt/guide.py` use the same `##` sections of `web/help/start.md` and `web/help/en/start.md` as tour steps.

## Current layout

| File/directory | Purpose |
|---|---|
| `src/kelid/crypto.py` | Key, password, encryption, and signature primitives |
| `src/kelid/container.py` | Binary envelope, content encryption, multi-file packing |
| `src/kelid/klp.py` | Packet/transition reading and verification without vault/web dependencies |
| `src/kelid/sessions.py` | Path policy, per-session locking, idle expiry |
| `src/kelid/web/sessions.js` | Browser session tracking and activity signalling |
| `src/kelid/vault.py` | Account registry, vault storage, crash-recovery notes |
| `src/kelid/service.py` | Main application operations |
| `src/kelid/audit.py` | Privacy-preserving rotating event log with allowlists |
| `src/kelid/server.py` | Local HTTP gateway |
| `src/kelid/cli.py` | Command-line commands |
| `src/kelid/web/` | Web frontend and help |
| `src/kelid_qt/` | Native PySide6/Qt desktop frontend (direct `KelidService`, no local gateway) |
| `scripts/` | Linux/Windows `.venv` installation helpers |
| `.opencode/skills/` | Project AI agent skills |
| `اسناد/` and `docs/en/` | Paired Persian/English documentation |
| `tests/` | Automated tests, including headless Qt tests |

## Base cryptography

- `RSA-3072-OAEP-SHA256` wraps recipient content keys.
- `AES-256-GCM` encrypts and authenticates content.
- `Ed25519` provides digital signatures.
- `Argon2id` derives keys from passwords.
- `SHA-256` produces digests and fingerprints.

RSA and Ed25519 keys are separate. Operations delegate to `cryptography` and `argon2-cffi`; inventing new cryptographic algorithms is not acceptable. Current Argon2id parameters: `memory_cost = 65536 KiB`, `time_cost = 3`, `parallelism = 1`, 32-byte output.

## Account storage

Default data directory is `~/.kelid`.

- `registry.json` holds reminder names and random account IDs; no secret keys.
- `account_<uuid>.kvlt` is the account's encrypted vault.
- Each vault contains its account ID, keysets, address book, and groups.
- Session handling lives in `sessions.py`/`service.py`; default idle timeout is 15 minutes. Save recovery and two-file transaction recovery are described in `SECURITY.md`.

Use `from kelid import klp` for vault-independent inspection: `klp.inspect(raw)` inspects without decrypting private content; `klp.verify_key_transition(raw)` verifies both signatures; accepting a contact key remains a service decision.

## Web gateway

`kelid serve` runs HTTP on `127.0.0.1`. The session/gateway token lives in `api.token`. It is local-only: no central server, email, user discovery, or cloud sync.

## Qt desktop edition

The optional desktop edition in `src/kelid_qt/` uses PySide6 (Qt 6), and runs via `kelid-qt` or `python -m kelid_qt`. It:

- calls `KelidService` directly and does not open `127.0.0.1`, use `api.token`, or require a browser;
- shares `~/.kelid` (or `--data-dir`) and the same formats/security paths with CLI and web;
- derives appearance and strings from `src/kelid/web/`: CSS tokens (`theme.py`), inline SVG icons (`icons_data.py`), and `i18n.js` phrases (`phrases.py`);
- covers welcome/unlock, overview, message, files, decrypt, keysets, contacts, groups, text and hashes, plugins, backup, and report/session pages, modal dialogs, `Ctrl+K` palette, and idle lock in the window;
- uses `QApplication.processEvents()` and measured chunk progress for long operations such as large-file chunking;
- writes exports atomically with `fsync`, hash read-back, and replacement;
- is an optional extra (`[qt]` in `pyproject.toml`); web and CLI remain unaffected without PySide6.

See `docs/en/qt-desktop.md` for details.

## File formats (legacy compatibility)

See the [KLP draft](../../protocol/klp-1.0/README.md) and file-format proposal.

| Extension | Current use |
|---|---|
| `.kelid` | Message/file packet with binary marker `KELIDC01` and v1, plus unified envelope v2; other exports also use `.kelid` |
| `.kpub` | Public keyset (legacy extension) |
| `.kkey` | Encrypted private keyset export (legacy extension) |
| `.kstatement` | Key-transition statement (legacy extension) |
| `.kbackup` | Encrypted account backup (legacy extension) |
| `.kvlt` | Internal account vault on disk |

Extensions alone are not trusted; internal markers and format versions are validated.

## Testing and maintenance

- Automated tests in `tests/`; at the time of writing 207 pass, including `tests/test_qt.py` under `QT_QPA_PLATFORM=offscreen`.
- Protocol vectors: `python -I protocol/klp-1.0/check_vectors.py`, baseline `KLP draft.1 | 7/7 | OK`.
- Localhost web/CLI version is `1.1.0` in `src/kelid/__init__.py` and Qt version is `1.1.0` in `src/kelid_qt/__init__.py`; `pyproject.toml` carries package/release version `1.1.0`.
- Documentation pairs live in `اسناد/` and `docs/en/`; synchronization rules are in `docs/en/knowledge-system-and-skills.md`.

## Data and performance notes

The container format accepts up to 4 GiB. Payloads over 70 MiB are split into independently nonce-authenticated chunks in inner format v2; readers keep v1 compatibility. Standard web/API paths still build payloads in memory; API request body limit is 600 MiB. The large-file path processes one 70 MiB chunk at a time in CLI, web, and Qt.
