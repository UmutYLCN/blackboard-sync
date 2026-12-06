# blackboardsyncapp.com refresh plan

Task: bbsync-site-plan (scout, plan only). Date: 2026-12-03.
Scope: a plan for the big site refresh that ships once the Mac App Store and Microsoft Store 2.0.0 builds are approved. No code, branch or PR was made.
Steering 001 (handled) added this requirement: an Apple product-page look, smooth 60 fps animation, and a strong showcase of the macOS, Windows and iPad apps with their real features. It is folded into sections 3, 5 and 6.

---

## 0. TL;DR

- Today the site is one page for one product: a free desktop app with a GitHub `.dmg` button and a Microsoft Store badge. The iPad app appears only in the legal and support pages. There is no iPad page, no App Store badge and no smart banner.
- Proposed structure:
  - `/` becomes a family overview: "Your Blackboard, on every device".
  - Three product pages: `/mac`, `/windows`, `/ipad`.
  - The existing `/support`, `/privacy` and `/terms` stay and get a nav refresh.
  - Everything is in EN and TR.
  - **`/mac` and `/windows` are already Worker download redirects** (section 4.1). Before they can become pages, the captain must decide the URLs.
- Visual direction: the "aurora" light background, the SF 800 headline with a blue → violet → burgundy gradient key word, and real app screens in device frames. All of this comes from the approved App Store slides. It replaces today's dark navy and cyan theme.
- Motion: CSS scroll-driven animations (`animation-timeline: view()`), animating only `transform` and `opacity`. An IntersectionObserver fallback covers browsers without support. No library is needed. `prefers-reduced-motion` switches everything off. The site stays static assets on the current Cloudflare Worker.
- `.dmg` retirement must happen in order, and it has one real lockout risk: users on macOS 11 and 12 (section 4.2).
- Work is split into 6 phases (section 9). Phases 1 and 2 can start before the stores approve; phase 3 is gated on approval.

---

## 1. What I did

- Read every file in `site/`: pages, CSS, JS, Worker, `_headers`, `_redirects`, `wrangler.jsonc`, `README.md`, `min-version.json` and the tests.
- Read `src/blackboard_sync/min_version.py`, `updater.py`, `docs/MAC_APP_STORE.md` and `docs/releases/2.0.0.md`.
- Compared the live site with the repo. Commands:
  - `curl -s https://blackboardsyncapp.com/ | diff - site/index.html` printed nothing, so the live home page matches `main` (4f70607).
  - Route status codes, using `curl -w "%{http_code} %{redirect_url}"`:

    | Route | Live answer |
    | --- | --- |
    | `/`, `/tr/`, `/support`, `/terms`, `/privacy`, `/min-version.json`, `/stats.json`, `/robots.txt` | 200 |
    | `/mac` | 302 to `.../releases/download/v1.7.1/Blackboard-Sync-1.7.1.dmg` |
    | `/windows` | 302 to `https://apps.microsoft.com/detail/9nxjcq5jl1kb` |
    | `/sitemap.xml` | 404 |
    | `/ipad` | 404 |

  - `/stats.json` returned `{"total":679,"mac":111,"windows":568,...}`. The `windows` figure is the hard-coded 568 Store downloads.
  - `/robots.txt` is Cloudflare's managed file: `Content-Signal: search=yes,ai-train=no`, with a long list of AI crawlers disallowed. It has no `Sitemap:` line.
- Looked at the design references (read-only):
  - The iPad slides in `data/bbsyncpro-store-design/final/{en,tr}/01–07` and that task's `report.md`, which documents the style tokens.
  - The macOS app captures in `docs/screenshots/` and `docs/images/`, and the Windows WebView2 captures in `docs/screenshots/windows-webui/`.

---

## 2. Current site, page by page

The site uses plain HTML/CSS/JS with no build step. There are 8 HTML pages (4 EN + 4 TR), `styles.css` (863 lines), `script.js` and `worker/index.js`. The CSP is strict: `img-src 'self'`, `script-src 'self'`, no inline scripts and no third-party scripts. No analytics run on the page; the Worker counts `/mac` and `/windows` clicks in Analytics Engine.

