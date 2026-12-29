# Installing and Using Abinot Kelid

This guide covers the web/CLI edition and the native Qt desktop edition on Linux, Windows, and macOS, including common installation failures.

## Requirements

- **Python 3.11 or newer**.
- A terminal or PowerShell.
- Disk space for your vault (`~/.kelid`) and backups.
- For the Qt desktop edition: `PySide6` 6.7 or newer, installed through the `qt` extra.
- For tests: `pytest`, installed through the `test` extra.

Runtime dependencies are listed in `pyproject.toml`: `cryptography` and `argon2-cffi`. Qt is optional; the web and command-line interfaces work without it.

## Getting the source

```bash
git clone https://github.com/Abinot/Kelid.git
cd Kelid
```

Run the commands below from the repository root (the directory containing `pyproject.toml` and `src/kelid`).

## Quick installation on Linux

On Debian/Ubuntu, install Python, the virtual environment module, pip, and Git first:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip git
```

Then install from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[qt]"
kelid-qt
```

**`python: command not found`**: many Linux distributions only provide `python3`. Use `python3` outside the virtual environment. After `source .venv/bin/activate`, `python` points to the virtual environment's interpreter.

**`error: externally-managed-environment`**: Debian/Ubuntu apply PEP 668 to system Python. Install inside a virtual environment instead of using `sudo pip install` or `--break-system-packages`. If creating the environment fails because `ensurepip` is missing, install `python3-venv` (or `python3-full`) and retry.

### Other Linux distributions

| Distribution | Install prerequisites |
|---|---|
| Debian / Ubuntu | `sudo apt install python3 python3-venv python3-pip git` |
| Fedora / RHEL | `sudo dnf install python3 python3-pip git` |
| Arch Linux | `sudo pacman -S --needed python python-pip git` |
| openSUSE | `sudo zypper install python3 python3-pip git` |

If the Qt application reports a missing `xcb` plugin or `libxcb-cursor`, install the runtime libraries on Debian/Ubuntu:

```bash
sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1
```

On Fedora, the equivalents include `xcb-util-cursor`, `libxkbcommon-x11`, `mesa-libEGL`, and `mesa-libGL`. On Wayland, try `QT_QPA_PLATFORM=xcb kelid-qt` if you see graphics problems. For headless testing use `QT_QPA_PLATFORM=offscreen`.

### Linux helper script

`scripts/install-linux.sh` creates `.venv` and installs without touching system Python:

```bash
chmod +x scripts/install-linux.sh
./scripts/install-linux.sh              # web/CLI + Qt desktop
./scripts/install-linux.sh --with-tests # also pytest
./scripts/install-linux.sh --web-only   # skip PySide6
```

Run `.venv/bin/kelid-qt` afterwards, or activate `.venv` and run `kelid-qt`.

## Quick installation on Windows

1. Install 64-bit Python 3.11+ from <https://www.python.org/downloads/> and enable **Add python.exe to PATH** during setup.
2. In PowerShell, from the project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[qt]"
kelid-qt
```

If PowerShell blocks the activation script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

In **Command Prompt**:

```bat
.venv\Scripts\activate.bat
```

If the `py` launcher is unavailable, use `python -m venv .venv` instead. If `kelid-qt` is still not recognized, run it directly from the environment:

```powershell
.\.venv\Scripts\kelid-qt.exe
# or
.\.venv\Scripts\python.exe -m kelid_qt
```

Windows helper script:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1 -WithTests
powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1 -WebOnly
```

## macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[qt]"
kelid-qt
```

If PySide6 reports incompatible Qt libraries, recreate `.venv` and make sure the Python version has matching PySide6 wheels.

## Running the applications

On first launch, choose Persian (default) or English (United States), then start the tour or continue to the app. Help opens locally in either edition. PDF dependencies (`fpdf2` and `uharfbuzz`) install with the application in the virtual environment.

The web UI stores `fa` or `en` in `web-language` in the selected data directory. Your choice survives a change of localhost port. Qt remembers the language and first-run choice separately in its desktop settings.

### Qt desktop edition

```bash
kelid-qt
# or, inside the environment:
python -m kelid_qt
```

Options:

```bash
kelid-qt --data-dir /path/to/data --idle-minutes 30 --lang en
kelid-qt --help
kelid-qt --version
```

- `--data-dir`: data directory; default `~/.kelid` (`%USERPROFILE%\.kelid` on Windows).
- `--idle-minutes`: auto-lock timeout, 1–240 minutes; default 15.
- `--lang fa|en`: interface language; Persian by default.

The Qt edition uses the same cryptographic core and data directory directly and **does not open the local web gateway**. Existing accounts under `~/.kelid` appear in the desktop app. Back up the data directory before opening it with a new release, and never run an older and newer version on the same data directory at the same time.

### Local web and CLI

```bash
kelid serve
```

Open the printed address, such as `http://127.0.0.1:54321/`, in a browser on the same device. The port can change between runs. Press `Ctrl+C` to stop. See `kelid --help` for all commands.

