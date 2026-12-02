"use strict";
// VeilGuard Chat: demo UI. Two interchangeable gateways with the same API:
//   local (default): everything runs in this browser (local/gateway.js: pdf.js + Transformers.js on WebGPU/WASM)
//   server (?api=server): the Python backend does it (baseline for benchmarks, needs `make dev`)

const API = document.querySelector('meta[name="veilguard-api"]').content.replace(/\/$/, "");
const MODE = new URLSearchParams(location.search).get("api") === "server" ? "server" : "local";
const $ = (sel) => document.querySelector(sel);
const CHAT = !!$("#composer");  // chat.html; false on anonymize.html (upload -> review -> masked text, nothing is sent)
const DEBUG = new URLSearchParams(location.search).has("debug");
const on = (sel, event, fn, opts) => $(sel)?.addEventListener(event, fn, opts);  // some elements exist on one page only
/** Lucide icon; dialogs.js puts the sprite (icons/lucide.svg) in the page */
const icon = (name) => `<svg class="ic" aria-hidden="true"><use href="#${name}"/></svg>`;

const serverApi = {
  async config() { return (await fetch(`${API}/api/config`)).json(); },
  async scan(file, mode, conversationId, signal, onStep = () => {}) {
    onStep({ layer: "upload" });
    const fd = new FormData();
    fd.append("file", file);
    if (conversationId) fd.append("conversation_id", conversationId);
    for (const w of VG.options?.().words ?? []) fd.append("words", w);
    const r = await fetch(`${API}/api/scan?mode=${mode}`, { method: "POST", body: fd, signal });
    if (!r.ok) throw new Error(`Lỗi máy chủ (${r.status})`);
    return r.json();
  },
  async preview(body) {
    const r = await fetch(`${API}/api/preview`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const p = await r.json();
    if (!r.ok) throw new Error(p.detail || "Lỗi");
    return p;
  },
  async forget(id) { await fetch(`${API}/api/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }); },
  async chat(body, onEvent) {
    const r = await fetch(`${API}/api/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, words: VG.options?.().words ?? [] }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    await readNdjson(r, onEvent);
  },
};
let api = null;
const apiReady = (MODE === "server" ? Promise.resolve(serverApi)
  : import("./local/gateway.js").then((m) => m.createGateway({
    assistant: new URLSearchParams(location.search).get("assistant") === "echo" ? "echo" : "proxy",
    askCode,
    options: () => VG.options?.() ?? {},
    onStatus: (c) => { cfg = c; renderStatus(); renderModelWait(); onLayersChanged(); renderScanWarn(); },
  }))).then((a) => (api = a));
const LABELS = ["Customer", "IdentityNumber", "Phone", "Email", "BankAccount", "TaxCode", "Address",
  "DateOfBirth", "Health", "Income", "Sensitive"];
const SOURCES = {
  ner: { icon: "bot", name: "NER" }, llm: { icon: "brain", name: "LLM" }, rule: { icon: "ruler", name: "Rule" },
  propagated: { icon: "repeat", name: "Lan truyền" }, vault: { icon: "folder", name: "Đã biết" }, user: { icon: "hand", name: "Bạn" },
};
const PLACEHOLDER = /\[([A-Za-z]+)_(\d+)\]/g;

// Every string from the server, the PDF or the AI goes through esc() before touching innerHTML.
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
/** insert: a click puts the placeholder in the message box (see insertToken). */
const tokenAttrs = (ph, label) => `data-ph="${ph}" role="button" tabindex="0" title="${label} · bấm để đưa vào khung chat"`;
const pills = (html, insert = false) => html.replace(PLACEHOLDER, (m, raw, n) => {
  const label = LABELS.find((l) => l.toLowerCase() === raw.toLowerCase()) ?? raw;  // models sometimes write [CUSTOMER_1]
  m = `[${label}_${n}]`;
  return `<span class="pill lb-${label}" ${insert ? tokenAttrs(m, label) : `title="${label}"`}>${m}</span>`;
});

/** Escape, then a tiny markdown subset: **bold**, `code`, whole-line _italic_, "- " lists, paragraphs. */
function md(text, withPills = true, insert = false) {
  let h = esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
  if (withPills) h = pills(h, insert);
  const out = [];
  let list = null, para = [];
  const flushPara = () => { if (para.length) out.push(`<p>${para.join("<br>")}</p>`); para = []; };
  const flushList = () => { if (list) out.push(`<ul>${list.join("")}</ul>`); list = null; };
  for (const line of h.split("\n")) {
    if (/^\s*[-*] /.test(line)) { flushPara(); (list ||= []).push(`<li>${line.replace(/^\s*[-*] /, "")}</li>`); }
    else if (!line.trim()) { flushList(); flushPara(); }
    else { flushList(); para.push(line.replace(/^_(.+)_$/, "<em>$1</em>")); }
  }
  flushList(); flushPara();
  return out.join("");
}

// ---------------------------------------------------------------- persisted conversations (this browser only)
// One list per account: they hold real values, the next person to log in on this machine must not find them.
let user = null;
const store = {
  key: () => user ? `veilguard.convs.${user}` : "veilguard.convs",
  box: () => VG.prefs.history === "session" ? sessionStorage : localStorage,  // setting: keep them, or only until the tab closes
  load() { try { return JSON.parse(store.box().getItem(store.key()) || "[]"); } catch { return []; } },
  save(convs) { try { store.box().setItem(store.key(), JSON.stringify(convs.slice(0, 30))); } catch { /* private mode */ } },
};
document.addEventListener("prefchange", (e) => {
  if (e.detail !== "history" || !CHAT || !current) return;
  try { (VG.prefs.history === "session" ? localStorage : sessionStorage).removeItem(store.key()); } catch { /* blocked storage */ }
  store.save(convs);
});
let convs = [];
let current = null;
let answering = null;        // conversation the AI is answering in
let cfg = {};
let review = null;           // document in the review dialog
let pending = null;          // reviewed attachment waiting to be sent with the next message
let lastPayload = null;
const knownRaw = new Map();  // conversation key -> Set of raw values seen in its scans (for the inspector check)

function newConv() {
  const c = { key: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()), id: null, title: "Cuộc trò chuyện mới", messages: [] };
  convs.unshift(c);
  return c;
}
function save() { if (CHAT) { store.save(convs); renderConvList(); } }

// ---------------------------------------------------------------- sidebar + status
function renderConvList() {
  $("#convList").innerHTML = convs.map((c) =>
    `<div class="conv"><button type="button" data-key="${esc(c.key)}" aria-current="${c === current}">${esc(c.title)}</button>
      <button type="button" class="del" data-del="${esc(c.key)}" title="Xóa cuộc trò chuyện" aria-label="Xóa cuộc trò chuyện ${esc(c.title)}">${icon("trash-2")}</button></div>`).join("");
}
/** Gone for good: the messages in this browser, and the document, values and placeholders the gateway holds for it. */
function deleteConv(c) {
  if (c === answering) return alert(VG.tr("AI đang trả lời cuộc trò chuyện này, hãy đợi xong rồi xóa."));
  if (!confirm(VG.tr(`Xóa cuộc trò chuyện “${c.title}”? Tin nhắn và tài liệu trong đó sẽ mất, không lấy lại được.`))) return;
  dropConv(c);
}
function dropConv(c) {
  if (c === current) { pending = null; input.value = ""; autoGrow(); }
  convs = convs.filter((x) => x !== c);
  sentDocs.delete(c.key);
  knownRaw.delete(c.key);
  if (c === current) { review = null; switchTo(convs[0] ?? newConv()); }
  save();
  if (c.id) apiReady.then((a) => a.forget(c.id)).catch((err) => console.warn("forget failed", err.name));
}
document.addEventListener("clearconversations", () => {  // settings
  if (answering) return alert(VG.tr("AI đang trả lời, hãy đợi xong rồi xóa."));
  if (!confirm(VG.tr(`Xóa tất cả ${convs.length} cuộc trò chuyện trên máy này? Không lấy lại được.`))) return;
  for (const c of [...convs]) dropConv(c);
});
on("#convList", "click", (e) => {
  const del = e.target.closest("button[data-del]");
  if (del) {
    deleteConv(convs.find((c) => c.key === del.dataset.del));
    return $("#convList button[aria-current=true]")?.focus();
  }
  const b = e.target.closest("button[data-key]");
  if (!b) return;
  switchTo(convs.find((c) => c.key === b.dataset.key));
  $("#sidebar").classList.remove("open");
});
on("#newChat", "click", () => { switchTo(newConv()); save(); });
on("#menuBtn", "click", () => $("#sidebar").classList.toggle("open"));

function switchTo(c) {
  if (CHAT && current && c !== current) job?.controller.abort();  // a file still being read belongs to the other conversation
  if (CHAT && current && c !== current) { input.value = input.value.replace(PLACEHOLDER, ""); closeDoc(); }  // they mean nothing in another conversation
  current = c;
  pending = null;
  lastPayload = null;
  renderChip();
  if (!CHAT) return;
  renderMessages();
  renderInspector();
  renderConvList();
  renderDocBtn();
}

