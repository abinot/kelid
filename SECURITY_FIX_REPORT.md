# Security Fix Report — Version 0.1.1

**Date:** 2026-12-07

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))

🇺🇸 American English (current) · [🇮🇷 فارسی](SECURITY_FIX_REPORT.fa.md)

This is a historical, focused fix report for version 0.1.1. It is **not** an independent security audit, and it does not describe the complete security review of later versions such as 0.4.1, 0.5.0, and 0.6.0. See [SECURITY.md](SECURITY.md) for the current security model.

## Cause and fix

1. **Stale session and password rollback.** Each session kept an independent copy of vault data and keys in memory and replaced the whole file on save. The saver now compares the fingerprint of the version it read with the on-disk version under an interprocess lock. A stale session is closed and the user must reopen the account. Changing the password closes other sessions for that account in the web gateway.
2. **Lost account-index updates.** Concurrent writes to the account index by two processes could drop one update. Reading, modifying, and writing the index now happen under an interprocess lock.
3. **Private text exposed on the command line.** `encrypt-message` now reads message text from standard input. Private notes come from `--note-file`. Legacy message-text arguments and `--private-note` are rejected.
4. **Local gateway hardening.** All HTTP routes, including the home page, check the local host and actual port. The request origin must match the local origin exactly. The `api.token` file is written atomically with mode `0600`.
5. **Selected typing keyset.** The selected keyset is persisted in the vault and public account-index metadata.

## Verification at the time

- 35 tests passed, covering stale-session rollback, keyset deletion, two-process races, CLI behavior, and HTTP restrictions.
- Local installation of 0.1.1 passed `pip check`, and the wheel included the web UI.
- In Chromium, `/api/state` returned 200 and account creation through the form produced no JavaScript error.

## Scope boundary

This report covers a focused fix review. It was not an independent cryptographic audit, did not include full input fuzzing or a full browser matrix, and did not test Windows file locking.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
