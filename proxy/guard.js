// Who may call the proxy: origin, access code, per-IP limits. Fails closed: no code configured or no database -> refused.
const MESSAGES = {
  bad_origin: [403, "Nguồn gọi không được phép"],
  bad_code: [401, "Mã truy cập demo không đúng"],
  too_many_attempts: [429, "Nhập sai mã quá nhiều lần, hãy thử lại sau"],
  bad_login: [401, "Sai tên đăng nhập hoặc mật khẩu"],
  login_required: [401, "Bạn cần đăng nhập để chat"],
  too_many_logins: [429, "Đăng nhập sai quá nhiều lần, hãy thử lại sau"],
  bad_username: [400, "Tên đăng nhập từ 3 đến 32 ký tự: chữ thường, số, dấu chấm, gạch dưới, gạch ngang"],
  weak_password: [400, "Mật khẩu cần ít nhất 8 ký tự"],
  username_taken: [409, "Tên đăng nhập này đã có người dùng"],
  too_many_registers: [429, "Đã tạo quá nhiều tài khoản từ mạng này, hãy thử lại sau"],
  rate_limited: [429, "Đã hết lượt chat trong giờ này, hãy thử lại sau"],
  too_large: [413, "Nội dung quá dài. Hãy mở cuộc trò chuyện mới hoặc dùng tài liệu ngắn hơn"],
  bad_request: [400, "Yêu cầu không hợp lệ"],
  not_configured: [503, "Chat chưa được cấu hình"],
  own_invalid: [400, "Cấu hình API của bạn chưa đúng: kiểm tra địa chỉ, key và tên model trong Cài đặt"],
  own_key: [422, "Nhà cung cấp của bạn từ chối API key"],
  own_model: [422, "Nhà cung cấp của bạn không nhận yêu cầu: kiểm tra lại tên model và API key"],
  own_limit: [429, "API của bạn đã hết lượt hoặc hết tiền"],
  own_failed: [502, "Không gọi được nhà cung cấp của bạn, hãy kiểm tra địa chỉ rồi thử lại"],
  providers_failed: [502, "Các nhà cung cấp AI đều đang bận hoặc lỗi, hãy thử lại sau"],
};
export class Refusal extends Error {
  constructor(code, headers = {}) { super(code); this.code = code; this.headers = headers; }
  response() {
    const [status, message] = MESSAGES[this.code];
    return new Response(JSON.stringify({ error: this.code, message }), { status, headers: { ...NO_STORE, "content-type": "application/json", ...this.headers } });
  }
}
export const NO_STORE = { "cache-control": "no-store", "x-content-type-options": "nosniff" };

export const sha256 = async (s) => new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
/** Compare digests, so the time taken says nothing about how much of the code matched. */
export async function sameSecret(a, b) {
  const [x, y] = await Promise.all([sha256(a), sha256(b)]);
  return x.reduce((d, v, i) => d | (v ^ y[i]), 0) === 0;
}

/** IPv6 users own a whole /64: count it as one. Stored only as a salted hash. */
export function ipBucket(ip) {
  if (!ip.includes(":")) return ip;
  const [head, tail] = ip.split("::"), h = head.split(":").filter(Boolean), t = (tail || "").split(":").filter(Boolean);
  return [...h, ...Array(tail === undefined ? 0 : 8 - h.length - t.length).fill("0"), ...t].slice(0, 4).join(":");
}

const HOUR = 3600;
let schemaReady = null;
function schema(db) {
  return (schemaReady ||= db.batch([
    db.prepare("CREATE TABLE IF NOT EXISTS rate (k TEXT, win INTEGER, n INTEGER, PRIMARY KEY (k, win))"),
    db.prepare("CREATE TABLE IF NOT EXISTS stats (day TEXT, provider TEXT, scan TEXT, n INTEGER, PRIMARY KEY (day, provider, scan))"),
  ]).catch((e) => { schemaReady = null; throw e; }));
}
export async function bump(db, k, win) {  // atomic
  const [, r] = await db.batch([
    db.prepare("DELETE FROM rate WHERE win < ?").bind(win),
    db.prepare("INSERT INTO rate (k, win, n) VALUES (?, ?, 1) ON CONFLICT (k, win) DO UPDATE SET n = n + 1 RETURNING n").bind(k, win),
  ]);
  return r.results[0].n;
}

export function checkOrigin(request, cfg) {
  const origin = request.headers.get("origin") || "";
  const local = cfg.allowLocalhost && /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
  if (!local && !cfg.origins.includes(origin)) throw new Refusal("bad_origin");
}

/** Identifies the caller (salted IP hash) and checks the code. Wrong codes are counted, so guessing stops working after a
 * few tries; sending none is not a guess (the page tries without before asking its user). */
export async function checkCode(request, env, cfg, required = true) {
  if ((required && !cfg.accessCode) || !env.DB) throw new Refusal("not_configured");
  await schema(env.DB);
  const now = Math.floor(Date.now() / 1000), win = Math.floor(now / HOUR), retry = { "retry-after": String(HOUR - (now % HOUR)) };
  const ip = await sha256(`${cfg.accessCode}|${ipBucket(request.headers.get("cf-connecting-ip") || "unknown")}`);
  const key = [...ip.slice(0, 12)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const bad = await env.DB.prepare("SELECT n FROM rate WHERE k = ? AND win = ?").bind(`bad:${key}`, win).first("n");
  if (!required) return { key, win, retry };
  if (bad >= cfg.badCodesPerHour) throw new Refusal("too_many_attempts", retry);
  const code = request.headers.get("x-access-code") || "";
  if (!(await sameSecret(code, cfg.accessCode))) {
    if (code) await bump(env.DB, `bad:${key}`, win);
    throw new Refusal("bad_code");
  }
  return { key, win, retry };
}

/** The user's own key costs the team nothing: counted apart, with a higher limit. */
export async function checkRate(env, cfg, { key, win, retry }, own = false) {
  if ((await bump(env.DB, `${own ? "own" : "chat"}:${key}`, win)) > (own ? cfg.ownPerHour : cfg.ratePerHour)) throw new Refusal("rate_limited", retry);
}
export const messagesLeft = async (env, cfg, { key, win }) =>
  Math.max(0, cfg.ratePerHour - ((await env.DB.prepare("SELECT n FROM rate WHERE k = ? AND win = ?").bind(`chat:${key}`, win).first("n")) ?? 0));

/** Counts only: day, who answered, how the sender had scanned. Read by the DPO page. */
export const countSend = (db, provider, scan) => db.prepare(
  "INSERT INTO stats (day, provider, scan, n) VALUES (?, ?, ?, 1) ON CONFLICT (day, provider, scan) DO UPDATE SET n = n + 1")
  .bind(new Date().toISOString().slice(0, 10), provider, scan).run();
export const readStats = async (db) => (await db.prepare(
  "SELECT day, provider, scan, n FROM stats ORDER BY day DESC, provider, scan LIMIT 1000").all()).results;