async function loadConfig() {
  try {
    await apiReady;
    cfg = await api.config();
  } catch (err) {
    const why = MODE === "server" ? "Không kết nối được backend" : `Không khởi động được AI trên trình duyệt (${err.message})`;
    setPill("bad", "Lỗi khởi động");
    $("#statusPop").innerHTML = `<span class="badge bad">${esc(why)}</span>`;
    return;
  }
  renderStatus();
  renderScanWarn();
  if (MODE === "local") onGpuState();
}

const llmName = () => cfg.llm_name || "Qwen3-4B";  // the server runs the 4B model, the browser its fine-tuned 0.6B
const canDeep = () => cfg.llm === "ready" || !!cfg.llm_loadable;
const mb = (bytes) => Math.round(bytes / 2 ** 20);

const rate = {};  // model -> {t, loaded, bps}: download speed for the ETA
function speed(m, p) {
  const now = performance.now(), r = rate[m];
  if (!r || p.loaded < r.loaded) { rate[m] = { t: now, loaded: p.loaded, bps: 0 }; return 0; }
  if (now - r.t >= 1000) {
    const bps = ((p.loaded - r.loaded) * 1000) / (now - r.t);
    rate[m] = { t: now, loaded: p.loaded, bps: r.bps ? 0.7 * r.bps + 0.3 * bps : bps };
  }
  return rate[m].bps;
}
const duration = (s) => s < 60 ? `${Math.ceil(s)} giây` : `${Math.ceil(s / 60)} phút`;
const size = (bytes) => bytes >= 2 ** 30 ? `${(bytes / 2 ** 30).toFixed(2)} GB` : `${mb(bytes)} MB`;
const sizes = (loaded, total) => total >= 2 ** 30 ? `${(loaded / 2 ** 30).toFixed(2)}/${(total / 2 ** 30).toFixed(2)} GB` : `${mb(loaded)}/${mb(total)} MB`;
/** "đang tải từ mạng 7% · 0.28/3.69 GB · 11.0 MB/s · còn ~6 phút" */
function loadText(m) {
  const p = cfg.progress?.[m], total = p?.total || (cfg.sizes_mb?.[m] || 0) * 2 ** 20, loaded = p?.loaded || 0;
  const pct = total ? Math.floor((100 * loaded) / total) : 0, bps = p ? speed(m, p) : 0;
  const verb = cfg.source?.[m] === "disk" ? "đang đọc từ máy" : "đang tải từ mạng";
  return { pct, text: `${verb} ${pct}% · ${sizes(loaded, total)}` + (bps > 0 ? ` · ${(bps / 2 ** 20).toFixed(1)} MB/s · còn ~${duration((total - loaded) / bps)}` : "") };
}

/** One line per model: state in words + a progress bar while it loads, so it's always clear what is happening. */
function modelRow(m) {
  const name = m === "ner" ? "NER" : llmName();
  const st = cfg[m], p = cfg.progress?.[m], where = cfg.plan?.[m]?.device === "webgpu" ? "GPU" : "CPU";
  const total = p?.total || (cfg.sizes_mb?.[m] || 0) * 2 ** 20;
  let cls = "mid", text, bar = "";
  const fromDisk = cfg.source?.[m] === "disk";
  if (st === "ready") {
    cls = fromDisk ? "ok" : "mid";
    text = `sẵn sàng trên ${where} · ${fromDisk ? `đã lưu trên máy (${size(total)})` : "CHƯA lưu được vào máy: lần sau phải tải lại"}`;
  } else if (st === "loading" && p?.total && p.loaded >= p.total) {
    text = `${fromDisk ? "đã đọc xong" : "đã tải xong"}, đang khởi tạo trên ${where}…`;
    bar = `<progress aria-label="Đang khởi tạo ${name}"></progress>`;  // no value = indeterminate
  } else if (st === "loading") {
    const t = loadText(m);
    text = t.text;
    bar = `<progress max="100" value="${t.pct}" aria-label="Tải ${name}"></progress>`;
  } else if (st === "unavailable") {
    cls = "bad";
    text = `không chạy được: ${cfg.errors?.[m] || "không rõ lý do"}`;
    if (m === "llm" && cfg.plan?.llm_fix) {
      text = `chưa tải (${size(total)}): ${cfg.errors?.llm}`;
      bar = `<button type="button" id="gpuGuideBtn" class="ghost-btn">${icon("zap")} Bật AI quét sâu</button>`;
    }
  } else {
    text = fromDisk ? `có sẵn trên máy (${size(total)}), sẽ đọc từ máy` : `chưa tải (${size(total)} từ mạng, tự tải khi mở file đầu tiên, chỉ tải một lần)`;
  }
  return `<div class="badge model ${cls}"><span>${icon(m === "ner" ? "bot" : "brain")} <b>${name}</b> ${esc(text)}</span>${bar}</div>`;
}

/** Where the models live: quota left, persisted or not, failed cache writes. Warnings stand out. */
function storageRow() {
  const st = cfg.storage;
  if (!st) return "";
  const bad = st.warnings.length || cfg.cache_errors?.length;
  const head = st.quota_gb == null ? "Lưu trữ: không rõ"
    : `Lưu trữ: còn được phép ${st.free_gb} GB (hạn mức ${st.quota_gb} GB, đã dùng ${st.usage_gb} GB) · ${st.persisted ? "đã giữ cố định" : "chưa giữ cố định"}`;
  const warn = [...st.warnings, ...(cfg.cache_errors || []).map((e) => `Ghi cache lỗi: ${e}`)];
  return `<div class="badge model ${bad ? "bad" : "ok"}" id="storageRow"><span>${icon("hard-drive")} ${esc(head)}${warn.map((w) => `<br><span class="warn-line">${icon("triangle-alert")} ${esc(w)}</span>`).join("")}</span></div>`;
}

/** The one pill in the sidebar: [color, text, download percent]. Details are in its popover. */
function pillState(deep) {
  const loading = ["ner", "llm"].filter((m) => cfg[m] === "loading");
  if (deep) return ["ok", "Sẵn sàng"];
  if (loading.length) {
    const sum = (f) => loading.reduce((a, m) => a + f(m), 0);
    const total = sum((m) => cfg.progress?.[m]?.total || (cfg.sizes_mb?.[m] || 0) * 2 ** 20);
    const pct = total ? Math.min(100, Math.floor((100 * sum((m) => cfg.progress?.[m]?.loaded || 0)) / total)) : 0;
    return ["mid", pct >= 100 ? "Đang khởi tạo AI…" : `Đang tải AI ${pct}%`, pct];
  }
  if (cfg.ner === "unavailable") return ["bad", "Chỉ quét bằng rules"];
  if (cfg.ner === "ready" && !canDeep()) return ["mid", "Sẵn sàng (quét nhanh)"];
  return ["mid", "Chưa tải AI"];
}
function setPill(cls, text, pct = null) {
  const pill = $("#statusPill");
  pill.className = `status-pill ${cls}`;
  pill.querySelector(".label").textContent = text;
  pill.style.setProperty("--pct", `${pct ?? 0}%`);
}

function renderStatus() {
  const deep = cfg.ner === "ready" && cfg.llm === "ready";
  const det = deep ? ["ok", `deep: NER + ${llmName()} + rules`]
    : cfg.llm_loadable ? ["mid", cfg.llm === "loading" || cfg.ner === "loading" ? "deep: đang tải AI…" : "deep: AI tải khi mở file đầu tiên"]
    : cfg.ner === "ready" ? ["mid", "fast: NER + rules"]
    : cfg.ner === "loading" ? ["mid", "fast: đang tải NER…"]
    : cfg.ner === "not_loaded" ? ["mid", "fast: NER tải khi mở file đầu tiên"] : ["bad", "chỉ rules (không có AI)"];
  const local = cfg.runtime === "browser";
  const gpu = local ? (cfg.plan?.llm ? ["ok", `WebGPU: ${cfg.gpu_name}`] : ["mid", "Không có WebGPU: NER chạy CPU (WASM)"])
    : (cfg.gpu ? ["ok", "GPU: " + cfg.gpu_name] : ["bad", "Không có GPU"]);
  const idle = local && ["ner", "llm"].filter((m) => cfg[m] === "not_loaded");
  const preload = idle?.length ? `<button type="button" id="preloadBtn" class="ghost-btn">${icon("download")} Tải AI ngay (${idle.map((m) => mb((cfg.sizes_mb?.[m] || 0) * 2 ** 20)).reduce((a, b) => a + b, 0)} MB)</button>` : "";
  setPill(...pillState(deep));
  setHtml($("#statusPop"), [
    `<span class="badge ${det[0]}" title="Lớp phát hiện đang chạy">${esc(det[1])}</span>`,
    ...(local ? [modelRow("ner"), modelRow("llm"), preload, storageRow()] : []),
    `<span class="badge ${gpu[0]}">${esc(gpu[1])}</span>`,
    DEBUG ? `<span class="badge ok" title="Bên trả lời chat">Chat: ${esc(cfg.assistant)}</span>` : "",
    local ? `<span class="badge ok" title="Tài liệu được đọc, quét và che ngay trong trình duyệt. Chat chỉ gửi bản đã ẩn danh">Chạy trên máy bạn: bản gốc không rời trình duyệt</span>`
      : `<span class="badge ${cfg.hf_offline ? "ok" : "mid"}">${cfg.hf_offline ? "Offline, không gọi mạng" : "HF online"}</span>`,
  ].join(""));
}
on("#status", "click", (e) => {
  if (e.target.closest("#preloadBtn")) api?.preload?.();
  if (e.target.closest("#gpuGuideBtn")) { $("#statusPop").hidePopover(); openGpuGuide(); }
});