### Tests and development setup

```bash
python -m pip install -e ".[qt,test]"
python -m pytest
python -I protocol/klp-1.0/check_vectors.py
```

Headless Qt tests on a server:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_qt.py
```

Browser tests require Playwright and Chromium; see [acceptance tests](acceptance-tests.md).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `python: command not found` | Only `python3` exists on many Linux systems | Use `python3` outside the venv; create and activate `.venv` so `python` works inside it |
| `error: externally-managed-environment` | PEP 668 system Python | Install in `.venv`; do not use `sudo pip install` |
| `No module named venv` / `ensurepip` error | `python3-venv` is missing | `sudo apt install python3-venv`, recreate `.venv` |
| `kelid-qt: command not found` | Environment not active or package not installed | Activate `.venv` or run `.venv/bin/kelid-qt` / `.\.venv\Scripts\kelid-qt.exe` |
| `PySide6 نصب نیست` | Only `.[test]` or web dependencies were installed | `python -m pip install -e ".[qt]"` in the same `.venv` |
| `Could not load the Qt platform plugin "xcb"` | Missing Qt system libraries | Install `libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1` on Debian/Ubuntu; try `QT_QPA_PLATFORM=wayland` or `xcb` |
| Desktop window cannot open on a server | No display server | Use `QT_QPA_PLATFORM=offscreen` for tests; real use needs X11/Wayland/remote desktop |
| `Activate.ps1 cannot be loaded` | PowerShell execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and reactivate |
| `pip` fails on old version | Outdated pip inside `.venv` | `python -m pip install --upgrade pip` |
| Accounts are missing | Different data directory selected | Check `--data-dir`; default is `~/.kelid` |

When asking for help, include the operating system and the outputs of `python --version` and `python -m pip --version`, but never include passwords, private keys, or message text.

## Updating and removing

```bash
git pull
source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[qt]"
```

Back up `~/.kelid` before upgrading. To remove the installation, delete `.venv`. The data directory `~/.kelid` is separate and remains until you delete it deliberately; delete it only after taking and verifying a backup.

## Creating an account

1. Choose account creation on the welcome screen.
2. Pick a unique, **non-identifying** reminder name; do not use your real name, social-media handle, email address, or workplace. Read the [human security guide](human-security-guide.md).
3. Use a long, unique password: at least 12 characters for the application rule, and ideally a random 16–20 character passphrase or a password-manager-generated secret.
4. Read the password and storage guidance.
5. Finish account creation.
6. Create a backup with a separate backup password and store it in a separate safe place.

A reminder name is a display label, not proof of real identity.

## Adding a contact

1. Ask the contact for their public-key file.
2. Verify the fingerprint through a channel independent of the message (for example in person or a separate voice call).
3. Import the public-key file into the address book.
4. Check the reminder name and fingerprint again.
5. Only then encrypt a message for that contact.

## Encrypting messages and files

For a short message choose spaced Persian, Base58 or Base64. Copy both marker lines and the body, or save `.txt`, `.md`, `.html` or `.pdf`. Paste the text or open the document under Decrypt. Use binary `.kelid` for older recipients. Encrypted files of any size remain binary.

- Password mode uses a separate strong password shared between sender and receiver out of band.
- Recipient mode requires the contact's public key in the address book.
- Signatures are optional and prove only that the signed data matches the signing key.
- A public note is not secret; it is readable before decryption.

```bash
kelid encrypt-file ./document.pdf --account sender --to recipient --sign --output ./document.kelid
kelid inspect ./document.kelid
kelid decrypt ./document.kelid --account recipient --output-dir ./restored
```

Do not trust a received file merely because of its name or extension; inspect its internal type, size, and signature.

## Backups and key transitions

Use a backup password separate from your account password, keep at least one copy on separate media or storage, and periodically test restoration with a temporary account. Rotating a keyset keeps the previous generation as historical; send transition statements only after verifying both fingerprints, and let the recipient review and accept the statement manually.

## Helpful commands

```bash
kelid --help
python -m kelid
kelid-qt --help
python -m kelid_qt --version
```

Command-line interfaces may change between releases; trust `--help` for the version you actually installed.

---

**Creators:** اَبینوت و fenrosys · **License:** GNU GPL v3 (see [LICENSE](../../LICENSE))
