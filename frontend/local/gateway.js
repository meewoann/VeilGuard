// The VeilGuard gateway running in the browser: a port of backend/app/main.py with the same request/response
// shapes, so app.js works against either. PDF parsing, detection, masking and the simulated AI all happen on this
// device; nothing about the document is sent anywhere (the only requests are for the runtime and model files).
import { extract } from "./docs.js";
import { ocrPool } from "./ocr-pool.js";
import { clean, PdfError } from "./pdf.js";
import {
  assistantPrompt, maskWords, echoPieces, echoReply, entId, joinPages, LLM_MODEL, merge, pageOf, UNCERTAIN, Vault, applyOverrides,
} from "./pipeline.js";
import { NER_MODEL } from "./ner.js";

const PDFJS_ROOT = "https://cdn.jsdelivr.net/npm/pdfjs-dist@6.5.438/", PDFJS = `${PDFJS_ROOT}build/`;
let pdfjsLoading = null;
/** pdf.js, loaded when first needed (or when the page is idle): it must not hold up the rest of the page. */
function loadPdfjs() {
  pdfjsLoading ??= import(`${PDFJS}pdf.min.mjs`).then((pdfjs) => {
    // pdf.js parses in its own worker; a cross-origin worker script needs a same-origin (blob) module shim.
    // Canvases there stay in memory: for a scan pdf.js probes how large a canvas may be, which crashes Chrome's GPU process (and
    // the LLM with it) on some drivers.
    const shim = `import "${PDFJS}pdf.worker.min.mjs";
      const get = OffscreenCanvas.prototype.getContext;
      OffscreenCanvas.prototype.getContext = function (type, o) { return get.call(this, type, { ...o, willReadFrequently: true }); };`;
    pdfjs.GlobalWorkerOptions.workerPort = new Worker(URL.createObjectURL(new Blob([shim], { type: "text/javascript" })), { type: "module" });
    return { ...pdfjs, wasmUrl: `${PDFJS_ROOT}wasm/` };  // decoders of scanned pages (JBIG2, JPEG 2000)
  }).catch((e) => { pdfjsLoading = null; throw e; });  // retry on the next file
  return pdfjsLoading;
}

const MAX_UPLOAD_BYTES = 20 * 2 ** 20;
const DEEP_TIMEOUT_MS = 900_000;  // about 250 chunks on a mid-range GPU; the progress bar shows where it is
const ECHO_DELAY_MS = 10;
const MIN_RAM_GB_FOR_LLM = 4;     // navigator.deviceMemory
const CACHE = "veilguard-models-v1";
const LLM_NAME = "Qwen3-0.6B";
const SIZES = { ner: 254, llm: { q4f16: 340, q4: 387 } };  // MiB (what the progress shows), before the download starts

const uid = () => crypto.randomUUID().replaceAll("-", "");
const idle = (fn) => globalThis.requestIdleCallback ? requestIdleCallback(fn, { timeout: 1500 }) : setTimeout(fn, 300);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ------------------------------------------------------------------------------------------------ hardware
async function detectHardware() {
  const hw = { webgpu: false, f16: false, fallback: false, adapter: null, ram_gb: navigator.deviceMemory ?? null,
    cores: navigator.hardwareConcurrency ?? null };
  try {
    const a = await navigator.gpu?.requestAdapter({ powerPreference: "high-performance" });
    if (a) {
      hw.webgpu = true;
      hw.f16 = a.features.has("shader-f16");
      hw.fallback = !!a.info?.isFallbackAdapter;  // software (SwiftShader): far too slow for an LLM
      hw.adapter = [a.info?.vendor, a.info?.architecture, a.info?.description].filter(Boolean).join(" ") || "GPU";
    }
  } catch { /* no WebGPU */ }
  return hw;
}

// ------------------------------------------------------------------------------------------------ storage
const MIN_QUOTA_GB = 1;  // the models need ~0.7 GB: below this they may not fit, and get downloaded again every visit
const gb = (bytes) => +(bytes / 2 ** 30).toFixed(2);

/** persist() asks the browser not to evict the model cache under storage pressure (granted more readily once the
 * site is installed as an app); estimate() says how much this site may store. */