// ---------------------------------------------------------------- WebGPU guide
// A page can neither change browser flags nor link to chrome:// pages, so the guide gives the address to paste.
const GPU_GUIDES = {
  "linux-flags": {
    why: "Chrome trên Linux tắt WebGPU mặc định nên chưa dùng được GPU của máy.",
    urls: ["chrome://flags/#enable-vulkan"],
    steps: ["Copy địa chỉ dưới đây, mở <strong>tab mới</strong> rồi dán vào thanh địa chỉ:",
      "Ở mục <strong>Vulkan</strong>, đổi <em>Default</em> thành <strong>Enabled</strong>.",
      "Bấm nút <strong>Relaunch</strong> ở góc dưới. Chrome tự khởi động lại."],
    more: "Bật thêm cờ này rồi Relaunch lần nữa (một số GPU Intel/AMD cần). Máy phải có GPU thật và driver Vulkan.",
    moreUrl: "chrome://flags/#enable-unsafe-webgpu",
  },
  hwaccel: {
    why: "Trình duyệt hỗ trợ WebGPU nhưng chưa dùng được GPU: thường do tắt tăng tốc phần cứng hoặc driver cũ.",
    urls: ["chrome://settings/system"],
    steps: ["Copy địa chỉ dưới đây, mở <strong>tab mới</strong> rồi dán vào thanh địa chỉ:",
      "Bật <strong>Sử dụng chế độ tăng tốc đồ họa khi có</strong> (Use graphics acceleration when available).",
      "Bấm <strong>Chạy lại</strong> (Relaunch). Nếu vẫn chưa được, cập nhật trình duyệt và driver GPU."],
  },
  browser: {
    why: "Trình duyệt này không có WebGPU.",
    urls: [],
    steps: ["Mở trang này bằng <strong>Chrome</strong> hoặc <strong>Edge</strong> bản mới trên máy tính có GPU."],
  },
};
const prefs = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* blocked storage */ } } };
const GUIDE_HIDE = "veilguard-gpu-guide-hide", GUIDE_PENDING = "veilguard-gpu-guide-pending";

/** At startup: no GPU -> show the guide; GPU on after following it -> start the download it announced. */
function onGpuState() {
  if (cfg.plan?.llm_fix) { if (!prefs.get(GUIDE_HIDE)) openGpuGuide(); return; }
  if (cfg.plan?.llm && prefs.get(GUIDE_PENDING)) { prefs.set(GUIDE_PENDING, null); api.preload(); }
}
function openGpuGuide() {
  const g = GPU_GUIDES[cfg.plan?.llm_fix];
  if (!g || $("#gpuDlg").open) return;
  const copy = (u) => `<span class="copy-row"><code>${esc(u)}</code><button type="button" class="ghost-btn" data-copy="${esc(u)}">Copy</button></span>`;
  $("#gpuWhy").textContent = g.why;
  $("#gpuSteps").innerHTML = g.steps.map((s, i) => `<li>${s}${g.urls[i] ? copy(g.urls[i]) : ""}</li>`).join("");
  $("#gpuMore").innerHTML = g.more ? `<summary>Vẫn chưa được?</summary><p>${esc(g.more)}</p>${copy(g.moreUrl)}` : "";
  $("#gpuMore").hidden = !g.more;
  $("#gpuAfter").textContent = g.urls.length ? `Bật xong, mở lại trang này: ${llmName()} (${size((cfg.sizes_mb?.llm || 0) * 2 ** 20)}) tự tải, có thanh tiến trình, chỉ tải một lần.` : "";
  $("#gpuHide").checked = !!prefs.get(GUIDE_HIDE);
  $("#gpuDlg").showModal();
}
$("#gpuDlg").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-copy]");
  if (!btn) return;
  prefs.set(GUIDE_PENDING, "1");
  try {
    await navigator.clipboard.writeText(btn.dataset.copy);
    btn.textContent = "Đã copy";
  } catch {  // clipboard blocked: select the text so Ctrl+C works
    getSelection().selectAllChildren(btn.previousElementSibling);
    btn.textContent = "Nhấn Ctrl+C";
  }
});
$("#gpuHide").addEventListener("change", () => prefs.set(GUIDE_HIDE, $("#gpuHide").checked ? "1" : null));

/** While a deep scan waits for the models to download, say so in the review dialog. */
function renderModelWait() {
  if (!review?.controller) return;
  const m = ["ner", "llm"].find((k) => cfg[k] === "loading");
  if (!m) return setDeepBar("running", "AI đang phân tích ngữ cảnh…", "brain", review.deepPct);
  const t = loadText(m);
  setDeepBar("running", `Quét sâu chờ ${m === "ner" ? "NER" : llmName()}: ${t.text}. Kết quả quét nhanh đã dùng được.`, "brain", t.pct);
}

// ---------------------------------------------------------------- sample files (fake data)
const SAMPLES = { "hop_dong_tin_dung.pdf": "Hợp đồng tín dụng", "ho_so_nhan_su.pdf": "Hồ sơ nhân sự", "holdout_phieu_kham.pdf": "Phiếu khám",
  "don_tro_cap.docx": "Đơn trợ cấp (Word)", "bang_nhan_su.xlsx": "Bảng nhân sự (Excel)",
  "scan_giay_xac_nhan.pdf": "PDF scan", "anh_chup.jpg": "Ảnh chụp" };
const SAMPLE_CHIPS = Object.entries(SAMPLES).map(([f, name]) =>
  `<button type="button" class="sample" data-sample="${f}">${icon("file-text")} ${name}</button>`).join("");
if ($("#samples")) $("#samples").innerHTML = SAMPLE_CHIPS;
document.addEventListener("click", async (e) => {
  const f = e.target.closest("[data-sample]")?.dataset.sample;
  if (!f) return;
  try {
    const r = await fetch(`samples/${f}`);
    if (!r.ok) throw new Error(r.status);
    handleFile(new File([await r.blob()], f));
  } catch (err) { showBlocked(`Không tải được file mẫu (${err.message}).`); }
});

// ---------------------------------------------------------------- messages
function renderMessages() {
  $("#convTitle").textContent = current.title;
  const box = $("#messages");
  if (!current.messages.length) {
    box.innerHTML = `<div class="welcome">
      <img src="assets/logo.webp" alt="" width="48" height="48">
      <h2>Thử VeilGuard</h2>
      <p>Đính kèm một file (PDF, Word, Excel…): file bị chặn lại để AI trên máy bạn tìm dữ liệu nhạy cảm, chỉ bản đã ẩn danh mới được gửi.</p>
      <div class="samples">${SAMPLE_CHIPS}</div></div>`;
    return;
  }
  box.innerHTML = "";
  current.messages.forEach((m) => box.appendChild(messageEl(m)));
  box.scrollTop = box.scrollHeight;
}

function messageEl(m) {
  const el = document.createElement("div");
  el.className = `msg ${m.role}`;
  updateMessageEl(el, m);
  return el;
}

function updateMessageEl(el, m) {
  if (m.role === "user") {
    const open = m.chip && docOf(m.chip.doc);
    const chip = m.chip ? `<div class="file-chip">${icon("file-text")} ${esc(m.chip.filename)} · ${icon("shield-check")} ${m.chip.count} đã ẩn${m.chip.mode ? ` · ${modeText(m.chip.mode)}` : ""}${open ? ` <button type="button" class="open-doc" data-doc="${esc(m.chip.doc)}">Mở tài liệu</button>` : ""}</div>` : "";
    const text = m.text ? `<div class="bubble" translate="no">${pills(esc(m.text), live.has(m))}</div>` : "";
    const sent = m.masked ? `<details class="sent-as" translate="no"><summary translate="yes">AI nhận được câu hỏi dạng</summary>${pills(esc(m.masked), live.has(m))}</details>` : "";
    el.innerHTML = chip + text + sent;
    return;
  }
  const real = m.showReal && m.display != null;
  const body = m.error ? `<p class="err" translate="yes">${icon("triangle-alert")} ${esc(m.error)}${m.login ? ` <a href="login" target="_blank" rel="noopener">Đăng nhập lại ở tab mới</a>, rồi quay lại đây gửi lại.` : ""}${m.settings ? ` <button type="button" class="open-settings plain-link" data-tab="${esc(m.settings)}">Mở Cài đặt</button>` : ""}</p>`
    : real ? `<div class="real-note" translate="yes">Đang hiện dữ liệu thật: chỉ trên máy bạn, AI không thấy</div>${md(m.display, false)}`
    : md(m.masked || "", true, live.has(m));
  el.innerHTML = `<div class="who">${icon("bot")} ${esc(m.provider || (m.proxy ? "AI" : "AI giả lập"))}</div><div translate="no" class="body ${m.streaming ? "typing" : ""}">${body}</div>` +
    (m.display != null ? `<div class="actions"><button type="button" class="reveal" aria-pressed="${!!m.showReal}">${icon(real ? "eye-off" : "eye")} ${real ? "Ẩn dữ liệu thật" : "Hiện dữ liệu thật"}</button></div>` : "");
  const btn = el.querySelector(".reveal");
  if (btn) btn.onclick = () => { m.showReal = !m.showReal; updateMessageEl(el, m); };
}

