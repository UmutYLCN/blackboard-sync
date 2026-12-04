import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";
import worker, { resetCache } from "../worker/index.js";
import { validateManifest, validateEntry } from "../worker/manifest.js";
import { mockAssets, mockCtx, mockEnv, mockFetch } from "./helpers.js";

beforeEach(() => {
  resetCache();
  delete globalThis.caches;
});

const DMG = "https://github.com/UmutYLCN/blackboard-sync/releases/download/v2.0.0/Blackboard-Sync-2.0.0.dmg";

function manifestWith(macos) {
  return JSON.stringify({ schema: 1, apps: { "blackboard-sync": { macos } } });
}

test("the shipped releases.json is valid and lists macOS as a .dmg and Windows as the Microsoft Store", async () => {
  const data = JSON.parse((await mockAssets().fetch(new Request("https://x/releases.json")).then((r) => r.text())));
  const manifest = validateManifest(data);
  assert.equal(manifest.macos.distribution, "dmg");
  assert.equal(manifest.windows.distribution, "microsoft-store");
  assert.match(manifest.macos.version, /^\d+\.\d+\.\d+$/);
  assert.match(manifest.macos.date, /^\d{4}-\d{2}-\d{2}$/);
});

test("/mac redirects to the manifest's .dmg without asking GitHub", async () => {
  const restore = mockFetch(async () => assert.fail("GitHub must not be called"));
  try {
    const env = mockEnv();
    const res = await worker.fetch(new Request("https://blackboardsyncapp.com/mac"), env, mockCtx());
    assert.equal(res.status, 302);
    assert.equal(res.headers.get("Location"), DMG);
  } finally {
    restore();
  }
});

test("/mac follows a manifest that moves macOS to the Mac App Store", async () => {
  const env = mockEnv({
    ASSETS: mockAssets({
      "/releases.json": manifestWith({
        distribution: "app-store",
        version: "3.0.0",
        url: "https://apps.apple.com/app/id6840591544",
        date: "2027-02-01",
      }),
    }),
  });
  const res = await worker.fetch(new Request("https://blackboardsyncapp.com/mac"), env, mockCtx());
  assert.equal(res.headers.get("Location"), "https://apps.apple.com/app/id6840591544");
});

test("/mac falls back to GitHub's latest release when the manifest is broken or unsafe", async () => {
  const latest = {
    assets: [{ name: "Blackboard-Sync-9.8.7.dmg", browser_download_url: DMG.replace("2.0.0", "9.8.7") }],
  };
  const restore = mockFetch(async () => Response.json(latest));
  try {
    for (const body of [
      "not json",
      manifestWith({ distribution: "dmg", version: "2.0.0", url: "https://evil.example/x.dmg" }),
      manifestWith({ distribution: "dmg", version: "latest", url: DMG }),
      JSON.stringify({ schema: 2, apps: {} }),
    ]) {
      resetCache();
      const env = mockEnv({ ASSETS: mockAssets({ "/releases.json": body }) });
      const res = await worker.fetch(new Request("https://blackboardsyncapp.com/mac"), env, mockCtx());
      assert.equal(res.headers.get("Location"), latest.assets[0].browser_download_url, body);
    }
  } finally {
    restore();
  }
});

test("/windows uses the manifest's Store link and keeps the built-in one as the fallback", async () => {
  const env = mockEnv();
  const ok = await worker.fetch(new Request("https://blackboardsyncapp.com/windows"), env, mockCtx());
  assert.equal(ok.headers.get("Location"), "https://apps.microsoft.com/detail/9nxjcq5jl1kb");
  const broken = mockEnv({ ASSETS: mockAssets({ "/releases.json": "{}" }) });
  const res = await worker.fetch(new Request("https://blackboardsyncapp.com/windows"), broken, mockCtx());
  assert.equal(res.headers.get("Location"), "https://apps.microsoft.com/detail/9nxjcq5jl1kb");
});

test("source=app marks an in-app download; anything else counts as the website", async () => {
  const env = mockEnv();
  const ctx = mockCtx();
  for (const query of ["?source=app", "", "?source=site", "?source=%3Cscript%3E"]) {
    await worker.fetch(new Request(`https://blackboardsyncapp.com/mac${query}`), env, ctx);
  }
  await Promise.all(ctx.promises);
  assert.deepEqual(env.downloads.map((p) => p.blobs[3]), ["app", "site", "site", "site"]);
  assert.ok(env.downloads.every((p) => p.blobs.length === 4 && p.doubles[0] === 1));
});

test("entries only accept their own distribution's links", () => {
  assert.equal(validateEntry({ distribution: "app-store", version: null, url: DMG }), null);
  assert.equal(validateEntry({ distribution: "dmg", version: "2.0.0", url: DMG + "/../x" }), null);
  assert.equal(validateEntry({ distribution: "dmg", version: "2.0.0", url: DMG }).page, DMG);
});
