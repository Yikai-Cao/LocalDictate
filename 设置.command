#!/bin/bash
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "请先安装 LocalDictate"; exit 1; }
exec .venv/bin/python -I preferences.py
