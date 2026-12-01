# Mac App Store package (`mas`)

`Blackboard Sync.app` can be built as a sandboxed Mac App Store (`mas`) flavor
alongside the notarized Developer ID `.dmg` (`direct`, see [SIGNING.md](SIGNING.md))
and the Microsoft Store MSIX (`msstore`, see [MSIX.md](MSIX.md)).

The Mac App Store build is **free** (no in-app purchase, no trial). At runtime
`blackboard_sync.licensing.current_distribution()` returns `"mas"` whenever the
app carries its bundled `assets/mas-distribution` marker, runs inside an
`APP_SANDBOX_CONTAINER_ID` container, or has `BBSYNC_DISTRIBUTION=mas` set in
the environment.

## How the `mas` flavor differs from the direct `.dmg`

| Area | Direct `.dmg` (`direct`) | Mac App Store (`mas`) |
| --- | --- | --- |
| Bundle ID | `io.github.umutylcn.blackboard-sync` | `com.blackboardsyncapp.mac` (override via `BBSYNC_MAS_BUNDLE_ID`) |
| Minimum macOS | 11.0 | 13.0 (`SMAppService.mainApp`) |
| App data folder | `~/Library/Application Support/blackboard-sync` | `~/Library/Containers/<bundle-id>/Data/Library/Application Support/blackboard-sync` |
| First-launch onboarding | School + default `~/Documents/University` prefilled | School and download folder start empty; student picks school, then chooses download folder via `NSOpenPanel` (`files.user-selected.read-write`); **no sync ever runs before a folder is chosen** |
| Folder persistence | Plain path in `settings.json` | App-scoped security-scoped bookmark in `dest-bookmark.json` (`files.bookmarks.app-scope`), resolved and activated on every launch and CLI `sync` run; changing folder in Settings re-creates the bookmark |
| Sign-in & silent SSO refresh | External Chromium via CDP + Playwright fallback to `WKWebView` | In-app `WKWebView` (`inapp_macos.py`) with persistent `WKWebsiteDataStore` only; Playwright and Node.js are excluded from the bundle |
| Start at login | `~/Library/LaunchAgents/*.plist` | `SMAppService.mainApp` (opt-in, off by default per Guideline 2.4.5(iii)) |
| App updates & removal | GitHub Releases self-updater + Trash uninstaller | Self-updater and GitHub checks disabled; App Store delivers updates (`updater.store_update_url()` opens the App Store page for minimum-version prompts) |
| AI study session card | Launches Terminal / iTerm2 (`osascript`) | Starts the tool in the chosen terminal through a helper script the student installs once (see [AI study session helper](#ai-study-session-helper)); copying the command is the last resort |
| Gemini Notebook | External Chromium Google sign-in; the `notebooklm-py` library adds files, after each sync if the student wants | Through **Safari** and the app's own Safari Web Extension (see [Gemini Notebook through Safari](#gemini-notebook-through-safari)); the library is excluded. Runs only when the student taps the card's button, never after a scheduled sync |
| App Review Demo Mode | Not shown by default | **Try the demo** button on the Get started screen runs the real sync engine offline against built-in sample courses, PDFs, announcements, and deadlines (`demo.py`) |

## Entitlements

| File | Used on | Keys |
| --- | --- | --- |
| `packaging/entitlements/mas.plist` | `Blackboard Sync.app` | `com.apple.security.app-sandbox`, `com.apple.security.network.client`, `com.apple.security.network.server` (loopback listener for Google Calendar OAuth 2.0 in `gcal.py`), `com.apple.security.files.user-selected.read-write`, `com.apple.security.files.bookmarks.app-scope` |
| `packaging/entitlements/mas-inherit.plist` | Any nested helper executable | `com.apple.security.app-sandbox`, `com.apple.security.inherit` |
| `packaging/entitlements/mas-safari-extension.plist` | `Contents/PlugIns/Blackboard Sync Extension.appex` | `com.apple.security.app-sandbox` |

Neither `com.apple.security.automation.apple-events` nor `com.apple.security.cs.allow-jit` is requested.

## AI study session helper

App Sandbox lets the app neither send a terminal AppleScript (Terminal and iTerm2 declare no
`com.apple.security.scripting-targets` access groups, so only a temporary Apple Events exception
would do) nor hand Terminal a `.command` file it wrote (Gatekeeper refuses a quarantined script).
So the card uses Apple's route for sandboxed apps, `NSUserUnixTask` (`mas_ai_helper.py`), and needs
no extra entitlement:

- **One-time permission.** The first click on a tool shows **Set up…** on the card. It opens an
  `NSOpenPanel` on `~/Library/Application Scripts/<bundle id>` (the app can read that folder but
  never write it unasked), worded as a permission request and kept on that folder; **Allow** writes
  `Blackboard Sync AI Launcher.sh` there and starts the tool. **Copy command instead** is the last resort.
- **The script** is generated from `ai_launcher.TOOLS`. It lists the installed tools (`tools`) and
  starts one (`open`) in Terminal, iTerm2, Ghostty, WezTerm, kitty or Alacritty, in an existing folder,
  with the same `.command` file and resume fallback as the direct build. It refuses any tool or
  terminal not on its list. An installed copy that differs from the current text counts as missing,
  so a new version asks for the setup again.

## Local sandboxed build (no Apple certificates required)

macOS `secinitd` enforces the full App Sandbox on an ad-hoc signed `.app` bundle
when none of the entitlements are provisioning-restricted:

```sh
./scripts/build-mas.sh
```

Verify the packaged self-tests inside the real sandbox container:

```sh
"dist/Blackboard Sync.app/Contents/MacOS/Blackboard Sync" --check-login-runtime
"dist/Blackboard Sync.app/Contents/MacOS/Blackboard Sync" --check-note-pdf
"dist/Blackboard Sync.app/Contents/MacOS/Blackboard Sync" --check-mas-sandbox
"dist/Blackboard Sync.app/Contents/MacOS/Blackboard Sync" --check-notebooklm
pluginkit -mAvvv -p com.apple.Safari.web-extension | grep blackboard-sync
```

Open `"dist/Blackboard Sync.app"` to test onboarding, `NSOpenPanel` security-scoped
bookmarks, **Try the demo**, in-app `WKWebView` sign-in, and notifications inside
`~/Library/Containers/com.blackboardsyncapp.mac/Data`.

## Gemini Notebook through Safari

App Sandbox lets the app neither drive a browser nor read Google's cookies, and Google refuses
embedded web views. So the `mas` build ships a Safari Web Extension
(`packaging/safari-extension`, built into `Contents/PlugIns/Blackboard Sync Extension.appex`
by `scripts/build-safari-extension.sh`, bundle ID `<app bundle ID>.SafariExtension`).

- The extension runs only on `notebook.google.com` and `notebooklm.google.com`. It makes the
  same few Gemini Notebook calls `notebooklm/gateway.py` makes with the library, from the
  page itself, so Safari uses the student's own Google session. The app never sees a Google
  cookie, token or password; `notebooklm/safari.json` only records when setup succeeded.
- The app and the page talk over a loopback bridge (`notebooklm/safari.py`; the existing
  `network.server` entitlement). The app opens Safari at the notebook page with the bridge's
  port and a one-time token in the address fragment, which never leaves the browser. The
  extension's background page relays every request, because Safari does not let a page
  reach `127.0.0.1`.
- **One-time setup** (the card's **Set up** button, or Settings > Gemini Notebook > **Set up…**)
  opens a small setup window that floats beside Safari with four numbered steps, done in order.
  Each step says exactly what to do, has a button that does it where the app can, and ticks
  itself off when it is done (`notebooklm/safari_setup.py`, drawn by
  `menubar/safari_setup_window.py`):
  1. **Turn on the Safari extension**: asked of Safari every second
     (`SFSafariExtensionManager.getStateOfSafariExtension`); **Open Safari Settings** shows it
     (`SFSafariApplication.showPreferencesForExtension`). That query is never the only evidence:
     in an ad-hoc build it fails over XPC (`NSCocoaErrorDomain` 4097), which counts as "cannot
     say", not "not listed". Then the notebook page opens at once and the extension reaching the
     bridge from it ticks the step, or the student presses **Continue**.
  2. **Allow it on notebook.google.com**: the app opens the page by itself once the extension is
     on. Safari tells no app which sites an extension may use, so this is seen indirectly: the
     extension's script, once allowed, reaches the app's bridge as the page loads. The extension
     also reloads the notebook tab when the permission is granted.
  3. **Sign in to Google in Safari**: the page's first call fails with "login" until someone is.
  4. **Connect**: the page lists the student's notebooks, and the app is marked connected.

  No step waits in silence: after a short wait (20 s to 2 min) the step says what is still
  missing in orange and offers its button again. A test build without an App Store receipt also
  explains Safari > Settings > Developer > **Allow unsigned extensions** when Safari does not list
  the extension, with a button that opens Safari itself (no app can open Safari's Developer pane,
  and its Extensions pane is empty until then); the store build never shows that. Settings > Gemini Notebook is one row:
  **Connected through Safari** with **Disconnect**, or **Not set up** with **Set up…**. A run
  that finds the extension off, or a page that does not answer, stops with a message naming the
  missing step, and the card offers the setup again.
- **Until that setup has finished once**, the card is a calm invitation (normal colours, one line,
  **Set up**), never a warning: the student may simply not want Gemini Notebook. No run tries it
  (`runner.run` returns at once and records nothing), and a `safari.json` mark from a build
  before the guided setup does not count. The warning style is kept for a setup that worked and
  has since broken; its message wraps on the card instead of being cut off.
- **Two copies of the extension** (test builds side by side) can both run on the page. Each
  request goes to exactly one page, so nothing is added twice, and the bridge serves only its
  own extension's protocol version (`safari.PROTOCOL`, sent as `X-BBSync-Version`): an older
  copy is turned away and cannot count as proof that the extension is on.
- **A run** starts only from the card's button. Safari comes to the front on the notebook page
  and shows a banner as each file goes in. The tab closes by itself when the run ends.

A local ad-hoc build only loads the extension with Safari > Settings > Developer >
**Allow unsigned extensions** ticked; Safari clears that whenever it quits.

## Building and signing the `.pkg` for App Store Connect

### One-time certificate & profile setup

1. **Bundle ID (App ID):** In <https://developer.apple.com/account/resources/identifiers/list>,
   register an explicit macOS App ID matching `com.blackboardsyncapp.mac`
   (or your chosen bundle ID, passed as `BBSYNC_MAS_BUNDLE_ID`).
2. **Certificates** (<https://developer.apple.com/account/resources/certificates/list>):
   - **Apple Distribution** (or **Mac App Distribution** / `3rd Party Mac Developer Application`) — signs the `.app` bundle and its inner Mach-O binaries.
   - **Mac Installer Distribution** (`3rd Party Mac Developer Installer`) — signs the `.pkg` installer built by `productbuild`.
3. **Provisioning Profile** (<https://developer.apple.com/account/resources/profiles/list>):
   - Create a **Mac App Store** provisioning profile for that App ID and your Apple Distribution certificate, and download `Blackboard_Sync_MAS.provisionprofile`.
   - Register a second App ID for the Safari extension, `com.blackboardsyncapp.mac.SafariExtension`,
     and download its own Mac App Store profile, `Blackboard_Sync_MAS_Safari_Extension.provisionprofile`.
4. **Numeric App ID:** `MAS_APP_ID` in `src/blackboard_sync/updater.py` holds the app
   record's Apple ID (`BBSYNC_MAS_APP_ID` overrides it at run time), so
   `updater.store_update_url()` links directly to
   `macappstore://apps.apple.com/app/id<APP_ID>`; without an ID it falls back to the
   generic `macappstore://showUpdatesPage`.

### Build, sign, and package command

With both certificates in your keychain and the downloaded `.provisionprofile`:

```sh
BBSYNC_GOOGLE_OAUTH_CLIENT_FILE=.bbsync/google-oauth-client.json \
BBSYNC_REQUIRE_GOOGLE_OAUTH=1 \
BBSYNC_MAS_BUNDLE_ID="com.blackboardsyncapp.mac" \
BBSYNC_MAS_BUILD_NUMBER="2" \
MAS_APP_IDENTITY="Apple Distribution: Your Name (H4JR94W8MJ)" \
MAS_INSTALLER_IDENTITY="3rd Party Mac Developer Installer: Your Name (H4JR94W8MJ)" \
MAS_PROVISIONING_PROFILE="/path/to/Blackboard_Sync_MAS.provisionprofile" \
MAS_EXTENSION_PROVISIONING_PROFILE="/path/to/Blackboard_Sync_MAS_Safari_Extension.provisionprofile" \
  ./scripts/build-mas.sh
```

Or sign and package an already-built `dist/Blackboard Sync.app` directly:

```sh
./scripts/sign-mas.sh "dist/Blackboard Sync.app" \
  --app-identity "Apple Distribution: Your Name (H4JR94W8MJ)" \
  --installer-identity "3rd Party Mac Developer Installer: Your Name (H4JR94W8MJ)" \
  --provisioning-profile "/path/to/Blackboard_Sync_MAS.provisionprofile" \
  --extension-provisioning-profile "/path/to/Blackboard_Sync_MAS_Safari_Extension.provisionprofile" \
  --pkg-output "dist/Blackboard-Sync-2.0.0-mas.pkg"
```

This embeds `Contents/embedded.provisionprofile`, signs every inner Mach-O binary
and framework inside-out, signs the Safari extension with
`packaging/entitlements/mas-safari-extension.plist` (and its own profile), signs `Blackboard Sync.app` with `packaging/entitlements/mas.plist`,
verifies the bundle with `codesign --verify --deep --strict`, builds
`dist/Blackboard-Sync-<version>-mas.pkg` via `productbuild --component "dist/Blackboard Sync.app" /Applications --sign ...`,
and checks the installer signature with `pkgutil --check-signature`.

With a real identity and a profile, the app and the extension are also signed with that
profile's `com.apple.application-identifier` and `com.apple.developer.team-identifier`
(TestFlight needs them); signing fails if the profile is for another bundle ID. The spec
also strips the `itms-services` scheme from the bundled `urllib.parse`, which App Review
rejects (`packaging/mas_compliance.py`).

Upload the resulting `.pkg` to App Store Connect with **Transporter** (or
`xcrun altool --upload-package ...`). Note that locally launching an `.app` signed
with an `Apple Distribution` certificate fails with `EXC_CRASH (Code Signature Invalid)`
on macOS by design — use the default ad-hoc (`-`) or an `Apple Development` identity
for local testing, and `Apple Distribution` + `3rd Party Mac Developer Installer`
for the `.pkg` uploaded to App Store Connect.