async function storageInfo(askPersist = false) {
  const st = { quota_gb: null, usage_gb: null, free_gb: null, persisted: false, warnings: [] };
  try {
    st.persisted = askPersist ? await navigator.storage.persist() : await navigator.storage.persisted();
    const { quota, usage } = await navigator.storage.estimate();
    Object.assign(st, { quota_gb: gb(quota), usage_gb: gb(usage), free_gb: gb(quota - usage) });
  } catch (e) {
    st.warnings.push(`Trình duyệt không cho biết dung lượng lưu trữ (${e.name})`);
    return st;
  }
  if (st.quota_gb < MIN_QUOTA_GB) {
    st.warnings.push(`Hạn mức lưu trữ chỉ ${st.quota_gb} GB (< ${MIN_QUOTA_GB} GB): model có thể không lưu được và phải tải lại mỗi lần mở. Giải phóng ổ đĩa hoặc dùng cửa sổ thường (không ẩn danh).`);
  }
  if (!st.persisted) {
    st.warnings.push("Lưu trữ chưa được giữ cố định (persisted = false): trình duyệt có thể xoá model khi thiếu chỗ. Cài ứng dụng (nút Cài ứng dụng) để giữ lâu dài.");
  }
  return st;
}

/** Which device/precision each model runs with, and why the LLM can't run (if so). */
function makePlan(hw) {
  const gpuOk = hw.webgpu && !hw.fallback;
  const plan = {
    ner: gpuOk && hw.f16 ? { device: "webgpu", dtype: "fp16" } : { device: "wasm", dtype: "fp16" },
    llm: gpuOk ? { device: "webgpu", dtype: hw.f16 ? "q4f16" : "q4" } : null,
    llm_reason: null,
    llm_fix: null,
  };
  // no usable GPU: llm_fix tells the UI which "turn it on" guide to show (a page cannot change browser flags itself)
  if (!gpuOk) {
    const ua = navigator.userAgent, chromium = /Chrome\//.test(ua) && !/Android/.test(ua);
    plan.llm_fix = !chromium ? "browser" : /Linux/.test(ua) ? "linux-flags" : "hwaccel";
    plan.llm_reason = hw.webgpu ? "WebGPU đang chạy bằng phần mềm, chưa dùng GPU thật"
      : plan.llm_fix === "browser" ? "trình duyệt/thiết bị không hỗ trợ WebGPU" : "trình duyệt chưa bật WebGPU";
  }
  else if (hw.ram_gb && hw.ram_gb < MIN_RAM_GB_FOR_LLM) { plan.llm = null; plan.llm_reason = `RAM ${hw.ram_gb} GB, cần ≥ ${MIN_RAM_GB_FOR_LLM} GB`; }
  return plan;
}

/** Files a model needs, as they appear in the cache: every one must be there for "read from disk". */
function modelFiles(plan) {
  const llm = plan.llm && [`onnx/model_${plan.llm.dtype}.onnx`, `onnx/model_${plan.llm.dtype}.onnx_data`, "tokenizer.json", "config.json"].map((f) => `${LLM_MODEL}/${f}`);
  return { ner: [`onnx/model_${plan.ner.dtype}.onnx`, "tokenizer.json", "config.json"].map((f) => `${NER_MODEL}/${f}`), llm };
}

/** "disk" if every file of the model is in Cache Storage, else "network". */
async function cacheSource(plan) {
  const out = { ner: "network", llm: plan.llm ? "network" : null };
  try {
    const keys = (await (await caches.open(CACHE)).keys()).map((r) => decodeURIComponent(r.url));
    for (const [m, files] of Object.entries(modelFiles(plan))) {
      if (files && files.every((f) => keys.some((k) => k.endsWith(f)))) out[m] = "disk";
    }
  } catch { /* no Cache Storage (e.g. some private windows): everything comes from the network */ }
  return out;
}

