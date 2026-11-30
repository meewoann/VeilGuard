"use strict";
// Counters from POST /api/stats. Same access code as the chat, kept in this tab only.
const $ = (s) => document.querySelector(s);
const KEY = "veilguard.code";

function render(rows) {
  const days = new Map();
  for (const r of rows) {
    const d = days.get(r.day) || { deep: 0, fast: 0, rules: 0, by: {} };
    d[r.scan] += r.n;
    d.by[r.provider] = (d.by[r.provider] || 0) + r.n;
    days.set(r.day, d);
  }
  let shallow = 0, total = 0;
  $("#dpoRows").replaceChildren(...[...days].map(([day, d]) => {
    const sum = d.deep + d.fast + d.rules;
    shallow += d.fast + d.rules;
    total += sum;
    const tr = document.createElement("tr");
    for (const v of [day, sum, d.deep, d.fast, d.rules, Object.entries(d.by).map(([p, n]) => `${p === "none" ? "không ai trả lời" : p}: ${n}`).join(", ")]) tr.insertCell().textContent = v;
    return tr;
  }));
  $("#dpoShallow").textContent = shallow;
  $("#dpoTotal").textContent = total;
  $("#dpoData").hidden = false;
}

async function load(code) {
  $("#dpoError").textContent = "";
  try {
    const r = await fetch("api/stats", { method: "POST", headers: { "X-Access-Code": code } });
    const data = await r.json();
    if (!r.ok) throw new Error(data.message);
    try { sessionStorage.setItem(KEY, code); } catch { /* asked again next time */ }
    render(data.rows);
  } catch (e) { $("#dpoError").textContent = e.message || "Không tải được số liệu"; }
}
$("#dpoForm").addEventListener("submit", (e) => { e.preventDefault(); load($("#dpoCode").value.trim()); });
try { const saved = sessionStorage.getItem(KEY); if (saved) load(saved); } catch { /* blocked storage */ }
