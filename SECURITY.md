# Abinot Kelid Security Policy and Threat Model

**Creators:** اَبینوت و fenrosys · **Versions covered:** localhost web/CLI 1.1.0, Qt desktop 1.1.0

🇺🇸 American English (current) · [🇮🇷 فارسی](SECURITY.fa.md)

## Goals

- Hide messages and files from observers of the transport path.
- Keep secret keys inside an encrypted vault.
- Keep each account's data and keysets separate from other accounts.
- Keep passwords, secret keys, and message plaintext out of event logs.
- Verify signatures and retain old keys for historical messages.

## Base cryptography (0.1)

| Purpose | Method |
|---|---|
| Data encryption | AES-256-GCM |
| Wrapping recipient content keys | RSA-3072-OAEP with SHA-256 |
| Digital signatures | Ed25519 |
| Password-based key derivation | Argon2id |
| Digests and fingerprints | SHA-256 |

Inner packets of format version 1 remain readable. For payloads larger than 70 MiB, version 2 inner packets encrypt each chunk with `AES-256-GCM` and a separate nonce, and verify the optional Ed25519 signature over the digest of the whole packet. The format limit is 4 GiB. The standard web and SDK paths hold one packet in memory. The general JSON request-body limit on the web gateway is 600 MiB.

Argon2id parameters in the base code are 64 MiB of memory, three passes, one lane, and a 32-byte output. The code delegates operations to the `cryptography` and `argon2-cffi` libraries; inventing a new cryptographic algorithm is not acceptable.

## 0.4 boundaries

- The large-file web path works only for an unlocked account. The local disk path is not sent to the service. The browser transfers one chunk at a time. Memory use includes temporary copies of that chunk, library overhead, and a manifest proportional to the number of chunks. The 70 MiB limit applies to the size of each output chunk.
- The service keeps one transfer per session, a random transfer identifier, and the vault version. After two minutes of transfer inactivity, cancellation, completion, or account lock, the transfer state reference is released. In password mode, the password remains in memory during the transfer. Definitive erasure of process memory or temporary browser files is not guaranteed.
- File names, sizes, order, and hashes are encrypted in the manifest. The chunk count and approximate file size remain visible. Recovery must finalize only after checking the final chunk and the whole-file hash. The HTTP response hash exists for comparison against the data written to disk. Packet validity depends on checking the encrypted container and, when present, the signature.
- In the browser, writing to the recovery destination stops if the stream is cancelled before whole-file confirmation. The file picker may create a new empty file. If verification fails after the stream is closed, the output is already on disk. Do not treat it as valid. An incomplete encryption folder is not cleaned up automatically.
- Private export and backup on the web require re-confirmation of the account password and verification of the vault version. Python code inside the same process is still trusted. A program with a valid token and an open session can change plugin permissions. Permissions restrict operations that can be executed on data the user selects.
- In the SDK, the key state reflects the time the output was produced. To authenticate the sender, verify their public key through an independent channel and pass it as `expected_signer`.

## Text and packet boundaries

Encoding and hashing provide no confidentiality. All three message representations wrap the same encrypted packet. Import removes the wrapper before normal packet and signature checks. The PDF attachment contains the encoded packet, including any readable public note, never the plaintext message. Reading exported documents executes no HTML and follows no external links.

Core tools act on explicit input. Local plugins require `text.apply` for their steps. Stored `sha256` steps cannot run, and their grants are never transferred to another tool.

## Qt edition boundaries (Qt 1.1.0, `main` branch)

- The Qt desktop edition calls `KelidService` directly in the same process and does not open the `127.0.0.1` gateway, `api.token`, or a browser. This removes the local gateway attack surface, but code inside the process and the device itself remain trusted.
- Idle lock is measured from window input events. Closing the window ends the app; leaving it open keeps the unlocked account accessible, so users on shared devices must click **Lock account** manually.
- Multiple Qt windows editing one data directory concurrently are unsupported. Web, CLI, and Qt share `~/.kelid` formats; concurrent editing can cause version conflicts and stale-session locking.
- Qt exports use a temporary file, `fsync`, hash read-back, and atomic replacement; success is shown only after verification.
- Qt uses the same encryption, plugin, backup, and audit paths and adds no algorithms or formats.
- Native file dialogs and in-app notifications may leave traces in temporary system memory or the window manager; definitive erasure is not guaranteed.
- Everyday user precautions are in the [Human security guide](docs/en/human-security-guide.md) / [راهنمای امنیت برای انسان‌ها](اسناد/راهنمای-امنیت-برای-انسان‌ها.md); the technical boundaries in this document take precedence.

