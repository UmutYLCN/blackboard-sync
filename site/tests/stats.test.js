import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";
import worker, { resetCache } from "../worker/index.js";
import { summarizeChecks, summarizeDownloads } from "../worker/stats.js";
import { mockCtx, mockEnv, mockFetch } from "./helpers.js";

beforeEach(() => {
  resetCache();
  delete globalThis.caches;
});

const PASSWORD = "correct horse battery";
const auth = (password, user = "captain") => ({ Authorization: `Basic ${btoa(`${user}:${password}`)}` });

const DOWNLOAD_ROWS = [
  { day: "2026-12-04 00:00:00", platform: "mac", source: "site", n: "5" },
  { day: "2026-12-04 00:00:00", platform: "mac", source: "app", n: "2" },
  { day: "2026-12-03 00:00:00", platform: "mac", source: "", n: "3" }, // before the source split
  { day: "2026-12-03 00:00:00", platform: "windows", source: "site", n: "1" },
  { day: "2026-11-30 00:00:00", platform: "mac", source: "site", n: "4" },
];
const CHECK_ROWS = [
  { day: "2026-12-04 00:00:00", version: "2.0.0", platform: "unknown", source: "min-version", n: "30" },
  { day: "2026-12-04 00:00:00", version: "2.0.1", platform: "unknown", source: "min-version", n: "10" },
  { day: "2026-12-03 00:00:00", version: "2.0.0", platform: "unknown", source: "min-version", n: "40" },
  { day: "2026-12-04 00:00:00", version: "2.0.1", platform: "macos", source: "api", n: "7" },
];
const GITHUB_RELEASES = [
  { tag_name: "v2.0.0", draft: false, published_at: "2026-12-04T18:45:25Z", assets: [
    { name: "Blackboard-Sync-2.0.0.dmg", download_count: 123 },
    { name: "SHA256SUMS.txt", download_count: 4 },
  ] },
  { tag_name: "v1.7.1", draft: false, published_at: "2026-11-10T10:00:00Z", assets: [
    { name: "Blackboard-Sync-1.7.1.dmg", download_count: 50 },
    { name: "Blackboard-Sync-Setup-1.7.1.exe", download_count: 9 },
  ] },
  { tag_name: "v9.9.9", draft: true, published_at: null, assets: [{ name: "x.dmg", download_count: 999 }] },
];

// Analytics Engine SQL API + GitHub, by URL; records every SQL query.
function mockBackends({ sqlStatus = 200 } = {}) {
  const queries = [];
  const restore = mockFetch(async (url, init = {}) => {
    const u = String(url);
    if (u.startsWith("https://api.cloudflare.com/client/v4/accounts/acct123/analytics_engine/sql")) {
      queries.push({ sql: init.body, authorization: init.headers && init.headers.Authorization });
      if (sqlStatus !== 200) return new Response("nope", { status: sqlStatus });
      return Response.json({ data: init.body.includes("FROM downloads") ? DOWNLOAD_ROWS : CHECK_ROWS });
    }
    if (u.startsWith("https://api.github.com/repos/UmutYLCN/blackboard-sync/releases")) return Response.json(GITHUB_RELEASES);
    throw new Error(`unexpected fetch ${u}`);
  });
  return { queries, restore };
}

const statsEnv = (extra = {}) =>
  mockEnv({
    STATS_PASSWORD: PASSWORD,
    CF_ACCOUNT_ID: "acct123",
    CF_API_TOKEN: "token-abc",
    RELEASES_API: "https://api.github.com/repos/UmutYLCN/blackboard-sync/releases",
    ...extra,
  });

const get = (path, headers = {}, env = statsEnv()) =>
  worker.fetch(new Request(`https://blackboardsyncapp.com${path}`, { headers }), env, mockCtx());

test("/stats asks for a password and never queries anything without it", async () => {
  const { queries, restore } = mockBackends();
  try {
    for (const path of ["/stats", "/stats/", "/stats/data.json"]) {
      const none = await get(path);
      assert.equal(none.status, 401, path);
      assert.match(none.headers.get("WWW-Authenticate"), /^Basic /);
      assert.equal(none.headers.get("Cache-Control"), "no-store");
      assert.equal((await get(path, auth("wrong password"))).status, 401, path);
      assert.equal((await get(path, { Authorization: "Bearer " + PASSWORD })).status, 401, path);
      assert.equal((await get(path, { Authorization: "Basic !!!" })).status, 401, path);
      assert.equal((await get(path, { Authorization: `Basic ${btoa("no-colon")}` })).status, 401, path);
    }
    assert.equal(queries.length, 0);
  } finally {
    restore();
  }
});

test("/stats fails closed when no password is configured", async () => {
  const { queries, restore } = mockBackends();
  try {
    for (const password of [undefined, "", "short"]) {
      const res = await get("/stats", auth(password || ""), statsEnv({ STATS_PASSWORD: password }));
      assert.equal(res.status, 503);
    }
    assert.equal(queries.length, 0);
  } finally {
    restore();
  }
});

