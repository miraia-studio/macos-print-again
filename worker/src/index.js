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

const ALLOWED = "https://github.com/miraia-studio/macos-print-again/releases/download/";
const SLUG = /^[a-z0-9][a-z0-9-]{0,79}$/;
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
        ctx.waitUntil(Promise.all([add(env.DOWNLOADS, t.slug), add(env.DOWNLOADS, `${t.slug}|${day}`)]));
      }
      return Response.redirect(t.to, 302);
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