### `/` and `/tr/` (`site/index.html`, 109 lines; TR mirror)

- **Head:**
  - Canonical and hreflang tags for EN, TR and x-default.
  - The OG/Twitter image is `raw.githubusercontent.com/.../assets/banner.png`, an external URL at 2048×512, which is the wrong shape for a social card.
  - Title: "Your course files, on your computer automatically."
- **Header:**
  - Pill nav: Features, Installation, GitHub, and an EN/TR switch.
- **Hero:**
  - Eyebrow "For macOS and Windows".
  - H1 "Your course files. Always with you."
  - Two buttons:
    - "Download for macOS (.dmg · Latest version)". It links to the GitHub releases page, and `script.js` rewrites it to the latest `.dmg` via the GitHub API.
    - The Microsoft Store badge, with `href=".../9nxjcq5jl1kb?hl=tr-TR&gl=TR"`. **The English page sends visitors to the Turkish Store locale** (`index.html:57`, pinned in `tests/store_link.py:5`).
  - Download counter ("679 → 600+ downloads").
  - A 1-minute autoplay promo video. The file is `promo-mac-tr.mp4` (Turkish UI) and it plays on the EN page too.
- **Features:** six cards:
  - Automatic downloads (hourly, with notifications)
  - Tidy folders
  - Courses (untick, self-heal)
  - Past terms · Coming soon
  - One-click updates
  - Easy uninstall

  Two of these, "one-click updates" and "easy uninstall", are `.dmg`-only behaviours. In the Store builds the stores handle updates, and the MAS build has no uninstall button.
- **Installation:** "macOS: open the .dmg and drag…" and "Windows: install from the Microsoft Store".
- **Privacy strip:** "Your password stays with you."
- **Footer:** Privacy, Support, Terms, License, GitHub, and the Anthology/Blackboard trademark disclaimer.

### `/support` (143 lines)

- Already covers all builds:
  - `.dmg`, MAS, Windows Store and iPad
  - Pro billing, restore, cancel and refund
  - Gemini Notebook setup on Mac (MAS) and iPad
  - Files app and "Open in" for GoodNotes
  - Account deletion
- Contact goes through GitHub Issues only.

### `/privacy` (235 lines)

- Organised by "five builds": macOS download, Mac App Store, Windows Setup (legacy), Microsoft Store and iPad.
- After retirement it needs the `.dmg` wording reduced to "older direct download".

### `/terms` (77 lines)

- Covers desktop and iPad, including the Pro subscription.

### Plumbing to keep

- **Worker routes:** `/mac`, `/windows`, `/stats.json` and MP4 byte ranges.
- **`min-version.json`:** fetched by the apps. It is served with `no-cache`; `tests/test_min_version.py` checks its schema.
- **`_redirects`:** `/gizlilik` → `/tr/privacy`.
- **Tests that pin current content:**
  - `tests/test_pages.py`: hero heading, download fallback, counter, `/mac` redirect to the `.dmg`.
  - `tests/test_store_link.py`: Windows badge URL.
  - `tests/test_support_pages.py`.

  Every phase below must update these tests in the same PR.

---

## 3. Proposed structure

| Path (EN / TR) | Purpose | Notes |
| --- | --- | --- |
| `/` · `/tr/` | Family overview | Hero, three product tiles, shared "how it works", privacy promise, footer |
| `/mac` · `/tr/mac` | Free Mac app (Mac App Store) | **URL conflicts with the Worker redirect; see Q1** |
| `/windows` · `/tr/windows` | Free Windows app (Microsoft Store) | Same conflict |
| `/ipad` · `/tr/ipad` | Blackboard Sync Pro for iPad (paid) | New |
| `/support`, `/privacy`, `/terms` (+ `/tr/…`) | Existing | Copy edits after retirement; new nav and footer |
| `/download` (optional) | Smart "get the app" redirect | Sends Mac, Windows and iPad visitors to their store, by user agent, with a fallback page. Replaces `/mac` and `/windows` as the link to share (Q2) |
| `/sitemap.xml` | New | All EN and TR pages, with hreflang alternates |

