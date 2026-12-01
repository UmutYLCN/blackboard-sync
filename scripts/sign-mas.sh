#!/bin/sh
# Sign the Mac App Store ("mas") build of "Blackboard Sync.app" inside-out with
# App Sandbox entitlements, optionally embed a provisioning profile, and build a
# signed productbuild .pkg for App Store Connect / Transporter.
#
# Local sandbox testing (ad-hoc, no certificates or profile needed):
#   ./scripts/sign-mas.sh "dist/Blackboard Sync.app"
#
# App Store submission (.pkg):
#   ./scripts/sign-mas.sh "dist/Blackboard Sync.app" \
#     --app-identity "Apple Distribution: Your Name (TEAMID)" \
#     --installer-identity "3rd Party Mac Developer Installer: Your Name (TEAMID)" \
#     --provisioning-profile /path/to/Blackboard_Sync_MAS.provisionprofile \
#     --extension-provisioning-profile /path/to/Blackboard_Sync_MAS_Safari_Extension.provisionprofile \
#     --pkg-output "dist/Blackboard-Sync-2.0.0-mas.pkg"
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

usage() {
  cat >&2 <<'EOF'
usage: scripts/sign-mas.sh APP_PATH [options]

Options:
  --app-identity IDENTITY         App signing identity ("Apple Distribution: ..." or
                                  "3rd Party Mac Developer Application: ...", or "-" for ad-hoc)
  --installer-identity IDENTITY   Installer identity ("3rd Party Mac Developer Installer: ...")
  --provisioning-profile PATH     Mac App Store .provisionprofile to embed at
                                  Contents/embedded.provisionprofile
  --extension-provisioning-profile PATH
                                  The Safari extension's own .provisionprofile (its bundle id is
                                  the app's plus .SafariExtension), embedded in the .appex
  --pkg-output PATH               Build a productbuild .pkg at PATH (requires --installer-identity
                                  unless --unsigned-pkg is also given)
  --unsigned-pkg                  Allow building an unsigned .pkg for packaging dry-runs
EOF
  exit 2
}

[ $# -ge 1 ] || usage
TARGET="$1"
shift

APP_IDENTITY="${MAS_APP_IDENTITY:--}"
INSTALLER_IDENTITY="${MAS_INSTALLER_IDENTITY:-}"
PROFILE_PATH="${MAS_PROVISIONING_PROFILE:-}"
EXTENSION_PROFILE_PATH="${MAS_EXTENSION_PROVISIONING_PROFILE:-}"
PKG_OUTPUT=""
UNSIGNED_PKG=0

while [ $# -gt 0 ]; do
  case "$1" in
    --app-identity)
      [ $# -ge 2 ] || usage
      APP_IDENTITY="$2"
      shift 2
      ;;
    --installer-identity)
      [ $# -ge 2 ] || usage
      INSTALLER_IDENTITY="$2"
      shift 2
      ;;
    --provisioning-profile)
      [ $# -ge 2 ] || usage
      PROFILE_PATH="$2"
      shift 2
      ;;
    --extension-provisioning-profile)
      [ $# -ge 2 ] || usage
      EXTENSION_PROFILE_PATH="$2"
      shift 2
      ;;
    --pkg-output)
      [ $# -ge 2 ] || usage
      PKG_OUTPUT="$2"
      shift 2
      ;;
    --unsigned-pkg)
      UNSIGNED_PKG=1
      shift
      ;;
    *)
      usage
      ;;
  esac
done

[ -d "$TARGET/Contents" ] || { echo "App bundle not found: $TARGET" >&2; exit 1; }

ENTITLEMENTS_APP="$ROOT/packaging/entitlements/mas.plist"
ENTITLEMENTS_INHERIT="$ROOT/packaging/entitlements/mas-inherit.plist"
ENTITLEMENTS_EXTENSION="$ROOT/packaging/entitlements/mas-safari-extension.plist"
CONTENTS="$TARGET/Contents"
EXEC_NAME="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$CONTENTS/Info.plist")"
MAIN="$CONTENTS/MacOS/$EXEC_NAME"

if [ -n "$PROFILE_PATH" ]; then
  [ -f "$PROFILE_PATH" ] || { echo "Provisioning profile not found: $PROFILE_PATH" >&2; exit 1; }
  cp "$PROFILE_PATH" "$CONTENTS/embedded.provisionprofile"
  chmod 0644 "$CONTENTS/embedded.provisionprofile"
fi

