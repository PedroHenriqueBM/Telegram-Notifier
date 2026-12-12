#!/usr/bin/env bash
# Builds the Linux executable into ./release/
# Usage: ./scripts/build.sh [--skip-tests]
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
VENV=".build-venv"
OUT="release"
NAME="telegram-notifier-linux-x86_64"

[ -d "$VENV" ] || "$PY" -m venv "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -q --upgrade pip
pip install -q -r requirements-dev.txt

if [ "${1:-}" != "--skip-tests" ]; then
  echo ">> Running tests"
  python -m pytest -q
fi

echo ">> Building with PyInstaller"
rm -rf build dist
pyinstaller packaging/telegram-notifier.spec --noconfirm --log-level WARN

echo ">> Smoke-testing the frozen executable"
if [ -n "${DISPLAY:-}" ]; then dist/telegram-notifier --selftest
elif command -v xvfb-run >/dev/null; then xvfb-run -a dist/telegram-notifier --selftest
else echo "   (skipped: no display / xvfb)"; fi

mkdir -p "$OUT"
cp --remove-destination dist/telegram-notifier "$OUT/$NAME"
chmod +x "$OUT/$NAME"
echo ">> Done: $OUT/$NAME"
