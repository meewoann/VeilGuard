"use strict";
// POST api/login (or api/register: anyone may sign up) sets an HttpOnly cookie; the mascot only observes UI state.
const $ = (id) => document.getElementById(id);
const HOME = "./";
const ERRORS = {
  bad_login: "Wrong username or password.",
  too_many_logins: "Too many attempts, please try again in an hour.",
  bad_username: "Usernames are 3 to 32 characters: letters, digits, dot, underscore or hyphen.",
  weak_password: "Passwords need at least 8 characters.",
  username_taken: "This username is taken, please pick another one.",
  too_many_registers: "Too many accounts made from this network, please try again later.",
  network: "Cannot reach the server, check your connection and try again.",
  other: "The login server has a problem, please try again later.",
};
const form = $("loginForm"), username = $("username"), password = $("password"), confirmPw = $("confirm"), veily = $("veily");
let requestState = "IDLE";
const INVALID = { bad_login: [username, password], bad_username: [username], username_taken: [username], weak_password: [password] };

// Log in and sign up share the card: the same two fields, other words, and the browser checks the sign-up rules first
let signingUp = false;
const TEXT = {
  login: { title: "Welcome back", intro: "A little shield. A safer space.", button: "Log in", busy: "Logging in…", status: "Signing you in…",
    done: "You're signed in. Welcome back!", switchText: "Need an account?", switchBtn: "Sign up" },
  signup: { title: "Create your account", intro: "Pick a username and a password. That is all.", button: "Create account", busy: "Creating account…",
    status: "Creating your account…", done: "Your account is ready. Welcome!", switchText: "Already have an account?", switchBtn: "Log in" },
};
const words = () => TEXT[signingUp ? "signup" : "login"];
function setMode(signUp) {
  signingUp = signUp;
  const t = words();
  $("loginTitle").textContent = t.title;
  $("loginIntro").textContent = t.intro;
  $("loginBtnText").textContent = t.button;
  $("switchText").textContent = t.switchText;
  $("registerBtn").textContent = t.switchBtn;
  document.title = `${signUp ? "Sign up" : "Log in"} · VeilGuard`;
  $("usernameHint").hidden = $("passwordHint").hidden = $("confirmBox").hidden = !signUp;
  confirmPw.required = signUp;
  if (!signUp) confirmPw.value = "";
  matchPasswords();
  password.autocomplete = signUp ? "new-password" : "current-password";
  if (signUp) { username.pattern = "[A-Za-z0-9][A-Za-z0-9._\\-]{2,31}"; password.minLength = 8; }
  else { username.removeAttribute("pattern"); password.removeAttribute("minlength"); }
  history.replaceState(null, "", signUp ? "#register" : location.pathname + location.search);
  if (requestState === "ERROR") { requestState = "IDLE"; showError(null); }
}

// Privacy takes precedence over every expression, including loading and errors.
function renderVeily() {
  veily.dataset.state = password.type === "text" ? "PASSWORD_VISIBLE"
    : requestState !== "IDLE" ? requestState
    : document.activeElement === password || document.activeElement === confirmPw ? "PASSWORD_FOCUS"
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
    if (INVALID[code]?.includes(input)) {
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", input === username ? "loginError usernameHint" : "loginError");
    } else {
      input.removeAttribute("aria-invalid");
      if (input === username) input.setAttribute("aria-describedby", "usernameHint");
      else input.removeAttribute("aria-describedby");
    }
  }
  if (code) {
    requestState = "ERROR";
    $("loginStatus").textContent = "";
    renderVeily();
  }
}
// sign up: the browser refuses to send until both passwords are the same (the server only ever gets one)
function matchPasswords() {
  confirmPw.setCustomValidity(signingUp && confirmPw.value && confirmPw.value !== password.value ? "The passwords do not match." : "");
}
password.addEventListener("input", matchPasswords);
confirmPw.addEventListener("input", matchPasswords);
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
  password.type = confirmPw.type = visible ? "text" : "password";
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
  $("loginStatus").textContent = words().status;
  $("loginBtnText").textContent = words().busy;
  $("loginBtn").disabled = true;
  try {
    const r = await fetch(signingUp ? "api/register" : "api/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.value, password: password.value }) });
    const data = await r.json().catch(() => ({}));
    if (r.ok) {
      requestState = "SUCCESS";
      renderVeily();
      $("loginStatus").textContent = words().done;
      VG.account.set(data.username);
      return location.replace(HOME);
    }
    (data.error === "bad_username" || data.error === "username_taken" ? username : password).select();
    showError(data.error ?? "other");
  } catch { showError("network"); }
  finally {
    form.removeAttribute("aria-busy");
    $("loginBtn").disabled = false;
    $("loginBtnText").textContent = words().button;
  }
});
$("registerBtn").addEventListener("click", () => { setMode(!signingUp); username.focus(); });
addEventListener("hashchange", () => setMode(location.hash === "#register"));
if (location.hash === "#register") setMode(true);
fetch("api/me").then((r) => r.ok ? r.json() : {}).then((me) => { if (me.username) { VG.account.set(me.username); location.replace(HOME); } }).catch(() => {});
