# Project Overview

## Name and identity

Persian name: **اَبینوت کلید**
Latin name: **Abinot Kelid**
Creator and copyright holder: **اَبینوت** (`Abinot`)

In Persian, the name begins with the phonetic mark «اَ»: «اَبینوت». In Latin, the first letter is always uppercase: `Abinot`. Abinot is the creator of the key system; Abinot Kelid is the product. Do not conflate the two names.

## Why it exists

Abinot Kelid lets each holder keep a cryptographic identity on their own device, encrypt messages and files for recipients, verify signatures, and control key movement and retention.

## Vision

- Multiple separate identities in one tool.
- Verifiable encryption and signatures.
- Long-term retention of previous keys.
- Sender identification through registered fingerprints, not claims inside the message.
- Unified files with clear internal markers and versions.
- A restrained, readable, efficient interface.
- Local web interface and a **native Qt desktop edition** over the same core and data.
- Synchronized Persian/English documentation, a human security guide, and clear context for human contributors and AI assistants.

## What it is not

- Not a social network or public user directory.
- No cloud service or central server.
- A username or reminder name is not proof of cryptographic identity.
- A valid signature alone is not proof of real identity.
- No promise of absolute security or anonymity against all threats.
- Not a multi-device synchronization tool in the current base.

## Repository

<https://github.com/Abinot/Kelid>

Public visibility does not transfer copyright ownership. `LICENSE` governs use, redistribution, and modification.

## Guiding principles

1. Security beats short-term convenience.
2. Every identity and session has clear data boundaries.
3. No key is deleted without deliberate action by its holder.
4. Every success claim is backed by real verification.
5. Sensitive data stays out of event logs.
6. Every file-format change has a rollback and old-format reading path.
7. Unfinished work is called planned, not done.
8. Project knowledge lives in the repository next to the code, not in hidden memory.
9. Installation must be clear, repeatable, and isolated in a virtual environment on both Linux and Windows.

## Current snapshot

Version `0.5.0` of the localhost web/CLI edition and version `0.6.0` of the Qt desktop edition (both on `main`) include the cryptographic core and vaults, local web gateway, CLI, and optional Qt desktop edition. See [philosophy and versioning](philosophy-and-versioning.md), [roadmap](roadmap.md), and the [human security guide](human-security-guide.md).

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
