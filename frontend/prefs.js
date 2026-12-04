"use strict";
// Language, theme, text size and other choices, for every page; also who is logged in. Loaded in <head>, not deferred: the page is
// drawn in the right colours at once. Everything is kept in this browser (localStorage), nothing is sent.
//   Texts: Vietnamese is in the pages and scripts. English comes from data-en on an element (landing, login, settings) or from the
//   dictionary in en.js, applied to whatever text the page shows, now or later. translate="no" (documents, messages) is left alone.
//   A choice fires "langchange" on document for what a page draws by itself.
const VG = (() => {
  const root = document.documentElement, KEY = "veilguard.prefs", USER = "veilguard.user";
  const DEFAULTS = { lang: "vi", theme: "system", size: "100", motion: "system", enter: "enter", width: "normal", provider: "auto", answer: "ui", length: "short", deepOnly: "off", history: "keep" };
  const CHOICES = { lang: ["vi", "en"], theme: ["system", "light", "dark"], size: ["90", "100", "115", "130"], motion: ["system", "off"], enter: ["enter", "ctrl"],
    width: ["normal", "wide"], provider: ["auto", "openrouter", "gemini", "nemotron", "groq", "cerebras", "own"], answer: ["ui", "vi", "en", "auto"], length: ["short", "detailed"], deepOnly: ["off", "on"], history: ["keep", "session"] };
  const read = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  const write = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* blocked storage: lasts as long as the page */ } };
  const prefs = { ...DEFAULTS };
  function load() {
    let saved = {};
    try { saved = JSON.parse(read(KEY) || "{}") ?? {}; } catch { /* not ours */ }
    if (!read(KEY) && read("veilguard.lang") === "en") saved = { lang: "en" };  // the choice made before there were settings
    for (const k in DEFAULTS) prefs[k] = CHOICES[k].includes(saved[k]) ? saved[k] : DEFAULTS[k];
  }
  const dark = matchMedia("(prefers-color-scheme: dark)"), still = matchMedia("(prefers-reduced-motion: reduce)");
  const reducedMotion = () => prefs.motion === "off" || still.matches;
  function apply() {
    root.lang = root.dataset.language ?? prefs.lang;
    root.dataset.theme = prefs.theme === "system" ? (dark.matches ? "dark" : "light") : prefs.theme;
    root.dataset.motion = prefs.motion;
    root.dataset.width = prefs.width;
    root.style.fontSize = prefs.size === "100" ? "" : `${prefs.size}%`;
    for (const input of document.querySelectorAll("input[data-pref]")) {
      input.checked = prefs[input.dataset.pref] === input.value;
    }
    for (const select of document.querySelectorAll("select[data-pref]")) select.value = prefs[select.dataset.pref];
  }
  function set(k, v) {
    const before = prefs.lang;
    prefs[k] = v;
    write(KEY, JSON.stringify(prefs));
    apply();
    if (prefs.lang !== before) translateAll();
    document.dispatchEvent(new CustomEvent("prefchange", { detail: k }));
  }
  load();
  apply();
  dark.addEventListener("change", apply);
  addEventListener("storage", (e) => { if (e.key === KEY) { const before = prefs.lang; load(); apply(); if (prefs.lang !== before) translateAll(); } });

  // ------------------------------------------------------------------------------------------------ texts
  const exact = new Map(), patterns = [];
  const squeeze = (s) => s.replace(/\s+/g, " ").trim();
  const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  for (const [vi, en] of globalThis.VG_EN ?? []) {
    if (vi.includes("{0}")) patterns.push([new RegExp(`^${escapeRe(vi).replace(/\\\{(\d)\\\}/g, "(.+?)")}$`, "s"), en, vi.replace(/\{\d\}/g, "").length]);
    else exact.set(vi, en);
  }
  patterns.sort((a, b) => b[2] - a[2]);  // the most specific first: "còn ~{0}" before "{0} phút"
  /** English for a Vietnamese text of the interface; a text that is not in the dictionary stays as it is. */
  function english(text, depth = 0) {
    const [, before, inner, after] = /^([\s·]*)(.*?)([\s·]*)$/s.exec(text), key = squeeze(inner);  // "10 đã ẩn · " next to an icon
    if (!key || depth > 4) return text;
    const around = (s) => before + s + after;
    if (exact.has(key)) return around(exact.get(key));
    const sep = key.includes(" · ") ? " · " : " + ", parts = key.split(sep);
    for (const [rx, en, length] of patterns) {
      if (parts.length > 1 && length < 18) break;  // a whole sentence may hold " · "; otherwise the parts are translated one by one
      const m = rx.exec(key);
      if (m) return around(en.replace(/\{(\d)\}/g, (_, i) => english(m[Number(i) + 1], depth + 1)));
    }
    return parts.length > 1 ? around(parts.map((p) => english(p, depth + 1)).join(sep)) : text;
  }
  const tr = (vi) => prefs.lang === "en" ? english(vi) : vi;

  const ATTRS = ["title", "aria-label", "placeholder"];
  const seen = new WeakMap();  // text node or element -> {name: {vi, shown}}
  function one(holder, name, get, put) {
    const all = seen.get(holder) ?? {}, now = get(), known = all[name];
    const vi = known && known.shown === now ? known.vi : now;  // ours from before, or a new text from the page
    const shown = tr(vi);
    if (shown !== now) put(shown);
    if (shown !== vi || known) { all[name] = { vi, shown }; seen.set(holder, all); }
  }
  function walk(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      const el = node.parentElement;
      if (el && el.translate && !/^(SCRIPT|STYLE)$/.test(el.tagName) && !el.closest("[data-en]")) one(node, "text", () => node.data, (s) => { node.data = s; });
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      for (const a of ATTRS) if (node.hasAttribute(a) && !node.hasAttribute("data-label-en")) one(node, a, () => node.getAttribute(a), (s) => node.setAttribute(a, s));
      if (node.translate || node.querySelector("[translate=yes], [title], [aria-label], [placeholder]")) for (const c of node.childNodes) walk(c);
    }
  }
  let fixed = null, title = null;
  function translateAll() {
    fixed ??= [...document.querySelectorAll("[data-en]")].map((el) => ({ el, vi: el.textContent, en: el.dataset.en }));
    for (const t of fixed) t.el.textContent = t[prefs.lang];
    for (const el of document.querySelectorAll("[data-label-en]")) {
      el.dataset.labelVi ??= el.getAttribute("aria-label");
      el.setAttribute("aria-label", prefs.lang === "en" ? el.dataset.labelEn : el.dataset.labelVi);
    }
    title ??= document.title;
    if (!document.querySelector("title[data-en]")) document.title = tr(title);
    if (globalThis.VG_EN) walk(document.body);
    document.dispatchEvent(new CustomEvent("langchange", { detail: prefs.lang }));
  }
  const watch = new MutationObserver((records) => {  // runs before the next paint: nothing is seen in the other language
    if (prefs.lang !== "en") return;
    for (const r of records) {
      if (r.type === "childList") r.addedNodes.forEach(walk);
      else if (r.type === "characterData") walk(r.target);
      else if (r.target.isConnected) one(r.target, r.attributeName, () => r.target.getAttribute(r.attributeName) ?? "", (s) => r.target.setAttribute(r.attributeName, s));
    }
  });

  // ------------------------------------------------------------------------------------------------ settings
  const GEAR = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/></svg>`;
  const seg = (pref, name, options) => `<div class="seg${pref === "lang" ? " lang" : ""}" role="radiogroup" aria-label="${name[0]}" data-label-en="${name[1]}">${options.map(([v, vi, en]) =>
    `<label><input type="radio" name="${pref}-${seq}" data-pref="${pref}" value="${v}"><span${en ? ` data-en="${en}"` : ""}>${vi}</span></label>`).join("")}</div>`;
  let seq = 0;
  const langSeg = () => (seq++, seg("lang", ["Ngôn ngữ", "Language"], [["vi", "VIE"], ["en", "ENG"]]));
  const tabs = [];
  let openSettings = () => {};  // set once the dialog exists  // [{id, vi, en, html, init(), open()}] added by settings.js on the pages of the app
  const row = (vi, en, control) => (`<div class="set-row"><span data-en="${en}">${vi}</span>${control}</div>`);
  function build() {
    for (const el of document.querySelectorAll("[data-tools]")) {
      el.innerHTML = `${langSeg()}<button type="button" class="gear" data-settings aria-label="Cài đặt" data-label-en="Settings">${GEAR}</button>`;
    }
    if (!document.querySelector("[data-settings]")) return;
    seq++;
    const chat = !!document.getElementById("composer");
    const general = `
      ${row("Ngôn ngữ", "Language", langSeg())}
      ${row("Giao diện", "Theme", seg("theme", ["Giao diện", "Theme"], [["system", "Theo máy", "System"], ["light", "Sáng", "Light"], ["dark", "Tối", "Dark"]]))}
      ${row("Cỡ chữ", "Text size", seg("size", ["Cỡ chữ", "Text size"], [["90", "Nhỏ", "Small"], ["100", "Vừa", "Normal"], ["115", "Lớn", "Large"], ["130", "Rất lớn", "Largest"]]))}
      ${row("Chuyển động", "Motion", seg("motion", ["Chuyển động", "Motion"], [["system", "Theo máy", "System"], ["off", "Tắt bớt", "Reduced"]]))}
      ${chat ? row("Khung chat", "Chat width", seg("width", ["Khung chat", "Chat width"], [["normal", "Vừa", "Normal"], ["wide", "Rộng", "Wide"]])) : ""}
      ${chat ? row("Gửi tin nhắn", "Send message", seg("enter", ["Gửi tin nhắn", "Send message"], [["enter", "Enter", ""], ["ctrl", "Ctrl + Enter", ""]])) : ""}
      ${chat ? row("Trò chuyện trên máy này", "Conversations on this device", `<button type="button" id="clearConvs" class="danger-btn" data-en="Delete all">Xóa tất cả</button>`) : ""}`;
    const all = [{ id: "general", vi: "Chung", en: "General", html: general }, ...tabs];
    document.body.insertAdjacentHTML("beforeend", `<dialog id="settingsDlg" class="settings" aria-labelledby="settingsTitle">
      <h2 id="settingsTitle" data-en="Settings">Cài đặt</h2>
      ${all.length > 1 ? `<div class="set-tabs" role="tablist">${all.map((t) => `<button type="button" role="tab" id="tab-${t.id}" aria-controls="panel-${t.id}" data-en="${t.en}">${t.vi}</button>`).join("")}</div>` : ""}
      <div class="set-panels">${all.map((t) => `<section id="panel-${t.id}" role="tabpanel" aria-labelledby="tab-${t.id}">${t.html}</section>`).join("")}</div>
      <div class="set-foot"><button type="button" id="resetPrefs" class="plain-btn" data-en="Reset">Đặt lại mặc định</button><form method="dialog"><button class="done-btn" data-en="Done">Xong</button></form></div>
    </dialog>`);
    const dlg = document.getElementById("settingsDlg"), buttons = [...dlg.querySelectorAll("[role=tab]")];
    let current = "general";
    const show = (id) => {
      current = id;
      for (const t of all) document.getElementById(`panel-${t.id}`).hidden = t.id !== id;
      for (const b of buttons) { b.setAttribute("aria-selected", String(b.id === `tab-${id}`)); b.tabIndex = b.id === `tab-${id}` ? 0 : -1; }
      all.find((t) => t.id === id).open?.();
    };
    for (const b of buttons) {
      b.addEventListener("click", () => show(b.id.slice(4)));
      b.addEventListener("keydown", (e) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (!step) return;
        const next = buttons[(buttons.indexOf(b) + step + buttons.length) % buttons.length];
        next.focus();
        show(next.id.slice(4));
      });
    }
    for (const t of all) t.init?.();
    show(current);
    openSettings = (id = current) => { dlg.showModal(); show(all.some((t) => t.id === id) ? id : current); };
    document.getElementById("resetPrefs").addEventListener("click", () => {
      const before = prefs.lang;
      Object.assign(prefs, DEFAULTS);
      write(KEY, JSON.stringify(prefs));
      apply();
      if (prefs.lang !== before) translateAll();
      for (const k in prefs) document.dispatchEvent(new CustomEvent("prefchange", { detail: k }));
      show(current);
    });
    document.getElementById("clearConvs")?.addEventListener("click", () => document.dispatchEvent(new Event("clearconversations")));
    document.addEventListener("click", (e) => { if (e.target.closest("[data-settings]")) { dlg.showModal(); show(current); } else if (e.target === dlg) dlg.close(); });
    document.addEventListener("change", (e) => { if (e.target.matches("[data-pref]")) set(e.target.dataset.pref, e.target.value); });
  }

  // ------------------------------------------------------------------------------------------------ who is logged in
  const account = {
    get: () => read(USER),
    set: (name) => write(USER, name),
    async logout() {  // false: the server could not be reached, still logged in
      try { if (!(await fetch("api/logout", { method: "POST" })).ok) return false; } catch { return false; }
      account.set(null);
      try { for (const k of Object.keys(sessionStorage)) if (k.startsWith("veilguard.ownkey.")) sessionStorage.removeItem(k); } catch { /* blocked storage */ }
      return true;
    },
  };
  /** [data-account]: the log in / register links in the page, or the greeting and "log out". */
  let open = false;  // the chat needs no account: nothing to log in to, no links
  function greet(box, links, name) {
    if (!name) { box.replaceChildren(...(open ? [] : links)); return; }
    const hello = Object.assign(document.createElement("span"), { className: "hello", textContent: `Hello, ${name}` });
    hello.setAttribute("translate", "no");
    const out = Object.assign(document.createElement("button"), { type: "button", className: "plain-btn" });
    out.textContent = prefs.lang === "en" ? "Log out" : "Đăng xuất";
    out.onclick = async () => { out.disabled = true; if (await account.logout()) greet(box, links, null); else out.disabled = false; };
    box.replaceChildren(hello, out);
  }
  function watchAccount() {
    const boxes = [...document.querySelectorAll("[data-account]")].map((box) => ({ box, links: [...box.childNodes] }));
    if (!boxes.length) return;
    const show = () => boxes.forEach(({ box, links }) => greet(box, links, account.get()));
    show();  // at once, from the last visit; then what the server says
    document.addEventListener("langchange", show);
    addEventListener("storage", (e) => { if (e.key === USER) show(); });
    fetch("api/me").then((r) => r.ok ? r.json() : null).then((me) => { if (me) { open = me.required === false; account.set(me.username); show(); } }).catch(() => { /* offline */ });
  }

  addEventListener("DOMContentLoaded", () => {
    build();
    apply();
    translateAll();
    watchAccount();
    if (globalThis.VG_EN) watch.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  });
  return { prefs, set, tr, tabs, openSettings: (id) => openSettings(id), ui: { seg, row }, english, account, reducedMotion };
})();