# The extension's profile goes in before the extended attributes are cleared below: a profile
# downloaded from the developer portal carries com.apple.quarantine, and cp copies it along.
if [ -n "$EXTENSION_PROFILE_PATH" ]; then
  [ -f "$EXTENSION_PROFILE_PATH" ] || { echo "Provisioning profile not found: $EXTENSION_PROFILE_PATH" >&2; exit 1; }
  for appex in "$CONTENTS"/PlugIns/*.appex; do
    [ -d "$appex" ] || continue
    cp "$EXTENSION_PROFILE_PATH" "$appex/Contents/embedded.provisionprofile"
    chmod 0644 "$appex/Contents/embedded.provisionprofile"
  done
fi

# Remove Finder / quarantine extended attributes so codesign accepts every file. This runs after
# every file is in the bundle (profiles included) and before anything is signed. App Store
# validation rejects a bundle in which any file keeps com.apple.quarantine (ITMS-91109).
xattr -cr "$TARGET"

# App Store validation (90362) rejects a bundle whose CFBundleExecutable is not its directory's
# name minus the extension, or names a file that is not there.
check_executable() { # BUNDLE
  name="$(basename "$1")"
  name="${name%.*}"
  exe="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$1/Contents/Info.plist")"
  if [ "$exe" != "$name" ] || [ ! -f "$1/Contents/MacOS/$exe" ]; then
    echo "$1: CFBundleExecutable \"$exe\" must be \"$name\" and exist in Contents/MacOS." >&2
    exit 1
  fi
}
check_executable "$TARGET"
for appex in "$CONTENTS"/PlugIns/*.appex; do
  [ -d "$appex" ] || continue
  check_executable "$appex"
done

if [ "$APP_IDENTITY" = "-" ]; then
  TIMESTAMP="--timestamp=none"
else
  TIMESTAMP="--timestamp"
fi

sign() {
  codesign --force --sign "$APP_IDENTITY" "$TIMESTAMP" "$@"
}

WORK="$(mktemp -d)"
LIST="$WORK/files"
trap 'rm -rf "$WORK"' EXIT

# Sets ENTITLEMENTS to what a bundle is signed with. With a real identity and the bundle's
# provisioning profile, that is the base file plus the profile's application and team
# identifiers: without them in the signature TestFlight cannot use the build. An ad-hoc
# signature must not claim them.
entitlements_for() { # BASE_PLIST PROFILE BUNDLE
  ENTITLEMENTS="$1"
  if [ -z "$2" ] || [ "$APP_IDENTITY" = "-" ]; then
    return 0
  fi
  security cms -D -i "$2" > "$WORK/profile.plist"
  app_id="$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.application-identifier' "$WORK/profile.plist")"
  team_id="$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.team-identifier' "$WORK/profile.plist")"
  bundle_id="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$3/Contents/Info.plist")"
  if [ "${app_id#*.}" != "$bundle_id" ]; then
    echo "Provisioning profile $2 is for $app_id, not $bundle_id" >&2
    exit 1
  fi
  ENTITLEMENTS="$WORK/$bundle_id.plist"
  cp "$1" "$ENTITLEMENTS"
  /usr/libexec/PlistBuddy -c "Add :com.apple.application-identifier string $app_id" \
    -c "Add :com.apple.developer.team-identifier string $team_id" "$ENTITLEMENTS"
}

# Sign every inner Mach-O library and helper executable before frameworks and the main bundle.
# App extensions (Contents/PlugIns) are bundles with their own sandbox: they are signed below.
find "$CONTENTS" -type f ! -path "$MAIN" ! -path "$CONTENTS/PlugIns/*" -print > "$LIST"
while IFS= read -r file; do
  desc="$(file -b "$file")"
  case "$desc" in
    Mach-O*executable*)
      sign --entitlements "$ENTITLEMENTS_INHERIT" "$file"
      ;;
    Mach-O*)
      sign "$file"
      ;;
    *)
      continue
      ;;
  esac
done < "$LIST"

# Nested frameworks (e.g. Python.framework) are signed after their inner contents.
find "$CONTENTS" -type d -path '*.framework/Versions/*' ! -name Current -prune -print | while IFS= read -r version; do
  sign "$version"
done

# The Gemini Notebook Safari extension (scripts/build-safari-extension.sh), with its own
# entitlements and, for the App Store, its own provisioning profile.
for appex in "$CONTENTS"/PlugIns/*.appex; do
  [ -d "$appex" ] || continue
  entitlements_for "$ENTITLEMENTS_EXTENSION" "$EXTENSION_PROFILE_PATH" "$appex"
  sign --entitlements "$ENTITLEMENTS" "$appex"
done

entitlements_for "$ENTITLEMENTS_APP" "$PROFILE_PATH" "$TARGET"
sign --entitlements "$ENTITLEMENTS" "$TARGET"
codesign --verify --deep --strict --verbose=2 "$TARGET"

if [ -n "$(xattr -lr "$TARGET" 2>/dev/null | grep 'com.apple.quarantine' || true)" ]; then
  echo "A file in $TARGET still has com.apple.quarantine." >&2
  exit 1
fi

if [ -n "$PKG_OUTPUT" ]; then
  mkdir -p "$(dirname "$PKG_OUTPUT")"
  rm -f "$PKG_OUTPUT"
  if [ -n "$INSTALLER_IDENTITY" ]; then
    productbuild --component "$TARGET" /Applications --sign "$INSTALLER_IDENTITY" "$PKG_OUTPUT"
    pkgutil --check-signature "$PKG_OUTPUT"
  elif [ "$UNSIGNED_PKG" -eq 1 ]; then
    productbuild --component "$TARGET" /Applications "$PKG_OUTPUT"
  else
    echo "Refusing to build $PKG_OUTPUT without --installer-identity (or pass --unsigned-pkg for a dry-run)." >&2
    exit 1
  fi
  echo "Built $PKG_OUTPUT"
fi
