// The watchman (B89). Runs on Cloudflare's timer, which is independent of GitHub's:
// - 3, 4 and 5 am Sydney: if today's data is not live yet, start the nightly run
//   (GitHub's own timer often starts it hours late, or not at all);
// - 6 am Sydney: if today's data is still not live, start the Watch workflow, which
//   checks the live file itself and sends Harvey the message (a GitHub issue).
// It reads only the first bytes of the live data.json (its "generated_at"), and keeps
// nothing. Without its GITHUB_TOKEN secret it can only log what it would have done.

const REPO = "Harveylrc/sydney-cine";
const DATA = "https://sydneycinema.com/data.json";
const UA = "sydney-cine-watchman (+https://sydneycinema.com)";

export function sydney(date) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-AU", {
      timeZone: "Australia/Sydney", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", hourCycle: "h23",
    }).formatToParts(date).map((p) => [p.type, p.value]),
  );
  return { day: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour) };
}

// Today's (Sydney) from 2 am on: as watch/live.py is_fresh.
export function isFresh(made, now) {
  if (!made) return false;
  const m = sydney(made), n = sydney(now);
  return m.day === n.day && m.hour >= 2;
}

export function decide(hour, fresh) {
  if (fresh) return "nothing";
  if (hour >= 3 && hour <= 5) return "start";
  if (hour === 6) return "alarm";
  return "nothing";
}

export async function liveMade(fetcher = fetch) {
  const response = await fetcher(`${DATA}?t=${Date.now()}`, { headers: { "User-Agent": UA } });
  if (!response.ok) return null;
  const reader = response.body.getReader();
  let text = "";
  while (text.length < 200) {
    const { value, done } = await reader.read();
    if (done) break;
    text += new TextDecoder().decode(value);
  }
  reader.cancel();
  const found = /"generated_at"\s*:\s*"([^"]+)"/.exec(text);
  return found ? new Date(found[1]) : null;
}

async function dispatch(workflow, inputs, env, fetcher) {
  const response = await fetcher(
    `https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": UA,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    },
  );
  return response.status; // 204 when started
}

export async function tick(now, env, fetcher = fetch) {
  let made = null;
  try {
    made = await liveMade(fetcher);
  } catch (error) {
    console.log(`couldn't read the live data: ${error}`);
  }
  const { hour } = sydney(now);
  const action = decide(hour, isFresh(made, now));
  const line = `Sydney ${hour}:00, live data made ${made ? made.toISOString() : "unknown"}: ${action}`;
  if (action === "nothing") return { action, line };
  if (!env.GITHUB_TOKEN) return { action, line: `${line} (no GITHUB_TOKEN: not sent)` };
  const status = action === "start"
    ? await dispatch("nightly.yml", { started_by: "timer" }, env, fetcher)
    : await dispatch("watch.yml", {}, env, fetcher);
  return { action, line: `${line}; GitHub answered ${status}`, status };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(new Date(event.scheduledTime), env).then((r) => console.log(r.line)));
  },
  async fetch() {
    return new Response("Not found", { status: 404 });
  },
};
