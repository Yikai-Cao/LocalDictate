#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
file=HandsFree-Scribe-1.1.0-arm64.dmg
work="$(mktemp -d /private/tmp/HandsFreeScribe-stage.XXXXXXXX)"
stage="$work/contents"
mkdir "$stage"
trap 'rm -rf "$work"' EXIT
# Finder/iCloud may attach FinderInfo to bundles inside Documents.
ditto --norsrc --noextattr "dist/HandsFree Scribe.app" "$stage/HandsFree Scribe.app"
codesign --verify --deep --strict "$stage/HandsFree Scribe.app"
ln -s /Applications "$stage/Applications"
cp packaging/Readme.txt "$stage/"
hdiutil create -quiet -ov -volname "HandsFree Scribe" -srcfolder "$stage" -format UDZO "$work/$file"
hdiutil verify "$work/$file" >/dev/null
cp "$work/$file" "dist/$file"
cmp "$work/$file" "dist/$file"
cd dist
shasum -a 256 "$file" | tee "$file.sha256"
ls -lh "$file"
