// The watchlist helper (B71; DECISIONS v3.1 (8)): one Cloudflare Worker that reads
// one page of a member's public Letterboxd watchlist and answers with the
// Letterboxd names of the films on it.
//
//   GET https://watchlist.sydneycinema.com/?user=<name>&page=<n>
//   -> {"films": ["in-the-mood-for-love", ...], "next": true, "pages": 43, "total": 1179}
//   or {"error": "not-found" | "private" | "refused" | "bad-request" | "unavailable"}
//
// Rules: answers only pages on sydneycinema.com (their Origin header); keeps
// nothing and logs nothing (no console output, no storage, logs switched off in
// wrangler.toml); each answer is cached by Cloudflare for ten minutes. Letterboxd:
// robots.txt checked before every page, our User-Agent, one page per call, and if
// Letterboxd refuses us the answer is "refused": nothing is tried again or worked
// around.

import { MAX_PAGE, USERNAME, USER_AGENT, allowed, parseWatchlist, refusal, robotsRules, watchlistPath } from "./letterboxd.js";

const LETTERBOXD = "https://letterboxd.com";
// The site, and its Cloudflare Pages address (B79: the preview; after B80 the same
// site). Branch previews (<hash>.sydneycinema.pages.dev) are not let in.
const ORIGINS = new Set(["https://sydneycinema.com", "https://www.sydneycinema.com", "https://sydneycinema.pages.dev"]);
const CACHE_SECONDS = 600;

// Browsers keep no copy ("no-store"; Cloudflare's own browser-cache setting would
// otherwise stretch it to hours): the ten-minute copy is kept by Cloudflare only.
function answer(body, status, origin) {
  const headers = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", Vary: "Origin" };
  if (origin) headers["Access-Control-Allow-Origin"] = origin;
  return new Response(JSON.stringify(body), { status, headers });
}
async function keep(cache, key, response) {
  const body = await response.clone().text();
  const headers = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${CACHE_SECONDS}` };
  await cache.put(key, new Response(body, { status: response.status, headers }));
}

// fetchImpl and cache are passed in so the tests can stand in for the network.
export async function handle(request, { fetchImpl = fetch, cache = caches.default } = {}) {
  const origin = request.headers.get("Origin");
  if (!ORIGINS.has(origin)) return answer({ error: "forbidden" }, 403, null);
  if (request.method === "OPTIONS") {
    return new Response(null, {
      status: 204,
      headers: { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Methods": "GET", Vary: "Origin" },
    });
  }
  const url = new URL(request.url);
  const user = url.searchParams.get("user") || "";
  const page = Number(url.searchParams.get("page") || "1");
  if (request.method !== "GET" || !USERNAME.test(user) || !Number.isInteger(page) || page < 1 || page > MAX_PAGE) {
    return answer({ error: "bad-request" }, 400, origin);
  }

  // One cache entry per member and page (names are not case-sensitive on Letterboxd).
  const key = new Request(`https://watchlist.sydneycinema.com/?user=${user.toLowerCase()}&page=${page}`);
  const cached = await cache.match(key);
  if (cached) return answer(JSON.parse(await cached.text()), cached.status, origin);

  const get = (path, cf) =>
    fetchImpl(LETTERBOXD + path, { headers: { "User-Agent": USER_AGENT }, redirect: "manual", cf });
  let result;
  try {
    const robots = await get("/robots.txt", { cacheTtl: 86400 });
    const robotsText = await robots.text();
    if (refusal(robots.status, robots.headers, robotsText) || robots.status !== 200) {
      return answer({ error: "refused" }, 503, origin);
    }
    const path = watchlistPath(user.toLowerCase(), page);
    if (!allowed(robotsRules(robotsText), path)) return answer({ error: "refused" }, 503, origin);

    const response = await get(path);
    const body = await response.text();
    if (refusal(response.status, response.headers, body)) return answer({ error: "refused" }, 503, origin);
    if (response.status === 404) {
      result = answer({ error: "not-found" }, 404, origin);
    } else if (response.status !== 200) {
      return answer({ error: "unavailable" }, 502, origin);
    } else {
      const { films, next, pages, total, isWatchlist } = parseWatchlist(body);
      if (!isWatchlist) return answer({ error: "unavailable" }, 502, origin);
      // A private watchlist shows no poster grid and says so.
      if (!films.length && /is private|private watchlist/i.test(body)) {
        result = answer({ error: "private" }, 403, origin);
      } else {
        result = answer({ films, next, pages, total }, 200, origin);
      }
    }
  } catch {
    return answer({ error: "unavailable" }, 502, origin);
  }
  await keep(cache, key, result);
  return result;
}

export default {
  fetch: (request) => handle(request),
};