// ---------------------------------------------------------------- composer
const input = $("#input");
on("#input", "input", autoGrow);
on("#input", "input", () => api?.loadNer?.(), { once: true });  // typed names need the NER before they leave
on("#input", "keydown", (e) => {
  const send = VG.prefs.enter === "ctrl" ? e.ctrlKey || e.metaKey : !e.shiftKey;
  if (e.key === "Enter" && send && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
});
function enterHint() { if (input) input.title = VG.prefs.enter === "ctrl" ? "Ctrl+Enter để gửi, Enter xuống dòng" : "Enter để gửi, Shift+Enter xuống dòng"; }
enterHint();
document.addEventListener("change", (e) => { if (e.target.matches("[data-pref=enter]")) enterHint(); });
function autoGrow() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 200) + "px"; }

on("#attachBtn", "click", () => $("#fileInput").click());
on("#fileInput", "change", (e) => { handleFile(e.target.files[0]); e.target.value = ""; });
const main = $("#main");
main.addEventListener("dragover", (e) => { e.preventDefault(); $("#dropHint").hidden = false; });
main.addEventListener("dragleave", (e) => { if (!main.contains(e.relatedTarget)) $("#dropHint").hidden = true; });
main.addEventListener("drop", (e) => { e.preventDefault(); $("#dropHint").hidden = true; handleFile(e.dataTransfer.files[0]); });

const pendingInfo = () => `${icon("file-text")} ${esc(pending.filename)} · ${icon("shield-check")} ${pending.count} đã ẩn · ${modeText(pending.mode)}${pending.rescanned ? " (đã quét lại)" : ""}${pending.rescanning ? ` · ${icon("refresh-cw")} đang quét sâu lại…` : ""}`;

