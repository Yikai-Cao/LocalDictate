#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/portable/bin:$PATH"
export MACOSX_DEPLOYMENT_TARGET=15.0
export PYTHONNOUSERSITE=1
site="$PWD/.build/portable/lib/python3.13/site-packages"
test -d "$site"
swift packaging/icon.swift
iconutil -c icns .build/LocalDictate.iconset -o .build/LocalDictate.icns
python packaging/notices.py
python -m PyInstaller --noconfirm --windowed --onedir --target-arch arm64 \
  --name "HandsFree Scribe" --specpath .build --icon "$PWD/.build/LocalDictate.icns" \
  --osx-bundle-identifier io.github.Yikai-Cao.LocalDictate \
  --hidden-import pynput.keyboard._darwin --hidden-import pynput.mouse._darwin \
  --collect-data opencc --collect-data mlx_qwen3_asr --collect-all mlx \
  --add-data "$site/silero_vad/data/silero_vad.onnx:support/silero_vad/data" \
  --add-data "$PWD/mixed.json:." --add-data "$PWD/.build/NOTICE.txt:." \
  --exclude-module tkinter --exclude-module pytest --exclude-module IPython \
  "$PWD/mac_app.py"
app="dist/HandsFree Scribe.app"
python - <<'PY'
from pathlib import Path
import plistlib
p=Path('dist/HandsFree Scribe.app/Contents/Info.plist')
info=plistlib.loads(p.read_bytes())
info.update(LSUIElement=True,NSHighResolutionCapable=True,
            CFBundleShortVersionString='1.1.0',CFBundleVersion='2',
            CFBundleDisplayName='HandsFree Scribe', CFBundleDevelopmentRegion='en', LSMinimumSystemVersion='15.0',
            NSMicrophoneUsageDescription='HandsFree Scribe records audio during dictation and transcribes it on this Mac.',
            NSInputMonitoringUsageDescription='Detect the dictation shortcut while you work in other apps.')
p.write_bytes(plistlib.dumps(info))
PY
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"
python packaging/audit.py
