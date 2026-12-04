import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const SITE = fileURLToPath(new URL("..", import.meta.url));

// Serves the real site/releases.json and site/min-version.json (or overrides) like the assets binding does.
export function mockAssets(overrides = {}) {
  const files = {
    "/releases.json": readFileSync(`${SITE}releases.json`, "utf8"),
    "/min-version.json": readFileSync(`${SITE}min-version.json`, "utf8"),
    ...overrides,
  };
  return {
    fetch: async (req) => {
      const body = files[new URL(req.url).pathname];
      return body === undefined
        ? new Response("not found", { status: 404 })
        : new Response(body, { status: 200, headers: { "Content-Type": "application/json" } });
    },
  };
}

export function mockEnv(overrides = {}) {
  const downloads = [];
  const checks = [];
  return {
    downloads,
    checks,
    DOWNLOADS: { writeDataPoint: (p) => downloads.push(p) },
    UPDATES: { writeDataPoint: (p) => checks.push(p) },
    ASSETS: mockAssets(),
    RELEASE_API: "https://api.github.com/repos/UmutYLCN/blackboard-sync/releases/latest",
    RELEASES_PAGE: "https://github.com/UmutYLCN/blackboard-sync/releases/latest",
    ...overrides,
  };
}

export function mockCtx() {
  const promises = [];
  return { promises, waitUntil: (p) => promises.push(p) };
}

export function mockFetch(handler) {
  const original = globalThis.fetch;
  globalThis.fetch = handler;
  return () => {
    globalThis.fetch = original;
  };
}