/** anonymize.html: the masked text of the reviewed document. Refreshed when a re-scan finds more. */
async function renderResult() {
  const att = pending;
  $("#result").hidden = !att;
  if (!att) return;
  $("#resultInfo").innerHTML = pendingInfo();
  $("#saveNote").hidden = true;
  const id = att.attachment_id;
  for (const b of ["#copyResult", "#saveResult"]) $(b).disabled = true;  // never hand out the text of an older scan
  try {
    const p = await api.preview({ attachment_id: id, overrides: att.overrides });
    const { formatsFor } = await import("./local/export.js");
    if (pending !== att || att.attachment_id !== id) return;
    setHtml($("#saveFormat"), formatsFor(att.filename).map((f) => `<option value="${f.id}">${esc(f.name)}</option>`).join(""));
    att.masked = p.masked_preview;
    att.spans = p.spans;
    $("#resultView").innerHTML = pills(esc(att.masked));
    for (const b of ["#copyResult", "#saveResult"]) $(b).disabled = !!att.rescanning;
  } catch (err) {
    $("#resultView").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
on("#copyResult", "click", async () => {
  try { await navigator.clipboard.writeText(pending.masked); $("#copyResult").lastChild.data = " Đã copy"; }
  catch { getSelection().selectAllChildren($("#resultView")); $("#copyResult").lastChild.data = " Nhấn Ctrl+C"; }
  setTimeout(() => { $("#copyResult").lastChild.data = " Copy"; }, 2000);
});
on("#saveResult", "click", async () => {
  const att = pending, btn = $("#saveResult"), format = $("#saveFormat").value;
  const note = (text) => { $("#saveNote").hidden = !text; $("#saveNote").textContent = text; };
  btn.disabled = true;
  note("Đang tạo file…");
  try {
    const { exportAs } = await import("./local/export.js");
    const { blob, kept } = await exportAs(format, att, async () => new Uint8Array(await (await fetch("assets/fonts/BeVietnamPro-Regular.ttf")).arrayBuffer()));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `tai-lieu-an-danh.${format}`;  // not the original name: it often contains the person's name
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
    note(kept === false ? "File gốc có phần không giữ lại an toàn được (hộp chữ, hình có chữ…): đã tạo file Word mới với đầy đủ nội dung." : "");
  } catch (err) {
    note(`Không tạo được file (${err.message}).`);
  } finally {
    btn.disabled = !!att.rescanning;
  }
});

function renderChip() {
  if (!CHAT) return renderResult();
  renderDocBtn();
  renderScanWarn();
  const box = $("#attachChip");
  box.hidden = !pending;
  if (!pending) return;
  box.innerHTML = `<span class="file-chip">${pendingInfo()}
    <button type="button" class="open-doc" data-doc="${esc(pending.attachment_id)}">Mở tài liệu</button>
    <button type="button" aria-label="Bỏ file">${icon("x")}</button></span>`;
  box.querySelector("button[aria-label]").onclick = () => { retoken(pending, []); if (shownDoc === pending) closeDoc(); pending = null; renderChip(); };
}

// ---------------------------------------------------------------- masked words -> message box
// A click on a masked word puts its placeholder in the message, as often as needed. The placeholder, never the value: the AI knows it
// from the document, and nothing real has to travel with the question. The document stays open beside the chat, masked next to original.
const live = new WeakSet();   // messages of this session: their placeholders are still the ones the gateway knows
const sentDocs = new Map();   // conversation key -> documents sent in this session (kept in memory only)
let shownDoc = null, docSeq = 0;
const docOf = (id) => [...(sentDocs.get(current?.key) ?? []), pending].find((d) => d && d.attachment_id === id);

function insertToken(ph) {
  const { selectionStart: a, selectionEnd: b, value: v } = input;
  const lead = a && !/[\s("“]/.test(v[a - 1]) ? " " : "", tail = b < v.length && /[\s.,;:?!)"”]/.test(v[b]) ? "" : " ";
  input.setRangeText(lead + ph + tail, a, b, "end");
  input.dispatchEvent(new Event("input"));
  if (matchMedia("(pointer: fine)").matches) input.focus();  // on a phone this would bring up the keyboard over the document
  const row = document.querySelector(".composer-row");
  row.classList.remove("popped");
  void row.offsetWidth;  // restart the animation
  row.classList.add("popped");
  $("#tokenSay").textContent = `Đã thêm ${ph} vào khung chat`;
}

/** The numbers of a document not sent yet can change (a re-scan finds more) or go (file removed): keep the message box in step. */
function retoken(att, spans) {
  if (!CHAT || !att?.spans) return;
  const at = new Map(att.spans.map(([s, , ph]) => [ph, s]));
  const now = (ph) => spans.find(([s, e]) => s <= at.get(ph) && at.get(ph) < e)?.[2] ?? "";
  input.value = input.value.replace(PLACEHOLDER, (ph) => at.has(ph) ? now(ph) : ph);
  autoGrow();
}

function renderDocBtn() { if (CHAT) $("#docBtn").hidden = !pending && !sentDocs.get(current.key)?.length; }
function closeDoc() { shownDoc = null; docSeq++; $("#docPanel").hidden = true; $("#docBtn").setAttribute("aria-expanded", "false"); }

/** The document as the AI gets it, line by line next to the original. */
async function openDoc(att) {
  toggleInspector(false);
  if (shownDoc !== att) $("#docView").textContent = "";
  shownDoc = att;
  const seq = ++docSeq;
  $("#docPanel").hidden = false;
  $("#docBtn").setAttribute("aria-expanded", "true");
  $("#docName").textContent = att.filename;
  try {
    const p = await api.preview({ attachment_id: att.attachment_id, overrides: att.overrides });
    if (seq !== docSeq) return;
    att.spans = p.spans;
    $("#docView").innerHTML = compareHtml(att.pages.join("\n\n"), p.spans, new Set(att.starts.slice(1)));
  } catch (err) {
    if (seq === docSeq) $("#docView").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
function compareHtml(text, spans, pageStarts) {
  let html = "", masked = "", orig = "", page = 1, start = 0, pos = 0;
  const flush = () => {
    if (pageStarts.has(start)) html += `<span class="page-break" data-page="${++page}"></span>`;
    html += `<div class="row"><div class="m">${masked || "&#8203;"}</div><div class="o">${orig || "&#8203;"}</div></div>`;
    masked = orig = "";
  };
  const plain = (s, e) => {
    text.slice(s, e).split("\n").forEach((part, i) => {
      if (i) { flush(); start = pos = pos + 1; }
      masked += esc(part);
      orig += esc(part);
      pos += part.length;
    });
  };
  for (const [s, e, ph] of spans) {
    plain(pos, s);
    const label = ph.slice(1, ph.lastIndexOf("_"));
    masked += pills(ph, true);
    orig += `<mark class="ent lb-${label}" ${tokenAttrs(ph, label)}>${esc(text.slice(s, e))}</mark>`;
    pos = e;
  }
  plain(pos, text.length);
  flush();
  return html;
}

function onToken(e) {
  if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
  const el = e.target.closest("[data-ph]");
  if (!el || (e.type === "click" && !getSelection().isCollapsed)) return;  // selecting text to copy is not a click
  e.preventDefault();
  insertToken(el.dataset.ph);
}
for (const sel of ["#messages", "#docView"]) { on(sel, "click", onToken); on(sel, "keydown", onToken); }
on("#messages", "click", (e) => { const b = e.target.closest(".open-settings"); if (b) VG.openSettings(b.dataset.tab); });
for (const sel of ["#messages", "#attachChip"]) {
  on(sel, "click", (e) => {
    const att = docOf(e.target.closest(".open-doc")?.dataset.doc);
    if (att) openDoc(att);
  });
}
on("#docBtn", "click", () => shownDoc ? closeDoc() : openDoc(pending ?? sentDocs.get(current.key).at(-1)));
on("#closeDoc", "click", closeDoc);
on("#docCompare", "click", () => {
  const compare = $("#docCompare").getAttribute("aria-pressed") !== "true";
  $("#docCompare").setAttribute("aria-pressed", String(compare));
  $("#docView").classList.toggle("only-masked", !compare);
});

on("#composer", "submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if ((!text && !pending) || $("#sendBtn").disabled) return;
  waitSend = false;
  const att = pending;
  pending = null;
  renderChip();
  input.value = "";
  autoGrow();
  if (current.title === "Cuộc trò chuyện mới") current.title = (text || att.filename).slice(0, 48);
  if (att) {
    const sent = sentDocs.get(current.key) ?? [];
    if (!sent.includes(att)) sentDocs.set(current.key, [...sent, att]);
    renderDocBtn();
  }
  const userMsg = { role: "user", text, chip: att && { filename: att.filename, count: att.count, mode: att.mode, doc: att.attachment_id } };
  const aiMsg = { role: "ai", masked: "", display: null, streaming: true, proxy: cfg.assistant === "proxy" };
  live.add(userMsg).add(aiMsg);
  current.messages.push(userMsg, aiMsg);
  renderMessages();
  const box = $("#messages");
  const userEl = box.children[box.children.length - 2], aiEl = box.lastElementChild;
  $("#sendBtn").disabled = true;
  const conv = answering = current;  // the user may look at another conversation meanwhile
  let draw = 0;
  const giveBack = () => {
    if (conv !== current) return;  // not answered: text and file go back to the composer, ready to send again
    if (!input.value) { input.value = text; autoGrow(); }
    if (att && !pending) { pending = att; renderChip(); }
  };
  try {
    await apiReady;
    await api.chat({ conversation_id: current.id, message: text, attachment_id: att?.attachment_id, overrides: att?.overrides }, (ev) => {
      if (ev.type === "meta") { conv.id = ev.conversation_id; userMsg.masked = ev.masked_message; updateMessageEl(userEl, userMsg); }
      else if (ev.type === "provider") { aiMsg.provider = `${ev.name} · ${ev.model}`; updateMessageEl(aiEl, aiMsg); }
      else if (ev.type === "delta") {
        aiMsg.masked += ev.text;
        draw ||= requestAnimationFrame(() => {  // the answer arrives in many small pieces: paint once per frame
          draw = 0;
          if (aiMsg.streaming) updateMessageEl(aiEl, aiMsg);
          box.scrollTop = box.scrollHeight;
        });
      }
      else if (ev.type === "done") { Object.assign(aiMsg, { masked: ev.masked, display: ev.display }); if (conv === current) { lastPayload = ev.payload; renderInspector(); } }
      else if (ev.type === "error") {
        aiMsg.error = ev.message;
        aiMsg.login = ev.login;
        if (ev.retry) giveBack();
      }
    });
  } catch (err) {
    aiMsg.error = err.message;
    aiMsg.settings = err.settings;
    giveBack();
  } finally {
    aiMsg.streaming = false;
    answering = null;
    updateMessageEl(aiEl, aiMsg);
    if (conv === current && !aiEl.isConnected) renderMessages();  // they left and came back while it was answering
    $("#sendBtn").disabled = false;
    save();
  }
});

// ---------------------------------------------------------------- access code for the chat proxy (this tab only)
const CODE_KEY = "veilguard.code";
async function askCode(wrong) {
  if (wrong) try { sessionStorage.removeItem(CODE_KEY); } catch { /* blocked storage */ }
  const dlg = $("#codeDlg");
  $("#codeError").hidden = !wrong;
  $("#codeInput").value = "";
  dlg.returnValue = "";
  dlg.showModal();
  await new Promise((r) => dlg.addEventListener("close", r, { once: true }));
  return dlg.returnValue === "ok" ? $("#codeInput").value.trim() || null : null;
}
askCode.saved = () => { try { return sessionStorage.getItem(CODE_KEY); } catch { return null; } };
askCode.accepted = (code) => { try { sessionStorage.setItem(CODE_KEY, code); } catch { /* asked again next time */ } };

// ---------------------------------------------------------------- "not deep-scanned yet" warning + wait, then send
let waitSend = false;    // composer: send by itself once the deep scan has covered what is about to leave
const missed = (hasNer) => `${hasNer ? "" : "tên người, "}bệnh án, thu nhập có thể chưa được che`;

function scanWarnHtml(hasNer, waiting, canWait, id) {
  const t = cfg.llm === "loading" ? loadText("llm") : null;
  return `<span>${icon("triangle-alert")} <b>Chưa quét sâu:</b> ${missed(hasNer)}. ` +
    `Bôi đen đoạn cần giấu trong bản xem lại để tự che.${t ? `<br>${llmName()} ${esc(t.text)}` : ""}</span>` +
    (t ? `<progress max="100" value="${t.pct}" aria-label="Tải ${llmName()}"></progress>` : "") +
    (canWait ? `<button type="button" id="${id}" class="ghost-btn" aria-pressed="${waiting}">${waiting ? "Đang đợi quét sâu… (bấm để huỷ)" : "Đợi quét sâu xong rồi gửi"}</button>` : "");
}
function setWarn(sel, html) {
  const box = $(sel);
  if (!box) return;
  box.hidden = !html;
  setHtml(box, html);
}
/** Only touch the DOM when something changed: cheap on every progress tick, and a button under the pointer stays alive. */
function setHtml(box, html) { if (box.vgHtml !== html) { box.vgHtml = html; box.innerHTML = html; } }
function renderScanWarn() {
  if (MODE !== "local" || !cfg.runtime) return;
  // composer: the next message (and its file) would leave without the LLM layer having looked at it
  const ready = cfg.llm === "ready" && (!pending || (pending.mode === "deep" && !pending.rescanning));
  const hasNer = cfg.ner === "ready" && (!pending || pending.layers?.includes("ner"));
  if (CHAT) {
    if (cfg.llm === "unavailable") waitSend = false;
    setWarn("#scanWarn", ready || cfg.assistant !== "proxy" ? "" : scanWarnHtml(hasNer, waitSend, cfg.llm === "loading" || !!pending?.rescanning, "waitSend"));
    if (waitSend && ready) $("#composer").requestSubmit();
  }
  // review dialog
  const d = review?.data;
  if (d && $("#reviewDlg").open) setWarn("#reviewWarn", d.mode === "deep" ? "" : scanWarnHtml(d.layers.includes("ner"), review.waitDeep, !!review.controller, "waitDeep"));
}
on("#scanWarn", "click", (e) => {
  if (!e.target.closest("#waitSend")) return;
  if (!waitSend && !input.value.trim() && !pending) return input.focus();
  waitSend = !waitSend;
  renderScanWarn();
});

async function readNdjson(response, onEvent) {
  const reader = response.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i);
      buf = buf.slice(i + 1);
      if (line.trim()) onEvent(JSON.parse(line));
    }
  }
}

// ---------------------------------------------------------------- payload inspector
on("#inspectorBtn", "click", () => toggleInspector());
on("#closeInspector", "click", () => toggleInspector(false));
function toggleInspector(show = $("#inspector").hidden) {
  if (show) closeDoc();
  $("#inspector").hidden = !show;
  $("#inspectorBtn").setAttribute("aria-expanded", String(show));
}

function renderInspector() {
  const banner = $("#leakBanner");
  if (!lastPayload) { $("#payloadView").innerHTML = `<span translate="yes">Chưa gửi tin nhắn nào.</span>`; banner.hidden = true; return; }
  const json = JSON.stringify(lastPayload, null, 2);
  $("#payloadView").innerHTML = pills(esc(json));
  // Same rule as the server's leak guard: skip bare given names (a title like "Anh" stays next to its token).
  const raw = [...(knownRaw.get(current.key) || [])].filter((v) => v.trim().split(/\s+/).length >= 2 || /[\d@]/.test(v));
  const leaked = raw.filter((v) => json.toLowerCase().includes(v.toLowerCase()));
  banner.hidden = false;
  banner.className = `banner ${leaked.length ? "danger" : "ok"}`;
  banner.innerHTML = leaked.length
    ? `${icon("triangle-alert")} Phát hiện ${leaked.length} giá trị thật trong dữ liệu gửi đi!`
    : `${icon("check")} Không có giá trị thật nào trong dữ liệu gửi đi (đã đối chiếu ${raw.length} giá trị nhạy cảm của cuộc trò chuyện này).`;
}

// ---------------------------------------------------------------- scan + review
function showBlocked(reason) {
  $("#blockedReason").textContent = reason;
  $("#blockedDlg").showModal();
}

async function scanFile(file, mode, signal, onStep) {
  await apiReady;
  return api.scan(file, mode, current.id, signal, onStep);
}

// ---------------------------------------------------------------- progress of a file being read and scanned
let job = null;  // {controller, stage, ...} of the file being worked on
const STAGES = {  // [text, share of the bar before it, its own share]; a stage that says nothing about its length just pulses
  start: ["Đang chuẩn bị…", 0, 5], upload: ["Đang gửi tới máy chủ của bạn…", 5, 60], text: ["Đang đọc chữ trong file", 5, 55],
  ocr: ["Đang đọc chữ trong ảnh (OCR) trang", 10, 50],
  ner: ["AI đang tìm tên người, địa chỉ", 60, 38], detect: ["Đang quét dữ liệu nhạy cảm", 60, 38],
};
function setJob(stage, done = 0, total = 0) {
  if (!job) return;
  const [text, from, share] = STAGES[stage] || STAGES.detect;
  const pct = Math.round(from + (total ? (share * done) / total : 0));
  const box = $("#scanJob");
  if (box.hidden) {
    box.hidden = false;
    box.innerHTML = `<div class="row">${icon("file-text")} <b translate="no">${esc(job.name)}</b><span class="stage"></span><button type="button" class="ghost-btn">Hủy</button></div>
      <div class="bar" role="progressbar" aria-label="Tiến trình xử lý file" aria-valuemin="0" aria-valuemax="100"><i></i></div><div class="sr-only" role="status"></div>`;
    box.querySelector("button").onclick = () => job?.controller.abort();
  }
  const count = total > 1 ? ` ${done}/${total}` : "";
  box.querySelector(".stage").textContent = `${text}${count} · ${pct}%`;
  if (job.stage !== stage) box.querySelector("[role=status]").textContent = text;  // announced once per stage
  job.stage = stage;
  const bar = box.querySelector(".bar");
  bar.setAttribute("aria-valuenow", pct);
  bar.classList.toggle("pulse", !total);
  bar.firstElementChild.style.transform = `scaleX(${Math.max(pct, 4) / 100})`;
}
function endJob(mine) {
  if (job !== mine) return;
  job = null;
  $("#scanJob").hidden = true;
}

async function handleFile(file) {
  if (!file) return;
  job?.controller.abort();  // a newer file replaces the one still being read
  const mine = job = { name: file.name, controller: new AbortController() };
  $("#scanJob").hidden = true;
  setJob("start");
  const aborted = new Promise((_, no) => mine.controller.signal.addEventListener("abort", () => no(new DOMException("aborted", "AbortError"))));
  let fast;
  try {
    fast = await Promise.race([aborted, scanFile(file, "fast", mine.controller.signal, (s) => {
      if (job !== mine) return;
      setJob(s.layer, s.done, s.total);
      if ((s.layer === "text" || s.layer === "ocr") && s.done === s.total) setJob("detect");
    })]);
  } catch (err) {
    if (err.name === "AbortError") return;
    return showBlocked(`Không kiểm tra được file (${err.message}), nên không gửi.`);
  } finally { endJob(mine); }
  if (fast.blocked) return showBlocked(fast.reason);
  current.id = fast.conversation_id;
  save();
  openReview(file, fast);
  if (canDeep()) {
    review.controller = new AbortController();
    review.deepStarted = performance.now();
    setDeepBar("running", "AI đang phân tích ngữ cảnh…");
    renderModelWait();
    renderScanWarn();  // a deep scan is running now: offer to wait for it
    scanFile(file, "deep", review.controller.signal, onDeepStep(review))
      .then((deep) => mergeDeep(deep))
      .catch((err) => { if (err.name !== "AbortError") setDeepBar("", `Lỗi phân tích sâu: ${err.message}`); });
  } else {
    setDeepBar("", `Lớp LLM không khả dụng: chỉ quét nhanh${cfg.errors?.llm ? ` (${cfg.errors.llm})` : ""}`);
  }
}

function openReview(file, data) {
  review = { file, data, disabled: new Set(), added: [], hidden: new Set(), newIds: new Set(), selection: null };
  rememberRaw(data);
  $("#reviewTitle").textContent = `Đã chặn ${file.name} để kiểm tra`;
  showWarnings(data);
  $("#previewView").textContent = "";  // never show the previous file while this one is being masked
  renderReview();
  $("#reviewDlg").showModal();
  renderScanWarn();
}

/** How the file was read (OCR), then what the scan itself has to say. */
function showWarnings(data, warnings = []) {
  const all = [...(data.notes ?? []), ...(warnings ?? [])];
  $("#warnBox").hidden = !all.length;
  $("#warnBox").textContent = all.join(" · ");
}

function rememberRaw(data) {
  const set = knownRaw.get(current.key) || new Set();
  data.entities.forEach((e) => set.add(e.text));
  knownRaw.set(current.key, set);
}

function setDeepBar(cls, text, ic = "brain", pct = null) {
  const bar = $("#deepBar");
  bar.hidden = false;
  bar.className = `deep-bar ${cls}`;
  setHtml(bar, `<span>${icon(ic)} ${esc(text)}${pct != null && pct > 0 ? ` <b>${pct}%</b>` : ""}</span>` +
    (cls === "running" ? `<span class="bar${pct ? "" : " pulse"}"><i style="transform:scaleX(${Math.max(pct || 0, 4) / 100})"></i></span>` : ""));
}
/** The LLM reads the document in pieces: show how far it is. */
const onDeepStep = (r) => (s) => {
  if (s.layer !== "llm" || review !== r || !r.controller) return;
  r.deepPct = Math.round((100 * s.done) / s.total);
  renderModelWait();
};

/** Swap in a newer scan of the same file, keeping the user's review decisions that still apply. */
function applyScan(d) {
  const before = new Set(review.data.entities.map((e) => e.id));
  review.newIds = new Set(d.entities.filter((e) => !before.has(e.id)).map((e) => e.id));
  review.disabled = new Set([...review.disabled].filter((id) => d.entities.some((e) => e.id === id)));
  review.data = d;
  rememberRaw(d);
}

function mergeDeep(deep, rescan = false) {
  if (!review || !$("#reviewDlg").open) return;
  if (deep.blocked) return setDeepBar("", `${deep.reason}`);
  applyScan(deep);
  review.controller = null;
  review.deepPct = null;
  const secs = ((performance.now() - review.deepStarted) / 1000).toFixed(1);
  if (deep.mode === "deep") setDeepBar("", `Đã phân tích ngữ cảnh${rescan ? " (tự quét lại khi LLM sẵn sàng)" : ""}: +${review.newIds.size} mục mới (${secs}s)`);
  else if (rescan) setDeepBar("", `NER vừa sẵn sàng: đã quét lại, +${review.newIds.size} mục mới`, "bot");
  else setDeepBar("", "Phân tích sâu không hoàn tất, đang dùng kết quả quét nhanh");
  showWarnings(deep, deep.warnings);
  renderReview();
  if (review.waitDeep && deep.mode === "deep" && !$("#confirmReview").disabled) $("#confirmReview").click();  // newly found items are masked by default
  review.waitDeep = false;
}

/** Entities as the server will apply them: user-added spans replace anything they overlap. */
function effectiveEntities() {
  const added = review.added.map((a) => ({ ...a, id: `user-${a.start}-${a.end}`, text: review.text.slice(a.start, a.end), sources: ["user"], user: true }));
  const server = review.data.entities.filter((e) => !added.some((a) => e.start < a.end && a.start < e.end));
  return [...server, ...added].sort((a, b) => a.start - b.start);
}
const layerHidden = (e) => !e.user && e.sources.every((s) => review.hidden.has(s));
const isMasked = (e) => e.user || (!review.disabled.has(e.id) && !layerHidden(e));

function overrides(includeSimulation) {
  const ents = effectiveEntities();
  const disabled = ents.filter((e) => !e.user && (review.disabled.has(e.id) || (includeSimulation && layerHidden(e)))).map((e) => e.id);
  return { disabled, added: review.added.map(({ label, start, end }) => ({ label, start, end })) };
}

function renderReview() {
  const d = review.data;
  review.text = d.pages.join("\n\n");
  review.lineStarts = [0];
  for (let i = review.text.indexOf("\n"); i >= 0; i = review.text.indexOf("\n", i + 1)) review.lineStarts.push(i + 1);
  review.lines = review.segs = null;
  const ents = effectiveEntities();
  const masked = ents.filter(isMasked);
  $("#reviewSub").textContent = `${d.pages.length} ${/\.(xlsx)$/i.test(review.file.name) ? "bảng" : /\.pptx$/i.test(review.file.name) ? "slide" : "trang"} · ${masked.length} thông tin nhạy cảm sẽ được che · ${d.mode === "deep" ? "quét sâu" : "quét nhanh"} (${d.layers.map((l) => SOURCES[l]?.name || l).join(" + ")}) trong ${d.took_ms} ms`;
  $("#scanMode").className = `mode-pill ${d.mode === "deep" ? "deep" : "fast"}`;
  $("#scanMode").innerHTML = modeText(d.mode) + (d.mode !== "deep" && review.controller ? " · quét sâu đang chạy" : "");
  $("#scanMode").title = d.mode === "deep" ? "Đã có lớp LLM đọc ngữ cảnh (bệnh án, thu nhập, tên gọi tắt…)"
    : "Chỉ rules + NER: chưa có LLM đọc ngữ cảnh, hãy tự rà bệnh án, thu nhập, tên gọi tắt";

  // layer filter: simulate "what if this layer didn't exist"
  const layers = ["ner", "llm", "rule", "propagated"].filter((l) => d.entities.some((e) => e.sources.includes(l)));
  $("#layerFilters").innerHTML = `<span class="muted">Lớp phát hiện:</span>` + layers.map((l) =>
    `<button type="button" data-layer="${l}" aria-pressed="${!review.hidden.has(l)}" title="Tắt để xem nếu không có lớp này thì cái gì bị lọt">
      ${icon(SOURCES[l].icon)} ${SOURCES[l].name} (${d.entities.filter((e) => e.sources.includes(l)).length})</button>`).join("");

  const counts = {};
  masked.forEach((e) => { counts[e.label] = (counts[e.label] || 0) + 1; });
  $("#labelChips").innerHTML = Object.entries(counts).map(([l, n]) => `<span class="chip lb-${l}">${l} ×${n}</span>`).join("");

  // original text with highlights; data-s carries the text offset of each segment (used for selection -> offsets)
  const cuts = d.page_starts;  // ascending; cuts[0] = 0
  let html = "", pos = 0, cut = 1;
  const plain = (s, e) => {
    let a = s;
    for (; cut < cuts.length && cuts[cut] <= e; cut++) {
      const c = cuts[cut];
      if (c <= s) continue;
      if (c > a) html += `<span data-s="${a}">${esc(review.text.slice(a, c))}</span>`;
      html += `<span class="page-break" data-page="${cut + 1}"></span>`;
      a = c;
    }
    if (e > a) html += `<span data-s="${a}">${esc(review.text.slice(a, e))}</span>`;
  };
  for (const e of ents) {
    plain(pos, e.start);
    const on = isMasked(e), leak = !on && layerHidden(e) && !review.disabled.has(e.id);
    const badge = e.sources.map((s) => SOURCES[s] ? icon(SOURCES[s].icon) : "").join("") + (e.uncertain ? icon("circle-question-mark") : "");
    const tip = `${e.label} · phát hiện bởi: ${e.sources.map((s) => SOURCES[s]?.name || s).join(", ")}` +
      (e.score != null ? ` · độ tin cậy ${e.score}` : "") + (e.uncertain ? " · AI không đồng thuận, có thể là địa điểm công cộng" : "") +
      (on ? " · bấm để bỏ che" : " · bấm để che lại");
    html += `<mark class="ent lb-${e.label}${on ? "" : " off"}${leak ? " leak" : ""}${e.uncertain ? " uncertain" : ""}${review.newIds.has(e.id) ? " flash" : ""}"
      data-s="${e.start}" data-id="${esc(e.id)}" data-src="${esc(e.sources.join(" "))}" title="${esc(tip)}" tabindex="0" role="button" aria-pressed="${on}">${esc(review.text.slice(e.start, e.end))}<span class="src" aria-hidden="true">${badge}</span></mark>`;
    pos = e.end;
  }
  plain(pos, review.text.length);
  $("#origView").innerHTML = html;

  const simulating = review.hidden.size > 0;
  $("#simBanner").hidden = !simulating;
  $("#simBanner").textContent = simulating ? `Chế độ mô phỏng: đang tắt lớp ${[...review.hidden].map((l) => SOURCES[l].name).join(", ")}. Phần tô đỏ "LỌT" sẽ bị gửi nguyên văn nếu thiếu lớp này.` : "";
  $("#confirmReview").disabled = simulating;
  $("#reviewHint").textContent = simulating ? "Bật lại mọi lớp phát hiện để gửi." : review.controller ? "Quét sâu chưa xong: tiếp tục bây giờ chỉ dùng kết quả quét nhanh." : "";
  renderScanWarn();
  refreshPreview();
}

let previewTimer = null, previewSeq = 0;
function refreshPreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(async () => {
    const seq = ++previewSeq;
    try {
      const p = await api.preview({ attachment_id: review.data.attachment_id, overrides: overrides(true) });
      if (seq !== previewSeq) return;
      // one <div> per line: the masked text keeps the original's line breaks, so line N == line N (scroll sync)
      // page markers at the same line index as in the original, so both panes line up visually too
      const pageAt = new Map(review.data.page_starts.slice(1).map((s, k) => [review.lineStarts.indexOf(s), k + 2]));
      $("#previewView").innerHTML = p.masked_preview.split("\n").map((l, i) => (pageAt.has(i) ? `<span class="page-break" data-page="${pageAt.get(i)}"></span>` : "") +
            `<div class="ln">${l ? pills(esc(l)) : "&#8203;"}</div>`).join("");
      review.lines = null;
      syncScroll($("#origView"), $("#previewView"));
    } catch (err) {
      $("#previewView").innerHTML = `<p class="err">${esc(err.message)}</p>`;
    }
  }, 120);
}

