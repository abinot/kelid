# Coding Assistant Rules for Abinot Kelid

**Creators:** اَبینوت و fenrosys · **Current version:** 0.4.1

🇺🇸 American English (current) · [🇮🇷 فارسی](AGENTS.fa.md)

Before making any change, read `README.md`, `SECURITY.md`, and the documents in `اسناد/` (and their English counterparts under `docs/en/`).

## Fundamental rules

1. The Persian software name is **اَبینوت کلید** and the Latin brand name is always `Abinot` with a capital `A`.
2. Do not build a central server or cloud service unless the maintainer separately approves it.
3. Read existing code before changing it; do not infer from requests that a feature is already implemented.
4. Never weaken any cryptographic part for UI convenience.
5. Do not invent new cryptographic algorithms; use well-known libraries and versioned schemes.
6. Keep each account's data, session identifier, keys, and address book separate.
7. Never log passwords, secret keys, raw message text, decrypted data, or gateway tokens.
8. Key transition must be deliberate; do not automatically delete previous keys.
9. Signature verification checks only signature validity; by itself it does not prove the sender's real name or identity.
10. Show progress percentages only from real measurements; never invent a percentage when no measurement exists.
11. File writes must be atomic; show a success message only after writing and verification succeed.
12. Run all baseline tests before and after a change and report the actual results.

## Current state

- Current version: `0.4.1`.
- Each service instance has one open account. Concurrent multi-session handling lives in `sessions.py`.
- Key rotation keeps the previous generation with the `historical` marker.
- The base transition statement uses version 1.
- Message and file packets use `.kelid`; other kinds still have separate extensions.
- The global event log, live graph, fingerprint-to-contact linking, and full redesign are future work.

## Language and identifiers

The software UI remains Persian; project documentation is maintained in both Persian and English. Stable identifiers such as `kelid`, `kelid.cli`, `AES-256-GCM`, `Ed25519`, gateway paths, and dependency names must not be changed without a compatibility plan. For every new Persian identifier, write a Persian note and an English note explaining its meaning.

## References

- Roadmap: `docs/en/roadmap.md` / `اسناد/نقشه-راه.md`
- Technical overview: `docs/en/technical-overview.md` / `اسناد/نمای-فنی.md`
- AI assistant context: `docs/en/ai-context.md` / `اسناد/شناخت-برای-هوش-مصنوعی.md`
- Acceptance criteria: `docs/en/acceptance-tests.md` / `اسناد/آزمون-پذیرش.md`

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