test("/stats only answers GET and HEAD", async () => {
  const res = await worker.fetch(new Request("https://blackboardsyncapp.com/stats", { method: "POST", headers: auth(PASSWORD) }), statsEnv(), mockCtx());
  assert.equal(res.status, 405);
});

test("/stats/data.json returns downloads, installs by version, share on the newest and GitHub counts", async () => {
  const { queries, restore } = mockBackends();
  try {
    const res = await get("/stats/data.json", auth(PASSWORD, "anyone"));
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("Cache-Control"), "no-store");
    assert.match(res.headers.get("X-Robots-Tag"), /noindex/);
    const data = await res.json();

    assert.equal(data.newest, "2.0.0"); // from releases.json
    const day = (list, period, platform) => list.find((e) => e.period === period && e.platform === platform);
    assert.deepEqual(day(data.downloads.daily, "2026-12-04", "mac"), { period: "2026-12-04", platform: "mac", site: 5, app: 2 });
    assert.deepEqual(day(data.downloads.daily, "2026-12-03", "mac"), { period: "2026-12-03", platform: "mac", site: 3, app: 0 });
    assert.deepEqual(day(data.downloads.weekly, "2026-11-30", "mac"), { period: "2026-11-30", platform: "mac", site: 12, app: 2 });
    assert.deepEqual(day(data.downloads.weekly, "2026-11-30", "windows"), { period: "2026-11-30", platform: "windows", site: 1, app: 0 });

    assert.deepEqual(data.installs.versions.map((v) => [v.version, v.total]), [["2.0.1", 10], ["2.0.0", 70]]);
    assert.equal(data.installs.total, 80);
    assert.equal(data.installs.newest, "2.0.0");
    assert.equal(data.installs.share, 70 / 80);
    assert.deepEqual(data.dmgChecks.versions.map((v) => [v.version, v.total]), [["2.0.1", 7]]);

    assert.deepEqual(data.releases, [
      { tag: "v2.0.0", published: "2026-12-04", dmg: 123, exe: 0 },
      { tag: "v1.7.1", published: "2026-11-10", dmg: 50, exe: 9 },
    ]);

    // The SQL API is called with the token, once per dataset.
    assert.equal(queries.length, 2);
    assert.ok(queries.every((q) => q.authorization === "Bearer token-abc"));
    assert.ok(queries.some((q) => /FROM downloads/.test(q.sql)));
    assert.ok(queries.some((q) => /FROM update_checks/.test(q.sql)));
  } finally {
    restore();
  }
});

test("/stats renders the numbers as a page with no scripts and escapes what it prints", async () => {
  const { restore } = mockBackends();
  try {
    const res = await get("/stats", auth(PASSWORD));
    assert.equal(res.status, 200);
    assert.match(res.headers.get("Content-Type"), /text\/html/);
    assert.match(res.headers.get("Content-Security-Policy"), /default-src 'none'/);
    const html = await res.text();
    assert.ok(!/<script/i.test(html));
    assert.match(html, /Share on the newest version/);
    assert.match(html, /87\.5%/); // 70 of 80 checks are on 2.0.0
    assert.match(html, /<td>v2\.0\.0<\/td><td>2026-12-04<\/td><td>123<\/td>/);
  } finally {
    restore();
  }
});

test("a failing Analytics Engine query shows an error for that section only", async () => {
  const { restore } = mockBackends({ sqlStatus: 500 });
  try {
    const data = await (await get("/stats/data.json", auth(PASSWORD))).json();
    assert.match(data.downloads.error, /500/);
    assert.match(data.installs.error, /500/);
    assert.equal(data.releases.length, 2); // GitHub still answers
    const html = await (await get("/stats", auth(PASSWORD))).text();
    assert.match(html, /Unavailable: /);
    assert.match(html, /v1\.7\.1/);
  } finally {
    restore();
  }
});

test("missing Cloudflare API secrets are reported without crashing the page", async () => {
  const { restore } = mockBackends();
  try {
    const res = await get("/stats/data.json", auth(PASSWORD), statsEnv({ CF_API_TOKEN: undefined }));
    assert.equal(res.status, 200);
    assert.match((await res.json()).downloads.error, /CF_API_TOKEN/);
  } finally {
    restore();
  }
});

test("summaries handle empty data", () => {
  assert.deepEqual(summarizeDownloads([]), { daily: [], weekly: [] });
  const checks = summarizeChecks([], "min-version", "2.0.0");
  assert.equal(checks.share, null);
  assert.equal(checks.total, 0);
});

test("weeks start on Monday", () => {
  const rows = [
    { day: "2026-12-06", platform: "mac", source: "site", n: 1 }, // Sunday
    { day: "2026-12-07", platform: "mac", source: "site", n: 1 }, // Monday
  ];
  assert.deepEqual(summarizeDownloads(rows).weekly.map((e) => e.period), ["2026-12-07", "2026-11-30"]);
});
