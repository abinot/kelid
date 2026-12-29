# Identity and keyset separation

Separate key, separate name, separate context.

> Warning: A normal digital signature with a fixed public key links messages belonging to the same cryptographic identity. Use independent keysets for identities that should not be linked.

## Default keyset contents

Each account has an RSA-3072 key pair for asymmetric encryption and an Ed25519 key pair for digital signatures by default. Additional keysets use independent random keys.

## What key import means

Importing a `PRIVATE_KEY` `.kelid` file or restoring an `ACCOUNT_BACKUP` `.kelid` file preserves the previous public and private keys. A new local UUID does not create a new cryptographic identity. To obtain an independent identity, generate a new keyset rather than copying an old key.

## Keeping identities apart

- Do not mix public keys, signatures, aliases, files, and accounts across activities.
- Do not republish one public key under several independent identities.
- Avoid shared metadata, signatures, or descriptions that accidentally link messages.
- Keep reminder names and descriptions non-descriptive.

## Important limitation

Separate keys do not prevent correlation through IP address, time, sending patterns, data size, writing style, chat accounts, or user behavior. Kelid is not a network anonymity or IP-hiding tool.

[Back to guide](start.md)