// ---------------------------------------------------------------- synchronized scrolling of the two panes
// Anchored on line numbers, not on scroll ratio: placeholders are shorter than the values they replace and
// lines wrap differently, so a ratio drifts. Falls back to the ratio if the line counts ever differ.
let syncDriven = null;  // pane we just scrolled programmatically; its own scroll event must not echo back

function origLineTop(i) {
  const pane = $("#origView"), offset = review.lineStarts[i];
  const segs = review.segs ??= pane.querySelectorAll("[data-s]");
  let lo = 0, hi = segs.length - 1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (Number(segs[mid].dataset.s) <= offset) lo = mid; else hi = mid - 1; }
  const el = segs[lo], node = el && el.firstChild;
  if (!node || node.nodeType !== Node.TEXT_NODE) return el ? el.offsetTop : 0;
  const k = Math.max(0, Math.min(offset - Number(el.dataset.s), node.length - 1));
  const range = document.createRange();
  range.setStart(node, k);
  range.setEnd(node, k + 1);
  const rect = range.getClientRects()[0] || el.getBoundingClientRect();
  return rect.top - pane.getBoundingClientRect().top + pane.scrollTop;
}

function syncScroll(from, to) {
  const lines = review.lines ??= $("#previewView").querySelectorAll(".ln");
  const n = review.lineStarts.length;
  let target;
  if (from.scrollTop <= 0) {
    target = 0;  // top stays top
  } else if (from.scrollTop + from.clientHeight >= from.scrollHeight - 2) {
    target = to.scrollHeight;  // bottom stays bottom
  } else if (lines.length !== n) {
    const max = from.scrollHeight - from.clientHeight;
    target = max > 0 ? (from.scrollTop / max) * (to.scrollHeight - to.clientHeight) : 0;
  } else {
    const top = (pane) => pane.id === "origView" ? origLineTop : (i) => lines[i].offsetTop;
    const topFrom = top(from), topTo = top(to), y = from.scrollTop;
    let lo = 0, hi = n - 1;  // last line whose top is at or above the viewport top
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (topFrom(mid) <= y) lo = mid; else hi = mid - 1; }
    const a = topFrom(lo), b = lo + 1 < n ? topFrom(lo + 1) : from.scrollHeight;
    const c = topTo(lo), d = lo + 1 < n ? topTo(lo + 1) : to.scrollHeight;
    target = c + (b > a ? Math.min(1, Math.max(0, (y - a) / (b - a))) : 0) * (d - c);
  }
  if (Math.abs(to.scrollTop - target) < 1) return;
  syncDriven = to;
  to.scrollTop = target;
  requestAnimationFrame(() => { if (syncDriven === to) syncDriven = null; });  // runs after that scroll event
}

