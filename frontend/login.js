"use strict";
// Log in (POST api/login sets an HttpOnly cookie this script cannot read). There is no sign-up: the button says whom to ask.
const $ = (id) => document.getElementById(id);
const HOME = "./";  // the landing page, greeting the user: where to go next is theirs to choose
const ERRORS = {
  bad_login: ["Sai tên đăng nhập hoặc mật khẩu.", "Wrong username or password."],
  too_many_logins: ["Đăng nhập sai quá nhiều lần, hãy thử lại sau một giờ.", "Too many attempts, please try again in an hour."],
  network: ["Không kết nối được máy chủ, hãy kiểm tra mạng rồi thử lại.", "Cannot reach the server, check your connection and try again."],
  other: ["Máy chủ đăng nhập đang lỗi, hãy thử lại sau.", "The login server has a problem, please try again later."],
};
let error = null;
function showError(code) {
  error = code;
  $("loginError").hidden = !code;
  if (code) $("loginError").textContent = (ERRORS[code] ?? ERRORS.other)[Number(document.documentElement.lang === "en")];
}
document.addEventListener("langchange", () => showError(error));

$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  showError(null);
  $("loginBtn").disabled = true;
  try {
    const r = await fetch("api/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: $("username").value, password: $("password").value }) });
    const data = await r.json().catch(() => ({}));
    if (r.ok) { VG.account.set(data.username); return location.replace(HOME); }
    showError(data.error ?? "other");
    $("password").select();
  } catch { showError("network"); }
  finally { $("loginBtn").disabled = false; }
});
$("registerBtn").addEventListener("click", () => $("registerDlg").showModal());
if (location.hash === "#register") $("registerDlg").showModal();  // "Register" on the landing page
else fetch("api/me").then((r) => r.ok ? r.json() : {}).then((me) => { if (me.username) { VG.account.set(me.username); location.replace(HOME); } }).catch(() => {});
