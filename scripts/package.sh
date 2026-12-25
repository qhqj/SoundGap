#!/bin/bash
# Assemble a local arm64 bundle. The isolated Python installation stays on the project volume.
set -euo pipefail
cd "$(dirname "$0")/.."
test -x .venv/bin/python
test -d node_modules/electron/dist/Electron.app
mkdir -p build .local/swift
stage="$(mktemp -d "$PWD/build/sg.XXXXXXXX")"
app="$stage/声隙 SoundGap.app"
ditto node_modules/electron/dist/Electron.app "$app"
res="$app/Contents/Resources"
info="$app/Contents/Info.plist"
rm "$res/default_app.asar"
mkdir -p "$res/app/backend" "$stage/Icon.iconset"
cp backend/*.py "$res/app/backend/"
cp -R dist desktop LICENSE package.json "$res/app/"
cp node_modules/electron/dist/LICENSE* "$res/"
printf '%s' "$PWD" > "$res/runtime.txt"
mv "$app/Contents/MacOS/Electron" "$app/Contents/MacOS/SoundGap"
plutil -replace CFBundleExecutable -string SoundGap "$info"
plutil -replace CFBundleIdentifier -string io.github.qhqj.soundgap "$info"
plutil -replace CFBundleName -string '声隙 SoundGap' "$info"
plutil -replace CFBundleDisplayName -string '声隙 SoundGap' "$info"
plutil -replace CFBundleVersion -string '1' "$info"
plutil -replace CFBundleShortVersionString -string '0.1.0' "$info"
swift -module-cache-path "$PWD/.local/swift" scripts/icon.swift "$stage/Icon.iconset"
iconutil -c icns "$stage/Icon.iconset" -o "$res/electron.icns"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
printf '%s\n' "$app"
