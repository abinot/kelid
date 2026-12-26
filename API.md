# Abinot Kelid API Gateway Guide

> Note: the Qt desktop edition (`kelid-qt`) calls `KelidService` directly and does not use this HTTP gateway or `api.token`.


**Creators:** اَبینوت و fenrosys · **Version:** 0.5.0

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

## Local plugins

Every endpoint in this section requires `POST`, a valid token, and an open session for that account. Paths share the `/api/plugins/` prefix. The `run` request body limit is 3 MiB; other plugin requests are limited to 64 KiB. All input fields are strings. Extra or duplicate fields are rejected.

| Path | Body | Result |
|---|---|---|
| `list` | `{}` or `{"query":"Persian text"}` | A `plugins` array with name, identifier, version, origin, operations, install state, and enabled state |
| `capabilities` | `{}` | Manifest `schema` version, step identifiers and Persian names in `steps`, and input limits in `limits` |
| `disable-all` | `{}` | Disable all plugins for this account in one save and return the number of changes in `disabled` |
| `install` | `{"id":"persian-encoder"}` | Install a built-in tool in the disabled state |
| `preview` | `{"manifest":"…"}` | Show the validated definition and `installed_version` without installing |
| `install-local` | `{"manifest":"…"}` | Install a local custom plugin in the disabled state |
| `update` | `{"manifest":"…"}` | Replace the same identifier with a higher version and disable it |
| `enable` | `{"id":"persian-encoder","grant":"text.encode,text.decode","version":"1"}` | Replace permissions for the selected version |
| `disable` | `{"id":"persian-encoder"}` | Revoke permissions and return the new state in `plugin` |
| `export` | `{"id":"local.persian-cleanup"}` | Return a `manifest` string for sharing a local plugin definition |
| `remove` | `{"id":"persian-encoder"}` | Remove it from the account and return the identifier in `removed` |
| `run` | One of the examples below | Explicitly run an enabled plugin |

```json
{"id":"persian-encoder","operation":"encode","text":"Hello"}
```

To restore text, send the `text` output with the `decode` operation. The input limit for encoding and custom transforms is 256 KiB in UTF-8. The decode limit is 786444 bytes so that even the largest permitted encoded output can be restored. Base42 is a reversible display encoding and provides no confidentiality.

```json
{"id":"file-inspector","operation":"inspect","data":"YWJj"}
```

The `data` input is Base64 text representing at most 2 MiB of binary data. The output contains `size` in bytes and `sha256` in hexadecimal. On the command line, `run file-inspector inspect` reads raw bytes from standard input. This limit applies only to the file inspector plugin.

```json
{"id":"local.persian-cleanup","operation":"apply","text":"  كي 123  "}
```

```json
{"id":"text-stats","operation":"count","text":"Hello world"}
```

Text statistics report Unicode code points in `characters`, whitespace-separated parts in `words`, lines according to `splitlines()` in `lines`, and UTF-8 size in `bytes`. A single trailing line break does not add an extra empty line. The text limit is 256 KiB.

In the `list` response, the `grants` array identifies active permissions. Send the `grant` value as one or more allowed identifiers separated by commas with no spaces. See the [permission and compatibility table](docs/en/plugin-permissions.md).

### Local plugin definition

For `manifest`, send the full text of the [example file](examples/persian-cleanup.kelidplugin) as a JSON string. For example, in JavaScript build the body with `JSON.stringify({manifest: await file.text()})`. After previewing, send the same validated content to install it. Check the identifier and steps, because the display name is chosen by the author and the publisher's identity is not verified.

- Manifest `schema` is `1`. The identifier follows `local\.[a-z][a-z0-9-]{0,47}`. The version is an integer from 1 to 999999.
- The name is at most 64 characters and may contain letters, digits, spaces, ZWNJ, dots, hyphens, and underscores, with at least one letter or digit.
- Each account may have at most 32 local plugins; each definition is at most 8 KiB and has 1–8 steps. Steps run in order. `newlines` converts line endings to LF, `trim` removes leading/trailing whitespace, `persian-letters` converts Arabic Yeh and Kaf, and `persian-digits` converts Arabic and Latin digits to Persian. `sha256` hashes the UTF-8 text at that step.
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
