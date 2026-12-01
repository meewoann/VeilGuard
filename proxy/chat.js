// POST /api/chat: masked messages in, answer out as NDJSON ({type: provider | delta | done | error}).
// Bodies are never logged: only timings, the provider used and error codes.
import { assistantPrompt } from "../frontend/local/pipeline.js";
import { checkLogin } from "./auth.js";
import { settings } from "./config.js";
import { ownProvider, ownRefusal } from "./own.js";
import { NO_STORE, Refusal, checkCode, checkOrigin, checkRate, countSend } from "./guard.js";

const SCANS = ["deep", "fast", "rules"];
const MAX_MESSAGES = 60;
const STYLES = { lang: ["vi", "en", "auto"], length: ["short", "detailed"] };

export async function handleChat({ request, env, waitUntil }) {
  const t0 = Date.now(), cfg = settings(env), attempts = [];
  const log = (outcome, extra = {}) => console.log(JSON.stringify({ event: "chat", outcome, ms: Date.now() - t0, attempts, ...extra }));
  try {
    checkOrigin(request, cfg);
    // 4 bytes per char is the worst case: refuse before reading a huge body
    const bytes = Number(request.headers.get("content-length"));
    if (!bytes || bytes > cfg.maxInputChars * 4 + 20000) throw new Refusal("too_large");
    const caller = await checkCode(request, env, cfg, cfg.requireCode);
    await checkLogin(request, env, cfg);
    const { messages, scan, style, prefer, own } = parseBody(await request.text(), cfg);
    const providers = own ? [ownProvider(own, cfg)] : [...cfg.providers].sort((a, b) => (b.id === prefer) - (a.id === prefer));
    if (!providers.length) throw new Refusal("not_configured");
    await checkRate(env, cfg, caller, !!own);
    if (own) cfg.timeoutMs = cfg.ownTimeoutMs;

    const answer = await firstAnswer({ ...cfg, providers }, messages, style, attempts);
    waitUntil(countSend(env.DB, answer?.provider.id ?? "none", scan).catch((e) => console.log(JSON.stringify({ event: "stats_error", name: e.name }))));
    if (!answer) throw own ? ownRefusal(attempts[0].code) : new Refusal("providers_failed");  // never falls back to another provider
    return new Response(relay(answer, cfg, log, scan), { headers: { ...NO_STORE, "content-type": "application/x-ndjson; charset=utf-8" } });
  } catch (e) {
    const refusal = e instanceof Refusal ? e : new Refusal("not_configured");  // e.g. database down: fail closed
    log(refusal.code, e instanceof Refusal ? {} : { error: e.name });
    return refusal.response();
  }
}

function parseBody(text, cfg) {
  let body;
  try { body = JSON.parse(text); } catch { throw new Refusal("bad_request"); }
  const ms = body?.messages;
  const ok = Array.isArray(ms) && ms.length && ms.length <= MAX_MESSAGES && SCANS.includes(body.scan) && ms.at(-1).role === "user" &&
    ms.every((m) => (m?.role === "user" || m?.role === "assistant") && typeof m.content === "string" && m.content);
  if (!ok) throw new Refusal("bad_request");
  if (ms.reduce((n, m) => n + m.content.length, 0) > cfg.maxInputChars) throw new Refusal("too_large");
  const style = body.style ?? {};
  if (!STYLES.lang.includes(style.lang ?? "vi") || !STYLES.length.includes(style.length ?? "short")) throw new Refusal("bad_request");
  return { scan: body.scan, style: { lang: style.lang, length: style.length }, prefer: typeof body.prefer === "string" ? body.prefer : null, own: body.own ?? null,
    messages: ms.map(({ role, content }) => ({ role, content })) };
}

/** Try the providers in order until one starts answering. Any failure (429, 5xx, timeout, rejected key, request too
 * large for its free tier, empty answer) moves on to the next. */
async function firstAnswer(cfg, messages, style, attempts) {
  for (const provider of cfg.providers) {
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), cfg.timeoutMs);
    let code;
    try {
      const res = await fetch(`${provider.baseUrl}/chat/completions`, {
        method: "POST", signal: ctl.signal, redirect: "manual",
        headers: { "content-type": "application/json", authorization: `Bearer ${provider.key}` },
        body: JSON.stringify({ model: provider.model, stream: true, [provider.tokensParam || "max_completion_tokens"]: cfg.maxOutputTokens, ...provider.extra,
          messages: [{ role: "system", content: assistantPrompt(messages, style) }, ...messages] }),
      });
      if (res.ok && res.body) {
        const events = sse(res.body), first = await nextText(events);
        if (first.text) { attempts.push({ provider: provider.id, code: 200 }); return { provider, events, first, ctl }; }
        code = first.error ? "stream_error" : "empty";
      } else code = res.status;
    } catch (e) {
      code = ctl.signal.aborted ? "timeout" : e.name;
    } finally {
      clearTimeout(timer);
    }
    attempts.push({ provider: provider.id, code });
    ctl.abort();  // drop whatever is left of this provider's response
  }
  return null;
}

async function* sse(body) {
  const reader = body.getReader(), dec = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split(/\r?\n/);
      buf = lines.pop();
      for (const line of lines) {
        const data = line.startsWith("data:") ? line.slice(5).trim() : "";
        if (data === "[DONE]") return;
        if (data) yield JSON.parse(data);
      }
    }
  } finally { reader.cancel().catch(() => {}); }
}

/** Next piece of answer text (reasoning and bookkeeping events are skipped). */
async function nextText(events) {
  let finish = null;
  for (;;) {
    const { value, done } = await events.next();
    if (done) return { end: true, finish };
    if (value.error) return { error: true };
    const choice = value.choices?.[0];
    finish = choice?.finish_reason || finish;
    if (choice?.delta?.content) return { text: choice.delta.content, finish, model: value.model };
  }
}

function relay({ provider, events, first, ctl }, cfg, log, scan) {
  const enc = new TextEncoder();
  let cancelled = false;
  return new ReadableStream({
    async start(out) {
      const send = (o) => out.enqueue(enc.encode(JSON.stringify(o) + "\n"));
      let finish = first.finish, outcome = "ok";
      try {
        send({ type: "provider", name: provider.name, model: (first.model || provider.model).split("/").pop().replace(/:free$/, "") });
        for (let ev = first; ; ) {
          if (ev.error) throw new Error("stream_error");
          finish = ev.finish || finish;
          if (ev.end) break;
          send({ type: "delta", text: ev.text });
          let timer;
          ev = await Promise.race([nextText(events), new Promise((_, no) => { timer = setTimeout(() => no(new Error("idle")), cfg.timeoutMs); })]);
          clearTimeout(timer);
        }
        send({ type: "done", truncated: finish !== "stop" })  // "length", or the stream just stopped;
      } catch (e) {
        outcome = cancelled ? "cancelled" : "interrupted";
        if (!cancelled) send({ type: "error", message: "Câu trả lời bị gián đoạn, hãy thử lại" });
      } finally {
        ctl.abort();
        log(outcome, { provider: provider.id, scan });
        if (!cancelled) out.close();
      }
    },
    cancel() { cancelled = true; ctl.abort(); },
  });
}
