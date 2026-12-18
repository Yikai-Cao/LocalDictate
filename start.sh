#!/bin/bash
# 本地语音输入：按住右Option说话，松开自动粘贴。Ctrl+C退出。
cd "$(dirname "$0")"
[ -x .venv/bin/python ] && [ -f model_path.txt ] || { echo "还没安装，先运行: bash setup.sh"; exit 1; }
export HF_HUB_OFFLINE=1
exec .venv/bin/python -I local_dictate.py "$@"
