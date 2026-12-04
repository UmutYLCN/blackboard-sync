# Blackboard Sync promotional site

English and Turkish promotional pages with local assets, plain HTML/CSS/JavaScript, and no build or dependencies.

Preview from the repository root:

```sh
python3 -m http.server 8000 --directory site
```

Open http://localhost:8000. The macOS button links to the `/mac` short link; `script.js` only fills in its version label, from `releases.json` and, when that fails, from GitHub's latest release. No analytics or trackers are included.

The Windows download button (`#download-windows`) is the Microsoft Store listing, not a GitHub asset, and `script.js` never rewrites it.exe` installer. The Store URL lives in `tests/store_link.py`, and `tests/test_store_link.py` (standard library only, no server needed) fails if either home page stops linking the button to it or if `script.js` or the Worker could rewrite it.

The Windows button shows Microsoft's official Store badge, light variant: `assets/microsoft-store-badge-en.svg` (English) and `assets/microsoft-store-badge-tr.svg` (Turkish). These are byte-for-byte copies of <https://get.microsoft.com/images/en-us%20light.svg> and <https://get.microsoft.com/images/tr%20light.svg>, downloaded on 2026-11-11 from the badge creator at <https://apps.microsoft.com/badge>. They are served locally because the CSP allows images only from `'self'`. The terms are on that page, under "Guidelines & best practices" and in its FAQ, and in Microsoft's Trademark and Brand Guidelines (<https://www.microsoft.com/en-us/legal/intellectualproperty/trademarks>). They say: use the badge only to link to your own Store listing; do not stretch, recolor, crop or otherwise modify it; scale it only in proportion; keep clear space around it. Microsoft can change the badge design, so download it again from the badge creator when that happens.

Short download links `/mac` and `/windows` and the public download counter route `/stats.json` are handled by a small Worker (`worker/index.js`). For `/mac`, it answers with a 302 to the macOS link in `releases.json` (see below); only when the manifest is unreadable does it read the latest release from the GitHub API (cached five minutes) and redirect to its `.dmg` asset, or to the latest release page when that fails too. `/windows` answers with a 302 to the Windows link in `releases.json`, the Microsoft Store listing (no Windows file is published on GitHub; the built-in Store link is the fallback) and still records the click. For `/stats.json`, it sums `.dmg` and `.exe` download counts across all GitHub releases (plus the 568 Microsoft Store downloads as of 2026-11-11), returns `{total, mac, windows, updated}`, caches the result for one hour with the Cache API, and falls back to the last cached value or `503` on upstream errors. The home pages load `/stats.json` to show the total rounded down to the nearest hundred with a plus sign (staying hidden when the request fails, JavaScript is disabled, or the total is below `100`). The Worker also answers byte ranges for the promo MP4. Every other path is served as a static asset without running the Worker. To try the links locally:

```sh
cd site
npx wrangler@4.149.0 dev --persist-to ../.wrangler/state
```

Keeping local state outside `site/` stops the dev server from reloading on its own writes.

## Download statistics

The Worker writes an event to the `downloads` Analytics Engine dataset (`DOWNLOADS` binding) for each `/mac` or `/windows` request using `ctx.waitUntil`. Data points record:

- `blob1`: target platform (`mac` or `windows`)
- `blob2`: visitor country code from `request.cf.country` (e.g. `TR`, `US`)
- `blob3`: referrer hostname only (e.g. `blackboardsyncapp.com`)
- `blob4`: `site` (the website's buttons, the default) or `app` (an in-app update download, link `/mac?source=app`); events from before this field existed have it empty and count as `site`
- `double1`: `1` (download counter)

No cookies, user IP addresses, or full referrer URLs are stored.

### SQL query

Read downloads per day and platform using the Cloudflare Analytics Engine SQL API:

```sql
SELECT
  toStartOfDay(timestamp) AS day,
  blob1 AS platform,
  sum(_sample_interval) AS downloads
FROM downloads
WHERE timestamp >= NOW() - INTERVAL '30' DAY
GROUP BY day, platform
ORDER BY day DESC, platform ASC
```

Query the API directly with `curl`:

```sh
curl -X POST "https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/analytics_engine/sql" \
  -H "Authorization: Bearer <API_TOKEN>" \
  -H "Content-Type: text/plain" \
  -d "SELECT toStartOfDay(timestamp) AS day, blob1 AS platform, sum(_sample_interval) AS downloads FROM downloads WHERE timestamp >= NOW() - INTERVAL '30' DAY GROUP BY day, platform ORDER BY day DESC, platform ASC"
