// Anonymous version checks.
//
// Two ways an installed app reaches us, both counted as one data point in the UPDATES dataset
// (blobs: platform, app version, source; doubles: 1). Nothing else is stored: no IP address,
// no user agent, no country, no identifier.
//   "api"          GET /api/update?platform=macos&version=2.0.1 (the .dmg app, from the version that calls it)
//   "min-version"  GET /min-version.json from an app that sends its version in its User-Agent
//                  (every 2.x build asks for this file); only the version in that header is kept.

import { APP, VERSION_RE, compareVersions, loadManifest, loadMinVersion } from "./manifest.js";

const API_PLATFORMS = new Set(["macos", "windows"]);
// The exact User-Agent the apps send (src/blackboard_sync/updater.py USER_AGENT).
const APP_USER_AGENT = /^blackboard-sync\/(\d{1,4}\.\d{1,4}\.\d{1,4}) \(update check\)$/;

export function recordCheck(env, ctx, platform, version, source) {
  const dataset = env.UPDATES;
  if (!dataset || typeof dataset.writeDataPoint !== "function") return;
  const write = () => {
    try {
      dataset.writeDataPoint({ blobs: [platform, version, source], doubles: [1] });
    } catch (err) {
      console.error("Failed to write update check data point:", err);
    }
  };
  if (ctx && typeof ctx.waitUntil === "function") {
    try {
      ctx.waitUntil(Promise.resolve().then(write));
    } catch (err) {
      console.error("Failed to schedule update check data point:", err);
    }
  } else {
    write();
  }
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  });
}

// GET /api/update?platform=macos&version=2.0.0
export async function handleUpdate(request, env, ctx) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  const url = new URL(request.url);
  const platform = url.searchParams.get("platform");
  const version = url.searchParams.get("version");
  // Strict allow-list: anything else is rejected and never stored.
  if (!platform || !API_PLATFORMS.has(platform) || !version || !VERSION_RE.test(version)) {
    return json({ error: "Expected ?platform=macos|windows&version=X.Y.Z" }, 400);
  }
  if (request.method === "GET") recordCheck(env, ctx, platform, version, "api");

  const [manifest, minVersion] = await Promise.all([loadManifest(request, env), loadMinVersion(request, env)]);
  const entry = manifest && manifest[platform];
  let latest = null;
  if (entry) {
    latest = {
      distribution: entry.distribution,
      version: entry.version,
      page_url: entry.page,
      date: entry.date,
      // A .dmg goes through the short link so an in-app update download is counted apart from site downloads.
      download_url: entry.distribution === "dmg" ? new URL("/mac?source=app", request.url).toString() : entry.url,
    };
  }
  const minimum = minVersion && minVersion.minimum && VERSION_RE.test(minVersion.minimum[platform] || "")
    ? minVersion.minimum[platform]
    : null;
  return json({
    schema: 1,
    app: APP,
    platform,
    latest,
    update_available: Boolean(latest && latest.version && compareVersions(latest.version, version) > 0),
    minimum,
    dmg_retired: Boolean(minVersion && minVersion.dmg_retired === true),
    mas_url: (minVersion && typeof minVersion.mas_url === "string" && minVersion.mas_url) || null,
  });
}

// GET /min-version.json: the static file, plus a count of the app version the request names.
export async function handleMinVersion(request, env, ctx) {
  const res = await env.ASSETS.fetch(request);
  if (request.method === "GET") {
    const match = APP_USER_AGENT.exec(request.headers.get("user-agent") || "");
    if (match && res.status === 200) recordCheck(env, ctx, "unknown", match[1], "min-version");
  }
  const headers = new Headers(res.headers);
  headers.set("Cache-Control", "no-cache, max-age=0, must-revalidate");
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
}
