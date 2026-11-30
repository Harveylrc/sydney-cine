// The watchlist helper (B71; DECISIONS v3.1 (8)): one Cloudflare Worker that reads
// one page of a member's public Letterboxd watchlist and answers with the
// Letterboxd names of the films on it.
//
//   GET https://watchlist.sydneycinema.com/?user=<name>&page=<n>
//   -> {"films": ["in-the-mood-for-love", ...], "next": true}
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
const ORIGINS = new Set(["https://sydneycinema.com", "https://www.sydneycinema.com"]);
const CACHE_SECONDS = 600;

function answer(body, status, origin, cache = false) {
  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": cache ? `public, max-age=${CACHE_SECONDS}` : "no-store",
    Vary: "Origin",
  };
  if (origin) headers["Access-Control-Allow-Origin"] = origin;
  return new Response(JSON.stringify(body), { status, headers });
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
  if (cached) {
    const body = await cached.text();
    return new Response(body, { status: cached.status, headers: { ...Object.fromEntries(cached.headers), "Access-Control-Allow-Origin": origin } });
  }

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
      result = answer({ error: "not-found" }, 404, origin, true);
    } else if (response.status !== 200) {
      return answer({ error: "unavailable" }, 502, origin);
    } else {
      const { films, next, isWatchlist } = parseWatchlist(body);
      if (!isWatchlist) return answer({ error: "unavailable" }, 502, origin);
      // A private watchlist shows no poster grid and says so.
      if (!films.length && /is private|private watchlist/i.test(body)) {
        result = answer({ error: "private" }, 403, origin, true);
      } else {
        result = answer({ films, next }, 200, origin, true);
      }
    }
  } catch {
    return answer({ error: "unavailable" }, 502, origin);
  }
  const stored = result.clone();
  stored.headers.delete("Access-Control-Allow-Origin");
  await cache.put(key, stored);
  return result;
}

export default {
  fetch: (request) => handle(request),
};
