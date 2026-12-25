#!/usr/bin/env bash
# Create an isolated virtual environment and install Abinot Kelid.
# Usage:
#   ./scripts/install-linux.sh                 # web/CLI + Qt desktop
#   ./scripts/install-linux.sh --with-tests    # also install pytest
#   ./scripts/install-linux.sh --web-only      # no PySide6 dependency
set -euo pipefail

cd "$(dirname "$0")/.."

WITH_TESTS=0
WEB_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --with-tests) WITH_TESTS=1 ;;
    --web-only) WEB_ONLY=1 ;;
    -h|--help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

PYTHON_BIN="${PYTHON:-}"
if [ -z "$PYTHON_BIN" ]; then
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi
if [ -z "$PYTHON_BIN" ]; then
  echo "Python 3.11+ was not found. On Debian/Ubuntu run:" >&2
  echo "  sudo apt update && sudo apt install python3 python3-venv python3-pip" >&2
  exit 1
fi

if ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "Python 3.11 or newer is required; found: $("$PYTHON_BIN" --version 2>&1)" >&2
  exit 1
fi

if ! "$PYTHON_BIN" -m venv --help >/dev/null 2>&1; then
  echo "The venv module is missing. On Debian/Ubuntu install python3-venv (or python3-full)." >&2
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv with $PYTHON_BIN ..."
  "$PYTHON_BIN" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip

EXTRAS="test"
if [ "$WEB_ONLY" -eq 0 ]; then
  if [ "$WITH_TESTS" -eq 1 ]; then
    EXTRAS="qt,test"
  else
    EXTRAS="qt"
  fi
fi
if [ "$WEB_ONLY" -eq 1 ] && [ "$WITH_TESTS" -eq 0 ]; then
  EXTRAS=""
fi

if [ -n "$EXTRAS" ]; then
  python -m pip install -e ".[$EXTRAS]"
else
  python -m pip install -e .
fi

echo
echo "Installation finished."
echo "Activate the environment first:"
echo "  source .venv/bin/activate"
if [ "$WEB_ONLY" -eq 0 ]; then
  echo "Then start the native desktop application with:"
  echo "  kelid-qt"
else
  echo "Then start the local web interface with:"
  echo "  kelid serve"
fi
echo "To run again without activation, use: .venv/bin/kelid-qt (or .venv/bin/kelid)"
