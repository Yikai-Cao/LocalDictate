#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
file=LocalDictate-1.0.0-arm64.dmg
stage="$(mktemp -d "$PWD/.build/stage.XXXXXXXX")"
codesign --verify --deep --strict dist/LocalDictate.app
ditto dist/LocalDictate.app "$stage/LocalDictate.app"
ln -s /Applications "$stage/Applications"
cp packaging/安装说明.txt "$stage/"
hdiutil create -quiet -ov -volname LocalDictate -srcfolder "$stage" -format UDZO "dist/$file"
cd dist
hdiutil verify "$file" >/dev/null
shasum -a 256 "$file" | tee "$file.sha256"
ls -lh "$file"
