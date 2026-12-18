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
  --name LocalDictate --specpath .build --icon "$PWD/.build/LocalDictate.icns" \
  --osx-bundle-identifier io.github.Yikai-Cao.LocalDictate \
  --hidden-import pynput.keyboard._darwin --hidden-import pynput.mouse._darwin \
  --collect-data opencc --collect-data mlx_qwen3_asr --collect-all mlx \
  --add-data "$site/silero_vad/data/silero_vad.onnx:support/silero_vad/data" \
  --add-data "$PWD/mixed.json:." --add-data "$PWD/.build/NOTICE.txt:." \
  --exclude-module tkinter --exclude-module pytest --exclude-module IPython \
  "$PWD/mac_app.py"
app="dist/LocalDictate.app"
python - <<'PY'
from pathlib import Path
import plistlib
p=Path('dist/LocalDictate.app/Contents/Info.plist')
info=plistlib.loads(p.read_bytes())
info.update(LSUIElement=True,NSHighResolutionCapable=True,
            CFBundleShortVersionString='1.0.0',CFBundleVersion='1',
            CFBundleDisplayName='LocalDictate', LSMinimumSystemVersion='15.0',
            NSMicrophoneUsageDescription='录制按键期间的声音，用于在这台 Mac 上转写文字。',
            NSInputMonitoringUsageDescription='识别你设置的全局听写快捷键。')
p.write_bytes(plistlib.dumps(info))
PY
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"
python packaging/audit.py
