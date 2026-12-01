// The user's own provider: their key travels with the request, is used once and never stored or logged. Only well-known providers or
// a public https address; redirects are not followed, so the key cannot be passed on.
import { checkLogin } from "./auth.js";
import { settings } from "./config.js";
import { NO_STORE, Refusal, bump, checkCode, checkOrigin } from "./guard.js";

export const PRESETS = {
  openai: { name: "OpenAI", baseUrl: "https://api.openai.com/v1", tokensParam: "max_completion_tokens" },
  gemini: { name: "Gemini", baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai", tokensParam: "max_completion_tokens" },
  openrouter: { name: "OpenRouter", baseUrl: "https://openrouter.ai/api/v1", tokensParam: "max_tokens" },
  groq: { name: "Groq", baseUrl: "https://api.groq.com/openai/v1", tokensParam: "max_completion_tokens" },
  cerebras: { name: "Cerebras", baseUrl: "https://api.cerebras.ai/v1", tokensParam: "max_completion_tokens" },
  mistral: { name: "Mistral", baseUrl: "https://api.mistral.ai/v1", tokensParam: "max_tokens" },
};

/** A public https host, nothing inside a network and not this site. */
export function publicUrl(text, cfg) {
  let u;
  try { u = new URL(text); } catch { return null; }
  const local = cfg.allowLocalhost && u.protocol === "http:" && u.hostname === "127.0.0.1";  // tests and development
  const host = u.hostname.toLowerCase().replace(/\.$/, "");
  const ok = u.protocol === "https:" && !u.port && host.includes(".") && !/^[\d.]+$/.test(host) && !host.includes(":") &&
    !/(^|\.)(localhost|local|internal|lan|home|corp|arpa|test|invalid)$/.test(host) && !cfg.origins.some((o) => new URL(o).hostname === host || host.endsWith(`.${new URL(o).hostname}`));
  return (ok || local) && !u.username && !u.password && !u.search && !u.hash ? u.href.replace(/\/+$/, "") : null;
}

/** body.own -> a provider as proxy/config.js describes them. */
export function ownProvider(own, cfg, needModel = true) {
  const str = (v, max) => typeof v === "string" && v.length <= max;
  const custom = own?.preset === "custom", preset = Object.hasOwn(PRESETS, own?.preset ?? "") ? PRESETS[own.preset] : null;
  const baseUrl = custom && str(own.baseUrl, 300) ? publicUrl(own.baseUrl.trim(), cfg) : preset?.baseUrl;
  const key = str(own?.key, 500) ? own.key.trim() : "", model = str(own?.model, 200) ? own.model.trim() : "";
  if (!baseUrl || !/^[\x21-\x7e]{8,500}$/.test(key) || (needModel ? !/^[\w.:/@+-]{1,200}$/.test(model) : false)) throw new Refusal("own_invalid");
  return { id: "own", name: preset?.name ?? new URL(baseUrl).hostname, baseUrl, key, model, tokensParam: preset?.tokensParam ?? "max_tokens", extra: {} };
}

/** What went wrong at the user's provider, in words they can act on. */
export const ownRefusal = (code) => new Refusal(code === 401 || code === 403 ? "own_key" : code === 400 || code === 404 || code === 422 ? "own_model" : code === 402 || code === 429 ? "own_limit" : "own_failed");

/** POST /api/models {own}: model ids the key can use. Checks key and address without spending a token. */
export async function handleModels({ request, env }) {
  try {
    const cfg = settings(env);
    checkOrigin(request, cfg);
    if (!(Number(request.headers.get("content-length")) <= 4000)) throw new Refusal("bad_request");
    const { key, win, retry } = await checkCode(request, env, cfg, false);
    await checkLogin(request, env, cfg);
    let body;
    try { body = JSON.parse(await request.text()); } catch { throw new Refusal("bad_request"); }
    const provider = ownProvider(body?.own, cfg, false);
    if ((await bump(env.DB, `models:${key}`, win)) > cfg.ownPerHour) throw new Refusal("rate_limited", retry);
    let res;
    try { res = await fetch(`${provider.baseUrl}/models`, { redirect: "manual", signal: AbortSignal.timeout(cfg.timeoutMs), headers: { authorization: `Bearer ${provider.key}` } }); }
    catch { throw new Refusal("own_failed"); }
    if (!res.ok) throw res.status === 404 || res.status === 400 ? new Refusal(provider.name === "Gemini" && res.status === 400 ? "own_key" : "own_failed") : ownRefusal(res.status);
    let data;
    try { data = (await res.json()).data; } catch { throw new Refusal("own_failed"); }
    if (!Array.isArray(data)) throw new Refusal("own_failed");
    const models = data.map((m) => String(m?.id ?? "").replace(/^models\//, "")).filter((id) => /^[\w.:/@+-]{1,200}$/.test(id)).sort().slice(0, 600);
    return new Response(JSON.stringify({ name: provider.name, models }), { headers: { ...NO_STORE, "content-type": "application/json" } });
  } catch (e) {
    return (e instanceof Refusal ? e : new Refusal("not_configured")).response();
  }
}
