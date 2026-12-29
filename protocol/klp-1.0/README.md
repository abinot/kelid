# Kelid Protocol | KLP 1.0

**Creators:** اَبینوت و fenrosys · **First draft:** 19 December 2026 · **Conformance base:** `kelid-client 0.2.9`

🇺🇸 American English (current) · [🇮🇷 فارسی](README.fa.md)

KLP defines rules for offline exchange of messages, files, and public keys. The goal of this version is to let another program read Kelid files and produce compatible output without running Kelid. Public release, independent auditing, and ratification of version 1.0 have **not** yet happened.

**Quick start** — after installing the project's Python dependencies, run `python -I check_vectors.py` from this directory. The [samples and expected results](vectors/index.json) and the [test and review guide](REVIEW.md) accompany this document.

## KLP-001 · Read/write contract

There are three independent numbers. `1.0-draft.1` is the document number, `0.2.9` is the application version, and each binary layer has its own number. No new bytes are added to the beginning of a file.

```text
.kelid       KELID-FILE v2  →  KELIDC01 v1/v2  →  ZIP  →  manifest.json + data/*
signed.asc   Base64         →  KELIDC01 v1     →  ZIP  →  manifest.json
public       KELID-FILE v2  →  KELID-PUBLIC-KEY v1
transition   KELID-FILE v2  →  KELID-KEY-TRANSITION v2
export       KELID-FILE v2  →  KELID-EXP1
```

- `u8/u16/u32/u64` are unsigned integers in bits, big-endian (most significant byte first). `B[n]` is exactly n bytes, and `||` is concatenation with no separator. Lengths are in bytes unless explicitly marked as characters. Fixed Latin strings are ASCII with no trailing bytes. `00` in hexadecimal notation is one zero byte.
- Text and JSON are written as strict UTF-8, without BOM and without altering character forms. Persian letter order, zero-width non-joiners, and CR/LF are preserved. In JSON the writer sorts keys, adds no extra whitespace, and produces no duplicate names. The important exception is the transition text conversion in KLP-007.
- Base64 in JSON fields uses the standard alphabet with required padding and no line breaks. In formulas, SHA256 produces the raw 32-byte value. `sha256` fields are 64-character lowercase hexadecimal strings. Generation times are UTC and ISO 8601.
- Before allocating memory, the reader must compare each length with its limit and with the remaining data. If structure validation, an existing signature, an authentication tag, or internal content fails verification, the final output must not be delivered. Names, paths, and file types supplied by input alone do not authorize writing to disk.
- The base scope is sections 001–005 and 011–012. Declare recipient, signature, and version-2 writing support separately in the support report. Transition, migration, backup, plugins, and Base42 are separate capabilities. Declare local limits and unsupported capabilities openly.

## KLP-002 · Identity and keys

The exact identifier of the algorithm suite is the JSON string below.

```text
RSA-3072-OAEP-SHA256+Ed25519+AES-256-GCM+Argon2id
```

The public body is a JSON object with `format="KELID-PUBLIC-KEY"`, `version=1`, the `suite` above, `rsa_public`, and `ed25519_public`. The RSA key is Base64 of a DER SubjectPublicKeyInfo structure of 3072 bits. The writer selects public exponent 65537. The Ed25519 key is Base64 of the raw 32-byte public key. Account local names and identifiers are not part of this object. A new writer must emit `suite`. For old public files without this field, the reference reader assumes the same constant value.

There are two distinct fingerprints. R and E are the public-key bytes after Base64 decoding.

```text
identity = SHA256("KELID-FINGERPRINT-v1" || R || E)
signer   = SHA256("KELID-SIGNER-v1" || E)
```

Both are displayed as uppercase hexadecimal in 16 groups of four digits separated by one ASCII space. To identify an identity, compare the identity fingerprint with the contact through a separate trusted channel. A packet signature carries only the signing key.

## KLP-003 · Message and file inside the packet

The encryption input is a ZIP using DEFLATE. The reader also accepts STORE. ZIP encryption, duplicate member names, and extra members are not allowed. `manifest.json` is at the root. Its fields are in the table.

| Field | Writer value |
|---|---|
| `format`, `version` | `KELID-PAYLOAD` and the number 1 |
| `kind`, `created_at` | `message` or `file`, and a UTC time |
| `message` | For messages, text with at least one non-whitespace character; for files, `null` |
| `private_notes` | Array of at most 64 strings totaling at most 1 MiB after UTF-8 encoding |
| `items` | Empty array for a message; 1 to 256 objects for a file |

Member number i (zero-based) has path `data/0000.bin` formatted with four decimal digits. Each object in `items` contains `internal` equal to that path, `name` as the original relative path, `mime` as text of at most 255 characters with no control characters below 32, `role` as one of `file/primary/attachment`, `modified` as an integer defaulting to zero, `size` as the original size, and `sha256` as the digest of the original bytes. Size and digest must match.

