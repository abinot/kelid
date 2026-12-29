# Signatures and message authenticity

Signing is optional; a real-world identity is not revealed automatically.

> Warning: A digital signature links the sender's cryptographic identity to the holder of the public key. Reusing one key in several contexts links those messages.

## What does a key signature prove?

An Ed25519 signature shows that the holder of the corresponding private key signed specific data and that the signed data has not changed since. By itself it does not prove a real name, job title, or legal ownership.

## What is sent with a signature?

Only the Ed25519 public key needed to verify the signature is included in the packet. Reminder names, account UUIDs, descriptions, and real names are not sent.

## Signing turned off

You can encrypt a message or file without signing it. Decryption still checks for tampering, but there is no signature to verify against the sender's key.

[Back to guide](start.md)
