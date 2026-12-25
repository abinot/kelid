# Unified File Format Proposal (Historical)

> Historical design document. Read the [KLP draft](../../protocol/klp-1.0/README.md) for actual 0.2.9+ bytes. The proposed `KELIDF02` marker is not used in current files.

## Goal

All transportable files produced by Abinot Kelid should use the `.kelid` extension. A shared extension does not imply identical inner data or safety; internal markers and versions must be checked.

This is a proposed version 2 design; not all file kinds have migrated yet.

## Inner kinds

`کلید_همگانی` (public key), `کلید_نهانی` (private key), `بیانیه_گذار_کلید` (key transition), `پشتیبان_حساب` (account backup), `پیام` (message), `پرونده` (file), `خزانه` (vault). Display names should be Persian; internal IDs are fixed and versioned.

## Proposed envelope

A fixed 8-byte marker (`KELIDF02`), 4-byte big-endian header length, canonical UTF-8 JSON header, 8-byte big-endian payload length, and kind-specific payload. The header must never contain secret keys or secrets.

Example header fields: `شناسه` (ID), `نگارش` (version), `گونه_پرونده` (kind), `کاربرد` (purpose), `ماهیت_داده` (data nature), `نگارش_ساختار_کلید` (key structure version), `شناسه_روش` (method ID), `کمینه_نگارش_خواندن` (minimum reader), `زمان_ساخت` (creation time).

## Safety requirements

1. Read the binary marker first; never trust extension alone.
2. Enforce clear size limits before reading header/payload.
3. Validate canonical, bounded header data.
4. Bind header fields affecting cryptographic decisions in AAD or signatures.
5. Always keep private keys in the encrypted payload.
6. Never put sensitive data in file names, headers, public notes, or logs.
7. Reject unknown kinds/versions clearly.
8. Reject truncated or trailing data.
9. Validate kind/method/version combinations against allowlists.
10. Keep signature verification separate from identity trust.

## Legacy compatibility

Recognize legacy kinds by content, not extension: `KELIDC01` v1 packets, `KELID-PUBLIC-KEY`, `KELID-KEY-TRANSITION`, legacy private exports/backups. Importing old files must not rewrite them automatically; build and verify a new version, then let the holder decide about the old copy.

## Current inner message/file packet

`KELIDC01` v1 remains readable. Version 2 splits payloads over 70 MiB into chunks of at most 70 MiB, each encrypted with `AES-256-GCM` and a unique nonce derived from a random prefix and chunk index; header/index/chunk size are authenticated. Optional Ed25519 signature covers the whole digest. Format limit: 4 GiB. Standard paths still assemble payloads in memory.

## Extension scope

At minimum `.kpub`, `.kkey`, `.kstatement`, `.kbackup` migrate to `.kelid`; internal `.kvlt` must be evaluated separately to avoid losing account access. Keep reading old extensions until migration completes.

## Private key files

The header may only state that the kind is encrypted private key and describe method/structure; raw private key, password, or recovery text are forbidden.

## Required tests

Wrong marker, truncated header, oversized length, trailing data; flipping a header byte failing AEAD/signature; unknown kind/incompatible version; legacy migration without data loss; private key never written in clear on disk; cross-implementation test vectors.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
