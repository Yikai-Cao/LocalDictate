#!/bin/bash
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "Install HandsFree Scribe first."; exit 1; }
exec .venv/bin/python -I preferences.py
