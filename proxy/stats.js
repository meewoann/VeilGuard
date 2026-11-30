// POST /api/stats: counters for the DPO page (no content, no IPs).
import { settings } from "./config.js";
import { NO_STORE, Refusal, checkCode, checkOrigin, readStats } from "./guard.js";

export async function handleStats({ request, env }) {
  try {
    const cfg = settings(env);
    checkOrigin(request, cfg);
    await checkCode(request, env, cfg);
    return new Response(JSON.stringify({ rows: await readStats(env.DB) }), { headers: { ...NO_STORE, "content-type": "application/json" } });
  } catch (e) {
    return (e instanceof Refusal ? e : new Refusal("not_configured")).response();
  }
}
