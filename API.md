# Abinot Kelid API Gateway Guide

> Note: the Qt desktop edition (`kelid-qt`) calls `KelidService` directly and does not use this HTTP gateway or `api.token`.


**Creators:** اَبینوت و fenrosys · **Version:** 1.1.0

🇺🇸 American English (current) · [🇮🇷 فارسی](API.fa.md)

This gateway is built for applications on the same device, not for a central server or cloud service.

## Startup

```bash
python -m pip install -e .
kelid serve
```

The program displays a local URL such as `http://127.0.0.1:54321/`. The port number may change on each run. The session token is created in `api.token` under `~/.kelid`. Never send it to an unknown service or application.

The following headers are for JSON requests. Large-file chunk requests use a separate binary content type.

```http
X-Kelid-Token: <contents-of-api.token>
X-Kelid-Session: <random-session-id>
Content-Type: application/json
```

To create, unlock, or recover an account, send a random, independent session identifier in the `X-Kelid-Session` header. The identifier must be 20–128 characters using Latin letters, digits, underscore, and hyphen. Keep the same session identifier until you lock the account.

The gateway accepts only the loopback origin of the same device, rejects foreign `Origin` headers, and does not enable open CORS. Do not put `api.token` in logs or a public repository.

## Account and state

In version 0.3.0 and later, the default idle timeout is 900 seconds. `GET /api/state` returns the `idle_seconds` value. In state output and lists, each row has a display-only `session_ref`. Only the requesting session receives its own `session_id` and `idle_remaining` fields (in seconds). Clients must keep their own identifiers for account switching. A display reference is not an authorization credential.

| Method | Path | Behavior |
|---|---|---|
| GET or POST | `/api/sessions/list` | List open sessions without extending their idle time |
| POST | `/api/sessions/activity` | With an empty `{}` body, extend the current open session only on user interaction |
| POST | `/api/sessions/lock` | Lock a session using its real identifier in the `session_id` field |
| GET | `/api/audit/list` | Return events only for the currently open account; otherwise 403 |

Reading state or logs, reporting UI events, and checking passwords do not extend a session. Requests that require an account after the session expires fail with an error for the valid locked identifier and `session_locked: true`. To continue, unlock again.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/state` | Read state and the account list |
| `POST` | `/api/preferences/language` | Save `{"language":"fa"}` or `{"language":"en"}` (64-byte request limit). Requires the gateway token, even before unlock. The data directory's `web-language` file holds only this choice, shared by the local web UI across ports. |
| `POST` | `/api/accounts/create` | Create an account |
| `POST` | `/api/accounts/unlock` | Unlock an account vault |
| `POST` | `/api/accounts/lock` | Lock the open vault |
| `POST` | `/api/accounts/rename` | Change the reminder name |
| `POST` | `/api/accounts/description` | Change the account note |
| `POST` | `/api/password/check` | Verify the password on this device |
| `POST` | `/api/password/change` | Change the password |

Example account creation request:

```json
{
  "reminder": "tree",
  "description": "optional note",
  "password": "a long unique passphrase",
  "password_confirmation": "a long unique passphrase",
  "read_reminder_guide": true,
  "remembered_password": true
}
```

## Keysets, contacts, and groups

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/keysets/create` | Create a separate keyset |
| `POST` | `/api/keysets/rotate` | Create a new generation and retain the previous one |
| `POST` | `/api/keysets/select` | Select a keyset |
| `POST` | `/api/keysets/rename` | Change the keyset reminder name |
| `POST` | `/api/keysets/export-public` | Export the public key |
| `POST` | `/api/keysets/export-private` | Private export requiring `uuid`, `account_password`, and `export_password` |
| `POST` | `/api/keysets/import-private` | Import a private key |
| `POST` | `/api/keysets/transition` | Create a signed transition statement |
| `POST` | `/api/keysets/transition/verify` | Verify a transition statement |
| `POST` | `/api/contacts/import` | Import a public key into the address book |
| `POST` | `/api/contacts/delete` | Remove a contact from the address book |
| `POST` | `/api/groups/create` | Create a group; up to 7 members |
| `POST` | `/api/groups/delete` | Remove a group |

