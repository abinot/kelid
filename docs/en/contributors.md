# Human Contributors Guide

## Overview

Abinot Kelid is an encryption tool focused on separating identities, key custody, and manual message/file exchange. It has no central service and does not treat a username as proof of identity.

## Before contributing

- Measure your request against the roadmap and versioning policy.
- Check whether a feature exists, is partial, or is only proposed.
- Read cryptographic files before changing them.
- For stored-data changes, write a migration and rollback plan.

## Contribution areas

Persian documentation; UI and accessibility; automated and failure-case tests; measured performance; security review and dependency checks; legacy-file compatibility; packaging and installation on Linux/Windows/macOS.

## Proposals

A proposal should state why, scope, expected outcome, risks, test plan, and compatibility. For cryptography or format changes, propose the design and test vectors before code.

## Review checklist

- Do baseline tests pass?
- Are passwords or private keys absent from logs/errors?
- Can another account read this account's data?
- Is a partial file ever shown as success?
- Is historical key data retained without user consent?
- Are progress numbers real?
- Are errors shown beside the relevant field?
- Are Persian/English docs, changelog, roadmap, and skills updated together?
- Are Qt changes verified headlessly and checked against the web CSS?

## Ownership and collaboration

Accepting a contribution does not automatically transfer brand ownership or copyright of prior work. Assignment/licensing terms must be set by the maintainer and remain compatible with `LICENSE`.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