/** Files of models this version no longer uses (e.g. the 3.7 GB Qwen3-4B) must not stay on the user's disk. */
async function dropOldModels() {
  try {
    const cache = await caches.open(CACHE);
    for (const req of await cache.keys()) if (![NER_MODEL, LLM_MODEL].some((m) => decodeURIComponent(req.url).includes(`/${m}/`))) await cache.delete(req);
  } catch { /* no Cache Storage */ }
}

// ------------------------------------------------------------------------------------------------ worker
function startWorker(plan, onMessage) {
  const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  const calls = new Map();
  let seq = 0;
  worker.onmessage = ({ data }) => {
    const call = calls.get(data.id);
    if (data.type === "result") { calls.delete(data.id); call.resolve(data.value); }
    else if (data.type === "error") { calls.delete(data.id); call.reject(Object.assign(new Error(data.message), { name: data.name })); }
    else if (data.type === "step") call?.onEvent?.(data);
    else onMessage(data);
  };
  worker.onerror = (e) => { for (const c of calls.values()) c.reject(new Error(e.message || "worker crashed")); calls.clear(); };
  const call = (type, args = {}, onEvent = null) => new Promise((resolve, reject) => {
    const id = ++seq;
    calls.set(id, { resolve, reject, onEvent });
    worker.postMessage({ id, type, ...args });
  });
  call("init", { plan }).catch(() => {});
  return {
    call,
    terminate() {
      worker.terminate();
      for (const c of calls.values()) c.reject(new Error("worker restarted"));
      calls.clear();
    },
  };
}

// ------------------------------------------------------------------------------------------------ gateway
const PROXY = new URL("../api/chat", import.meta.url);  // Cloudflare Pages Function on this site (proxy/chat.js)
const CHAT_IDLE_MS = 60_000;

/** Send the masked payload to the chat proxy and stream the answer. Nothing but masked text goes in here. */
async function askProxy(payload, scan, askCode, onEvent, { style, prefer, own }) {
  const body = JSON.stringify({ messages: payload.messages, scan, style, prefer, own });  // undefined ones are left out
  let res, err = null;
  // first try with the saved code or none: the proxy says whether it wants one
  for (let code = askCode.saved(); ; ) {
    try { res = await fetch(PROXY, { method: "POST", headers: { "Content-Type": "application/json", ...(code && { "X-Access-Code": code }) }, body }); }
    catch {  // on a developer's machine the page itself still opens from the service worker when the server is off
      throw new ChatError(/^(localhost|127\.)/.test(location.hostname) ? `Máy chủ ${location.host} đang tắt: chạy lại make dev (hoặc make web-serve) rồi gửi lại`
        : "Không kết nối được máy chủ chat, hãy kiểm tra mạng rồi thử lại");
    }
    err = res.ok ? null : await res.json().catch(() => ({}));
    if (err?.error === "login_required") throw Object.assign(new ChatError("Phiên đăng nhập đã hết hạn."), { login: true });
    if (err?.error !== "bad_code") { if (res.ok && code) askCode.accepted(code); break; }
    code = await askCode(!!code);  // null = the user closed the dialog
    if (!code) throw new ChatError("Cần mã truy cập demo để chat");
  }
  if (err) {
    const wait = Math.ceil(Number(res.headers.get("retry-after")) / 60);
    throw new ChatError((err.message || `Máy chủ chat lỗi (${res.status})`) + (wait ? ` (khoảng ${wait} phút nữa)` : ""));
  }
  if (!(res.headers.get("content-type") || "").includes("ndjson")) throw new ChatError("Trang này chưa có máy chủ chat");
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = "", masked = "";
  for (;;) {
    let timer;
    const idle = new Promise((_, no) => { timer = setTimeout(() => no(new ChatError("AI trả lời quá lâu, hãy thử lại")), CHAT_IDLE_MS); });
    const { value, done } = await Promise.race([reader.read(), idle]).catch((e) => {
      reader.cancel().catch(() => {});
      throw e instanceof ChatError ? e : new ChatError("Câu trả lời bị gián đoạn, hãy thử lại");
    }).finally(() => clearTimeout(timer));
    if (done) throw new ChatError("Câu trả lời bị gián đoạn, hãy thử lại");
    buf += dec.decode(value, { stream: true });
    const lines = buf.split("\n");
    buf = lines.pop();
    for (const ev of lines.filter(Boolean).map((l) => JSON.parse(l))) {
      if (ev.type === "provider") onEvent({ type: "provider", name: ev.name, model: ev.model });
      else if (ev.type === "delta") { masked += ev.text; onEvent(ev); }
      else if (ev.type === "error") throw new ChatError(ev.message);
      else if (ev.type === "done") {
        if (ev.truncated) { const t = "\n\n_(câu trả lời bị cắt vì quá dài)_"; masked += t; onEvent({ type: "delta", text: t }); }
        return masked;
      }
    }
  }
}
class ChatError extends Error {}  // message is safe to show

