# Vault password

The password is the key to your keys.

> Warning: Kelid does not store the password. If you forget it and have no usable backup file, access to private keys may be lost.

## Choosing a password

- At least 12 characters and adequate strength are required; a long, varied, unique passphrase is best.
- Avoid reused passwords, names, birthdays, and guessable phrases.
- Use different passwords for the vault and backup files.
- Store the password in a trusted password manager or keep a secure offline recovery method.

## Breached-password check

The local check covers a limited list of common passwords. Because registration is offline, it cannot cover every public breach database or every leaked password.

## Changing over time

Review password security periodically. Forced scheduled changes are not necessary; change immediately after suspected exposure, unsafe use, device theft, or a security incident.

**Technology:** key derivation uses Argon2id and vault encryption uses AES-256-GCM.

[Back to guide](start.md)