for (const [from, to] of [["#origView", "#previewView"], ["#previewView", "#origView"]]) {
  let queued = false;
  $(from).addEventListener("scroll", () => {
    if (!review || syncDriven === $(from) || queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; if (review && syncDriven !== $(from)) syncScroll($(from), $(to)); });
  }, { passive: true });
}

// ---------------------------------------------------------------- re-scan when a model finishes loading
// The page is usable before the models are: rules (+ NER) answer at once, the LLM downloads in the background. When a
// layer becomes ready, documents still open are scanned again so they get it too.
const modeText = (mode) => mode === "deep" ? `${icon("brain")} Quét sâu` : `${icon("zap")} Quét nhanh`;
let wasReady = { ner: false, llm: false };
const needsRescan = (d) => (cfg.llm === "ready" && d.mode !== "deep") || (cfg.ner === "ready" && !d.layers.includes("ner"));

function onLayersChanged() {
  const now = { ner: cfg.ner === "ready", llm: cfg.llm === "ready" };
  const became = (now.ner && !wasReady.ner) || (now.llm && !wasReady.llm);
  wasReady = now;
  if (became) rescanOpen();
}

function rescanOpen() {
  const mode = cfg.llm === "ready" ? "deep" : "fast";
  // 1. the document in the review dialog (a deep pass already waiting for the model picks it up by itself)
  const r = review;
  if (r && $("#reviewDlg").open && r.controller && cfg.llm !== "ready" && cfg.ner === "ready" && !r.data.layers.includes("ner")) {
    // the deep pass is still waiting for the LLM download: give the open document NER now, deep comes later
    scanFile(r.file, "fast").then((d) => {
      if (review !== r || !$("#reviewDlg").open || d.blocked || r.data.mode === "deep") return;
      applyScan(d);
      renderReview();
    }).catch(() => {});
  }
  if (r && $("#reviewDlg").open && !r.controller && needsRescan(r.data)) {
    r.controller = new AbortController();
    r.deepStarted = performance.now();
    setDeepBar("running", `${mode === "deep" ? "LLM" : "NER"} vừa sẵn sàng: đang quét lại…`, "refresh-cw");
    renderReview();
    scanFile(r.file, mode, r.controller.signal, onDeepStep(r))
      .then((d) => { if (review === r) mergeDeep(d, true); })
      .catch((err) => { if (err.name !== "AbortError") setDeepBar("", `Lỗi khi quét lại: ${err.message}`); });
  }
  // 2. a reviewed attachment waiting to be sent: same review decisions, new scan
  const att = pending;
  if (att?.file && !att.rescanning && needsRescan(att)) {
    att.rescanning = true;
    renderChip();
    (async () => {
      try {
        const d = await scanFile(att.file, mode);
        if (d.blocked) return;
        const p = await api.preview({ attachment_id: d.attachment_id, overrides: att.overrides });
        if (pending !== att) return;  // sent or removed meanwhile
        retoken(att, p.spans);
        Object.assign(att, { spans: p.spans, attachment_id: d.attachment_id, count: p.count, mode: d.mode, layers: d.layers, fastOnly: false, rescanned: true });
        rememberRaw(d);
        if (shownDoc === att) openDoc(att);
      } catch (err) {
        console.warn("re-scan of the pending attachment failed", err.name);  // the fast result stays in place
      } finally {
        att.rescanning = false;
        if (pending === att) renderChip();
      }
    })();
  }
}

