# Confirming Sensitive Exports

When exporting a full account backup or a private keyset in the local interface/web, review the account name and keyset name in the confirmation dialog. Enter the current account password every time. Choose a strong, separate password for encrypting the output file and keep it for recovery. The application does not force the two passwords to differ.

The form is cleared after submission or closing. A wrong account password yields no export and you may retry. If the vault changed in another session, the stale session locks; unlock with the current password and retry.

## Local gateway compatibility since 0.4.0

Both paths require the account's open session, gateway token, and a `POST` JSON request. Send passwords only in the body; never put them in URLs, event logs, or shell history.

| Path | Request fields |
|---|---|
| `/api/keysets/export-private` | `uuid` (keyset), `account_password`, `export_password` (file) |
| `/api/backup/export` | `account_password`, `backup_password` (file) |

Earlier clients must send `account_password`. Successful responses still contain `filename` and `data`. Wrong/missing password returns HTTP 400; if `session_locked` is true, treat the session as closed. File formats and recovery flow are unchanged. Public-key export does not need this confirmation.

## Scope and tests

The service compares the key derived from the supplied password and vault salt with the session key, and checks the vault version before confirmation and after building the export. If the version changes or cannot be read, the output is discarded. This check applies during export and does not invalidate previously delivered files. Python code already inside the trusted process can still call the service directly; clearing the form does not guarantee memory erasure.

```sh
PYTHONPATH=src python -m pytest tests/test_exports.py tests/test_server.py tests/test_sessions.py
PYTHONPATH=src python tests/browser_exports.py
```

The Qt desktop **Export confirmation** dialog implements the same account-password re-confirmation before private/backup export and clears fields after closing.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
