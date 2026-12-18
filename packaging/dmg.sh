#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
file=LocalDictate-1.0.0-arm64.dmg
stage="$(mktemp -d /private/tmp/LocalDictate-stage.XXXXXXXX)"
trap 'rm -rf "$stage"' EXIT
# Finder/iCloud may attach FinderInfo to bundles inside Documents.
ditto --norsrc --noextattr dist/LocalDictate.app "$stage/LocalDictate.app"
codesign --verify --deep --strict "$stage/LocalDictate.app"
ln -s /Applications "$stage/Applications"
cp packaging/安装说明.txt "$stage/"
hdiutil create -quiet -ov -volname LocalDictate -srcfolder "$stage" -format UDZO "dist/$file"
cd dist
hdiutil verify "$file" >/dev/null
shasum -a 256 "$file" | tee "$file.sha256"
ls -lh "$file"