## Encryption, decryption, and backup

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/encrypt/message` | Encrypt a message |
| `POST` | `/api/encrypt/files` | Encrypt files |
| `POST` | `/api/decrypt` | Decrypt a packet |
| `POST` | `/api/inspect` | Inspect format and signature |
| `POST` | `/api/backup/export` | Backup requiring `account_password` and `backup_password` |
| `POST` | `/api/backup/import` | Restore a backup with a new password |

Password-mode message example:

```json
{
  "message": "secret text",
  "mode": "password",
  "password": "a different strong passphrase",
  "sign": false,
  "public_note": "this note is readable by anyone",
  "private_notes": ["a private note"]
}
```

In recipient mode, `mode` is `recipients` and the `recipients` array contains contact or group identifiers. Binary data is carried in JSON as Base64.

`POST /api/encrypt/message` accepts `encoding`: `persian` (default), `base58`, or `base64`. The response contains `armor` (text with Persian markers), `encoding` and `bytes` (transport Base64 of the binary `.kelid` file). Send new or legacy English armor to `/api/inspect` or `/api/decrypt` as `{"encoding":"text","data":"…"}`. For exported documents send the file bytes as `data` with `encoding:"base64"`. The transport encoding is never part of the saved binary file.

## Core tools

`POST /api/tools/…` requires a gateway token and an open session. The request limit is 4 MiB, or 16 MiB for `export`.

| Path | Body | Response |
|---|---|---|
| `encode`, `decode` | `{"text":"…","encoding":"persian"}` | `text` and `encoding`; same three choices as above |
| `stats` | `{"text":"…"}` | `characters` (code points), `words` (whitespace separated), `lines` (splitlines), UTF-8 `bytes` |
| `hash` | `{"text":"…"}` or `{"data":"YWJj"}` | Byte `size` and hexadecimal `sha256` |
| `inspect-file` | `{"data":"YWJj"}` | Size, hash and outer envelope metadata in `kelid` or `null` |
| `export` | `{"armor":"…","format":"md"}` | Base64 `data` for `txt`, `md`, `html`, or `pdf` |

Tool text is limited to 256 KiB UTF-8; `decode` accepts up to 1,179,666 encoded bytes. Input `data` represents up to 2 MiB of raw bytes in Base64. Base58 accepts up to 32 KiB before encoding, PDF up to 131,072 characters of armor.

## Local plugins

Every endpoint in this section requires `POST`, a valid token, and an open session for that account. Paths share the `/api/plugins/` prefix. The `run` request body limit is 3 MiB; other plugin requests are limited to 64 KiB. All input fields are strings. Extra or duplicate fields are rejected.

| Path | Body | Result |
|---|---|---|
| `list` | `{}` or `{"query":"Persian text"}` | A `plugins` array with name, identifier, version, origin, operations, install state, and enabled state |
| `capabilities` | `{}` | Manifest `schema` version, step identifiers and Persian names in `steps`, and input limits in `limits` |
| `disable-all` | `{}` | Disable all plugins for this account in one save and return the number of changes in `disabled` |
| `preview` | `{"manifest":"…"}` | Show the validated definition and `installed_version` without installing |
| `install-local` | `{"manifest":"…"}` | Install a local custom plugin in the disabled state |
| `update` | `{"manifest":"…"}` | Replace the same identifier with a higher version and disable it |
| `enable` | `{"id":"local.persian-cleanup","grant":"text.apply","version":"1"}` | Replace permissions for the selected version |
| `disable` | `{"id":"local.persian-cleanup"}` | Revoke permissions and return the new state in `plugin` |
| `export` | `{"id":"local.persian-cleanup"}` | Return a `manifest` string for sharing a local plugin definition |
| `remove` | `{"id":"local.persian-cleanup"}` | Remove it from the account and return the identifier in `removed` |
| `run` | Example below | Explicitly run an enabled plugin |

```json
{"id":"local.persian-cleanup","operation":"apply","text":"  كي 123  "}
```

`grants` in `list` includes `text.apply` when the plugin may run on up to 256 KiB of UTF-8 text. See [permissions and compatibility](docs/en/plugin-permissions.md).

### Local plugin definition

For `manifest`, send the full text of the [example file](examples/persian-cleanup.kelidplugin) as a JSON string. For example, in JavaScript build the body with `JSON.stringify({manifest: await file.text()})`. After previewing, send the same validated content to install it. Check the identifier and steps, because the display name is chosen by the author and the publisher's identity is not verified.

- Manifest `schema` is `1`. The identifier follows `local\.[a-z][a-z0-9-]{0,47}`. The version is an integer from 1 to 999999.
- The name is at most 64 characters and may contain letters, digits, spaces, ZWNJ, dots, hyphens, and underscores, with at least one letter or digit.
- Each account may have at most 32 local plugins; each definition is at most 8 KiB and has 1–8 steps. Steps run in order. `newlines` converts line endings to LF, `trim` removes leading/trailing whitespace, `persian-letters` converts Arabic Yeh and Kaf, and `persian-digits` converts Arabic and Latin digits to Persian.
- The API accepts no executable plugin code, network address, or file path. Plugins have no automatic access to messages, files, or account keys. Installation and state are stored in the encrypted vault. Restoring a backup disables all plugins.
- A vault change in another session locks the stale session on the next plugin request. That request returns a 400 error with `session_locked: true`, and the account must be unlocked again.

## Large files on the web

All routes in this section require `POST`, the token, an open session, and `Content-Length`. Paths share the `/api/large/` prefix. Only one transfer may remain active per session. If the next step is not performed within 120 seconds, start over.

For `start`, the JSON body may be up to 64 KiB. Example of a signed, encrypted transfer for that account, with size in bytes as a string:

```json
{"direction":"encrypt","filename":"sample.bin","size":"32768","mode":"recipients","recipients":[],"include_self":true,"sign":true}
```

For password mode, use `mode="password"` and the `password` field. For recovery, send `{"direction":"decrypt"}` and include `password` when needed. The response contains `transfer`, `part_size`, and `count`. During recovery, `count` is initially `null`.

For subsequent steps, set `X-Kelid-Transfer` to the `transfer` value and `Content-Type` to `application/octet-stream`. Send each request only after fully receiving the previous response.

| Path | Body | Successful response |
|---|---|---|
| `manifest` | Recovery only: bytes of `manifest.kelid` | JSON containing `filename`, `size`, `count`, `signed`, and `fingerprint` |
| `part` | One chunk in order with the `X-Kelid-Part` header starting at 1 | Encrypted or decrypted chunk bytes |
| `finish` | Empty | On encryption, the encrypted manifest; on recovery, `{"ok":true}` after whole-file hash verification |
| `cancel` | Empty | `{"ok":true}` |

At most 100,000 chunks are accepted. Every input encryption chunk except the last is exactly 69 MiB. For an empty file, send one zero-length chunk. The limit for each encrypted chunk and for the manifest is 70 MiB. File names start at `part-00001.kelid`. The binary response carries the `X-Kelid-SHA256` header for comparison when read from disk. During recovery, keep the output temporary until `finish` succeeds. On error, cancel the transfer. This gateway has no resume from a middle chunk.

## Data contracts

- Send passwords only in the `POST` request body, never in the URL or headers.
- Reminder names, account identifiers, and contact names are not written into the outgoing message packet.
- The base version supports up to 7 public-key recipients per packet.
- The packet format accepts up to 4 GiB and encrypts data over 70 MiB in independent authenticated chunks. On the standard path the whole request is read into memory, and the JSON body limit is 600 MiB.
- `public_note` is intentionally outside the encrypted data; never write secrets or personal data in it.

## Trust boundary

The gateway token grants access to the local Abinot Kelid process. Any program that obtains it can send authorized requests. This gateway does not create a separate security boundary against malware or a malicious process running as the same user.

The base gateway still has no stable versioning, fine-grained scopes, rate limiting, or independent review. Changes to routes or data structures must come with a new version and a conformance test.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
