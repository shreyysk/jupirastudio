#!/bin/bash
# Mac / Linux: double-click (Mac) or run ./start.command
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  python3 scripts/start.py
else
  echo "Python is not installed yet. Get it from https://www.python.org/downloads/ and run this again."
  open https://www.python.org/downloads/ 2>/dev/null
fi
