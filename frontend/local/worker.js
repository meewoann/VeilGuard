// Model host: inference in a Web Worker so the page never freezes. The gateway starts two of these, one for the NER and one for
// the LLM: loading or running Qwen never makes a file wait for its quick scan. Everything runs on this device
// (WebGPU, or WASM on the CPU). The only network traffic is downloading model files and the runtime; document
// text never leaves this worker except back to the page.
import * as T from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2/dist/transformers.min.js";

import { loadNer, NER_MODEL } from "./ner.js";
import { DeadlineExceeded, detect, LLM_MAX_NEW_TOKENS, LLM_MODEL, LLM_SYSTEM_PROMPT, llmDetect } from "./pipeline.js";

const MODELS_URL = new URL("../models/", import.meta.url).href;

// The NER model is served by this site (split into <25 MiB parts); the LLM comes straight from the Hugging Face
// hub. Both end up in Cache Storage, so a second visit loads from disk.
T.env.localModelPath = MODELS_URL;
T.env.allowLocalModels = true;
T.env.allowRemoteModels = true;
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
const HUB_NER = `https://huggingface.co/${NER_MODEL}/resolve/main/`;
T.env.fetch = async (url, opts) => {
  let u = String(url instanceof Request ? url.url : url);
  // Transformers.js 4.3.2 probes tokenizer_config.json on the hub even with local_files_only: answer it locally
  if (u.startsWith(HUB_NER)) u = `${MODELS_URL}${NER_MODEL}/${u.slice(HUB_NER.length).split("?")[0]}`;
  if (!u.startsWith(MODELS_URL)) return fetch(url, opts);
  const rel = decodeURIComponent(u.slice(MODELS_URL.length));
  if (!rel.startsWith(`${NER_MODEL}/`)) return new Response(null, { status: 404 });  // not hosted here -> hub
  parts ??= await fetch(`${MODELS_URL}parts.json`).then((r) => r.json());
  const p = parts[rel];
  if (!p) return fetch(u, opts);
  let i = 0;
  const body = new ReadableStream({
    async pull(ctrl) {
      if (i >= p.n) return ctrl.close();
      const r = await fetch(`${u}.part${i++}`);
      if (!r.ok) return ctrl.error(new Error(`HTTP ${r.status} for part ${i - 1}`));
      ctrl.enqueue(new Uint8Array(await r.arrayBuffer()));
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
  // served by this site only: never ask the hub about it (no request for files the export doesn't ship)
  const ner = await loadNer(T, { ...plan.ner, local_files_only: true, progress_callback: progress("ner") });
  await ner("Ông Nguyễn Văn A sống ở Hà Nội.");  // warm-up (WebGPU shader compile / WASM init)
  post({ type: "status", model: "ner", status: "ready", warmup_s: +((performance.now() - t) / 1000).toFixed(1) });
  return ner;
}

async function loadLlm() {
  if (!plan.llm) throw new Error("Thiết bị không có WebGPU, lớp LLM không chạy được");
  post({ type: "status", model: "llm", status: "loading" });
  const t = performance.now();
  const opts = { progress_callback: progress("llm") };
  const tok = await T.AutoTokenizer.from_pretrained(LLM_MODEL, opts);
  const model = await T.AutoModelForCausalLM.from_pretrained(LLM_MODEL, { ...plan.llm, ...opts });

  const run = async (messages, maxNewTokens, onText = null) => {
    const inputs = tok.apply_chat_template(messages, { add_generation_prompt: true, return_dict: true });
    const streamer = onText ? new T.TextStreamer(tok, { skip_prompt: true, skip_special_tokens: true, callback_function: onText }) : undefined;
    const out = await model.generate({ ...inputs, max_new_tokens: maxNewTokens, do_sample: false, streamer });
    const n = inputs.input_ids.dims[1];
    return tok.batch_decode(out.slice(null, [n, null]), { skip_special_tokens: true })[0];
  };
  const llm = {
    generate: (chunk) => run([{ role: "system", content: LLM_SYSTEM_PROMPT }, { role: "user", content: chunk }], LLM_MAX_NEW_TOKENS),
    chat: run,
  };
  await llm.generate("Ông Nguyễn Văn A, SĐT 0912345678.");  // warm-up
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
  async generate({ chunk, system = null }) {
    const llm = await loadModel("llm");
    return exclusive(async () => {
      const t = performance.now();
      const raw = system ? await llm.chat([{ role: "system", content: system }, { role: "user", content: chunk }], LLM_MAX_NEW_TOKENS)
        : await llm.generate(chunk);
      return { raw, ms: Math.round(performance.now() - t) };
    });
  },

  /** The simulated cloud AI in "local" mode: the on-device LLM answers the masked conversation. */
  async chat({ messages, maxNewTokens }, id) {
    const llm = await loadModel("llm");
    return exclusive(() => llm.chat(messages, maxNewTokens, (text) => text && post({ id, type: "delta", text })));
  },
};

self.onmessage = async ({ data: { id, type, ...args } }) => {
  try {
    post({ id, type: "result", value: await handlers[type](args, id) });
  } catch (e) {
    post({ id, type: "error", name: e?.name || "Error", message: String(e?.message || e) });
  }
};
