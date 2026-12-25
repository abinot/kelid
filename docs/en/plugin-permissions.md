# Plugin Permissions in Abinot Kelid 0.4

## Selecting and revoking

1. Install a plugin from the **افزونه‌ها** (Plugins) page. Installation grants no permission.
2. Click **فعال‌سازی** (Enable) and review name, ID, and version. For local plugins also review the step order.
3. Tick only the operations you want. Nothing is selected by default. Click **اجازه و فعال‌سازی** (Allow and enable) or cancel.
4. Active permissions are shown on the plugin card. To change them, disable and enable again. **غیرفعال‌سازی همه** (Disable all) revokes permissions for all plugins of this account while retaining definitions.

| Plugin | Operation | Grant ID | Input/use |
|---|---|---|---|
| Persian Base42 encoder | `encode` | `text.encode` | Display text with Persian letters/digits |
| Persian Base42 encoder | `decode` | `text.decode` | Restore encoded text |
| File inspector | `inspect` | `file.inspect` | Size and SHA-256 of selected file |
| Text statistics | `count` | `text.count` | Character/word/line/byte counts |
| Local plugin | `apply` | `text.apply` | Run displayed steps in order on entered text |

For example, granting only `text.encode` disables decode in the runner and rejects direct `decode` requests. Persian Base42 is not confidentiality.

## CLI

Each `enable` replaces previous grants; disabling revokes them.

```sh
kelid plugin --account Baram install persian-encoder
kelid plugin --account Baram enable persian-encoder --grant text.encode
kelid plugin --account Baram enable persian-encoder --grant text.encode,text.decode
kelid plugin --account Baram disable persian-encoder
```

Without `--grant`, the CLI displays name/version/all proposed grants and only yes/y/yes approves all; non-interactive input requires explicit `--grant`. Use comma-separated IDs without spaces.

## Gateway contract

In an open account session, `POST /api/plugins/capabilities` with `{}` returns the `permissions` map; each operation maps to `id` and `label`. `POST /api/plugins/list` returns supported `operations` and active `grants`.

Example `POST /api/plugins/enable`:

```json
{"id":"persian-encoder","grant":"text.encode","version":"1"}
```

All three values are strings. Empty, duplicate, incompatible, or wrong-version grants are rejected without changing existing grants. Each successful request replaces the whole previous selection. Disable uses `id` only; `disable-all` uses `{}`.

## Storage and compatibility

- Grants are stored in that account's vault for the specific plugin ID/version. Locking keeps them; removing, disabling, updating, or restoring a backup clears them. `.kelidplugin` exports only the definition.
- Legacy active state without explicit grants is treated as disabled in 0.4; definitions remain. Clients that only send an ID to enable must be updated.
- Version 0.3 does not understand new active-plugin fields; keep pre-upgrade backups for rollback.
- The service checks grants before execution. Local plugins are predefined step lists; grants do not allow external code, network access, arbitrary paths, or key access. Any program with an open session and valid gateway token can change grants itself; do not share the session/token with plugins or other apps.

The Qt plugin consent dialog and runner enforce the same per-operation grants.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
