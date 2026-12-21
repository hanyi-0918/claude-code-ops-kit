#!/bin/sh
# Build OpsBoard.app into app/build/. Needs the Xcode command line tools (swiftc).
# The app remembers where this repo is (Info.plist key OpsKitDir), so don't move the repo after building;
# if you do, just build again.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
KIT=$(cd "$HERE/.." && pwd)
APP="$HERE/build/OpsBoard.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O "$HERE/OpsBoard.swift" -o "$APP/Contents/MacOS/OpsBoard"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>OpsBoard</string>
  <key>CFBundleIdentifier</key><string>io.github.opskit.board</string>
  <key>CFBundleName</key><string>OpsBoard</string>
  <key>CFBundleDisplayName</key><string>运行看板</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>OpsKitDir</key><string>$KIT</string>
</dict></plist>
EOF
codesign --force --sign - "$APP" >/dev/null 2>&1 || true   # ad-hoc sign so Gatekeeper lets a local build run
echo "$APP"
