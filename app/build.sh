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
# Signing. By default the build is ad-hoc signed so Gatekeeper lets a local build run.
# Ad-hoc signatures change on every build, so macOS treats each rebuild as a new app and
# asks again for folder access (Downloads, Documents, ...). To keep those grants across
# rebuilds, create a self-signed code-signing certificate once (Keychain Access ->
# Certificate Assistant -> Create a Certificate, type "Code Signing") and pass its name
# or SHA-1 hash:  OPSBOARD_SIGN_ID="My Local Signing" ./app/build.sh
SIGN_ID="${OPSBOARD_SIGN_ID:-}"
if [ -n "$SIGN_ID" ] && security find-identity -p codesigning 2>/dev/null | grep -qF "$SIGN_ID"; then
  codesign --force --sign "$SIGN_ID" "$APP" >/dev/null 2>&1 || {
    echo "codesign with \"$SIGN_ID\" failed; falling back to ad-hoc" >&2
    codesign --force --sign - "$APP" >/dev/null 2>&1 || true
  }
else
  if [ -n "$SIGN_ID" ]; then
    echo "OPSBOARD_SIGN_ID=\"$SIGN_ID\" not found in the keychain; using ad-hoc signing" >&2
  fi
  codesign --force --sign - "$APP" >/dev/null 2>&1 || true
fi
echo "$APP"
