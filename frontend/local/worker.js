// Model host: inference in a Web Worker so the page never freezes. The gateway starts two of these, one for the NER and one for
// the LLM: loading or running Qwen never makes a file wait for its quick scan. Everything runs on this device
// (WebGPU, or WASM on the CPU). The only network traffic is downloading model files and the runtime; document
// text never leaves this worker except back to the page.
import * as T from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2/dist/transformers.min.js";

import { loadNer, NER_MODEL } from "./ner.js";
import { DeadlineExceeded, detect, LLM_MAX_NEW_TOKENS, LLM_MODEL, LLM_SYSTEM_PROMPT, llmDetect } from "./pipeline.js";

const MODELS_URL = new URL("../models/", import.meta.url).href;

// Both models are served by this site (split into <25 MiB parts) and end up in Cache Storage, so a second visit loads from disk.
T.env.localModelPath = MODELS_URL;
T.env.allowLocalModels = true;
T.env.allowRemoteModels = true;  // asked for on the hub = answered by this site (env.fetch below); the CSP blocks the hub anyway
T.env.cacheKey = "veilguard-models-v1";
// Cache Storage through env.customCache: same storage as the library's default, but a failed write (quota, eviction,
// a 4 GB file the browser refuses) is reported to the page instead of being swallowed. This is also where OPFS
// would plug in if Cache Storage ever turns out to be the problem (docs/step-5-client-side.md).
T.env.useCustomCache = true;
T.env.customCache = {
  async match(key) {
    return (await caches.open(T.env.cacheKey)).match(key);
  },
  async put(key, response) {
    const file = String(key).split("/").pop();
    try {
      await (await caches.open(T.env.cacheKey)).put(key, response);
    } catch (e) {
      console.warn(`model cache write failed for ${file}: ${e.name}: ${e.message}`);  // file name only, no user data
      self.postMessage({ type: "cache_error", file, name: e?.name || "Error", message: String(e?.message || e) });
    }
  },
};
let parts = null;
const HUB = "https://huggingface.co/";
const PARALLEL = 4, TRIES = 4;

/** One part, retried: a dropped connection costs one 20 MB part, not the whole model (finished parts are in the HTTP cache). */
async function fetchPart(url) {
  for (let k = 1; ; k++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return new Uint8Array(await r.arrayBuffer());
    } catch (e) {
      if (k === TRIES) throw new Error(`${e.message} for ${url.split("/").pop()}`);
      await new Promise((ok) => setTimeout(ok, 1000 * 2 ** k));
    }
  }
}

T.env.fetch = async (url, opts) => {
  let u = String(url instanceof Request ? url.url : url);
  // Transformers.js 4.3.2 probes tokenizer_config.json on the hub even with local_files_only: answer it locally
  if (u.startsWith(HUB)) u = `${MODELS_URL}${u.slice(HUB.length).replace("/resolve/main/", "/").split("?")[0]}`;
  if (!u.startsWith(MODELS_URL)) return fetch(url, opts);
  const rel = decodeURIComponent(u.slice(MODELS_URL.length));
  if (![NER_MODEL, LLM_MODEL].some((m) => rel.startsWith(`${m}/`))) return new Response(null, { status: 404 });  // not hosted here
  parts ??= fetch(`${MODELS_URL}parts.json`, { cache: "no-cache" }).then((r) => r.json()).catch((e) => { parts = null; throw e; });
  const p = (await parts)[rel];
  if (!p) return fetch(u, opts);
  // a few parts at a time (keeps the line full between parts), handed on in order
  const coming = [];
  let next = 0, sent = 0;
  const more = () => {
    while (next < p.n && coming.length < PARALLEL) {
      const part = fetchPart(`${u}.part${next++}`);
      part.catch(() => {});  // reported when its turn comes
      coming.push(part);
    }
  };
  const body = new ReadableStream({
    async pull(ctrl) {
      if (sent === p.n) return ctrl.close();
      more();
      const bytes = await coming.shift();
      sent++;
      more();
      for (let i = 0; i < bytes.length; i += 2 ** 21) ctrl.enqueue(bytes.subarray(i, i + 2 ** 21));  // small pieces: smooth progress
    },
  });
  return new Response(body, { headers: { "content-length": String(p.size), "content-type": "application/octet-stream" } });
};

const post = (msg) => self.postMessage(msg);
const PROGRESS_MS = 200;  // a download reports every network chunk (hundreds per second): the page needs a few
const progress = (model) => {
  let last = 0;
  return (p) => {
    if (p.status !== "progress_total") return;
    const now = performance.now();
    if (now - last < PROGRESS_MS && p.loaded < p.total) return;
    last = now;
    post({ type: "progress", model, loaded: p.loaded, total: p.total });
  };
};

