// Reading a public Letterboxd watchlist page (B71). No network here: index.js
// fetches, this file understands what came back. tests/test_worker.py runs it in node.

export const USER_AGENT = "sydney-cine/0.1 (+contact in README)"; // as scrapers/__init__.py
const AGENT = "sydney-cine";

// A Letterboxd username: letters, digits and underscores.
export const USERNAME = /^[A-Za-z0-9_]{1,40}$/;
export const MAX_PAGE = 200;

// The page's address for a member and page number.
export function watchlistPath(user, page) {
  return page === 1 ? `/${user}/watchlist/` : `/${user}/watchlist/page/${page}/`;
}

// The films on one watchlist page, by their Letterboxd names, in page order, and
// whether a next page exists.
export function parseWatchlist(html) {
  const grid = html.indexOf('class="poster-grid"');
  const films = [];
  if (grid >= 0) {
    for (const m of html.slice(grid).matchAll(/data-item-slug="([^"]+)"/g)) {
      if (!films.includes(m[1])) films.push(m[1]);
    }
  }
  return {
    films,
    next: /<a class="next" href="[^"]+"/.test(html),
    pages: pageCount(html),
    total: filmCount(html),
    isWatchlist: grid >= 0 || /watchlist/i.test(title(html)),
  };
}

// How many pages the watchlist has (B84): the highest number in the page links at
// the foot ("1 2 3 … 43"), or 1 for a watchlist with no page links; null if unsure.
export function pageCount(html) {
  const numbers = [...html.matchAll(/class="paginate-(?:page|current)[^"]*">(?:<a [^>]*>|<span>)(\d+)</g)].map((m) => Number(m[1]));
  if (numbers.length) return Math.max(...numbers);
  return /<a class="next" href=/.test(html) ? null : 1;
}

// Letterboxd's own count of the films on the watchlist (B84): the watchlist block's
// data-num-entries="1179", else the heading's "1,179 titles"; null if neither.
export function filmCount(html) {
  const entries = html.match(/data-num-entries="(\d+)"/);
  if (entries) return Number(entries[1]);
  const heading = html.match(/js-watchlist-count">([\d,]+)/);
  return heading ? Number(heading[1].replace(/,/g, "")) : null;
}

const title = (html) => (html.match(/<title>([^<]*)/) || [, ""])[1];

// Why an answer is a refusal (B69's rule: stop, never work around), or null.
export function refusal(status, headers, body) {
  if (status === 403 || status === 429) return `HTTP ${status}`;
  if (headers.get("cf-mitigated")) return `Cloudflare ${headers.get("cf-mitigated")}`;
  if ((status === 200 || status >= 500) && /<title>\s*(?:Just a moment|Attention Required|Access denied)/i.test(body.slice(0, 5000))) {
    return `a block or challenge page (HTTP ${status})`;
  }
  return null;
}

// robots.txt: the rules of the group naming us, else of `*`; * and $ in paths;
// the longest matching rule wins, Allow on a tie (as letterboxd.py).
export function robotsRules(text, agent = AGENT) {
  const groups = [];
  let agents = [];
  let rules = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.split("#")[0].trim();
    const at = line.indexOf(":");
    if (at < 0) continue;
    const field = line.slice(0, at).trim().toLowerCase();
    const value = line.slice(at + 1).trim();
    if (field === "user-agent") {
      if (rules.length) {
        groups.push([agents, rules]);
        agents = [];
        rules = [];
      }
      agents.push(value.toLowerCase());
    } else if ((field === "allow" || field === "disallow") && agents.length && value) {
      rules.push([field === "allow", value]);
    }
  }
  if (agents.length) groups.push([agents, rules]);
  for (const wanted of [agent.toLowerCase(), "*"]) {
    const named = groups.filter(([names]) => names.includes(wanted));
    if (named.length) return named.flatMap(([, r]) => r);
  }
  return [];
}

export function allowed(rules, path) {
  let best = null;
  for (const [allow, rule] of rules) {
    const anchored = rule.endsWith("$");
    const body = (anchored ? rule.slice(0, -1) : rule)
      .split("*")
      .map((part) => part.replace(/[.+?^${}()|[\]\\]/g, "\\$&"))
      .join(".*");
    if (new RegExp(`^${body}${anchored ? "$" : ""}`).test(path)) {
      if (!best || rule.length > best[0] || (rule.length === best[0] && allow)) best = [rule.length, allow];
    }
  }
  return best ? best[1] : true;
}
