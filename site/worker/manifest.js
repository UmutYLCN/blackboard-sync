// The releases manifest (site/releases.json): per app and platform, where it is distributed
// right now (a .dmg on GitHub, the Mac App Store or the Microsoft Store), with version, link and date.
// A store launch is a one-line change of "distribution" and "url" in that file.

export const MANIFEST_PATH = "/releases.json";
export const APP = "blackboard-sync";
export const PLATFORMS = ["macos", "windows"];

// Where each kind of distribution may point; anything else in the manifest is ignored.
const URL_PREFIXES = {
  dmg: "https://github.com/UmutYLCN/blackboard-sync/releases/download/",
  "app-store": "https://apps.apple.com/",
  "microsoft-store": "https://apps.microsoft.com/",
};
const PAGE_PREFIXES = [
  "https://github.com/UmutYLCN/blackboard-sync/releases/",
  "https://apps.apple.com/",
  "https://apps.microsoft.com/",
];

export const VERSION_RE = /^\d{1,4}\.\d{1,4}\.\d{1,4}$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function safeUrl(value, prefixes) {
  if (typeof value !== "string" || /\s/.test(value) || value.includes("..")) return null;
  return prefixes.some((prefix) => value.startsWith(prefix) && value.length > prefix.length) ? value : null;
}

// One manifest entry, or null when it is malformed (the caller then falls back to GitHub).
export function validateEntry(entry) {
  if (!entry || typeof entry !== "object") return null;
  const prefix = URL_PREFIXES[entry.distribution];
  if (!prefix) return null;
  const url = safeUrl(entry.url, [prefix]);
  if (!url) return null;
  const version = typeof entry.version === "string" && VERSION_RE.test(entry.version) ? entry.version : null;
  if (entry.distribution === "dmg" && !version) return null;
  return {
    distribution: entry.distribution,
    version,
    url,
    page: safeUrl(entry.page, PAGE_PREFIXES) || url,
    date: typeof entry.date === "string" && DATE_RE.test(entry.date) ? entry.date : null,
  };
}

// {platform: entry} for one app; invalid entries are left out.
export function validateManifest(data, app = APP) {
  if (!data || typeof data !== "object" || data.schema !== 1) return null;
  const apps = data.apps && typeof data.apps === "object" ? data.apps : null;
  const platforms = apps && apps[app] && typeof apps[app] === "object" ? apps[app] : null;
  if (!platforms) return null;
  const result = {};
  for (const platform of PLATFORMS) {
    const entry = validateEntry(platforms[platform]);
    if (entry) result[platform] = entry;
  }
  return result;
}

// Read the manifest from the static assets; null when it is missing or broken.
export async function loadManifest(request, env) {
  try {
    const res = await env.ASSETS.fetch(new Request(new URL(MANIFEST_PATH, request.url).toString()));
    if (!res.ok) return null;
    return validateManifest(await res.json());
  } catch (err) {
    console.error("Failed to read the releases manifest:", err);
    return null;
  }
}

// min-version.json from the static assets (minimum versions, dmg_retired, mas_url); null when unreadable.
export async function loadMinVersion(request, env) {
  try {
    const res = await env.ASSETS.fetch(new Request(new URL("/min-version.json", request.url).toString()));
    if (!res.ok) return null;
    const data = await res.json();
    return data && data.schema === 1 ? data : null;
  } catch (err) {
    console.error("Failed to read min-version.json:", err);
    return null;
  }
}

export function compareVersions(a, b) {
  const pa = a.split(".").map(Number);
  const pb = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if (pa[i] !== pb[i]) return pa[i] - pb[i];
  return 0;
}
