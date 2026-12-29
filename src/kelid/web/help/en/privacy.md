# Privacy and limits

Cryptographic separation is not a replacement for operational security.

> Warning: No software can guarantee that no observer under any conditions will link two identities. Metadata and user behavior can still correlate identities.

## What Kelid does

- Keeps private and public keys inside an encrypted vault.
- Does not include reminder names, UUIDs, or real names in messages.
- Removes recipient identifiers from the outer header in group mode.
- Encrypts the original file name and path inside the packet.
- Makes digital signatures optional.

## What Kelid does not guarantee

- Hiding IP address, sending time, packet size, or traffic patterns.
- Protection against malware, keyloggers, device administrator access, or memory capture while the vault is open.
- Anonymizing chat accounts or removing writing-style fingerprints.
- Untraceable use of a fixed public key.

## Local execution model

The web interface runs on `127.0.0.1` and protects requests with a local session token. There is no external service, online registration, user search, or key server. The Qt desktop edition talks directly to the local service and does not depend on the local web server.

[Back to guide](start.md)
