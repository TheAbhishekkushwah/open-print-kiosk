#!/usr/bin/env bash
# OpenPrint Kiosk - 1-click launcher for Linux / macOS
set -e
echo "🖨️  Starting OpenPrint Kiosk..."
if [ ! -d ".venv" ]; then
  echo "Creating virtualenv..."
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt
python main.py
