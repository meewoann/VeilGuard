"use strict";
// VIE/ENG for the landing and login pages. Vietnamese is in the page, English in data-en: no second page to keep in step.
// The choice is remembered on this device. "langchange" is sent on document for what a page draws by itself.
const texts = [...document.querySelectorAll("[data-en]")].map((el) => ({ el, vi: el.textContent, en: el.dataset.en }));
const labels = [...document.querySelectorAll("[data-label-en]")].map((el) => ({ el, vi: el.getAttribute("aria-label"), en: el.dataset.labelEn }));
function setLang(to) {
  document.documentElement.lang = to;
  for (const t of texts) t.el.textContent = t[to];
  for (const l of labels) l.el.setAttribute("aria-label", l[to]);
  document.querySelector(`.lang input[value=${to}]`).checked = true;
  document.dispatchEvent(new CustomEvent("langchange", { detail: to }));
}
for (const input of document.querySelectorAll(".lang input")) {
  input.addEventListener("change", () => {
    setLang(input.value);
    try { localStorage.setItem("veilguard.lang", input.value); } catch { /* blocked storage: Vietnamese next time */ }
  });
}
// after the page's own script (both are deferred) has started listening
addEventListener("DOMContentLoaded", () => {
  try { setLang(localStorage.getItem("veilguard.lang") === "en" ? "en" : "vi"); } catch { /* blocked storage */ }
});
