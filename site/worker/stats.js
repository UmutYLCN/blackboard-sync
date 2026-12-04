// The private stats page: /stats (HTML) and /stats/data.json, behind a password.
//
// Secrets (wrangler secret put ...), see site/README.md:
//   STATS_PASSWORD   the password; without it the page answers 503 (it never opens unprotected)
//   CF_ACCOUNT_ID    the Cloudflare account that owns the Analytics Engine datasets
//   CF_API_TOKEN     an API token with Account > Account Analytics > Read (the SQL API)

import { APP, loadManifest, compareVersions } from "./manifest.js";

const DEFAULT_RELEASES_API = "https://api.github.com/repos/UmutYLCN/blackboard-sync/releases";
const DAILY_ROWS = 14;
const WEEKLY_ROWS = 8;
const DAY_MS = 86400000;

const DOWNLOADS_SQL = `SELECT toStartOfDay(timestamp) AS day, blob1 AS platform, blob4 AS source, sum(_sample_interval) AS n
FROM downloads WHERE timestamp > NOW() - INTERVAL '60' DAY GROUP BY day, platform, source ORDER BY day DESC`;
const CHECKS_SQL = `SELECT toStartOfDay(timestamp) AS day, blob2 AS version, blob1 AS platform, blob3 AS source, sum(_sample_interval) AS n
FROM update_checks WHERE timestamp > NOW() - INTERVAL '30' DAY GROUP BY day, version, platform, source ORDER BY day DESC`;

// ---- password ----

async function digest(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

// Compare through SHA-256 digests so the check does not depend on where the strings differ.
async function passwordMatches(given, expected) {
  const a = await digest(given);
  const b = await digest(expected);
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

function basicPassword(request) {
  const header = request.headers.get("Authorization") || "";
  const match = /^Basic ([A-Za-z0-9+/=]+)$/.exec(header);
  if (!match) return null;
  try {
    const decoded = new TextDecoder().decode(Uint8Array.from(atob(match[1]), (c) => c.charCodeAt(0)));
    const colon = decoded.indexOf(":");
    return colon < 0 ? null : decoded.slice(colon + 1); // any user name
  } catch {
    return null;
  }
}

// null when the request may see the stats, otherwise the response to send instead.
export async function authorize(request, env) {
  const expected = env.STATS_PASSWORD;
  if (typeof expected !== "string" || expected.length < 8) {
    return new Response("Stats are not configured.", { status: 503, headers: { "Cache-Control": "no-store" } });
  }
  const given = basicPassword(request);
  if (given !== null && (await passwordMatches(given, expected))) return null;
  return new Response("Password required.", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="Blackboard Sync stats", charset="UTF-8"',
      "Cache-Control": "no-store",
    },
  });
}

// ---- data ----

async function sql(env, query) {
  if (!env.CF_ACCOUNT_ID || !env.CF_API_TOKEN) throw new Error("CF_ACCOUNT_ID or CF_API_TOKEN is not set");
  const res = await fetch(
    `https://api.cloudflare.com/client/v4/accounts/${encodeURIComponent(env.CF_ACCOUNT_ID)}/analytics_engine/sql`,
    { method: "POST", headers: { Authorization: `Bearer ${env.CF_API_TOKEN}` }, body: query },
  );
  if (!res.ok) throw new Error(`Analytics Engine SQL API responded ${res.status}`);
  const body = await res.json();
  if (!body || !Array.isArray(body.data)) throw new Error("Analytics Engine SQL API returned no data");
  return body.data.map((row) => ({ ...row, day: String(row.day).slice(0, 10), n: Number(row.n) || 0 }));
}

function addTo(map, key, n) {
  map.set(key, (map.get(key) || 0) + n);
}

