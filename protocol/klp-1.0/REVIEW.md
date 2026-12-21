# KLP 1.0 Conformance and Review Guide

**Creators:** اَبینوت و fenrosys · **First draft:** 19 December 2026

🇺🇸 American English (current) · [🇮🇷 فارسی](REVIEW.fa.md)

## Local run

Checking the [seven vectors](vectors/index.json) needs no account, vault, or web service. Python 3.11 or newer and the two libraries `cryptography` and `argon2-cffi` are required. Run from this document's directory in a virtual environment with the dependencies installed.

```bash
python -I check_vectors.py
```

A successful run prints `KLP draft.1 | 7/7 | OK`. This helper only reads the fixed bundled vectors, uses no Kelid module, and is not designed to process arbitrary untrusted input. On a mismatch, the process exits with a non-zero code. To install dependencies in a virtual environment, run `python -m pip install -r requirements.txt` from the small bundle root or `python -m pip install -e ".[test]"` from the full project root.

To run tests from the full project root, use:

```bash
python -m pytest tests/test_klp.py
python -m pytest
```

The full test suite creates real 70 MiB parts in memory. On low-memory machines, check the seven vectors separately.

## Reading the vector list

The `offset` number is where the body starts from the beginning of the file; `aad_bytes` is the length of A from the start of the body; and `cipher_bytes` includes the authentication tag. `bytes` and `sha256` refer to the whole sample file. All content is synthetic. The public string `public_test_password` is only for the two password-based vectors. No private key or vault is distributed.

| Sample | Expected result |
|---|---|
| [signed.kelid](vectors/signed.kelid) | Persian message matching `message` including CRLF, ZWNJ, and emoji; plaintext note; valid signature with the previous key |
| [signed.asc](vectors/signed.asc) | The same 490 inner bytes of the signed packet after unwrapping the frame |
| [binary.kelid](vectors/binary.kelid) | A single unsigned file packet with 259 bytes, from 00 to ff and then 00 ff 00, equal to `binary_hex` |
| [recipients.kelid](vectors/recipients.kelid) | Seven slots and a valid signature. For this fixed vector only structure and signature are testable |
| [old-public.kelid](vectors/old-public.kelid) | The original identity and signing key of the signed samples |
| [new-public.kelid](vectors/new-public.kelid) | The successor identity matching the transition statement |
| [transition.kelid](vectors/transition.kelid) | Two valid signatures on the generation 1 to 2 transition, with a Persian reason |

`index.json` also contains four `hex`/`text` pairs for Base42. The pytest suite compares the round-trip conversion against these four results. The standalone checker only inspects the seven files.

## Automated review scope

- `tests/test_klp.py` reads the fixed vectors with the application. In a separate test it builds a fresh packet for two temporary recipients and opens it for both. The 968-byte packet is also reconstructed with 257-byte chunks.
- Tests for the exact boundary of 73400320 bytes and one byte more are in `tests/test_crypto_container.py`, using the binary layer directly. No fixed 70 MiB file is bundled.
- For other local paths, see `tests/test_large_file.py`, `tests/test_transfer_parts.py`, `tests/test_fileformat.py`, `tests/test_service.py`, `tests/test_vault.py`, and `tests/test_plugins.py`.
- Changing a published vector or its hash must be done with review and a recorded reason in the next revision. The per-file hash detects accidental changes and does not replace a release signature.

## Before ratifying version 1.0

**Independent audit status is open.** The second checker was written in the same project and uses the same cryptographic libraries. A green test or byte-level conformance is not independent security validation.

| Open item | Evidence needed to close |
|---|---|
| External protocol review | Independent reviewer, exact version and scope identifier, assessment of the public framing, signature, identity, and transition boundaries, report, and follow-up outcome |
| Cross-product conformance | Independent implementation from this specification and two-way message/file exchange in both modes and both inner versions |
| Historical compatibility | Real version-1 transition statements and old wrappers with source and recorded result |
| Backup interoperability | Decision on versioning the internal account structure and testing recovery between versions, without publishing real private keys |
| Storage durability in the application | Version 0.3.0 tests process-interruption recovery in `tests/test_recovery.py` and write failure in `tests/test_vault_transactions.py`. Power-loss and cross-filesystem testing remain open |
| Release | Ratified version-numbering rules, multi-platform test report, named release approver, and package signature |

## Reviewer result template

```text
Document version and bundle identifier =
Reviewer name and date =
Program, version, and operating system =
Capabilities tested and items out of scope =
Public test input and expected result =
Actual result and differences =
Follow-up, decision, and retest date =
```

Use only synthetic samples in external reports. No user secret or account content may appear in a report.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [`../../LICENSE`](../../LICENSE))