## Data on disk

- `registry.json` contains reminder names and random account identifiers; it does not contain secret keys.
- `account_<uuid>.kvlt` is that account's vault, encrypted with AES-GCM.
- The default directory is `~/.kelid`.
- `api.token` is created when the gateway runs and must be protected like a secret.
- The gateway token is written atomically with `0600` permissions; an existing symbolic link is not followed.

## Save-error recovery

Since version 0.2.10, vault edits are first applied to a separate copy. During saving, the on-disk version is checked under a lock. A version conflict locks the stale session. Changing private information such as an account description does not require rewriting the public registry.

Renaming and publishing a public key lock the registry and vault in that order. Before replacement, the bytes of the temporary file are read back. For a two-file change, a temporary copy of the previous encrypted vault is retained with restricted access. If writing the registry fails, the program rechecks whether the change was recorded. If not recorded, it restores the previous vault or removes the unrecorded new vault. If the state cannot be determined or recovery is impossible, further edits to the affected vault stop.

Since version 0.3.0, when registering or recovering an account, renaming, or publishing a key, a temporary `.kelid-pending.json` note is saved before replacing the vault. This note contains the expected public registry, account identifier, version digests, and any temporary file name. Reminder names and public keys are public. Private vault data and passwords do not enter this note. The digests detect accidental corruption; they do not prove authenticity against a compromised device.

At startup or on the next registry access, the program checks both versions under a lock. If the vault has not changed, the initial state is preserved. If the expected vault has been committed, the incomplete registry commit is completed. On a mismatch, the program stops rewriting. In that state do not delete the note file and do not run an older version on the same directory. First back up the entire directory.

Tests simulate forced process stops at three save boundaries. Physical power loss, hardware failure, account deletion, and full durability across all filesystems are not covered. Older versions do not read the recovery note. To roll back to an older version, first let this version finish recovery, close the program, and back up the directory. The vault and KLP exchange formats have not changed.

## Trust boundaries

- Each session's idle timeout is enforced on the local server. In-flight operations may finish. A successful user request extends the timeout. Listing sessions and logs, checking status, and automatic event reporting do not extend it.
- For fast switching, the browser stores only session identifiers belonging to that tab in `sessionStorage`. Duplicating a tab in some browsers can duplicate this state. Closing a tab does not necessarily close the server session immediately. To lock immediately, choose "Lock account".
- Automatic lock drops application references to keys. It does not erase stored content on disk or copies in temporary system memory.
- The web gateway listens on `127.0.0.1`.
- API requests require a random token.
- The request host and origin must exactly match the service's local address and actual port.
- When the password changes, other web sessions for that account are closed. Saves from an old session in another process are also rejected by the vault-version check.
- Do not pass messages or private notes as command-line arguments; use standard input and `--note-file`.
- Request bodies, passwords, message text, and keys must not be written to web logs.
- A public key is also linkable identity data; export it only at the user's explicit request.
- The packet's public note sits outside the encrypted data and is readable by anyone.

## Outside the guarantee scope

- Hiding network addresses or preventing traffic analysis.
- Resistance to malware, keyloggers, root access, or a compromised administrator on the device.
- Definitive erasure of secrets from Python process memory.
- Fully hiding packet sizes or timing.
- Retroactive confidentiality for groups and earlier messages.
- Preventing someone who can access process memory after unlocking the vault from reading data.

## Work required before broad release

1. Independent review of the cryptographic code and key-transition protocol.
2. Testing malformed, truncated, extended, and tampered data.
3. Testing save-failure recovery.
4. Testing isolation between accounts and sessions.
5. Dependency review, reproducible builds, and signing release artifacts.
6. Reviewing secret leakage through logs, clipboard, error messages, or file paths.
7. Maintaining test vectors and cross-version conformance tests.

## Vulnerability reporting

Do not publish a vulnerability before coordinating with the maintainer. A secure contact route must be added to the repository's security section by اَبینوت; this document does not invent an address or email.

> The current base has not undergone an independent security audit. Never promise "absolute security" or permanent anonymity.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
