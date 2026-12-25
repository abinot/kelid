# Key Transition and Identity Retention

> Historical design notes. Actual v2 statement fields and v1 reading rules are in protocol section KLP-007 of the [KLP draft](../../protocol/klp-1.0/README.md).

## Fundamental principle

Key transition is not a silent key replacement. It must create a verifiable link between the previous identity and the new key while retaining old keys for verifying historical messages.

## What exists in the base

The code can create a new keyset and keep the previous generation as `historical`. The current statement contains both old and new keysets and their public keys, proves possession of the new signing key, signs permission to link with the old key, records method IDs/time, and is exported manually with version 1. Version 2 adds generation/structure versions, UTC creation time, migration reason, and old/new fingerprints.

## Verification steps

1. Build canonical statement content.
2. Derive old/new fingerprints from public keys.
3. New key signs a domain-separated proof of possession.
4. Old key signs permission to link the same digest and proof.
5. Verify both signatures and all public keys.
6. Bind all header decisions in signatures.
7. Reject unknown versions; keep compatibility readers for old versions.

Two signatures prevent some forgery, but if the old key was not already trusted as the contact identity, the statement alone does not prove real identity.

## Manual recipient flow

Sender creates a new keyset and statement, sends the `.kelid` file, and the recipient imports it manually. The app shows registered identity, old/new fingerprints, methods, versions, time, reason, and both signature results. The recipient compares the old fingerprint with their address book. If the old key is known and trusted, they may deliberately add the new key to the same identity; if unknown, the app must not trust it automatically.

## Key statuses

- **New:** received but not yet accepted.
- **Active:** accepted for new messages.
- **Historical:** retained to verify older messages.
- **Deprecated:** not suggested for new messages.
- **Revoked:** must not be trusted for new messages, but remains for history.

## Hard prohibitions

- No server/contributor may automatically delete the old key.
- The statement author must not automatically delete old keys after transition.
- Accepting a new key never overwrites the old key.
- No statement creates trust without the recipient's deliberate action.
- Revoked keys remain for history, not new trust.

The transaction statement version 1 is also readable; new statements use version 2 and both old/new keys are retained. The Qt UI exposes manual transition verification and acceptance.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