**Navigation:**
- Logo · Mac · Windows · iPad · Support · EN/TR.
- A product page gets a sticky sub-bar with the product name and its store badge, like Apple's local nav.
- GitHub moves to the footer and to the Mac/Windows "open source" line. The iPad app is a separate codebase, so the iPad page should not say "source on GitHub" (Q6).

**How the two products relate (one line used everywhere):**
- **Blackboard Sync** (Mac and Windows) is free and keeps your course files in a folder on your computer.
- **Blackboard Sync Pro** (iPad) is the paid iPad app that brings the same files, plus deadlines, announcements and Gemini Notebook, to your iPad.
- They are separate apps with separate store listings. Nothing syncs between them (they share no account), so the site must not imply cross-device sync (Q5).

---

## 4. Downloads, `.dmg` retirement and `min-version.json`

### 4.1 Store buttons

| Platform | Button | Target | Asset |
| --- | --- | --- | --- |
| Mac | Official "Download on the Mac App Store" badge (black, EN and TR artwork) | `https://apps.apple.com/app/id6840591544` (`MAS_APP_ID` in `src/blackboard_sync/updater.py:71`) | Get the official badge files from Apple's marketing resources and serve them locally (the CSP is `img-src 'self'`) |
| Windows | Existing official Microsoft badge (`assets/microsoft-store-badge-{en,tr}.svg`) | `https://apps.microsoft.com/detail/9nxjcq5jl1kb`. **Drop the hard-coded `?hl=tr-TR&gl=TR` on EN**: use `hl=en-US` on EN or no params; TR keeps `tr-TR` | Already local |
| iPad | Official "Download on the App Store" badge | `https://apps.apple.com/app/id6834083945` | As for Mac |

Rules for the store buttons:
- Use only the official badge artwork, with no restyling. This follows the Apple and Microsoft guidelines (see `site/README.md`).
- Badges link only to our own listings.
- On every page, keep a plain text link next to each badge, such as "Mac App Store ↗", for accessibility.

**Fate of the Worker routes:**
- `/mac` should 302 to the MAS listing once it is live. Today it goes to the `.dmg`.
- `/windows` already goes to the Store.
- If the product pages take these paths, the Worker answers only on, say, `/get/mac` and `/get/windows`, and `run_worker_first` in `wrangler.jsonc` changes to match. Old shared `/mac` links would then open the page instead of downloading. That is acceptable, because the page's main button is the store badge.
- **Decide in Q1.**

### 4.2 `.dmg` retirement: required order

Facts from the code:
- `min_version.py:206-210`: `dmg_retired: true` takes effect only in **direct `.dmg` builds that have `min_version.py`**. That means 2.0.0 and later; `v1.7.1` has no such file (`git show v1.7.1:src/blackboard_sync/min_version.py` fails).
- `docs/releases/2.0.0.md` says the 2.0.0 GitHub `.dmg` is "the final direct `.dmg`", so that it carries this check.
- The latest GitHub release is still `v1.7.1` (`git tag`, and the live `/mac` redirect).
- 1.7.1 users self-update from GitHub `releases/latest` (`updater.py` in v1.7.1).