$("#layerFilters").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-layer]");
  if (!b) return;
  const l = b.dataset.layer;
  review.hidden.has(l) ? review.hidden.delete(l) : review.hidden.add(l);
  renderReview();
});

function toggleEntity(mark) {
  const id = mark.dataset.id;
  if (id.startsWith("user-")) review.added = review.added.filter((a) => `user-${a.start}-${a.end}` !== id);
  else review.disabled.has(id) ? review.disabled.delete(id) : review.disabled.add(id);
  review.newIds.clear();
  renderReview();
}
$("#origView").addEventListener("click", (e) => {
  const m = e.target.closest("mark.ent");
  if (m && getSelection().isCollapsed) toggleEntity(m);
});
$("#origView").addEventListener("keydown", (e) => {
  const m = e.target.closest("mark.ent");
  if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggleEntity(m); }
});

// select text -> "Ẩn thêm"
$("#addLabel").innerHTML = LABELS.map((l) => `<option value="${l}"${l === "Sensitive" ? " selected" : ""}>${l}</option>`).join("");
function offsetOf(node, off) {
  const el = (node.nodeType === Node.TEXT_NODE ? node.parentElement : node).closest("[data-s]");
  if (!el || !$("#origView").contains(el)) return null;
  return Number(el.dataset.s) + (node.nodeType === Node.TEXT_NODE ? off : (off > 0 ? el.textContent.length : 0));
}
$("#origView").addEventListener("mouseup", () => {
  const sel = getSelection();
  const pop = $("#addPopover");
  if (sel.isCollapsed) { pop.hidden = true; return; }
  let a = offsetOf(sel.anchorNode, sel.anchorOffset), b = offsetOf(sel.focusNode, sel.focusOffset);
  if (a == null || b == null) return;
  [a, b] = [Math.min(a, b), Math.max(a, b)];
  while (a < b && /\s/.test(review.text[a])) a++;
  while (b > a && /\s/.test(review.text[b - 1])) b--;
  if (b <= a) { pop.hidden = true; return; }
  review.selection = { start: a, end: b };
  const rect = sel.getRangeAt(0).getBoundingClientRect();
  pop.hidden = false;
  pop.style.left = `${Math.min(rect.left, innerWidth - 300)}px`;
  pop.style.top = `${rect.bottom + 8}px`;
});
$("#addBtn").addEventListener("click", () => {
  if (!review.selection) return;
  review.added.push({ label: $("#addLabel").value, ...review.selection });
  review.selection = null;
  $("#addPopover").hidden = true;
  getSelection().removeAllRanges();
  renderReview();
});

$("#reviewWarn").addEventListener("click", (e) => {
  if (!e.target.closest("#waitDeep")) return;
  review.waitDeep = !review.waitDeep;
  renderScanWarn();
});
$("#cancelReview").addEventListener("click", () => $("#reviewDlg").close());
$("#reviewDlg").addEventListener("close", () => {
  $("#addPopover").hidden = true;
  if (review?.controller) review.controller.abort();
});
$("#confirmReview").addEventListener("click", () => {
  retoken(pending, []);
  if (shownDoc && shownDoc === pending) closeDoc();
  pending = {
    attachment_id: review.data.attachment_id, overrides: overrides(false), filename: review.file.name,
    count: effectiveEntities().filter(isMasked).length, fastOnly: !!review.controller,
    file: review.file, pages: review.data.pages, starts: review.data.page_starts, mode: review.data.mode, layers: review.data.layers,
  };
  $("#reviewDlg").close();
  renderChip();
  CHAT ? input.focus() : $("#result").scrollIntoView({ behavior: "smooth" });
});

// ---------------------------------------------------------------- PWA: offline app shell + install
// The service worker caches only the app's own files and the pinned runtime (see sw.js), never user data.
if (MODE === "local" && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch((e) => console.warn("service worker not registered", e.name));
  // a new version of the site just took over: load it now if that interrupts nothing, else at the next visit
  const updating = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (updating && !job && !review && !pending && !lastPayload && !input?.value && !document.querySelector("dialog[open]")) location.reload();
  });
}
let installPrompt = null;
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; if ($("#installBtn")) $("#installBtn").hidden = false; });
on("#installBtn", "click", async () => {
  if (!installPrompt) return;
  installPrompt.prompt();
  await installPrompt.userChoice;
  installPrompt = null;
  $("#installBtn").hidden = true;
});
// installed apps get persistent storage far more readily: ask again so the models are not evicted
addEventListener("appinstalled", () => { if ($("#installBtn")) $("#installBtn").hidden = true; apiReady.then((a) => a.persist?.()); });

// ---------------------------------------------------------------- boot
if (!CHAT) { $("#confirmReview").textContent = "Tạo bản ẩn danh"; $("#previewTitle").textContent = "Bản đã ẩn danh"; }
/** Chat with the real AI needs an account (the proxy checks it again on every message). Not asked for: ?assistant=echo, ?api=server. */
async function whoAmI() {
  if (!CHAT || MODE !== "local" || new URLSearchParams(location.search).get("assistant") === "echo") return true;
  try {
    const r = await fetch("api/me");
    if (!r.ok) throw new Error(r.status);
    const me = await r.json();
    if (me.required && !me.username) { VG.account.set(null); location.replace("login"); return false; }
    user = me.username;
    VG.account.set(user);
  } catch { user = VG.account.get(); }  // offline: the conversations of whoever was logged in stay readable, sending needs the server anyway
  try {  // conversations from before there were accounts go to the first one used in this browser
    const old = localStorage.getItem("veilguard.convs");
    if (user && old && !localStorage.getItem(store.key())) { localStorage.setItem(store.key(), old); localStorage.removeItem("veilguard.convs"); }
  } catch { /* blocked or full storage: they stay where they are */ }
  $("#account").hidden = !user;
  $("#account span").textContent = user ?? "";
  $("#logoutBtn").onclick = async () => {
    if (!(await VG.account.logout())) return alert(VG.tr("Không kết nối được máy chủ nên chưa đăng xuất được."));
    location.replace("./");
  };
  return true;
}
whoAmI().then((ok) => {
  if (!ok) return;
  convs = CHAT ? store.load() : [];
  switchTo((CHAT && convs[0]) || newConv());
  loadConfig();
});