// ------------------------------------------------------------------------------------------------ models
let plan = null;  // {ner: {device, dtype}, llm: {device, dtype} | null}, decided by the page from the hardware, sent before anything else
const loading = {};

function loadModel(name) {
  if (!loading[name]) {
    loading[name] = (name === "ner" ? loadNerModel() : loadLlm()).catch((e) => {
      delete loading[name];  // allow a retry later
      throw e;
    });
  }
  return loading[name];
}

async function loadNerModel() {
  post({ type: "status", model: "ner", status: "loading" });
  const t = performance.now();
  const ner = await loadNer(T, { ...plan.ner, local_files_only: true, progress_callback: progress("ner") });
  await ner("Ông Nguyễn Văn A sống ở Hà Nội.");  // warm-up (WebGPU shader compile / WASM init)
  post({ type: "status", model: "ner", status: "ready", warmup_s: +((performance.now() - t) / 1000).toFixed(1) });
  return ner;
}

async function loadLlm() {
  if (!plan.llm) throw new Error("Thiết bị không có WebGPU, lớp LLM không chạy được");
  post({ type: "status", model: "llm", status: "loading" });
  const t = performance.now();
  const opts = { progress_callback: progress("llm"), local_files_only: true };
  const tok = await T.AutoTokenizer.from_pretrained(LLM_MODEL, opts);
  const model = await T.AutoModelForCausalLM.from_pretrained(LLM_MODEL, { ...plan.llm, ...opts });

  const run = async (messages, maxNewTokens) => {
    const inputs = tok.apply_chat_template(messages, { add_generation_prompt: true, enable_thinking: false, return_dict: true });
    const out = await model.generate({ ...inputs, max_new_tokens: maxNewTokens, do_sample: false });
    const n = inputs.input_ids.dims[1];
    return tok.batch_decode(out.slice(null, [n, null]), { skip_special_tokens: true })[0];
  };
  const llm = { generate: (chunk, system = LLM_SYSTEM_PROMPT) => run([{ role: "system", content: system }, { role: "user", content: chunk }], LLM_MAX_NEW_TOKENS) };
  // warm-up (shader compile) and self-test: a GPU/driver that computes wrongly must not pass for a deep scan that found nothing
  const raw = await llm.generate("Ông Nguyễn Văn Bình, SĐT 0912345678, đang điều trị viêm gan B.");
  if (!["Nguyễn Văn Bình", "0912345678", "viêm gan B"].every((v) => raw.includes(v))) throw new Error("self-test failed");
  post({ type: "status", model: "llm", status: "ready", warmup_s: +((performance.now() - t) / 1000).toFixed(1) });
  return llm;
}

// ------------------------------------------------------------------------------------------------ requests
let gpu = Promise.resolve();  // one inference at a time: ORT sessions are not re-entrant
const exclusive = (fn) => { const r = gpu.then(fn, fn); gpu = r.catch(() => {}); return r; };

const handlers = {
  init({ plan: p }) { plan = p; return true; },
  load({ model }) { return loadModel(model).then(() => true); },

  /** The LLM layer alone, in its own worker: {ents} or {error}. The timeout starts once the model is loaded. */
  async llm({ text, timeoutMs }, id) {
    const llm = await loadModel("llm");
    return exclusive(async () => {
      try {
        return { ents: await llmDetect(text, llm.generate, performance.now() + timeoutMs, undefined, (done, total) => post({ id, type: "step", layer: "llm", done, total })) };
      } catch (e) {
        return { error: { deadline: e instanceof DeadlineExceeded, name: e?.name || "Error", message: String(e?.message || e) } };
      }
    });
  },

  /** pii.detect: rules + NER here, plus what the LLM worker found (or how it failed). */
  async detect({ text, useNer, llm }, id) {
    const model = useNer ? await loadModel("ner") : null;
    return exclusive(async () => {
      const [ents, info] = await detect(text, {
        ner: model && ((t) => model(t, (done, total) => post({ id, type: "step", layer: "ner", done, total }))),
        llm: llm && (async () => {
          if (llm.ents) return llm.ents;
          throw llm.error.deadline ? new DeadlineExceeded(llm.error.message) : Object.assign(new Error(llm.error.message), { name: llm.error.name });
        }),
      });
      return { ents, info };
    });
  },

  /** Dev/bench: raw model output + timing for one chunk (returned to the page only, never logged). */
  async generate({ chunk, system }) {
    const llm = await loadModel("llm");
    return exclusive(async () => {
      const t = performance.now();
      const raw = await llm.generate(chunk, system);
      return { raw, ms: Math.round(performance.now() - t) };
    });
  },
};

self.onmessage = async ({ data: { id, type, ...args } }) => {
  try {
    post({ id, type: "result", value: await handlers[type](args, id) });
  } catch (e) {
    post({ id, type: "error", name: e?.name || "Error", message: String(e?.message || e) });
  }
};
