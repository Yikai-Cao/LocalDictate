#!/bin/bash
# Hold the shortcut to dictate. Press Control+C to quit.
cd "$(dirname "$0")"
[ -x .venv/bin/python ] && [ -f model_path.txt ] || { echo "Run bash setup.sh to install HandsFree Scribe."; exit 1; }
export HF_HUB_OFFLINE=1
exec .venv/bin/python -I local_dictate.py "$@"
