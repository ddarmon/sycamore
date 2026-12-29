#!/bin/bash
# Build Sycamore.app and put it in ~/Applications. Usage: app/build.sh [folder to put it in]
# The app only holds the window. It runs the server from this folder, so changes to the page or the math need no new build.
# After a new build, macOS asks once more whether Sycamore may use the Documents folder (the app is signed for this Mac only).
set -e
here=$(cd "$(dirname "$0")/.." && pwd); to=${1:-$HOME/Applications}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
A=$T/Sycamore.app; mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources" "$to"
swiftc -swift-version 5 -O -o "$A/Contents/MacOS/Sycamore" "$here/app/main.swift" "$here/app/${WINDOW:-window.swift}"
cp "$here/app/icon.icns" "$A/Contents/Resources/"
# macOS keeps the icon of a sheet until CFBundleVersion changes, so that is the time of the build.
# Sheets open in Sycamore, except in the app that tests/app.sh builds: that one must not take them over
types=$(cat <<'X'
<key>UTExportedTypeDeclarations</key><array><dict>
<key>UTTypeIdentifier</key><string>com.daviddarmon.sycamore-sheet</string>
<key>UTTypeDescription</key><string>Sycamore sheet</string>
<key>UTTypeConformsTo</key><array><string>public.json</string></array>
<key>UTTypeIcons</key><dict><key>UTTypeIconBadgeName</key><string>icon</string><key>UTTypeIconText</key><string>Sycamore</string></dict>
<key>UTTypeTagSpecification</key><dict><key>public.filename-extension</key><array><string>sycamore</string></array></dict>
</dict></array>
<key>CFBundleDocumentTypes</key><array><dict>
<key>CFBundleTypeName</key><string>Sycamore sheet</string>
<key>CFBundleTypeRole</key><string>Editor</string>
<key>LSHandlerRank</key><string>Owner</string>
<key>LSItemContentTypes</key><array><string>com.daviddarmon.sycamore-sheet</string></array>
</dict></array>
X
)
cat > "$A/Contents/Info.plist" <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.daviddarmon.sycamore${WINDOW:+.test}</string>
<key>CFBundleName</key><string>Sycamore</string>
<key>CFBundleExecutable</key><string>Sycamore</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$(sed -n 's/^version = "\(.*\)"/\1/p' "$here/pyproject.toml")</string>
<key>CFBundleVersion</key><string>$(date +%Y%m%d.%-H%M)</string>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.education</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSSupportsAutomaticTermination</key><false/>
<key>NSDocumentsFolderUsageDescription</key><string>Sycamore and your sheets are in this folder.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
<key>SycamoreRoot</key><string>$here</string>
$([ "$WINDOW" ] || echo "$types")
</dict></plist>
X
plutil -lint -s "$A/Contents/Info.plist"
codesign --force --sign - "$A"
if [ -e "$to/Sycamore.app" ]; then rm -rf "$to/Sycamore.app"; fi
mv "$A" "$to/"; echo "$to/Sycamore.app"
[ "$WINDOW" ] || /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$to/Sycamore.app"      # a double-click on a sheet finds it at once
