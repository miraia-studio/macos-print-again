// Tests of the download counter worker without Cloudflare: a fake KV store.
// Run: node worker/test.mjs
import assert from "node:assert/strict";
import worker, { target } from "./src/index.js";

const FILE = "https://github.com/miraia-studio/macos-print-again/releases/download/carps-cups-1.0/resurrect-carps-cups-1.0.pkg";

function kv() {
  const m = new Map();
  return { m, get: async k => m.get(k) ?? null, put: async (k, v) => void m.set(k, v),
           list: async () => ({ keys: [...m.keys()].map(name => ({ name })), list_complete: true }) };
}
async function call(path, env, agent = "Mozilla/5.0 (Macintosh)", method = "GET") {
  const waits = [];
  const res = await worker.fetch(new Request("https://w.example" + path, { method, headers: { "user-agent": agent } }),
                                 env, { waitUntil: p => waits.push(p) });
  await Promise.all(waits);
  return res;
}
const q = s => encodeURIComponent(s);

// target(): only our release files, a clean slug
assert.ok(target(new URL(`https://w/d/canon-mf3110?to=${q(FILE)}`)));
for (const bad of ["https://evil.example/x.pkg",
                   "https://github.com/someone/else/releases/download/a/b.pkg",
                   "https://github.com/miraia-studio/macos-print-again/releases/download/../x",
                   FILE + "/extra", FILE + "?a=b"]) {
  assert.equal(target(new URL(`https://w/d/canon-mf3110?to=${q(bad)}`)), null, bad);
}
assert.equal(target(new URL(`https://w/d/Bad_Slug?to=${q(FILE)}`)), null);

// a download is counted per model and per day, then redirected
const env = { DOWNLOADS: kv(), STATS_KEY: "s3cret" };
let res = await call(`/d/canon-mf3110?to=${q(FILE)}`, env);
assert.equal(res.status, 302);
assert.equal(res.headers.get("location"), FILE);
await call(`/d/canon-mf3110?to=${q(FILE)}`, env);
const day = new Date().toISOString().slice(0, 10);
assert.equal(env.DOWNLOADS.m.get("canon-mf3110"), "2");
assert.equal(env.DOWNLOADS.m.get(`canon-mf3110|${day}`), "2");

// bots, HEAD and requests without a user agent are redirected but not counted
await call(`/d/canon-mf3110?to=${q(FILE)}`, env, "Googlebot/2.1");
await call(`/d/canon-mf3110?to=${q(FILE)}`, env, "Mozilla/5.0", "HEAD");
await call(`/d/canon-mf3110?to=${q(FILE)}`, env, "");
assert.equal(env.DOWNLOADS.m.get("canon-mf3110"), "2");

// anything else is 404; stats need the key; robots.txt keeps bots out
assert.equal((await call(`/d/canon-mf3110?to=${q("https://evil.example/x")}`, env)).status, 404);
assert.equal((await call("/stats", env)).status, 404);
assert.equal((await call("/stats?key=wrong", env)).status, 404);
const stats = await (await call("/stats?key=s3cret", env)).json();
assert.equal(stats["canon-mf3110"], 2);
assert.match(await (await call("/robots.txt", env)).text(), /Disallow: \//);
assert.equal((await call("/", env)).status, 404);
// badges: the count of a model, the total, never counting a view
assert.equal(env.DOWNLOADS.m.get("_total"), "2");
let svg = await (await call("/badge/canon-mf3110.svg", env)).text();
assert.match(svg, />Downloads: 2</);
svg = await (await call("/badge/total.svg", env)).text();
assert.match(svg, />Downloads: 2</);
assert.match(await (await call("/badge/brother-dcp-1610w-series.svg", env)).text(), />Downloads: 0</);
assert.equal((await call("/badge/Bad_Slug.svg", env)).status, 404);
assert.equal((await call("/badge/../x.svg", env)).status, 404);
assert.equal(env.DOWNLOADS.m.get("canon-mf3110"), "2");
const head = (await call("/badge/total.svg", env)).headers;
assert.equal(head.get("content-type"), "image/svg+xml");
assert.match(head.get("content-security-policy"), /default-src 'none'/);
console.log("worker tests: ok");
