import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";
import worker, { resetCache } from "../worker/index.js";
import { mockAssets, mockCtx, mockEnv } from "./helpers.js";

beforeEach(() => {
  resetCache();
  delete globalThis.caches;
});

async function update(query, env = mockEnv(), headers = {}) {
  const ctx = mockCtx();
  const req = new Request(`https://blackboardsyncapp.com/api/update${query}`, { headers });
  req.cf = { country: "TR" };
  const res = await worker.fetch(req, env, ctx);
  await Promise.all(ctx.promises);
  return { res, body: await res.json(), env };
}

test("/api/update answers with the latest release and logs one anonymous data point", async () => {
  const { res, body, env } = await update("?platform=macos&version=1.7.1", mockEnv(), {
    "user-agent": "blackboard-sync/1.7.1 (update check)",
    "cf-connecting-ip": "203.0.113.9",
    cookie: "a=b",
  });
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
  assert.equal(body.latest.version, "2.0.0");
  assert.equal(body.latest.distribution, "dmg");
  assert.equal(body.latest.download_url, "https://blackboardsyncapp.com/mac?source=app");
  assert.equal(body.update_available, true);
  assert.equal(body.minimum, "1.7.2");
  assert.equal(body.dmg_retired, false);
  // Platform, version and source only: no country, referrer, user agent or address.
  assert.deepEqual(env.checks, [{ blobs: ["macos", "1.7.1", "api"], doubles: [1] }]);
});

test("/api/update reports no update when the app is current or newer", async () => {
  assert.equal((await update("?platform=macos&version=2.0.0")).body.update_available, false);
  assert.equal((await update("?platform=macos&version=2.1.0")).body.update_available, false);
});

test("/api/update returns the store link when the platform is distributed through a store", async () => {
  const { body } = await update("?platform=windows&version=2.0.0");
  assert.equal(body.latest.distribution, "microsoft-store");
  assert.equal(body.latest.download_url, "https://apps.microsoft.com/detail/9nxjcq5jl1kb");
  assert.equal(body.update_available, false);
});

test("/api/update still answers when the manifest is unreadable", async () => {
  const env = mockEnv({ ASSETS: mockAssets({ "/releases.json": "oops" }) });
  const { res, body } = await update("?platform=macos&version=2.0.0", env);
  assert.equal(res.status, 200);
  assert.equal(body.latest, null);
  assert.equal(body.update_available, false);
});

test("/api/update rejects anything but a known platform and a plain X.Y.Z version, and stores nothing", async () => {
  for (const query of [
    "",
    "?platform=macos",
    "?version=2.0.0",
    "?platform=linux&version=2.0.0",
    "?platform=macos&version=2.0",
    "?platform=macos&version=2.0.0-rc1",
    "?platform=macos&version=latest",
    "?platform=macos&version=2.0.0%0A",
    "?platform=macos&version=<script>1.2.3",
    "?platform=macos&version=12345.0.0",
    "?platform=macos%20&version=2.0.0",
  ]) {
    const { res, env } = await update(query);
    assert.equal(res.status, 400, query);
    assert.deepEqual(env.checks, [], query);
  }
});

test("/api/update accepts only GET and HEAD, and HEAD is not counted", async () => {
  const env = mockEnv();
  const post = await worker.fetch(new Request("https://blackboardsyncapp.com/api/update?platform=macos&version=2.0.0", { method: "POST" }), env, mockCtx());
  assert.equal(post.status, 405);
  const head = await worker.fetch(new Request("https://blackboardsyncapp.com/api/update?platform=macos&version=2.0.0", { method: "HEAD" }), env, mockCtx());
  assert.equal(head.status, 200);
  assert.deepEqual(env.checks, []);
});

test("a missing UPDATES binding never breaks the answer", async () => {
  const env = mockEnv({ UPDATES: undefined });
  const { res } = await update("?platform=macos&version=2.0.0", env);
  assert.equal(res.status, 200);
});

test("/min-version.json counts the version in the app's User-Agent and serves the file uncached", async () => {
  const env = mockEnv();
  const ctx = mockCtx();
  const req = new Request("https://blackboardsyncapp.com/min-version.json", {
    headers: { "user-agent": "blackboard-sync/2.0.0 (update check)", "cf-connecting-ip": "203.0.113.9" },
  });
  const res = await worker.fetch(req, env, ctx);
  await Promise.all(ctx.promises);
  assert.equal(res.status, 200);
  assert.equal((await res.json()).schema, 1);
  assert.match(res.headers.get("Cache-Control"), /no-cache/);
  assert.deepEqual(env.checks, [{ blobs: ["unknown", "2.0.0", "min-version"], doubles: [1] }]);
});

test("/min-version.json ignores browsers, other clients and odd User-Agents", async () => {
  const env = mockEnv();
  const ctx = mockCtx();
  for (const ua of [
    "Mozilla/5.0 (Macintosh) Safari/605.1.15",
    "blackboard-sync/2.0.0",
    "blackboard-sync/2.0.0 (update check) extra",
    "blackboard-sync/2.0 (update check)",
    "",
  ]) {
    const res = await worker.fetch(new Request("https://blackboardsyncapp.com/min-version.json", { headers: { "user-agent": ua } }), env, ctx);
    assert.equal(res.status, 200);
  }
  await Promise.all(ctx.promises);
  assert.deepEqual(env.checks, []);
});
