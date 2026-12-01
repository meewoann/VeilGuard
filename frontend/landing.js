"use strict";
// Demo frame: swap each sample value for its token, one after the other. Local only: nothing is sent.
const demo = document.querySelector("#demo");
const values = [...demo.querySelectorAll(".v")].map((el) => ({ el, vi: [el.textContent, el.dataset.token], en: [el.dataset.rawEn ?? el.textContent, el.dataset.tokenEn] }));
let lang = "vi";
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const STEP_MS = still ? 0 : 170;
let timers = [];

function show(sent) {
  timers.forEach(clearTimeout);
  demo.classList.toggle("sent", sent && STEP_MS === 0);
  const swap = (v) => {
    const el = v.el;
    el.textContent = v[lang][Number(sent)];
    el.classList.toggle("token", sent);
  };
  timers = values.map((v, i) => setTimeout(swap, sent ? i * STEP_MS : 0, v));
  // "this is everything that is sent" only once every value has been replaced
  timers.push(setTimeout(() => demo.classList.toggle("sent", sent), sent ? values.length * STEP_MS : 0));
}
for (const input of demo.querySelectorAll("input")) input.addEventListener("change", () => { clearTimeout(auto); show(input.value === "sent"); });

// once, by itself, when the frame is on screen; never against the visitor's motion setting or after a click
let auto = null;
if (!still) {
  new IntersectionObserver((entries, observer) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    observer.disconnect();
    auto = setTimeout(() => {
      const sent = demo.querySelector("input[value=sent]");
      if (!sent.checked) { sent.checked = true; show(true); }
    }, 2200);
  }, { threshold: 0.6 }).observe(demo);
}

// Vietnamese is in the page, English in data-en: no second page to keep in step. The choice is remembered on this device.
const texts = [...document.querySelectorAll("[data-en]")].map((el) => ({ el, vi: el.textContent, en: el.dataset.en }));
const labels = [...document.querySelectorAll("[data-label-en]")].map((el) => ({ el, vi: el.getAttribute("aria-label"), en: el.dataset.labelEn }));
function setLang(to) {
  lang = document.documentElement.lang = to;
  for (const t of texts) t.el.textContent = t[to];
  for (const l of labels) l.el.setAttribute("aria-label", l[to]);
  for (const v of values) v.el.textContent = v[to][Number(v.el.classList.contains("token"))];  // the frame stays at the step it is at
  document.querySelector(`.lang input[value=${to}]`).checked = true;
}
for (const input of document.querySelectorAll(".lang input")) {
  input.addEventListener("change", () => {
    setLang(input.value);
    try { localStorage.setItem("veilguard.lang", input.value); } catch { /* blocked storage: Vietnamese next time */ }
  });
}
try { setLang(localStorage.getItem("veilguard.lang") === "en" ? "en" : "vi"); } catch { /* blocked storage */ }
