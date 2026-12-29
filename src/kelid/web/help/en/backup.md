# Backup and transfer

Keys can be transferred without migrating the whole account.

> Warning: Backup files and private-key exports are sensitive assets. Do not put them in public chat or unencrypted extra cloud storage.

## Unified file types

- **`.kelid` — ACCOUNT_BACKUP:** account backup; payload is encrypted with a separate password.
- **`.kelid` — PRIVATE_KEY:** encrypted export of a private keyset.
- **`.kelid` — PUBLIC_KEY:** public key to share with others.
- **`.kelid` — KEY_STATEMENT:** signed statement linking two key generations.

Older extensions `.kbackup`, `.kkey`, `.kpub`, and `.kstatement` remain readable for compatibility; new exports use `.kelid`.

## Moving to another device

For a full transfer, move the backup file and restore it in a fresh Kelid setup. To move only cryptographic identity, import a `PRIVATE_KEY` `.kelid` file. Share a `PUBLIC_KEY` file to receive messages from others.

## Changing passwords

Changing the vault password does not change identity keys; it re-encrypts the vault protection layer. To change algorithms or identity keys, create a new keyset generation.

> Warning: Restoring a backup or importing a private key keeps the previous public keys; a new local UUID does not mean a new cryptographic identity. Generate a new key for an independent identity.

[Back to guide](start.md)
