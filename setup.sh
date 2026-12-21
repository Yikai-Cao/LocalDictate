#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
export PATH="$HOME/.local/bin:$PATH"
[[ "$(uname -m)" == arm64 ]] || { echo "Run in a native Apple silicon terminal."; exit 1; }
command -v uv >/dev/null || { echo "Install uv first with brew install uv."; exit 1; }
size=""
model=""
mixed=0
case "${1:-}" in
  --small) size=0.6B ;;
  --large) size=1.7B ;;
  --mixed) mixed=1 ;;
  --model-dir) model="$(cd "${2:?Missing model path}" && pwd)" ;;
  "") if [[ -s model_path.txt ]]; then model="$(cat model_path.txt)"; fi ;;
  *) echo "Usage: bash setup.sh [--small | --large | --mixed | --model-dir PATH]"; exit 1 ;;
esac
if [[ ! -x .venv/bin/python ]]; then uv venv --python 3.13 .venv; fi
PY="$ROOT/.venv/bin/python"
uv pip install --python "$PY" -r requirements.txt
# Only the ONNX weights from silero-vad are used. Avoid installing PyTorch.
uv pip install --python "$PY" --target "$ROOT/support" --only-binary :all: --no-deps \
  "silero-vad==6.2.0" "onnxruntime==1.23.2" "opencc-python-reimplemented==0.1.7"
"$PY" -I -c 'import sys;sys.path[:0]=[".","support"];import voice,opencc;voice.VoiceMeter()'
if [[ -z "$model" ]]; then
  if [[ "$mixed" == 1 ]]; then
    repo=Maxkuo/Qwen3-ASR-1.7B-zh-TW-mlx-q8
    rev=46519f6c7513d9846cfeabda237d27286a09d46a
  else
    if [[ -z "$size" ]]; then
      if (( $(sysctl -n hw.memsize) >= 17179869184 )); then size=1.7B; else size=0.6B; fi
    fi
    repo="Qwen/Qwen3-ASR-$size"
    case "$size" in
      1.7B) rev=7278e1e70fe206f11671096ffdd38061171dd6e5 ;;
      0.6B) rev=5eb144179a02acc5e5ba31e748d22b0cf3e303b0 ;;
    esac
  fi
  model="$ROOT/models/${repo#*/}"
  .venv/bin/hf download "$repo" --revision "$rev" --local-dir "$model"
fi
if [[ ! -f "$model/config.json" ]] || ! compgen -G "$model/*.safetensors" >/dev/null; then
  echo "Model incomplete. Check the folder or try again."; exit 1
fi
[[ -f vocab.txt ]] || printf '# One term per line. Save to use on the next recording.\n' > vocab.txt
export HF_HUB_OFFLINE=1
"$PY" -I -c 'import sys;sys.path.insert(0,".");import local_dictate as d;d.ASR(sys.argv[1],None)' "$model"
if [[ "$mixed" == 0 || ! -s model_path.txt ]]; then
  printf '%s\n' "$model" > model_path.txt
fi
chmod +x "HandsFree Scribe.command" Settings.command start.sh
echo "Installed. Open Settings.command to configure dictation or HandsFree Scribe.command to start."
