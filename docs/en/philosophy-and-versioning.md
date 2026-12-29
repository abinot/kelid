# Philosophy and Versioning

This document defines the project's decision framework and versioning contract for human contributors and AI assistants.

## 1. Project philosophy

### Local-first and independent

Abinot Kelid keeps identity and data exchange on the user's own device. There is **no central server, cloud account, social network, or hidden sync**. The local web gateway listens only on `127.0.0.1`; the Qt desktop edition talks directly to the same local core. Every proposal must first be tested against this principle.

### Conservative cryptography

- Use known libraries (`cryptography`, `argon2-cffi`) and standard, versioned schemes; do not invent algorithms.
- Never weaken cryptography for UI convenience.
- Changes to algorithms, Argon2id parameters, nonce generation, AAD, signature verification, or packet formats require a migration plan, test vectors, and security review.
- Security beats short-term convenience, but never promise absolute security or complete anonymity.

### Evidence over guesses

- Progress percentages come only from real measurements.
- Success messages appear only after atomic writing and actual read-back verification.
- "Valid signature" is not "verified real identity".
- A roadmap item is not done until code, tests, and documentation exist.
- Report actual test results; do not hide failures or tests that could not run.

### User data and informed consent

- Each account's data, vault, session, keys, and address book stay separate.
- Old keys and generations are never deleted automatically; key transitions require deliberate action and manual recipient acceptance.
- Human-consent actions (deleting contacts/groups, private export, key status changes, accepting transition statements) are never automated.
- Passwords, private keys, message plaintext, and decrypted content never leak into logs, error messages, or temporary files.

### Simplicity, readability, and bilingual documentation

- The UI is Persian RTL by default; English LTR is also supported.
- Project docs are maintained in both Persian and English.
- Persian terms appear with a discreet technical equivalent; stable external identifiers (`kelid`, `API`, `AES-256-GCM`, `Ed25519`) are not translated arbitrarily.
- Code must stay simple, testable, reviewable, and maintainable.

### Living documentation

- Code and docs change together; docs are part of the product.
- Every behavioral change updates tests, changelog, and—when relevant—roadmap and guides.
- Knowledge lives in the repository so newcomers and AI assistants work without hidden memory.

## 2. Versioning scheme

### Software version

Each interface version follows `MAJOR.MINOR.PATCH`: the localhost web/CLI version lives in `src/kelid/__init__.py` (current `1.1.0`) and the Qt desktop version in `src/kelid_qt/__init__.py` (current `1.1.0`). `pyproject.toml` tracks the Python distribution/latest release version `1.1.0`. `kelid version` reports `1.1.0` and `kelid-qt --version` reports `1.1.0`.

| Component | When it increases | Example |
|---|---|---|
| `MAJOR` | From 1.0 onward: any incompatible public API, format, or behavior change without automatic migration | `1.1.0` → `2.0.0` |
| `MINOR` | New feature or notable compatible behavior change | `1.0.0` → `1.1.0` |
| `PATCH` | Bug fix, documentation/translation improvement, compatible UI fix | `1.1.0` → `1.1.1` |

Additional rules:

- The `0.x` development period ended with `1.0.0`. From 1.0 onward, `MINOR` and `PATCH` releases must remain backward-compatible; an incompatible public change requires a new `MAJOR` with an explicit migration plan. Historical `0.x` releases may have contained documented `MINOR` migrations.
- Pre-release labels use `1.1.0-rc.1`, `-beta.1`, or `-alpha.1`. Ordering uses the increasing pre-release number; build metadata is not used for precedence.
- The application version never replaces format or protocol versions.
- No long-term support or back-porting commitment exists until the maintainer announces one; backwards-compatible reading of old formats is preferred.

### Independently versioned surfaces

| Surface | Current version | Change rule |
|---|---|---|
| Python package / latest release | `1.1.0` | Table above |
| Localhost web and CLI | `1.1.0` | Independent web/CLI version |
| Qt desktop | `1.1.0` | Independent Qt version |
| KLP protocol draft | `1.0 draft` | Until ratified, changes need test vectors and review notes |
| Inner message/file packet | Reads `v1` and `v2`; writes `v2` for large payloads | New version must keep reading old versions and add compatibility tests |
| `.kelid` envelope | `v2` (reads `v1` and un-enveloped files) | Header changes need migration plan and tests |
| Key-transition statement | Reads `v1`/`v2`; creates `v2` | Manual acceptance; keep old-version reading |
| Plugin manifest schema | `schema = 1`; each plugin has its own integer `version` | New schema must support old versions or document migration |
| Account vault | Internal version increments on each save | Structure changes need crash recovery, migration, and tests |
| Documentation baseline | `1.0` | Structural docs changes only |

### Bump rules

1. Bump the version in one focused change together with `CHANGELOG.md` and `CHANGELOG.fa.md`.
2. Any data/interface-breaking change needs a rollback path and migration guide before release.
3. Dependency ranges in `pyproject.toml` stay explicit; Qt remains optional so web/CLI work without it.
4. Each interface reports its own version: `kelid` reads `kelid.__version__` (localhost web/CLI, currently `1.1.0`) and `kelid-qt` reads `kelid_qt.__version__` (Qt desktop, currently `1.1.0`). Bump both together in one focused change; keep them aligned unless the maintainer announces a separate release.
5. After release, the Git tag (for example `v1.1.0` while both editions are aligned) and published artifact must match that interface's file version; repeated version changes without releases are not allowed.

## 3. Release process

Before release:

- [ ] Run baseline tests and record actual output (`pytest`, headless Qt tests, `protocol/klp-1.0/check_vectors.py`).
- [ ] For web UI changes, check JS/HTML syntax and run browser tests when available.
- [ ] `compileall` on `src` must succeed.
- [ ] Persian and English docs (installation, Qt, human security, roadmap, technical overview, AI context) stay in sync.
- [ ] `CHANGELOG.md` / `CHANGELOG.fa.md` record confirmed changes; roadmap items are not marked done prematurely.
- [ ] No real passwords, private keys, tokens, or account data appear in tests, examples, or reports.
- [ ] Format/dependency compatibility is reviewed; failures are recorded with versioning/migration notes.
- [ ] Check `GPL-3.0-only` in the distribution and include the license and third-party notices.

## 4. Qt edition versioning

The Qt desktop edition no longer has a separate branch; it is developed on `main` alongside the web/CLI core. Its version is tracked separately (`src/kelid_qt/__init__.py`, currently `1.1.0`) and is aligned in this release with the web/CLI core (`1.1.0`). Changes to Qt and web/CLI must:

- use `KelidService` security paths and add no new algorithms;
- remain compatible with `~/.kelid` data;
- pass both Qt tests and base tests;
- document behavioral differences (for example, idle lock runs in the window instead of on the local server).

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