```

### Creating the read-only API token

1. Go to **My Profile** > **API Tokens** in the Cloudflare dashboard (<https://dash.cloudflare.com/profile/api-tokens>).
2. Click **Create Token**, then choose **Create Custom Token** at the bottom.
3. Give the token a name (e.g. `Downloads Analytics Reader`).
4. Under **Permissions**, select **Account** > **Account Analytics** > **Read**.
5. Under **Account Resources**, choose **Include** > **All accounts** (or your specific account).
6. Click **Continue to summary**, then **Create Token**, and save the generated token.

Browser checks run in the Website GitHub Actions workflow against Wrangler's
real asset server, including EN/TR navigation without JavaScript, narrow screens,
download API failures and the legacy privacy redirects. With the server above
running and pytest/Playwright plus Chromium installed, run
`python -m pytest -q site/tests` from the repository root. Screenshots are attached
to the workflow run; tests and test caches are excluded from published assets.

English stays at `/` and `/privacy`. Turkish is served at `/tr/` and `/tr/privacy`
from `tr/index.html` and `tr/privacy.html`. The EN/TR links in the header switch to
the corresponding page, and internal links keep the current language. These are
complete HTML pages with translated metadata and alternate-language links; they
work without JavaScript or browser storage. Both languages use the same CSS,
download-link script, video and images. The header scrolls with the page.

`_redirects` sends the old Turkish address `/gizlilik` (and `/gizlilik.html`) to
`/tr/privacy` with a 301. Extensionless paths and redirects are handled by
Cloudflare's asset server, so check them with `wrangler dev` rather than
`python3 -m http.server`.

The production site is served at <https://blackboardsyncapp.com/>. The root domain is
attached to the existing Cloudflare Worker as a custom domain; `/privacy` serves
`privacy.html`, and `/mac` and `/windows` remain the short download routes.

Cloudflare Workers Builds settings:

- Root directory: `/site`
- Build command: leave empty
- Deploy command: `npx wrangler deploy` (reads `wrangler.jsonc`)

`.assetsignore` keeps the Worker code, Wrangler config and this README out of the published assets.

`_headers` applies security headers and a one-day asset cache; HTML/CSS/JS revalidate because their filenames are not versioned. The one-minute MP4 (`assets/promo-mac-tr.mp4`, made with `promo/mac.html`; see `promo/README.md`) is served with the other assets (Workers allow 25 MiB per asset). It has no sound. The Worker answers byte ranges for it, which Safari needs to play video; the assets binding alone sends the whole file. A changed video or poster gets a new file name, because assets are cached for a day. Native video controls allow pausing; reduced-motion preferences disable automatic playback when JavaScript is enabled.

The social card references the existing public repository banner by absolute URL. The page declares `https://blackboardsyncapp.com/` as its canonical URL. Page assets, the video included, are local. Header and footer logos use 128 px PNGs with 256 px retina variants; the favicon is a separate 32 px PNG. Review screenshots are linked from an earlier commit in the pull request and are not included in the deployed folder.

## Releases manifest

`releases.json` says, per app and platform, where the app is distributed now: `distribution` (`dmg`, `app-store` or `microsoft-store`), `version`, `url`, `page` and `date`. The Worker reads it for `/mac`, `/windows` and `/api/update`; entries whose link is not on the host that distribution allows (`worker/manifest.js`) are ignored and the GitHub fallback is used. A store launch is a change of `distribution` and `url` in one entry, for example macOS to `{"distribution": "app-store", "version": "3.0.0", "url": "https://apps.apple.com/app/id…", "date": "…"}`.

`.github/workflows/release-manifest.yml` runs when a GitHub release is published (or by hand with a tag). If the release has a `.dmg`, is newer and macOS is still a `.dmg`, it opens a pull request that updates the macOS entry (`scripts/update-releases-manifest.py`). It never pushes to `main` and never deploys itself: the site goes live through the Cloudflare Workers Builds connection above (a merge to `main`) or, without it, by hand with `cd site && npx wrangler@4.149.0 deploy`.

## Update checks

- `GET /api/update?platform=macos|windows&version=X.Y.Z` validates both values strictly (anything else is a 400 and is not stored), writes one data point to the `update_checks` dataset (`UPDATES` binding) and answers `{latest: {distribution, version, page_url, date, download_url}, update_available, minimum, dmg_retired, mas_url}` from `releases.json` and `min-version.json`. For a `.dmg`, `download_url` is `/mac?source=app`, so in-app update downloads are counted apart from website downloads. The data point is `blob1` platform, `blob2` version, `blob3` source `api`, `double1` `1`: no IP address, user agent, country or identifier.
- `GET /min-version.json` is still the static file, but the Worker serves it and counts the version in the app's own `User-Agent` (`blackboard-sync/2.0.0 (update check)`, exact match only, nothing else from the header is kept) as `blob1` `unknown`, `blob2` version, `blob3` source `min-version`. Every 2.x build asks for this file about once a day, so this counts active installs by version across all builds without any app change; the platform is not known.

## Stats page

`/stats` (HTML) and `/stats/data.json` are protected with HTTP Basic auth: any user name, the password from `STATS_PASSWORD`. Without a password configured they answer 503, never an open page. They show downloads per day and per week by platform (website vs in-app), checks per version over the last seven days with the share on the newest version (from `releases.json`), the `.dmg` app's `/api/update` checks, and GitHub's download counts per release asset. Each source fails on its own with a message on the page.

Secrets the maintainer sets once (`cd site`), values are never committed:

```sh
npx wrangler@4.149.0 secret put STATS_PASSWORD   # a long password, at least 8 characters
npx wrangler@4.149.0 secret put CF_ACCOUNT_ID    # the Cloudflare account id (dashboard sidebar)
npx wrangler@4.149.0 secret put CF_API_TOKEN     # token with Account > Account Analytics > Read (see above)
```

The `update_checks` dataset is created by the first data point after a deploy. To try the page locally, add `--var STATS_PASSWORD:something-long` to `wrangler dev`; without the two Cloudflare values the Analytics Engine sections show an error and the GitHub section still works. Consider a Cloudflare rate-limiting rule on `/stats*` against password guessing.

Worker tests (`tests/*.test.js`, run by `tests/test_worker.py`) mock the assets binding, Analytics Engine and the SQL API.