So the order is:
1. Publish the **2.0.0 `.dmg` GitHub release**, so 1.7.1 users auto-update into a build that can read `dmg_retired`. *(Captain's call on timing, Q3.)*
2. Wait until the MAS 2.0.0 listing is **live**. Then set `"mas_url": "https://apps.apple.com/app/id6840591544"` (or `macappstore://apps.apple.com/app/id6840591544`; both pass `valid_mas_url`).
3. Allow a soak period so most `.dmg` users reach 2.0.0 (Q3). Then set `"dmg_retired": true`, switch `/mac` to the MAS, remove the `.dmg` button and `script.js`'s GitHub-API rewrite, and remove `api.github.com` from the CSP `connect-src`.
4. **Lockout risk:** the MAS build needs **macOS 13**, while the `.dmg` supports **macOS 11** (`docs/MAC_APP_STORE.md` table). The `dmg_retired` check ignores the OS version (`min_version.py:207`). Flipping it would stop syncing for macOS 11–12 users and send them to a store page they cannot install from. The captain must choose (Q4):
   - (a) accept this;
   - (b) ship a code change first that skips retirement below macOS 13;
   - (c) keep 2.0.0 `.dmg` downloadable from a small "older Macs" link.
5. Also bump `minimum` (today `1.7.2`) only with intent. Raising `minimum.macos` above 2.0.0 later affects `.dmg` users too.

### 4.3 Download counter

- The `/stats.json` total comes from GitHub `.dmg`/`.exe` asset counts plus the hard-coded 568 Store downloads (`worker/index.js:14`).
- After retirement this figure goes stale, and Apple and Microsoft do not expose live counts.
- Recommendation: **remove the counter** from the redesigned pages, and remove `/stats.json` with it (or keep it unused) (Q7).

---

## 5. Page content (EN copy direction; TR mirrors it)

The features below come from the code, the docs and the store slides; none are invented. Mark the claims to verify at write time.

### 5.1 Home `/`

1. **Hero:**
   - "Your Blackboard. On every device."
   - Sub: "Course files, deadlines and announcements, downloaded and organised for you."
   - Three device silhouettes (MacBook, PC window, iPad) showing real screens.
   - Three store badges.
2. **Product tiles (3):**
   - Mac · Free
   - Windows · Free
   - iPad · Blackboard Sync Pro · Subscription

   Each tile shows one screenshot and "Learn more ›".
3. **How it works:** pick your school (193 built-in universities, or type your Blackboard address) → sign in on your school's own page, MFA included → choose courses → files arrive in tidy folders.
4. **Privacy promise:** the password is typed only on the school's page and never stored; no analytics or tracking in the apps. Link to `/privacy`.
5. **FAQ (short):**
   - Is it official? No; use the trademark disclaimer.
   - Which device should I use?
   - Is the Mac app still free? Yes.

### 5.2 Mac `/mac` (free, Mac App Store; macOS 13+)

Feature sections, in scroll order. Sources: `docs/MAC_APP_STORE.md`, `docs/USAGE.md`, `docs/releases/2.0.0.md` and the current site.

1. **Automatic sync:** checks Blackboard every hour in the background, downloads new files and sends a notification. Menu bar icon for quick status.
2. **Tidy folders:** a `University/<term>/<course>` structure in a folder you choose. MAS keeps persistent access through a security-scoped bookmark.
3. **Home at a glance:** recent downloads with colored course codes and NEW badges, plus announcements and upcoming deadlines (`docs/screenshots/recent-new-*`, `announcements-*`).
4. **Courses:** pick the courses you want; deleted or damaged files come back.
5. **Calendar and deadlines,** with optional Google Calendar sync to a separate "Blackboard Deadlines" calendar (`docs/images/calendar-*`).
6. **Gemini Notebook:** send course files to Google NotebookLM through Safari and the app's Safari extension. Runs only when you press the button.
7. **AI study session:** start your AI tool (e.g. Antigravity CLI) in your term folder from Home or the menu bar.
8. **Sign-in:** in-app school sign-in with MFA. The app never sees your password.
9. **Languages:** EN, TR, ES, FR, DE, AR (right-to-left).
10. **Try the demo** without an account.
11. **Updates** through the App Store.

The "Past terms · Coming soon" card should be dropped or kept (Q8).

### 5.3 Windows `/windows` (free, Microsoft Store)

The same core sections as Mac, using the Windows WebView2 captures (`docs/screenshots/windows-webui/`: start, up-to-date, activity, calendar, courses, settings). Windows-specific points:
- System tray icon.
- Light/dark theme setting (USAGE "Theme (Windows)").
- Gemini Notebook through the app's own Google sign-in.
- AI study session.
- Updates through the Microsoft Store.
- Google Calendar.

**Verify:** whether "Start at login" and notifications behave the same on Windows before claiming them.

### 5.4 iPad `/ipad` (Blackboard Sync Pro, paid)

Sections follow the 7 approved store slides (EN/TR finals exist; their headlines can be reused):

1. Hero: "No more one-by-one downloads. It's all on your iPad." with chips Course files · Course folders · Deadlines · Announcements (slide 01).
2. Pick your school: 193 built-in universities (02).
3. Choose your courses (03).
4. Sync activity (04).
5. Calendar and deadlines (05).
6. Announcements (06).
7. Gemini Notebook via the Safari extension: "You see and confirm every file before it goes." (07, editorial serif).
8. Files app integration, plus Open in GoodNotes and Notability (from `/support`).
9. Sign in with Apple or Google; school sign-in kept separate.
10. **Pricing block:**
    - Pro Monthly / Pro Yearly.
    - "Prices shown in the App Store".
    - Free download; Pro unlocks the features.
    - Links to Terms (subscription section) and Support (cancel/restore).

    Show prices only if the captain wants them hard-coded (Q9). Prices vary by storefront, so the default is not to list them.
11. Note: landscape only; iPadOS version requirement **TBD** (Q10).

---

## 6. Visual direction and motion

### 6.1 Look (from the approved store sets)

- **Background:** the "aurora" (blue top-left, lilac right, pink bottom on `#F7F8FD`), the same as the iPad and macOS App Store slides (`data/bbsyncpro-store-design/report.md:16`). Use a light theme by default. A dark variant for `prefers-color-scheme: dark` is optional (Q11).
- **Type:**
  - System font stack (`-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", …`).
  - Headlines in weight 800 with −0.02em tracking, at very large sizes (clamp ~48–112 px).
  - The key word gets the blue → violet → burgundy gradient (`background-clip: text`).
  - One editorial serif moment for Gemini Notebook (New York → `ui-serif, Georgia` fallback).
  - No webfonts, so nothing slows loading.
- **App screens:**
  - Real captures only, re-exported at 2× in AVIF/WebP with a PNG fallback.
  - Frames are self-drawn CSS/SVG device outlines (thin dark bezel, as in the store slides), not Apple's device artwork. This avoids trademark and licensing issues.
  - Mac screens get a window chrome, Windows screens a Win11-style window, and iPad screens a landscape tablet outline.
- **Components:** glass check chips (slide 01), course-code color pills (CSE303 purple, CSE301 green, …) as decorative motifs, rounded 20–28 px cards.
- **Icon:** the new blue-folder macOS icon (PR #209) and the iPad icon. Regenerate `logo-128/256.png` and the favicon, and make a 1200×630 OG image per page, served locally.

### 6.2 Apple-style storytelling per product page

1. Huge headline, then the device sliding up into view.
2. A **pinned scene**: the device stays sticky while 3–4 feature captions scroll past and the screen inside crossfades between captures (Home → Courses → Calendar → Announcements).
3. A feature grid: tiles with short copy and small screenshots.
4. A Gemini Notebook "zoom" moment: the confirm card scales up out of the screen, mirroring slide 07.
5. A closing CTA band with the store badge.

### 6.3 How it stays at 60 fps

- Animate **only `transform` and `opacity`**; never width, height, top, filter or box-shadow on scroll. Use `will-change` only on the few pinned layers, set while active.
- **Primary technique:** CSS scroll-driven animations (`animation-timeline: view()` / `scroll()`, `animation-range`). These run off the main thread in Chromium and are now in Safari. Wrap them in `@supports (animation-timeline: view())`.
- **Fallback:** a small `IntersectionObserver` (~1 KB) that toggles a class for one-shot reveal transitions. There is no per-frame scroll JS and no `scroll` listeners.
- **No animation library by default.** If one is ever needed, use Motion One / `motion` mini (~3 KB), self-hosted to fit the CSP. Avoid GSAP and ScrollTrigger unless a scene truly needs scrubbed timelines (Q12).
- **Screen crossfades:** stacked `<img>`s with opacity only, with sizes and `decoding="async"` set. Lazy-load everything below the fold; give the hero image `fetchpriority="high"`.
- **Video:**
  - Short muted loops (H.264 MP4 plus an optional WebM/AV1) with `playsinline` and a poster.
  - Play/pause on visibility through IntersectionObserver.
  - Keep the existing Worker byte-range route.
  - Make **EN and TR versions**: today the EN page plays the TR video.
- **`prefers-reduced-motion: reduce`:** all reveals become static, nothing pins or crossfades, and videos show their poster with controls. Without JS, the page is fully readable and static.
- **Performance budget per page** (Cloudflare static assets, HTTP/3, edge cached):

  | Item | Budget |
  | --- | --- |
  | HTML + CSS | ≤ 60 KB gzip |
  | JS | ≤ 10 KB |
  | Above-the-fold images | ≤ 300 KB |
  | Total first load (excluding lazy media) | ≤ 1 MB |
  | LCP | < 2.0 s on 4G |
  | CLS | < 0.05 |
  | INP | < 200 ms |

  Check with Lighthouse in CI (the Website workflow already runs Playwright), plus a manual DevTools Performance trace at 4× CPU throttling to confirm no long frames.
- **Caching:** `assets/*` are already cached for a day. Use content-hashed or versioned filenames for new media, as README already requires for changed video.

---

## 7. EN + TR

- Keep the current model: complete static HTML per language under `/` and `/tr/`, with hreflang on every page, and an EN/TR switch that goes to the matching page. The no-JS behaviour is already tested in `test_language_navigation_keeps_the_corresponding_page`.
- Every screenshot and video needs EN and TR captures. The iPad slides and Windows captures already exist in both; the Mac set needs EN and TR recaptures of the 2.0.0 UI.
- Store links per language: Apple links are locale-neutral; the Microsoft link uses `hl=en-US` or `hl=tr-TR`.
- Copy is written in EN first, then TR, by the same reviewer-checked process used for the iPad slides. Turkish needs native review, especially of the headlines.
- The desktop app now speaks ES, FR, DE and AR as well. More site languages are out of scope unless the captain wants them (Q13).

---

## 8. SEO and smart banner basics

- **Smart App Banner:** `<meta name="apple-itunes-app" content="app-id=6834083945">` for the iPad app, on `/ipad` and `/`. Safari shows it only on iPhone and iPad; Mac Safari ignores it. Do not put the Mac app ID there: on an iPad the banner would point at an app that cannot install. Adding it does not need a CSP change.
- **Microsoft:** no standard banner. Use the badge only.
- **Per page:** a unique `<title>` and meta description, canonical, hreflang (en, tr, x-default), and `og:image` at 1200×630 hosted on our own domain. Drop the `raw.githubusercontent` reference.
- **JSON-LD `SoftwareApplication`:** one block each for Mac (`operatingSystem: macOS 13`, `offers.price: 0`), Windows (`price: 0`) and iPad (no hard-coded price, or `offers` omitted). Note: `script-src 'self'` does not block `type="application/ld+json"`, which is data, not script.
- **Files:** add `sitemap.xml`, and add a `Sitemap:` line to robots. robots.txt is Cloudflare-managed today, so check in the dashboard whether a custom one can coexist (Q14).
- **Target keywords:** "Blackboard download all files", "Blackboard course files Mac", "Blackboard iPad", and Turkish equivalents ("Blackboard dosyaları indir").
- **Redirects:** keep `/gizlilik`. If `/mac` and `/windows` become pages, keep the old download behaviour on new `/get/*` paths.

---

## 9. Phased order of work (each phase is one later ship task / PR)

| # | Phase | Gate | Contents |
| --- | --- | --- | --- |
| 1 | **Foundations and design system** | None; can start now | New CSS tokens (aurora, type scale, gradient text, cards, chips); header/nav/footer; locally served official badges (Apple ×2 langs, Microsoft fixed locale); new logo, favicon and OG images; reduced-motion and IntersectionObserver base (≤ 10 KB JS). Apply to the existing legal and support pages so nothing breaks. Update `test_pages.py` and `test_store_link.py` |
| 2 | **iPad page** `/ipad` + `/tr/ipad` | None; the app is live | The first full product page and the motion prototype (pinned scene, crossfades, Notebook zoom). Smart App Banner. JSON-LD. A performance budget check in CI |
| 3 | **Home overview + Mac and Windows pages** | Q1 decided; content can be built before approval but **merges after MAS and MS Store approval** | Three product tiles, Mac/Windows feature sections with new EN/TR 2.0.0 captures and short loops, a new Worker route layout (`/get/*` or whatever Q1 decides) and `run_worker_first` update; remove the `.dmg` hero button, `script.js` GitHub rewrite, counter (Q7) and `api.github.com` from the CSP |
| 4 | **`.dmg` retirement switch** | After the 2.0.0 `.dmg` GitHub release + MAS live + soak (Q3) + Q4 decided | `min-version.json`: `mas_url` → id6840591544, then `dmg_retired: true` in a separate commit; `/mac`/`/get/mac` → MAS; tests in `test_min_version.py` and `test_pages.py` |
| 5 | **Support, Privacy and Terms copy pass** | After phase 4 | Reword "five builds" so `.dmg` reads as legacy; update "How do I update" and the uninstall sections; consistent product naming |
| 6 | **SEO finish and launch QA** | After phase 3 | `sitemap.xml`, robots sitemap line, Search Console / Bing Webmaster submission, Lighthouse ≥ 95 on all pages in both languages, real-device checks (iPad Safari banner, Windows Edge, Mac Safari), and a 60 fps trace check |

Phase 3 can be built on a branch while stores review, then merged on approval.

---

## 10. Open questions for the captain

1. **URLs:** should `/mac` and `/windows` become product pages, with download redirects moving to `/get/mac` and `/get/windows`? Or should the pages be `/macos` and `/win` and the redirects stay as they are? Recommendation: pages at `/mac` and `/windows`, redirects at `/get/*`.
2. Add a single shareable smart link `/download` that picks the store by device?
3. **Timing:** when to publish the 2.0.0 `.dmg` GitHub release (the "final `.dmg`")? And how long a soak before `dmg_retired: true` (for example 2–4 weeks after MAS approval)?
4. **macOS 11–12 users:** flipping `dmg_retired` stops their syncing and sends them to a MAS build that needs macOS 13. Accept, add an OS check in code first, or keep a 2.0.0 `.dmg` link for older Macs?
5. **Positioning:** are desktop and iPad presented as one family ("Blackboard Sync") with "Pro" only on iPad? Confirm that nothing should suggest cross-device sync.
6. Should the iPad page mention open source? The desktop is on GitHub; the iPad app's repo is separate.
7. Remove the download counter and `/stats.json`?
8. "Past terms · Coming soon": drop it from the new pages, or keep it?
9. Show iPad prices on the site, or "see the App Store"? Is there a free trial or free tier to mention?
10. Minimum iPadOS version and whether iPhone is planned. This affects copy ("iPad only").
11. Light only, or also a dark site theme? The store slides are light; the current site is dark.
12. Is any library acceptable for motion (Motion One ~3 KB), or pure CSS plus IntersectionObserver only? Recommendation: pure CSS first.
13. Is the site staying EN+TR only, or adding ES, FR, DE or AR to match the desktop app?
14. Keep Cloudflare's managed robots.txt (it blocks AI crawlers) and add a sitemap line, or replace it with our own?
15. Who records the new EN and TR Mac 2.0.0 promo loops? The old one is TR only, and the live EN page plays the Turkish video.

---

## 11. Small issues found today (can ship independently, before the refresh)

- `site/index.html:57`: the EN Microsoft Store link has `?hl=tr-TR&gl=TR`, so English visitors get a Turkish Store page. The fix is an EN-specific URL in `tests/store_link.py` and in the page.
- The EN home page plays `promo-mac-tr.mp4` (Turkish UI).
- The OG image is an external 2048×512 banner on `raw.githubusercontent.com`, which crops badly as a social card.
- There is no `sitemap.xml` (404) and no Smart App Banner, even though the iPad app is live.
