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

document.addEventListener("langchange", ({ detail }) => {
  lang = detail;
  for (const v of values) v.el.textContent = v[lang][Number(v.el.classList.contains("token"))];  // the frame stays at the step it is at
});