Names are unique, at most 4096 bytes, and written with `/` separators. Do not write absolute paths, empty components, `.` or consecutive `..` path components, the `:` character, or NUL. Before validation, the reference reader converts backslashes to slashes and normalizes with PurePosixPath. Extraction must remain confined to the user-selected directory. The total unpacked size is at most 4 GiB. For primary files the reference producer reserves the same limit minus 2 MiB.

**Inline message display** — The inner body from the first byte of `KELIDC01` through the end of the signature is converted to Base64. Write at most 72 characters per line with LF. The first line is `-----BEGIN KELID MESSAGE-----` and the last line is `-----END KELID MESSAGE-----`. The reference output has no LF after the last line. The reader removes spaces from the body. The outer file wrapper does not go inside this text.

The `signed.asc` vector and SDK `to_armor` retain this representation. The app also reads it. For new messages the app surrounds the same inner packet with Persian markers and uses spaced Persian symbols by default, or Base58 or Base64. Send a binary `.kelid` to older app versions.

## KLP-004 · Binary framing

### Outer file wrapper

| Offset from zero | Size | Value |
|---|---|---|
| 0 | 10 | `KELID-FILE` |
| 10 | 1 | zero |
| 11 | 1 | wrapper number: writer 2, reader 1 or 2 |
| 12 | 4 | `u32 H` from 1 to 16384 |
| 16 | H | Public JSON |
| 16 + H | to end of file | Non-empty body of the expected type |

The root object has a `faradade` member. Its required members are `شناسه` equal to `KELID-FILE`, `نسخه` equal to byte 11 as a number, and `گونه` matching the table. The reference writer also emits `maqsad`, `mohtava`, `ravand`, `algoritm`, `نسخه_اَبینوت`, and `زمان_ساخت`. The spelling of these names and of the kind values must be preserved exactly.

| Kind in file | Identifier in application | Body |
|---|---|---|
| `بستهٔ_رمزشده` | `ENCRYPTED_CONTAINER` | KELIDC01 |
| `کلید_عمومی` | `PUBLIC_KEY` | KLP-002 |
| `بیانیهٔ_گذار_کلید` | `KEY_STATEMENT` | KLP-007 |
| `کلید_خصوصی` | `PRIVATE_KEY` | KLP-008 |
| `پشتیبان_حساب` | `ACCOUNT_BACKUP` | KLP-008 |

**Trust boundary** — This metadata is plaintext and is not covered by the inner packet signature or its authenticated data. Time, algorithm description, identity evidence, and the choice of decryption method are not established by it. Match the type against the user's request and the actual body structure.

### Inner header for messages and files

Read in order from the start of the body. `P` is the number of bytes in the final ZIP and `C = 73400320` (70 MiB). The writer version is 1 for `P <= C` and 2 for `P > C`. A compressible original file may still produce a version-1 packet despite a large original size.

| Field | Type | Rule |
|---|---|---|
| magic | B[8] | `KELIDC01` in both versions |
| version, mode, flags | three u8 | version 1 or 2; mode 0 password or 1 recipient; flag 0 or 1 for signature presence |
| salt | B[16] | fresh random in both modes |
| nonce or prefix | B[12] or B[8] | fresh random, respectively for version 1 or 2 |
| public_note | u32 N then B[N] | plaintext UTF-8 up to 4096 bytes; the writer rejects NUL |
| slots | u8 S then S times B[384] | mode 0: S=0; mode 1: S=7 |
| sender | u16 L then B[L] | no signature: L=0; signed: L=32 and raw Ed25519 public key |
| version-1 descriptor | u64 | encrypted-text size including tag, i.e. P+16 |
| version-2 descriptor | u64 then two u32 | P, then C, then number of chunks equal to ceiling(P/C) |

Only one of the two descriptor rows is written. `A` is all original bytes from the inner magic through the end of that descriptor. Extract A from the input for verification. The total inner packet, including overhead and signature, is at most 4 GiB.

### Data and packet trailer

- Version 1 has exactly P+16 bytes of AES-GCM output immediately after A.
- Version 2 writes, for each chunk index i from zero, first `u32 n` equal to `min(C, P-i*C)` and then `B[n+16]`. The chunk index comes from the read order. Empty chunks or an incorrect chunk count are rejected.
- Both versions end with `u16 T || B[T]`. T is zero without a signature and 64 with a signature. Trailing data after that is forbidden.

**Byte example** — [signed.kelid](vectors/signed.kelid) is exactly 968 bytes. H is 462. Ranges are written with an inclusive start and exclusive end.

```text
[  0,  16)  4b 45 4c 49 44 2d 46 49 4c 45 00 02 00 00 01 ce
[ 16, 478)  JSON
[478, 587)  A
[587, 902)  ciphertext + tag
[902, 904)  00 40
[904, 968)  Ed25519
```

