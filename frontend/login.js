"use strict";
// POST api/login sets an HttpOnly cookie; the mascot only observes UI state.
const $ = (id) => document.getElementById(id);
const HOME = "./";
const ERRORS = {
  bad_login: "Wrong username or password.",
  too_many_logins: "Too many attempts, please try again in an hour.",
  network: "Cannot reach the server, check your connection and try again.",
  other: "The login server has a problem, please try again later.",
};
const form = $("loginForm"), username = $("username"), password = $("password"), veily = $("veily");
let requestState = "IDLE";

// Privacy takes precedence over every expression, including loading and errors.
function renderVeily() {
  veily.dataset.state = password.type === "text" ? "PASSWORD_VISIBLE"
    : requestState !== "IDLE" ? requestState
    : document.activeElement === password ? "PASSWORD_FOCUS"
    : document.activeElement === username ? "USERNAME_FOCUS" : "IDLE";
  if (veily.dataset.state !== "USERNAME_FOCUS") {
    veily.style.removeProperty("--gaze-x");
    veily.style.removeProperty("--gaze-y");
  }
}
function showError(code) {
  $("loginError").hidden = !code;
  $("loginError").textContent = code ? ERRORS[code] ?? ERRORS.other : "";
  for (const input of [username, password]) {
    if (code === "bad_login") {
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", "loginError");
    } else {
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
    }
  }
  if (code) {
    requestState = "ERROR";
    $("loginStatus").textContent = "";
    renderVeily();
  }
}
form.addEventListener("focusin", renderVeily);
form.addEventListener("focusout", () => queueMicrotask(renderVeily));
form.addEventListener("input", () => {
  if (requestState === "ERROR") { requestState = "IDLE"; showError(null); }
  renderVeily();
});
function trackCaret() {
  if (document.activeElement !== username) return;
  const progress = (username.selectionStart ?? 0) / Math.max(username.value.length, 16);
  veily.style.setProperty("--gaze-x", `${Math.max(-2, Math.min(2, progress * 4 - 2))}px`);
  veily.style.setProperty("--gaze-y", "2px");
}
for (const event of ["input", "click", "keyup", "focus"]) username.addEventListener(event, trackCaret);
document.addEventListener("selectionchange", trackCaret);
$("passwordToggle").addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  $("passwordToggle").textContent = visible ? "Hide" : "Show";
  $("passwordToggle").setAttribute("aria-label", visible ? "Hide password" : "Show password");
  $("passwordToggle").setAttribute("aria-pressed", String(visible));
  renderVeily();
});

// One timer, paused in background tabs and when reduced motion is requested.
let blinkTimer;
function scheduleBlink() {
  clearTimeout(blinkTimer);
  veily.removeAttribute("data-blink");
  if (document.hidden || VG.reducedMotion()) return;
  blinkTimer = setTimeout(() => {
    if (["IDLE", "USERNAME_FOCUS", "PASSWORD_FOCUS"].includes(veily.dataset.state)) veily.setAttribute("data-blink", "");
    blinkTimer = setTimeout(scheduleBlink, 140);
  }, 2800 + Math.random() * 3400);
}
document.addEventListener("visibilitychange", scheduleBlink);
document.addEventListener("prefchange", scheduleBlink);
matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", scheduleBlink);
addEventListener("pagehide", () => clearTimeout(blinkTimer));
addEventListener("pageshow", () => { renderVeily(); scheduleBlink(); });
renderVeily();
scheduleBlink();

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (requestState === "LOADING" || requestState === "SUCCESS") return;
  showError(null);
  requestState = "LOADING";
  renderVeily();
  form.setAttribute("aria-busy", "true");
  $("loginStatus").textContent = "Signing you in…";
  $("loginBtnText").textContent = "Logging in…";
  $("loginBtn").disabled = true;
  try {
    const r = await fetch("api/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.value, password: password.value }) });
    const data = await r.json().catch(() => ({}));
    if (r.ok) {
      requestState = "SUCCESS";
      renderVeily();
      $("loginStatus").textContent = "You're signed in. Welcome back!";
      VG.account.set(data.username);
      return location.replace(HOME);
    }
    password.select();
    showError(data.error ?? "other");
  } catch { showError("network"); }
  finally {
    form.removeAttribute("aria-busy");
    $("loginBtn").disabled = false;
    $("loginBtnText").textContent = "Log in";
  }
});
$("registerBtn").addEventListener("click", () => $("registerDlg").showModal());
if (location.hash === "#register") $("registerDlg").showModal();
else fetch("api/me").then((r) => r.ok ? r.json() : {}).then((me) => { if (me.username) { VG.account.set(me.username); location.replace(HOME); } }).catch(() => {});
