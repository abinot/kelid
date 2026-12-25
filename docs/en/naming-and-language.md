# Naming, Language, and Compatibility

## Why not translate everything at once?

Python and build tools have stable identifiers and paths. Package names, module names, command names, dependency names, gateway paths, and current file fields are compatibility surfaces. Translating them without a migration plan can break installation, imports, and reading old data.

Persian is used for documentation, UI, messages, new conceptual naming, and new version metadata; external identifiers change only with a compatibility plan and migration tests.

## What uses Persian?

- UI text and guides.
- Error and user messages.
- Newly added documentation file names where tooling allows.
- Conceptual naming in docs.
- New format metadata field names if the design and cross-implementation tests accept them.
- Package description in `pyproject.toml`.

## What stays stable for now?

- `src/kelid`, `src/kelid_qt`, package name `kelid-client`, console scripts `kelid` and `kelid-qt`.
- Modules referenced by `pyproject.toml`.
- Dependency names and third-party APIs.
- Current API paths and JSON fields.
- Current internal file identifiers/format markers.
- GitHub-recognized files such as `README.md`, `LICENSE`, `SECURITY.md`.

## New Persian identifiers

Python allows Unicode identifiers, but external tools, terminals, build systems, plugins, and team maintenance may behave differently. Before adding a new Persian identifier:

1. Check support in all target tools.
2. Write install/run tests on Linux, Windows, and macOS.
3. Add a Persian note and an English note for each Persian name.
4. If it becomes part of an external interface, keep an old/new mapping for the compatibility period.

Example:

```python
# فراداده (faradade) = metadata: descriptive data around primary data.
# Metadata is descriptive information associated with the primary data.
faradade = {"گونه": "کلید_همگانی", "نگارش": 2}
```

## File names and extensions

- Project docs may use Persian names under `اسناد/`; English counterparts use `docs/en/`.
- Transportable application files should end in `.kelid`.
- `.py`, `pyproject.toml`, and build-tool special names are system identifiers and must not change without a plan.
- Read internal data by marker/version, never only extension.

## Package description

`pyproject.toml` description is Persian, while `name`, `scripts`, and import paths stay unchanged until a migration plan exists. Note: the `license` metadata discrepancy (`Apache-2.0` in `pyproject.toml` vs GPLv3 in `LICENSE`/README) awaits a separate maintainer decision.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
