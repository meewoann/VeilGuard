"use strict";
// Demo frame: swap each sample value for its token, one after the other. Local only: nothing is sent.
const demo = document.querySelector("#demo");
const values = [...demo.querySelectorAll(".v")].map((el) => ({ el, vi: [el.textContent, el.dataset.token], en: [el.dataset.rawEn ?? el.textContent, el.dataset.tokenEn] }));
let lang = "vi";
const still = VG.reducedMotion();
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
  timers = values.map((v, i) => setTimeout(swap, i * STEP_MS, v));  // both ways, one after the other
  if (STEP_MS) scan();
  // "this is everything that is sent" only once every value has been replaced
  timers.push(setTimeout(() => demo.classList.toggle("sent", sent), sent ? values.length * STEP_MS : 0));
}
// a beam runs down the page while the values turn into codes
const paper = demo.querySelector(".paper");
function scan() {
  // the beam's lower edge reaches each value as it turns into a code: from the first value's middle to the last one's
  const top = paper.getBoundingClientRect().top, beam = parseFloat(getComputedStyle(paper, "::after").height);
  const mid = (v) => { const r = v.el.getBoundingClientRect(); return r.top + r.height / 2 - top - beam; };
  paper.style.setProperty("--y0", `${mid(values[0])}px`);
  paper.style.setProperty("--y1", `${mid(values.at(-1))}px`);
  paper.style.setProperty("--scan", `${((values.length - 1) * STEP_MS) / 0.85}ms`);
  paper.classList.remove("scanning"); void paper.offsetWidth; paper.classList.add("scanning");
}
paper.addEventListener("animationend", (e) => { if (e.animationName === "scan") paper.classList.remove("scanning"); });  // the values' own animations bubble here too
// a soft light follows the pointer over the frame
demo.addEventListener("pointermove", (e) => {
  const r = demo.getBoundingClientRect();
  demo.style.setProperty("--mx", `${e.clientX - r.left}px`); demo.style.setProperty("--my", `${e.clientY - r.top}px`);
  demo.classList.add("lit");
});
demo.addEventListener("pointerleave", () => demo.classList.remove("lit"));
// by itself, original <-> sent, while the frame is on screen; never against the visitor's motion setting, and a click stops it for good
let auto = null, clicked = false;
for (const input of demo.querySelectorAll("input")) input.addEventListener("change", () => { clicked = true; clearInterval(auto); show(input.value === "sent"); });
function flip() {
  const next = demo.querySelector("input:not(:checked)");
  next.checked = true;  // no change event: that is for clicks
  show(next.value === "sent");
}
if (!still) {
  new IntersectionObserver((entries) => {
    clearInterval(auto);
    if (!clicked && entries.some((e) => e.isIntersecting)) auto = setInterval(flip, 3500);
  }, { threshold: 0.6 }).observe(demo);
}

document.addEventListener("langchange", ({ detail }) => {
  lang = detail;
  for (const v of values) v.el.textContent = v[lang][Number(v.el.classList.contains("token"))];  // the frame stays at the step it is at
});

// headline: the kinds of data from the list further down, typed one after another and deleted like with backspace
const swap = document.querySelector(".swap");
const typed = swap.firstChild;  // the text node; the caret span comes after it
const kinds = [...document.querySelectorAll(".labels li")].map((li) => ({ vi: li.textContent, en: li.dataset.en }));
const inSentence = (s) => (/^.\p{Ll}/u.test(s) ? s[0].toLocaleLowerCase() + s.slice(1) : s);  // "Số điện thoại" -> "số điện thoại", CCCD stays
let kind = Math.max(0, kinds.findIndex((x) => x.vi === "CCCD"));
const word = () => [...`${inSentence(kinds[kind][lang])}.`];  // by character, so a letter with its accent is one step
let shown = word().length, deleting = false, timer = null;
function tick() {
  const w = word();
  if (!deleting && shown < w.length) shown++;
  else if (!deleting) { deleting = true; return (timer = setTimeout(tick, 1700)); }  // hold the whole word
  else if (shown > 0) shown--;
  else { deleting = false; kind = (kind + 1) % kinds.length; return (timer = setTimeout(tick, 350)); }
  typed.data = w.slice(0, shown).join("");
  timer = setTimeout(tick, deleting ? 40 : 75 + Math.random() * 50);  // uneven, like a person typing
}
document.addEventListener("langchange", () => { shown = word().length; deleting = false; typed.data = word().join(""); clearTimeout(timer); if (!still) timer = setTimeout(tick, 1700); });
