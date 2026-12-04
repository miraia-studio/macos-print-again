// printagain download counter: a Cloudflare Worker.
//
// A "Download the installer" button on the site links to
//   https://<worker>/d/<model-slug>?to=<release file URL>
// The worker adds one to the count of that model and of that day, then
// redirects to the file in the GitHub release. It stores no IP address, no
// user agent and nothing else about the person: only "<slug>" and
// "<slug>|<YYYY-MM-DD>" with a number.
//
// It redirects only to files of this repository's releases, so it can never
// be used to send someone elsewhere. Search engine bots are asked to stay out
// (robots.txt) and obvious bots are not counted.
//
// /stats?key=<STATS_KEY> returns every count as JSON, for the maintainer.
// /badge/<slug>.svg and /badge/total.svg draw "Downloads: N" as a small
// image for the site's pages; looking at a badge counts nothing.

const ALLOWED = "https://github.com/miraia-studio/macos-print-again/releases/download/";
const SLUG = /^[a-z0-9][a-z0-9-]{0,79}$/;
const TOTAL = "_total";
const QUIET = "#5B6670", QUIET_DARK = "#9AA6B0";  // --quiet of the site's style.css

export function badge(n) {
  const text = `Downloads: ${n}`;
  const width = Math.ceil(text.length * 8.4) + 4;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="20" role="img" aria-label="${text}">` +
    `<style>text{font:15px -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif;fill:${QUIET}}` +
    `@media (prefers-color-scheme:dark){text{fill:${QUIET_DARK}}}</style>` +
    `<text x="0" y="15">${text}</text></svg>`;
}

const BOT = /bot|crawl|spider|slurp|preview|fetch|monitor|curl|wget|python|httpclient|headless/i;

export function target(url) {
  const slug = url.pathname.slice(3);
  const to = url.searchParams.get("to") || "";
  if (!SLUG.test(slug)) return null;
  if (!to.startsWith(ALLOWED) || to.includes("..") || /[\s"'<>\\]/.test(to)) return null;
  const rest = to.slice(ALLOWED.length);
  if (!/^[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+$/.test(rest)) return null;
  return { slug, to };
}

async function add(kv, key) {
  const now = parseInt((await kv.get(key)) || "0", 10);
  await kv.put(key, String(now + 1));
}

async function stats(kv) {
  const out = {};
  let cursor;
  do {
    const page = await kv.list({ cursor });
    for (const k of page.keys) out[k.name] = parseInt((await kv.get(k.name)) || "0", 10);
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  return out;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/robots.txt") {
      return new Response("User-agent: *\nDisallow: /\n", { headers: { "content-type": "text/plain" } });
    }
    if (url.pathname.startsWith("/d/")) {
      const t = target(url);
      if (!t) return new Response("Not found", { status: 404 });
      const agent = request.headers.get("user-agent") || "";
      if (request.method === "GET" && agent && !BOT.test(agent)) {
        const day = new Date().toISOString().slice(0, 10);
        ctx.waitUntil(Promise.all([add(env.DOWNLOADS, t.slug), add(env.DOWNLOADS, `${t.slug}|${day}`),
                                   add(env.DOWNLOADS, TOTAL)]));
      }
      return Response.redirect(t.to, 302);
    }
    const b = url.pathname.match(/^\/badge\/([a-z0-9][a-z0-9-]{0,79}|total)\.svg$/);
    if (b) {
      const key = b[1] === "total" ? TOTAL : b[1];
      const n = parseInt((await env.DOWNLOADS.get(key)) || "0", 10);
      return new Response(badge(n), { headers: {
        "content-type": "image/svg+xml",
        "cache-control": "public, max-age=300",
        "x-content-type-options": "nosniff",
        "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'",
      } });
    }
    if (url.pathname === "/stats") {
      if (!env.STATS_KEY || url.searchParams.get("key") !== env.STATS_KEY) {
        return new Response("Not found", { status: 404 });
      }
      return new Response(JSON.stringify(await stats(env.DOWNLOADS), null, 2) + "\n",
                          { headers: { "content-type": "application/json" } });
    }
    return new Response("Not found", { status: 404 });
  },
};