/** assistant: "proxy" (cloud AI through the proxy, masked text only) | "echo" (simulated, offline) */
export async function createGateway({ onStatus = () => {}, assistant = "proxy", askCode = null, options = () => ({}) } = {}) {
  const hw = await detectHardware();
  const plan = makePlan(hw);
  let [storage, source] = await Promise.all([storageInfo(true), cacheSource(plan)]);
  const status = { ner: "not_loaded", llm: plan.llm ? "not_loaded" : "unavailable" };
  const progress = {}, warmup = {}, errors = {}, cacheErrors = [];
  if (!plan.llm) errors.llm = plan.llm_reason;
  const VAULTS = new Map(), ATTACHMENTS = new Map(), HISTORY = new Map(), PAGES = new WeakMap();

  const onWorker = async (m) => {
    if (m.type === "progress") progress[m.model] = { loaded: m.loaded, total: m.total };
    if (m.type === "status") { status[m.model] = m.status; if (m.warmup_s != null) warmup[m.model] = m.warmup_s; }
    if (m.type === "cache_error") cacheErrors.push(`${m.file}: ${m.name} (${m.message})`.slice(0, 200));
    if (m.type === "status" && m.status === "ready") {  // the download just landed on disk (or failed to): re-check
      [storage, source] = await Promise.all([storageInfo(), cacheSource(plan)]);
    }
    onStatus(config());
  };
  const nerWorker = startWorker(plan, onWorker);
  let llmWorker = null;  // started with the first load of the LLM
  const workerOf = (model) => model === "ner" ? nerWorker : (llmWorker ??= startWorker(plan, onWorker));
  const call = (...a) => nerWorker.call(...a);

  /** A failed GPU load (usually out of VRAM) leaves that worker's WebGPU device broken: end it, the NER worker is untouched. */
  function resetWithoutLlm(reason) {
    llmWorker?.terminate();
    llmWorker = null;
    plan.llm = null;
    plan.llm_reason = reason;
    errors.llm = reason;
    status.llm = "unavailable";
    onStatus(config());
  }

  const load = (model) => {
    if (status[model] === "unavailable") return Promise.reject(new Error(errors[model]));
    return workerOf(model).call("load", { model }).catch((e) => {
      const msg = `${e.name}: ${e.message}`;
      if (msg.includes("worker restarted")) throw e;  // another load already failed and reset the worker
      if (model === "llm" && plan.llm?.dtype === "q4f16" && !msg.includes("memory")) {
        // half precision does not work on this device: the float32 variant of the same model does
        llmWorker?.terminate();
        llmWorker = null;
        plan.llm = { device: "webgpu", dtype: "q4" };
        return load("llm");
      }
      if (model === "llm") {
        const vram = /memory|Invalid Buffer|device (was )?lost/i.test(msg);
        resetWithoutLlm(vram ? `không đủ bộ nhớ GPU cho ${LLM_NAME} (cần ~1-2 GB VRAM trống)` : `không chạy được trên GPU này (${msg.slice(0, 200)})`);
      } else {
        status[model] = "unavailable";
        errors[model] = msg.slice(0, 300);
        onStatus(config());
      }
      throw e;
    });
  };

  function config() {
    return {
      runtime: "browser",
      gpu: plan.llm !== null || plan.ner.device === "webgpu",
      gpu_name: hw.adapter,
      hardware: hw,
      plan,
      ner: status.ner,
      llm: status.llm,
      llm_loadable: !!plan.llm,
      progress: { ...progress },
      sizes_mb: { ner: SIZES.ner, llm: SIZES.llm[plan.llm?.dtype ?? "q4"] },
      llm_name: LLM_NAME,
      models: { ner: NER_MODEL, llm: plan.llm ? `${LLM_MODEL} (${plan.llm.dtype})` : null },
      llm_backend: plan.llm ? "transformers.js (webgpu)" : null,
      warmup_s: { ...warmup },
      errors: { ...errors },
      storage,
      source: { ...source },          // where each model will load from: "disk" (cached) | "network"
      cache_errors: [...cacheErrors], // failed cache writes: the model works this time but downloads again next time
      assistant,
    };
  }

  // Get the models going once the page has settled, NER first: from disk for returning visitors, else downloaded while the user is
  // still choosing a file (~0.6 GB in all). Not on metered connections: there the first file starts it.
  idle(async () => {
    dropOldModels();
    loadPdfjs().catch(() => {});
    const net = navigator.connection, metered = net?.saveData || net?.type === "cellular";
    if (source.ner === "disk" || !metered) await load("ner").catch(() => {});
    if (plan.llm && (source.llm === "disk" || !metered)) await load("llm").catch(() => {});
  });

  const runLlm = (text, onStep) => llmWorker.call("llm", { text, timeoutMs: DEEP_TIMEOUT_MS }, onStep);

  /** pii.detect in the worker. Deep = NER + LLM; if the LLM can't run, the NER result comes back with a warning. */
  async function detect(text, deep, onStep = null) {
    if (!deep) {
      const useNer = status.ner === "ready";
      if (status.ner === "not_loaded") load("ner").catch(() => {});  // download in the background, deep waits for it
      return call("detect", { text, useNer }, onStep);
    }
    const pre = [];
    let useNer = true, useLlm = !!plan.llm;
    await load("ner").catch(() => { useNer = false; pre.push(`Lớp NER không khả dụng (${errors.ner})`); });
    if (useLlm) await load("llm").catch(() => { useLlm = false; });
    if (!useLlm) pre.push(`Lớp LLM không khả dụng (${errors.llm}), chỉ có kết quả fast`);
    let llm = null;
    try {
      if (useLlm) llm = await runLlm(text, onStep);
      if (llm?.error && !llm.error.deadline) {  // usually a lost GPU (driver reset, sleep, crash): a fresh worker gets a new one
        console.warn("llm restarted after", llm.error.name);
        llmWorker?.terminate();
        llmWorker = null;
        status.llm = "not_loaded";
        await load("llm");
        llm = await runLlm(text, onStep);
      }
    }
    catch (e) {  // the LLM worker died: the other layers still answer
      resetWithoutLlm(`lỗi khi chạy (${e.name})`);
      pre.push(`Lớp LLM lỗi (${e.name}), chỉ có kết quả fast`);
    }
    const r = await call("detect", { text, useNer, llm });
    r.info.warnings = pre.concat(r.info.warnings);
    return r;
  }

  function pagesOf(file, onStep, signal) {
    if (!PAGES.has(file)) {
      PAGES.set(file, file.arrayBuffer().then((b) => extract(file.name, new Uint8Array(b), loadPdfjs,
        (done, total, layer = "text") => onStep({ layer, done, total }), () => ocrPool(signal))));
      PAGES.get(file).catch(() => PAGES.delete(file));  // e.g. pdf.js could not be downloaded: try again next time
    }
    return PAGES.get(file);
  }

  function attachmentEntities(attachmentId, overrides, conversationId = null) {
    const att = ATTACHMENTS.get(attachmentId);
    if (!att || (conversationId && att.conversation_id !== conversationId)) throw new Error("Không tìm thấy file đính kèm");
    return [att, applyOverrides(att.text, att.entities, overrides)];
  }

  return {
    config,

    /** onStep({layer: "text" | "ner" | "llm", done, total}) while it works */
    async scan(file, mode, conversationId, signal, onStep = () => {}) {
      if (file.size > MAX_UPLOAD_BYTES) return { blocked: true, reason: `File quá lớn (> ${MAX_UPLOAD_BYTES / 2 ** 20} MB)` };
      let pages;
      try { pages = await pagesOf(file, onStep, signal); }
      catch (e) {
        if (e instanceof PdfError) return { blocked: true, reason: e.message };
        throw e;
      }
      signal?.throwIfAborted();
      const [text, starts] = joinPages(pages);
      const t0 = performance.now();
      let ents, info;
      try {
        ({ ents, info } = await detect(text, mode === "deep", onStep));
        ents = maskWords(text, ents, options().words ?? []);
      }
      catch (e) {  // fail closed: a detection error must never let the file through
        console.error("detection failed", e.name);
        return { blocked: true, reason: "Lỗi khi nhận diện dữ liệu nhạy cảm, file bị chặn để an toàn" };
      }
      if (signal?.aborted) throw new DOMException("aborted", "AbortError");
      const tookMs = Math.round(performance.now() - t0);

      let cid = conversationId;
      if (!VAULTS.has(cid)) { cid = uid(); VAULTS.set(cid, new Vault()); }
      const preview = VAULTS.get(cid).clone().mask(text, ents);
      const attachmentId = uid();
      ATTACHMENTS.set(attachmentId, { conversation_id: cid, text, entities: ents, pages: pages.length, mode: info.mode, layers: info.layers });
      const stats = {};
      for (const e of ents) stats[e.label] = (stats[e.label] || 0) + 1;
      return {
        blocked: false, conversation_id: cid, attachment_id: attachmentId,
        mode: info.mode, mode_requested: mode, warnings: info.warnings, layers: info.layers, took_ms: tookMs,
        pages, notes: pages.notes ?? [], page_starts: starts,
        entities: ents.map((e) => ({ id: entId(e), label: e.label, text: e.text, start: e.start, end: e.end,
          page: pageOf(starts, e.start), source: e.source, sources: e.sources, score: e.score, uncertain: e.score <= UNCERTAIN })),
        masked_preview: preview, stats,
      };
    },

    async preview({ attachment_id, overrides }) {
      const [att, ents] = attachmentEntities(attachment_id, overrides);
      const vault = VAULTS.get(att.conversation_id).clone();
      // spans: where each placeholder goes in the original text, so the page can export the masked document in any format
      return { masked_preview: vault.mask(att.text, ents), count: ents.length,
        spans: [...ents].sort((a, b) => a.start - b.start).map((e) => [e.start, e.end, vault.placeholder(e.label, e.text, e.ref)]) };
    },

    /** The conversation was deleted: drop everything kept for it. */
    async forget(cid) {
      VAULTS.delete(cid);
      HISTORY.delete(cid);
      for (const [id, a] of ATTACHMENTS) if (a.conversation_id === cid) ATTACHMENTS.delete(id);
    },

    /** Same flow as POST /api/chat; events: meta -> delta* -> done (or error). */
    async chat({ conversation_id, message = "", attachment_id = null, overrides = null }, onEvent) {
      message = clean(message).trim();
      let att = null, docEnts = [], cid;
      if (attachment_id) { [att, docEnts] = attachmentEntities(attachment_id, overrides, conversation_id); cid = att.conversation_id; }
      else if (VAULTS.has(conversation_id)) cid = conversation_id;
      else { cid = uid(); VAULTS.set(cid, new Vault()); }
      if (!message && !att) throw new Error("Tin nhắn trống");
      const vault = VAULTS.get(cid), opts = options();
      // a document only leaves for a real AI once the NER has read it: rules alone miss names (leak_test.py)
      if (assistant === "proxy" && att && !att.layers.includes("ner")) {
        throw new Error(status.ner === "unavailable" ? "Bộ nhận diện tên (NER) không chạy được trên máy này, VeilGuard không gửi tài liệu để an toàn"
          : "Tài liệu chưa được NER quét nên có thể còn tên thật. NER đang tải, tài liệu sẽ tự quét lại, hãy gửi lại sau ít giây");
      }

      const maskedDoc = att ? vault.mask(att.text, docEnts) : null;  // document first: its values become "known"
      let msgEnts = [];
      // what stood between the raw text and the AI for this send: deep (LLM too) | fast (NER + rules) | rules
      const used = { ner: status.ner === "ready", llm: status.llm === "ready" };
      const scan = used.llm && used.ner && (!att || att.mode === "deep") ? "deep" : used.ner && (!att || att.layers.includes("ner")) ? "fast" : "rules";
      if (opts.ownProblem && assistant === "proxy") throw Object.assign(new Error(opts.ownProblem), { settings: "ai" });  // nothing is sent
      if (opts.deepOnly && assistant === "proxy" && scan !== "deep") {
        throw new Error(status.llm === "unavailable" ? "Cài đặt của bạn chỉ cho gửi khi đã quét sâu, nhưng máy này không quét sâu được. Tắt mục này trong Cài đặt, Riêng tư để gửi"
          : "Cài đặt của bạn chỉ cho gửi khi đã quét sâu. Hãy đợi AI quét sâu xong rồi gửi lại");
      }
      if (message) {
        try {  // whatever layers are already loaded; a chat message never triggers a model download
          const seen = vault.hide(message);  // placeholders clicked into the message are not detected again
          const llm = used.llm ? await llmWorker.call("llm", { text: seen, timeoutMs: DEEP_TIMEOUT_MS }) : null;
          const { ents } = await call("detect", { text: seen, useNer: used.ner, llm });
          msgEnts = vault.outside(message, maskWords(message, merge(ents.concat(vault.knownEntities(message))), opts.words ?? []));
        } catch (e) {  // fail closed: if we can't check the message, it doesn't go out
          throw new Error("Không kiểm tra được tin nhắn, VeilGuard đã chặn để an toàn");
        }
      }
      const maskedQ = message ? vault.mask(message, msgEnts) : "Hãy tóm tắt tài liệu này.";
      const content = att ? `<tài liệu>\n${maskedDoc}\n</tài liệu>\n\n${maskedQ}` : maskedQ;
      if (!HISTORY.has(cid)) HISTORY.set(cid, []);
      const history = HISTORY.get(cid);
      const messages = [...history, { role: "user", content }];
      const payload = { system: assistantPrompt(messages, opts.style), messages };
      const leaked = vault.leaks(payload.messages.map((m) => m.content).join("\n"));
      if (leaked.length) throw new Error(`VeilGuard chặn tin nhắn: còn dữ liệu thật chưa được che (${leaked.join(", ")})`);
      history.push(payload.messages[payload.messages.length - 1]);

      onEvent({ type: "meta", conversation_id: cid, masked_message: maskedQ, masked_count: docEnts.length + msgEnts.length });
      let masked = "";
      try {
        if (config().assistant === "proxy") {
          masked = await askProxy(payload, scan, askCode, onEvent, opts);
        } else {
          for (const piece of echoPieces(echoReply(payload))) {
            masked += piece;
            onEvent({ type: "delta", text: piece });
            await sleep(ECHO_DELAY_MS);
          }
        }
      } catch (e) {
        console.error("assistant failed", e.name);
        history.pop();  // unanswered: the next message must not re-send it
        onEvent({ type: "error", message: e instanceof ChatError ? e.message : "AI gặp lỗi, hãy thử lại", retry: true, login: !!e.login });
        return;
      }
      history.push({ role: "assistant", content: masked });
      onEvent({ type: "done", masked, display: vault.unmask(masked), payload });
    },

    /** Dev/bench: raw LLM output for one chunk of text. */
    debugGenerate: (chunk, system = undefined) => workerOf("llm").call("generate", { chunk, system }),

    /** Ask again for persistent storage (browsers grant it more readily after the app is installed). */
    async persist() { storage = await storageInfo(true); onStatus(config()); return storage.persisted; },

    /** The name detector alone (254 MB): a typed message should not wait for a first PDF to get it. */
    loadNer() { if (status.ner === "not_loaded") load("ner").catch(() => {}); },

    /** Start downloading the models ahead of the first file (e.g. from a button). */
    preload() { load("ner").catch(() => {}); if (plan.llm) load("llm").catch(() => {}); },
  };
}
