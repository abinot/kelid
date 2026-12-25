# Abinot Kelid Python SDK Guide

`kelid.sdk` creates and reads messages/files compatible with the KLP 1.0 draft without creating an account, unlocking a vault, or running a server. It calls the application's own encryption and format primitives.

## Run the example

From the repository root in a Python 3.11+ virtual environment:

```sh
python -m pip install .
PYTHONPATH=src python examples/klp_sdk.py
```

The [runnable example](../../examples/klp_sdk.py) encrypts a Persian message and two files in memory with a random password and checks restored bytes; it prints only the test result.

## Password send/receive

```python
from getpass import getpass
from kelid import sdk

password = getpass("Package password: ")
packet = sdk.encrypt_message(
    "Hello", password=password, public_note="sample", private_notes=["secret note"]
)
armor = sdk.to_armor(packet)
opened = sdk.decrypt(armor, password=password, max_payload_size=1_048_576)
assert opened.message == "Hello"
assert opened.private_notes == ("secret note",)

files = {"report/sample.bin": bytes(range(256))}
packet = sdk.encrypt_files(files, password=password)
opened = sdk.decrypt(packet, password=password, max_payload_size=1_048_576)
assert {item.name: item.data for item in opened.files} == files
```

- Encryption output is `.kelid` bytes. `to_armor` wraps bytes as Base64 text; outer metadata is not included in armor. `decrypt` reads both forms.
- Creating a packet requires the application password policy; reading old packets is not tied to the new creation policy.
- Public note, container size, mode, and signature metadata are readable before decryption; never put secrets in `public_note`.
- `encrypt_files` accepts 1–256 relative names and binary content; default MIME is `application/octet-stream`. `File` exposes name, data, size, SHA-256, MIME, role, and modification time.

## Signatures and recipients

Export your encrypted private key from the application, obtain the recipient's public key, and compare `sdk.identity_fingerprint(recipient)` through an independent channel first.

```python
from getpass import getpass
from pathlib import Path
from kelid import sdk

recipient = Path("recipient-public.kelid").read_bytes()
exported = Path("sender-private.kelid").read_bytes()
with sdk.PrivateKey(exported, password=getpass("Key export password: ")) as sender:
    packet = sdk.encrypt_message("Hello", recipients=[recipient], signer=sender)
```

Recipient decrypts with their private export and a previously verified sender public key:

```python
with sdk.PrivateKey(exported, password=getpass("Key export password: ")) as key:
    opened = sdk.decrypt(packet, private_key=key, expected_signer=trusted,
                         max_payload_size=1_048_576)
```

- Provide either a password or 1–7 distinct public keys; include your own public key to decrypt for yourself. Signing is optional in both modes.
- `sdk.inspect(packet)` returns public metadata and signature verification result. A valid signature alone does not prove a real name; pass `expected_signer` to require a specific sender. Unsigned or differently signed packets are rejected.
- `signer_fingerprint` is the Ed25519 signing key fingerprint (`None` if unsigned); `identity_fingerprint` covers both RSA and Ed25519 public keys. Do not compare them directly.
- `sdk.verify_key_transition(statement_bytes)` verifies the statement. Compare `old_fingerprint` with the previously trusted identity and `new_fingerprint` with the new key before accepting; the SDK never updates contacts automatically.
- Private key status is read when exporting. A `historical` old key can read old packets and is not accepted for new signing. Later revocation is not propagated into old exports; the caller must track current validity.
- Leaving `with` releases internal key references; Python cannot guarantee full memory erasure. Never log passwords, keys, or decrypted content.

## Limits and errors

All processing is in memory; internal 70 MiB chunking does not cap memory usage at that size. Bound input sizes first. `max_payload_size` (bytes, default 4 GiB) applies to total decrypted ZIP content plus `manifest.json`; it is not a process memory cap.

The SDK writes no files to disk. Validate names and avoid overwriting/symlink following at the destination. Handle `ValueError` for wrong passwords, invalid signatures, or malformed data, and `TypeError` for wrong argument types.

```sh
python -m pytest tests/test_sdk.py
```

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