function isoDay(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

// Monday of the week a "YYYY-MM-DD" day falls in.
function weekStart(day) {
  const ms = Date.parse(`${day}T00:00:00Z`);
  const back = (new Date(ms).getUTCDay() + 6) % 7;
  return isoDay(ms - back * DAY_MS);
}

// Rows of {day, platform, source, n} -> daily and weekly tables of site vs in-app downloads per platform.
export function summarizeDownloads(rows) {
  const group = (keyOf) => {
    const map = new Map();
    for (const row of rows) {
      const source = row.source === "app" ? "app" : "site"; // events before the split are all site clicks
      const key = `${keyOf(row.day)}|${row.platform}`;
      const entry = map.get(key) || { period: keyOf(row.day), platform: row.platform, site: 0, app: 0 };
      entry[source] += row.n;
      map.set(key, entry);
    }
    return [...map.values()].sort((a, b) => b.period.localeCompare(a.period) || a.platform.localeCompare(b.platform));
  };
  const take = (list, periods) => {
    const keep = new Set([...new Set(list.map((e) => e.period))].slice(0, periods));
    return list.filter((e) => keep.has(e.period));
  };
  return {
    daily: take(group((day) => day), DAILY_ROWS),
    weekly: take(group(weekStart), WEEKLY_ROWS),
  };
}

// Update-check rows -> check counts per version and day, and the share of the newest version.
// A check is one app asking whether it is up to date: an install asks about once a day (and when it
// starts or is checked by hand), so the counts follow the active installs without identifying any.
export function summarizeChecks(rows, source, newest, today = isoDay(Date.now())) {
  const own = rows.filter((row) => row.source === source);
  const days = [...new Set(own.map((row) => row.day))].sort().reverse().slice(0, 7);
  const byVersion = new Map();
  for (const row of own) {
    if (!days.includes(row.day)) continue;
    const entry = byVersion.get(row.version) || { version: row.version, total: 0, perDay: {} };
    entry.total += row.n;
    entry.perDay[row.day] = (entry.perDay[row.day] || 0) + row.n;
    byVersion.set(row.version, entry);
  }
  const versions = [...byVersion.values()].sort((a, b) => compareVersions(b.version, a.version));
  const total = versions.reduce((sum, v) => sum + v.total, 0);
  const newestVersion = newest || (versions[0] && versions[0].version) || null;
  const onNewest = newestVersion && byVersion.has(newestVersion) ? byVersion.get(newestVersion).total : 0;
  return {
    source,
    days,
    versions,
    total,
    newest: newestVersion,
    share: total > 0 ? onNewest / total : null,
    today,
  };
}

// GitHub download counts per release asset (.dmg and the older .exe), newest release first.
export async function fetchReleaseDownloads(env) {
  const api = new URL((env && env.RELEASES_API) || DEFAULT_RELEASES_API);
  api.searchParams.set("per_page", "100");
  const res = await fetch(api.toString(), {
    headers: { "User-Agent": "blackboard-sync-site", Accept: "application/vnd.github+json" },
    cf: { cacheTtl: 300, cacheEverything: true },
  });
  if (!res.ok) throw new Error(`GitHub releases API responded ${res.status}`);
  const releases = await res.json();
  if (!Array.isArray(releases)) throw new Error("Releases payload is not an array");
  return releases
    .filter((r) => r && !r.draft && typeof r.tag_name === "string" && Array.isArray(r.assets))
    .map((r) => {
      let dmg = 0;
      let exe = 0;
      for (const asset of r.assets) {
        const count = asset && Number.isFinite(asset.download_count) ? asset.download_count : 0;
        if (/\.dmg$/i.test(asset.name || "")) dmg += count;
        else if (/\.exe$/i.test(asset.name || "")) exe += count;
      }
      return { tag: r.tag_name, published: (r.published_at || "").slice(0, 10), dmg, exe };
    });
}

async function settle(promise) {
  try {
    return { ok: true, value: await promise };
  } catch (err) {
    console.error(err);
    return { ok: false, error: String(err && err.message ? err.message : err) };
  }
}

export async function collectStats(request, env) {
  const [downloads, checks, releases, manifest] = await Promise.all([
    settle(sql(env, DOWNLOADS_SQL)),
    settle(sql(env, CHECKS_SQL)),
    settle(fetchReleaseDownloads(env)),
    loadManifest(request, env),
  ]);
  const newest = (manifest && manifest.macos && manifest.macos.version) || null;
  return {
    generated: new Date().toISOString(),
    app: APP,
    newest,
    downloads: downloads.ok ? summarizeDownloads(downloads.value) : { error: downloads.error },
    // Every 2.x build asks for min-version.json (any platform, store builds too); only the .dmg app uses the API.
    installs: checks.ok ? summarizeChecks(checks.value, "min-version", newest) : { error: checks.error },
    dmgChecks: checks.ok ? summarizeChecks(checks.value, "api", newest) : { error: checks.error },
    releases: releases.ok ? releases.value : { error: releases.error },
  };
}

// ---- page ----

const esc = (value) =>
  String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function table(head, rows) {
  if (rows.length === 0) return "<p class=\"muted\">No data yet.</p>";
  const cells = (list, tag) => `<tr>${list.map((c) => `<${tag}>${esc(c)}</${tag}>`).join("")}</tr>`;
  return `<table>${cells(head, "th")}${rows.map((r) => cells(r, "td")).join("")}</table>`;
}

const errorNote = (section) => `<p class="error">Unavailable: ${esc(section.error)}</p>`;

function downloadsHtml(d) {
  if (d.error) return errorNote(d);
  const head = ["", "Platform", "From the website", "From inside the app", "Total"];
  const rows = (list) => list.map((e) => [e.period, e.platform, e.site, e.app, e.site + e.app]);
  return `<h3>Per day</h3>${table(head, rows(d.daily))}<h3>Per week (from Monday)</h3>${table(head, rows(d.weekly))}`;
}

function checksHtml(c) {
  if (c.error) return errorNote(c);
  const days = [...c.days].sort().reverse();
  const rows = c.versions.map((v) => [v.version, v.total, ...days.map((day) => v.perDay[day] || 0)]);
  const share = c.share === null ? "no data yet" : `${(c.share * 100).toFixed(1)}% (${c.newest})`;
  return `<p><strong>Share on the newest version over the last ${c.days.length} days:</strong> ${esc(share)}</p>${table(
    ["Version", "Checks", ...days],
    rows,
  )}`;
}

function releasesHtml(list) {
  if (list.error) return errorNote(list);
  return table(["Release", "Published", ".dmg downloads", ".exe downloads"], list.map((r) => [r.tag, r.published, r.dmg, r.exe]));
}

export function renderStatsPage(stats) {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>Stats</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:56rem;padding:0 1rem;color:#1b1f24}
table{border-collapse:collapse;margin:.5rem 0 1.5rem}th,td{border:1px solid #d0d7de;padding:.3rem .7rem;text-align:right}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}.muted{color:#656d76}.error{color:#b00020}
</style></head><body>
<h1>Blackboard Sync stats</h1>
<p class="muted">Generated ${esc(stats.generated)}. Newest version in the releases manifest: ${esc(stats.newest || "unknown")}.</p>
<h2>Downloads</h2>
<p class="muted">Clicks on the short links /mac and /windows. “From the website” are the site’s download buttons, “from inside the app” are in-app update downloads (?source=app). Counts are sampled-adjusted.</p>
${downloadsHtml(stats.downloads)}
<h2>Active installs by version</h2>
<p class="muted">Daily version checks from every 2.x build (.dmg, Mac App Store, Microsoft Store), counted by the version the app reports. An install checks about once a day, so the counts follow active installs; no install is identified. Builds before 2.0.0 do not appear until they update.</p>
${checksHtml(stats.installs)}
<h2>.dmg app update checks</h2>
<p class="muted">Checks that reach /api/update (the .dmg app, from the version that uses it).</p>
${checksHtml(stats.dmgChecks)}
<h2>GitHub downloads per release</h2>
<p class="muted">Counted by GitHub for every download of the release file: the website, in-app updates and direct links together.</p>
${releasesHtml(stats.releases)}
</body></html>`;
}

const PAGE_HEADERS = {
  "Cache-Control": "no-store",
  "X-Robots-Tag": "noindex, nofollow",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
};

export async function handleStats(request, env) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  const denied = await authorize(request, env);
  if (denied) return denied;
  const stats = await collectStats(request, env);
  if (new URL(request.url).pathname === "/stats/data.json") {
    return new Response(JSON.stringify(stats), {
      headers: { ...PAGE_HEADERS, "Content-Type": "application/json; charset=utf-8" },
    });
  }
  return new Response(renderStatsPage(stats), {
    headers: { ...PAGE_HEADERS, "Content-Type": "text/html; charset=utf-8" },
  });
}
