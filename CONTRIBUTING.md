# Contributing to Abinot Kelid

**Creators:** اَبینوت و fenrosys

🇺🇸 American English (current) · [🇮🇷 فارسی](CONTRIBUTING.fa.md)

Thank you for helping improve Abinot Kelid. This software must stay simple, testable, reviewable, and secure.

## Before touching code

1. Read `README.md`, `SECURITY.md`, `AGENTS.md`, and the documents in `اسناد/` (English counterparts are under `docs/en/`). Load the relevant skill under `.opencode/skills/` when doing specialized work.
2. Separate the current implementation state from future wishes; see the [versioning contract](docs/en/philosophy-and-versioning.md) and [knowledge system](docs/en/knowledge-system-and-skills.md).
3. Run the baseline test suite.
4. Before changing a file format or cryptography, write a technical design and backward-compatibility plan.
5. For documentation or installation changes, read the [install guide](docs/en/install-and-usage.md), [Qt guide](docs/en/qt-desktop.md), and [human security guide](docs/en/human-security-guide.md).

## Code layout

| Location | Purpose |
|---|---|
| `src/kelid/crypto.py` | Key, password, encryption, and signature primitives |
| `src/kelid/container.py` | File envelope and data packaging |
| `src/kelid/vault.py` | Vault storage and account registry |
| `src/kelid/service.py` | Main application operations |
| `src/kelid/plugins.py` | Per-account plugin registry and lifecycle |
| `src/kelid/plugin_manifest.py` | Plugin definition validation |
| `src/kelid/plugin_runtime.py` | Restricted transforms on explicit input |
| `src/kelid/web/plugins.js` | Plugin listing, creation, preview, and execution UI |
| `src/kelid/server.py` | Local web gateway |
| `src/kelid/cli.py` | Command-line commands |
| `src/kelid/web/` | Web frontend |
| `src/kelid_qt/` | Native PySide6/Qt desktop frontend (direct `KelidService`, no local gateway) |
| `tests/` | Automated tests, including headless `tests/test_qt.py` |
| `scripts/` | Linux/Windows `.venv` install helpers |
| `.opencode/skills/` | Project AI agent skills (security, Qt parity, docs/release, install support) |
| `اسناد/` and `docs/en/` | Paired Persian and English project documentation |

## Testing the plugin interface

After installing the project, if Python Playwright and Chromium are available, run the browser test with `python tests/browser_plugins.py`. The test uses a temporary account and local gateway independent of real accounts.

## Safety commitments

- Do not invent a new cryptographic algorithm or protocol.
- Never reuse one key for both RSA and Ed25519.
- Do not change Argon2id parameters, nonce generation, AAD, or signature verification without security review.
- Never put passwords, secret keys, message text, decrypted payloads, or gateway tokens in logs.
- Use temporary files and atomic replacement for file writes.
- Never delete or overwrite an old key during a key transition.
- Do not equate signature validity with the sender's real identity.
- For every new path, write tests for success, failure, tampering, and incompatibility.
- Do not automate actions requiring human consent without the user's request.

## Language policy

- The application UI remains Persian.
- Project documentation is maintained in Persian and English. Keep both counterparts in sync when behavior changes.
- In user-facing Persian text, introduce a Persian term with its technical equivalent shown discreetly in parentheses or a small label.
- Do not arbitrarily translate external identifiers such as the Python package name, `API` paths, algorithm names, the `kelid` command, or dependency names.
- If a new identifier uses a Persian term, add a short Persian note and an English note explaining its meaning.
- Do not change `LICENSE` in an unrelated work item.

## Workflow

On Linux (Debian/Ubuntu), install `python3 python3-venv python3-pip git` first. Do not install into system Python or run `sudo pip`; on Linux use `python3` outside the virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[qt,test]"
pytest
# headless Qt tests on a server:
QT_QPA_PLATFORM=offscreen pytest tests/test_qt.py
```

On Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[qt,test]"
pytest
```

Helper scripts `scripts/install-linux.sh` and `scripts/install-windows.ps1` perform the virtual-environment setup. For web/CLI only, replace `.[qt,test]` with `.[test]` (or `.[qt]` for desktop runtime).

After a change:

```bash
python -m compileall -q src
pytest
python -I protocol/klp-1.0/check_vectors.py
```

Documentation and behavior changes must keep Persian and English counterparts in sync (`README.md`/`README.en.md`, `*.fa.md` pairs, `اسناد/` and `docs/en/`), update `CHANGELOG.md`/`CHANGELOG.fa.md`, and mark roadmap items accurately.

In a pull request, describe why the change is needed, which files changed, the risks, the tests run (with actual results), compatibility, documentation/skill updates, and any manual step that requires the user.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](LICENSE))
