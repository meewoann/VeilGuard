"use strict";
// The settings that need the app (chat.html, anonymize.html): which AI answers and with whose key, privacy, self-check. Loaded after app.js.
// Everything stays in this browser; the user's API key only leaves it inside a chat request to this site's proxy, which does not keep it.
(() => {
  const chat = CHAT && MODE === "local";
  const read = (box, k) => { try { return box.getItem(k); } catch { return null; } };
  const write = (box, k, v) => { try { v ? box.setItem(k, v) : box.removeItem(k); } catch { /* blocked storage */ } };
  const who = () => VG.account.get() ?? "";  // one set per account: the next person on this machine must not use this key
  const json = (s, other) => { try { return JSON.parse(s) ?? other; } catch { return other; } };

  // ------------------------------------------------------------------------------------------------ the user's own provider and words
  const own = {
    load() {
      const c = json(read(localStorage, `veilguard.own.${who()}`), {});
      const k = `veilguard.ownkey.${who()}`;
      return { preset: c.preset ?? "openai", baseUrl: c.baseUrl ?? "", model: c.model ?? "", remember: !!c.remember, key: read(sessionStorage, k) ?? read(localStorage, k) ?? "" };
    },
    save({ key, ...c }) {
      write(localStorage, `veilguard.own.${who()}`, JSON.stringify(c));
      const k = `veilguard.ownkey.${who()}`;
      write(c.remember ? localStorage : sessionStorage, k, key);
      write(c.remember ? sessionStorage : localStorage, k, null);
    },
  };
  /** What is missing before a message can go to the user's own provider; null when nothing is. Said before sending, not after. */
  function ownProblem(c) {
    const saved = !!read(localStorage, `veilguard.own.${who()}`);
    if (!c.key) return saved && !c.remember ? "API key của bạn đã mất khi đóng tab (chưa chọn Ghi nhớ). Nhập lại key trong Cài đặt, AI" : "Bạn đang chọn API của tôi nhưng chưa nhập API key";
    if (!/^[\x21-\x7e]{8,500}$/.test(c.key)) return "API key không hợp lệ: có khoảng trắng, dấu tiếng Việt hoặc quá ngắn";
    if (c.preset === "custom" && !/^https:\/\/[^\s/?#]+\.[^\s/?#]+(\/[^\s?#]*)?$/.test(c.baseUrl)) return "Địa chỉ API phải có dạng https://tên-miền/…";
    if (!c.model) return "Bạn chưa chọn model cho API của mình";
    if (!/^[\w.:/@+-]{1,200}$/.test(c.model)) return "Tên model không hợp lệ: không được có khoảng trắng";
    return null;
  }
  const request = ({ preset, baseUrl, model, key }) => ({ preset, model, key, ...(preset === "custom" && { baseUrl }) });
  const MAX_WORDS = 200;
  const words = {
    load: () => json(read(localStorage, `veilguard.words.${who()}`), []),
    parse: (text) => [...new Set(text.split("\n").map((w) => w.normalize("NFC").replace(/\s+/g, " ").trim()).filter((w) => w.length >= 2 && w.length <= 100))].slice(0, MAX_WORDS),
    save: (list) => write(localStorage, `veilguard.words.${who()}`, list.length ? JSON.stringify(list) : null),
  };

  /** What the gateway needs to know for each scan and message. */
  VG.options = () => {
    const p = VG.prefs, lang = p.answer === "ui" ? p.lang : p.answer;
    return {
      words: words.load(),
      deepOnly: p.deepOnly === "on",
      style: lang === "vi" && p.length === "short" ? undefined : { lang, length: p.length },
      prefer: p.provider === "auto" || p.provider === "own" ? undefined : p.provider,
      own: p.provider === "own" ? request(own.load()) : undefined,
      ownProblem: p.provider === "own" ? ownProblem(own.load()) : null,
    };
  };

  // ------------------------------------------------------------------------------------------------ AI
  const { seg, row } = VG.ui;
  const PRESETS = [["openai", "OpenAI"], ["gemini", "Google Gemini"], ["openrouter", "OpenRouter"], ["groq", "Groq"], ["cerebras", "Cerebras"], ["mistral", "Mistral"], ["custom", "Khác (tương thích OpenAI)"]];
  let me = null;
  const fetchMe = async () => { try { const r = await fetch("api/me"); return r.ok ? await r.json() : null; } catch { return null; } };

  /** The same choice in two places: the AI tab and the picker next to the message box. */
  function fillChoices(select) {
    const now = VG.prefs.provider;
    const list = [["auto", "Tự động"], ...(me?.providers ?? []).filter((p) => p.id !== "dev").map((p) => [p.id, `${p.name} (${p.model.split("/").pop().replace(/:free$/, "")})`]), ["own", "API của tôi"]];
    if (!list.some(([id]) => id === now)) list.splice(1, 0, [now, now]);  // chosen before, not offered now
    select.replaceChildren(...list.map(([id, name]) => new Option(name, id)));
    select.value = now;
  }
  function fillProviders() {
    fillChoices($("#provider"));
    fillChoices($("#modelPick"));
    $("#ownBox").hidden = VG.prefs.provider !== "own";
    $("#left").textContent = me?.left != null ? `${me.left}/${me.limit}` : "không rõ";
  }
  function fillOwn() {
    const c = own.load();
    $("#ownPreset").value = c.preset;
    $("#ownUrl").value = c.baseUrl;
    $("#ownKey").value = c.key;
    $("#ownModel").value = c.model;
    $("#ownRemember").checked = c.remember;
    $("#ownUrlRow").hidden = c.preset !== "custom";
  }
  const readOwn = () => ({ preset: $("#ownPreset").value, baseUrl: $("#ownUrl").value.trim(), key: $("#ownKey").value.trim(), model: $("#ownModel").value.trim(), remember: $("#ownRemember").checked });
  const say = (id, cls, text) => { const el = $(id); el.className = `set-note ${cls}`; el.textContent = text; };
  /** Model ids the key can use, or an error to show. No token is spent. */
  async function ownModels(c) {
    try {
      const r = await fetch("api/models", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ own: request(c) }) });
      const data = await r.json().catch(() => ({}));
      return r.ok ? data : { error: data.message ?? `Máy chủ chat lỗi (${r.status})` };
    } catch { return { error: "Không kết nối được máy chủ chat, hãy kiểm tra mạng rồi thử lại" }; }
  }
  const judge = (c, r) => r.error ? ["bad", r.error]
    : !c.model ? ["warn", `Key dùng được (${r.models.length} model). Hãy chọn model.`]
    : r.models.length && !r.models.includes(c.model) ? ["warn", `Key dùng được nhưng không thấy model ${c.model} trong danh sách.`]
    : ["ok", `Kết nối được ${r.name}, model ${c.model} sẵn sàng.`];

  if (chat) {
    const pick = $("#modelPick");
    pick.hidden = new URLSearchParams(location.search).get("assistant") === "echo";  // the stand-in AI answers whatever is picked
    fillChoices(pick);
    fetchMe().then((m) => { me = m; fillChoices(pick); });
    // the user's own API, not set up yet: straight to where it is set up
    pick.addEventListener("change", () => {  // runs before the document's listener saves the choice: save it first, the tab shows it
      if (pick.value === "own" && ownProblem(own.load())) { VG.set("provider", "own"); VG.openSettings("ai"); }
    });
    VG.tabs.push({ id: "ai", vi: "AI", en: "AI", html: `
      ${row("Nhà cung cấp", "Provider", `<select id="provider" data-pref="provider" aria-label="Nhà cung cấp"></select>`)}
      <div id="ownBox" class="own" hidden>
        <p class="set-note">Key đi kèm từng tin nhắn qua máy chủ VeilGuard tới nhà cung cấp bạn chọn, không được lưu hay ghi log ở đó. Chỉ bản đã ẩn danh được gửi đi. Không tự chuyển sang nhà cung cấp khác khi lỗi.</p>
        <label>Nhà cung cấp của bạn <select id="ownPreset">${PRESETS.map(([v, n]) => `<option value="${v}">${n}</option>`).join("")}</select></label>
        <label id="ownUrlRow" hidden>Địa chỉ API <input id="ownUrl" type="url" inputmode="url" placeholder="https://api.example.com/v1" maxlength="300" spellcheck="false"></label>
        <label>API key <input id="ownKey" type="password" autocomplete="off" maxlength="500" spellcheck="false"></label>
        <label>Model <input id="ownModel" list="ownModels" maxlength="200" spellcheck="false" autocapitalize="none" placeholder="Bấm Thử kết nối để tải danh sách"><datalist id="ownModels"></datalist></label>
        <label class="check"><input id="ownRemember" type="checkbox"> Ghi nhớ key trên máy này (không chọn: mất khi đóng tab)</label>
        <div class="set-actions"><button type="button" id="ownTest" class="done-btn">Thử kết nối</button><button type="button" id="ownForget" class="plain-btn">Xóa key</button></div>
        <p id="ownSay" class="set-note" role="status"></p>
      </div>
      ${row("AI trả lời bằng", "AI answers in", seg("answer", ["AI trả lời bằng", "AI answers in"], [["ui", "Theo giao diện", "Interface"], ["vi", "Tiếng Việt", "Vietnamese"], ["en", "Tiếng Anh", "English"], ["auto", "Theo câu hỏi", "Question"]]))}
      ${row("Độ dài câu trả lời", "Answer length", seg("length", ["Độ dài câu trả lời", "Answer length"], [["short", "Ngắn gọn", "Short"], ["detailed", "Chi tiết", "Detailed"]]))}
      ${row("Lượt chat còn lại trong giờ", "Messages left this hour", `<b id="left">…</b>`)}`,
      init() {
        $("#provider").addEventListener("change", () => { $("#ownBox").hidden = $("#provider").value !== "own"; });
        $("#ownBox").addEventListener("input", () => { $("#ownUrlRow").hidden = $("#ownPreset").value !== "custom"; say("#ownSay", "", ""); own.save(readOwn()); });
        $("#ownPreset").addEventListener("change", () => { $("#ownKey").value = $("#ownModel").value = ""; $("#ownModels").replaceChildren(); own.save(readOwn()); });  // a key belongs to one provider
        $("#ownTest").addEventListener("click", async () => {
          const c = readOwn(), local = ownProblem({ ...c, model: c.model || "-" });  // what is wrong in the form itself; the model is checked against the list
          if (local) return say("#ownSay", "bad", local);
          $("#ownTest").disabled = true;
          say("#ownSay", "", "Đang thử…");
          const r = await ownModels(c);
          $("#ownTest").disabled = false;
          if (!r.error) $("#ownModels").replaceChildren(...r.models.map((id) => new Option(id, id)));
          say("#ownSay", ...judge(c, r));
        });
        $("#ownForget").addEventListener("click", () => { $("#ownKey").value = ""; own.save(readOwn()); say("#ownSay", "ok", "Đã xóa key khỏi máy này."); });
      },
      async open() { fillOwn(); fillProviders(); me = await fetchMe(); fillProviders(); } });
  }

  // ------------------------------------------------------------------------------------------------ privacy
  VG.tabs.push({ id: "privacy", vi: "Riêng tư", en: "Privacy", html: `
    <label class="stack"><span data-en="Always mask these words">Luôn che các từ này</span>
      <textarea id="words" rows="5" spellcheck="false" placeholder="Mỗi dòng một từ hoặc cụm từ: tên dự án, tên công ty, biệt danh…"></textarea></label>
    <p id="wordsSay" class="set-note" role="status"></p>
    ${chat ? row("Chỉ gửi khi đã quét sâu", "Send only after a deep scan", seg("deepOnly", ["Chỉ gửi khi đã quét sâu", "Send only after a deep scan"], [["off", "Không", "No"], ["on", "Có", "Yes"]])) : ""}
    ${chat ? row("Lịch sử trò chuyện", "Conversation history", seg("history", ["Lịch sử trò chuyện", "Conversation history"], [["keep", "Lưu trên máy", "Keep"], ["session", "Mất khi đóng tab", "Until the tab closes"]])) : ""}`,
    init() {
      $("#words").addEventListener("input", () => {
        const list = words.parse($("#words").value);
        words.save(list);
        say("#wordsSay", "", list.length ? `${list.length} từ sẽ được che, không phân biệt hoa thường. Áp dụng cho tin nhắn mới và file mở sau.` : "");
      });
    },
    open() { $("#words").value = words.load().join("\n"); $("#words").dispatchEvent(new Event("input")); } });

  // ------------------------------------------------------------------------------------------------ check
  const SAMPLE = "Ông Nguyễn Văn Bình, CCCD 001090012345, điện thoại 0912 345 678, email binh.nguyen@vidu.vn";
  async function detection() {
    const d = await api.scan(new File([SAMPLE], "kiem-tra.txt"), "fast", null);
    if (d.blocked) return ["bad", d.reason];
    api.forget(d.conversation_id);
    const missed = ["001090012345", "0912 345 678", "binh.nguyen@vidu.vn"].filter((v) => d.masked_preview.includes(v));
    if (missed.length) return ["bad", `Không che được ${missed.length} giá trị mẫu`];
    return d.masked_preview.includes("Nguyễn Văn Bình") ? ["warn", "Che đúng số và email mẫu; tên người cần NER"] : ["ok", `Che đúng cả 4 giá trị mẫu (${d.took_ms} ms)`];
  }
  const model = (m, name) => cfg[m] === "ready" ? ["ok", "sẵn sàng"] : cfg[m] === "loading" ? ["warn", "đang tải"] : cfg[m] === "unavailable" ? [m === "ner" ? "bad" : "warn", cfg.errors?.[m] ?? "không rõ lý do"] : ["warn", "chưa tải, tự tải khi mở file đầu tiên"];
  const CHECKS = [
    ["Mạng", () => navigator.onLine ? ["ok", "có kết nối"] : ["warn", "đang mất mạng: vẫn ẩn danh được, không chat được"]],
    ["GPU", () => cfg.plan?.llm ? ["ok", cfg.gpu_name ?? "WebGPU"] : cfg.runtime === "browser" ? ["warn", cfg.plan?.llm_reason ?? "không rõ lý do"] : [cfg.gpu ? "ok" : "warn", cfg.gpu_name ?? "Không có GPU"]],
    ["NER (tên người, địa chỉ)", () => model("ner")],
    ["LLM (quét sâu)", () => model("llm")],
    ["Nhận diện thử", detection],
    ["Dung lượng", () => !cfg.storage ? null : cfg.storage.quota_gb == null ? ["warn", "không rõ"] : [cfg.storage.warnings.length ? "warn" : "ok", `đã dùng ${cfg.storage.usage_gb} GB, còn ${cfg.storage.free_gb} GB`]],
    ["Chạy khi mất mạng", () => MODE !== "local" ? null : navigator.serviceWorker?.controller ? ["ok", "đã sẵn sàng"] : ["warn", "chưa, tải lại trang một lần"]],
    ["Đăng nhập", () => !me ? ["bad", "không kết nối được máy chủ"] : me.username ? ["ok", me.username] : me.required ? ["warn", "chưa đăng nhập: chưa chat được"] : ["ok", "không cần"]],
    ["Máy chủ chat", () => !me?.providers ? null : me.providers.length ? [me.left === 0 ? "warn" : "ok", me.left != null ? `còn ${me.left}/${me.limit} lượt trong giờ` : me.providers.map((p) => p.name).join(", ")] : ["bad", "Chat chưa được cấu hình"]],
    ["API của bạn", async () => { if (!chat || VG.prefs.provider !== "own") return null; const c = own.load(), local = ownProblem({ ...c, model: c.model || "-" }); return local ? ["bad", local] : judge(c, await ownModels(c)); }],
  ];
  const MARK = { ok: "check", warn: "triangle-alert", bad: "x" };
  let checking = false, report = "";
  async function runChecks() {
    if (checking) return;
    checking = true;
    $("#runChecks").disabled = true;
    $("#copyChecks").hidden = true;
    $("#checks").replaceChildren();
    me = await fetchMe();
    const lines = [];
    for (const [name, check] of CHECKS) {
      let result;
      try { result = await check(); } catch (e) { result = ["bad", `Lỗi khi kiểm tra (${e.name})`]; }
      if (!result) continue;
      const li = document.createElement("li");
      li.className = result[0];
      li.innerHTML = `${icon(MARK[result[0]])}<b></b><span></span>`;
      li.querySelector("b").textContent = name;
      li.querySelector("span").textContent = result[1];
      $("#checks").append(li);
      lines.push(`${{ ok: "OK", warn: "!!", bad: "XX" }[result[0]]} ${VG.tr(name)}: ${VG.tr(result[1])}`);
    }
    report = [`VeilGuard ${new Date().toISOString().slice(0, 16)} ${navigator.userAgent}`, ...lines].join("\n");
    $("#copyChecks").hidden = false;
    $("#runChecks").disabled = checking = false;
  }
  async function showStorage() {
    let bytes = 0;
    try {
      for (const req of await (await caches.open("veilguard-models-v1")).keys()) bytes += Number((await caches.match(req))?.headers.get("content-length")) || 0;
    } catch { /* no Cache Storage */ }
    const used = cfg.storage?.usage_gb;
    $("#modelSize").textContent = bytes ? size(bytes) : used != null ? `${used} GB` : "không rõ";
  }
  VG.tabs.push({ id: "check", vi: "Kiểm tra", en: "Check", html: `
    <p class="set-note">Thử từng phần của VeilGuard trên máy này. Không gọi AI, không tốn lượt chat.</p>
    <div class="set-actions"><button type="button" id="runChecks" class="done-btn">Kiểm tra ngay</button><button type="button" id="copyChecks" class="plain-btn" hidden>Copy kết quả</button></div>
    <ul id="checks" class="checks" aria-live="polite"></ul>
    ${MODE === "local" ? row("AI đã tải về máy", "AI files on this device", `<span><b id="modelSize">…</b> <button type="button" id="dropModels" class="danger-btn">Xóa</button></span>`) : ""}`,
    init() {
      $("#runChecks").addEventListener("click", runChecks);
      $("#copyChecks").addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(report); $("#copyChecks").textContent = "Đã copy"; } catch { $("#copyChecks").textContent = "Không copy được"; }
        setTimeout(() => { $("#copyChecks").textContent = "Copy kết quả"; }, 2000);
      });
      $("#dropModels")?.addEventListener("click", async () => {
        if (!confirm(VG.tr("Xóa các file AI đã tải? Lần dùng sau sẽ phải tải lại (khoảng 0,6 GB)."))) return;
        await caches.delete("veilguard-models-v1");
        location.reload();
      });
    },
    open() { if (MODE === "local") showStorage(); } });
})();