## KLP-005 · Packet protection and signature

This section records the choices of application 0.2.9. Parameters are not negotiable in the body. Implementations must use tested libraries and a cryptographic random generator.

**Mode 0** — The password's UTF-8 bytes, without shortening or normalization, plus the header salt, are passed to Argon2id version 19 (decimal) with memory 65536 KiB, three passes, one lane, and a 32-byte key. Password strength rules are the application's policy. [Argon2 reference](https://www.rfc-editor.org/rfc/rfc9106.html)

**Mode 1** — A fresh 32-byte content key is generated for the packet. For each of 1 to 7 recipients, the same key is wrapped with RSA-3072 OAEP, SHA-256, MGF1 with SHA-256, and label exactly `Kelid content key v1`. Remaining slots are filled with 384 random bytes per unused slot and all seven slots are written in random order. The salt is still present in A in this mode. The recovered key must be 32 bytes. [RSAES-OAEP reference](https://www.rfc-editor.org/rfc/rfc8017.html#section-7.1)

**Encryption** — AES-256-GCM with a 16-byte tag at the end of each call's output. In version 1, the nonce is the 12 bytes from the header and the authenticated data is A. Version 2 uses the following per-chunk relations. A key/nonce combination must never repeat. [AESGCM reference](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)

```text
nonce_i = prefix || u32(i)
AAD_i   = A || "KELID-CHUNK-v2" || u32(i) || u32(n)
```

**Signature** — The normal Ed25519 signature is computed over the input below. In version 2, `records` is the concatenation of all length-prefixed records and ciphertext data in order. The difference in what is covered by the signature in the two versions is intentional in this specification and must be preserved for compatibility. [Ed25519 reference](https://www.rfc-editor.org/rfc/rfc8032.html#section-5.1)

```text
v1  A || ciphertext_with_tag || u16(64)
v2  "KELID-CONTAINER-SIGNATURE-v2" || SHA256(A || records)
```

The reader first validates the structure and any present signature, then decrypts and verifies all authentication tags, and finally validates the ZIP. "Unsigned", "valid signature with unknown key", and "valid signature with trusted key" are three different outcomes. An invalid signature aborts the operation.

## KLP-006 · Three meanings of a part

| Path | Unit | Output |
|---|---|---|
| KELIDC01 version 2 | At most 70 MiB of the ZIP | One packet with multiple authenticated records |
| `split-file` | 1 byte to 70 MiB of prepared file, default 70 MiB | Binary parts and plaintext `KELID-PARTS` manifest |
| `encrypt-large-file` | 69 MiB of original data; the last part may be shorter | Independent packets up to 70 MiB and encrypted `KELID-LARGE-FILE` manifest |

Both JSON manifests have `format` from the table, `version=1`, `filename` as the base name without a path, `size` as the total size, `sha256`, `part_size`, and an ordered `parts` array with 1 to 100000 members. Each member has `name`, `size`, and `sha256`. Names are numbered from one and have at least five decimal digits. The number of parts equals ceiling(size / part_size). In the encryption path, an empty file still has one zero-byte part.

- In the first multi-file path, for `a.kelid` the manifest name is `a.kelid.parts.json` and the first part is `a.kelid.part00001`. Digests and sizes apply to the transferred bytes themselves. The manifest is at most 48 MiB. These digests are used to check reassembly and do not authenticate the sender's identity.
- In the second path, `manifest.kelid` is a message packet whose text is the JSON manifest. `part_size=72351744`. The first `part-00001.kelid` is a file packet whose only primary member is named `part-00001.bin`. The size and digest of each part and of the whole file refer to the original bytes after decryption. The signing mode and public key, or their absence, must match the manifest. Names, order, count, sizes, and digests must all be checked before final output is delivered.

## KLP-007 · Identity transition

The statement body is JSON. In version 2, before the two signatures are added, the core object has exactly these fields.

```text
format = "KELID-KEY-TRANSITION"
version = 2
created_at
old_suite                 new_suite
old_rsa_public            new_rsa_public
old_ed25519_public        new_ed25519_public
old_generation            new_generation
old_key_structure_version new_key_structure_version
migration_reason
```

Public keys and suites follow section 002. The old generation is a positive integer and the new generation is exactly one greater. Both structure versions are 1 in the current writer. The migration reason must be 1 to 256 characters, contain non-whitespace text, and have no characters below 32. The writer normalizes runs of whitespace between words in the reason. The time is written to second precision with the `+00:00` suffix.

To produce canonical bytes, write only the core fields with sorted names and no extra whitespace. In this particular case non-ASCII characters are written as Unicode escapes and hex digits are lowercase. Characters outside the BMP use surrogate pairs. The reference conversion in Python is:

```python
json.dumps(core, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
```

```text
D = SHA256("KELID-KEY-TRANSITION-v2" || canonical)
P = Ed25519_sign(new, "KELID-NEW-KEY-POSSESSION-v2" || D)
Q = Ed25519_sign(old, "KELID-OLD-KEY-AUTHORIZATION-v2" || D || P)
```

`new_key_possession` is Base64(P) and `old_key_authorization` is Base64(Q), added to the object. In input Q, P itself is raw. Each signature must be exactly 64 bytes. The reader must validate the field set, both signatures, and both public-key bodies. The sample [transition.kelid](vectors/transition.kelid) includes a Persian reason.

For compatibility, the version-1 reader removes the two generation fields, the two structure-version fields, and the reason from the main field set and uses `v1` instead of `v2` in all three constant strings. The current writer produces only version 2. Accepting a transition requires matching the previously trusted identity and an explicit user choice. Keep the old key for history. The public statement reveals the link between the two identities.

## KLP-008 · Backup and private-key export

Two transportable exports are protected with a separate password. `purpose` is `account-backup-v1` for backup and `private-keyset-v1` for a keyset.

```text
H = "KELID-EXP1" || salt[16] || nonce[12] || u16(len(purpose)) || purpose
body = H || u64(len(ciphertext_with_tag)) || ciphertext_with_tag
```

The plaintext is JSON compressed as UTF-8, with sorted fields and direct Persian characters. Key derivation is as in password mode in section 005, and AES-GCM authenticated data is exactly H through the end of purpose. The 8-byte length is outside H. The requested type and purpose must match before output is delivered. The internal structure of accounts, private keys, and local `.kvlt` files depends on the application version. This document does not guarantee account-recovery compatibility across products.

## KLP-009 · Optional plugin

A `.kelidplugin` file is a plaintext UTF-8 JSON definition of up to 8192 bytes. It has exactly five unique fields.

| Field | Rule |
|---|---|
| `schema` | integer 1 |
| `id` | full match against `local\.[a-z][a-z0-9-]{0,47}` |
| `name` | 1 to 64 characters, no leading/trailing whitespace, at least one letter or digit; Unicode letters and digits, spaces, hyphen, underscore, dot, and ZWNJ are allowed |
| `version` | integer 1 to 999999 |
| `steps` | 1 to 8 steps in array order |

The steps in this version are `trim`, `newlines`, `persian-digits`, `persian-letters`, and `sha256`. This definition contains no executable code and grants no key-operation authority. Plugins are not required to read messages. Installation or restore does not grant automatic activation. Software-store and package-signing policy are outside this document.

The current app accepts `sha256` only when reading previously stored definitions. They remain disabled and can be exported or removed. Use the built-in hash tool for new work.

## KLP-010 · Optional Persian Base42 display

The exact order of the 42 characters from value zero to 41 in Unicode logical order is:

```text
ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی۰۱۲۳۴۵۶۷۸۹
```

First write the original byte length in a u32, then place the data in 4-byte blocks. Pad the end of an incomplete block on the right with zeros. Each block is an unsigned integer displayed as six base-42 digits from most to least significant, including leading zeros. Empty data also has one length block.

The reader checks the block count, the range below 2^32, the alphabet, and that padding is zero. A text reader removes whitespace before conversion. The strict binary representation has no spaces. The default text encoding is UTF-8. This conversion is reversible and provides no confidentiality. Text inside ZIP remains UTF-8.

## KLP-011 · Compatibility

- Read the wrapper, container, payload, transition, and manifest numbers separately. Return a clear error for an unknown version; do not downgrade it to an older version.
- In the absence of the full `KELID-FILE` prefix plus the zero byte, the reference reader routes the input to the legacy reader for that type. The legacy reader must confirm the type. A wrapper with a valid prefix but an invalid number or length is not treated as a legacy file.
- The reference writer produces wrapper 2, container 1 or 2, payload 1, public-key 1, and transition 2. For old containers, the reference reader does not retroactively impose the new requirement that P `<=` C on version 1.
- The old proposed `KELIDF02` string is not used in files of this version. The format's 4 GiB limit does not mean every interface supports that size. The web request body limit is 600 MiB, including transfer overhead.
- For a breaking change, the affected layer number, migration specification, test vectors, and policy for reading previous versions must be defined before release.

## KLP-012 · Conformance

Use the [vector list](vectors/index.json) and [review checklist](REVIEW.md). Fresh outputs need not match the fixed sample bytes because of time, salt, nonce, and cryptographic randomization. When reading a fixed sample, bytes, sizes, and results must match. When producing a fresh packet, compare the two-way read result, recovered content, and signature status. Test data is public. No password or key from these tests may be used for real data.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [`../../LICENSE`](../../LICENSE))
