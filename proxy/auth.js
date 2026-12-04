// Log in to chat: accounts and sessions in D1. Anyone may sign up (a few accounts per IP and hour); the five team accounts are seeded.
// Passwords are stored as salted PBKDF2, sessions as the hash of a random cookie. Nothing here is logged.
import accounts from "./accounts.json" with { type: "json" };
import { hashPassword, randomHex } from "./accounts.mjs";
import { settings } from "./config.js";
import { NO_STORE, Refusal, bump, checkCode, checkOrigin, messagesLeft, sameSecret, sha256 } from "./guard.js";

const COOKIE = "vg_session", DAYS = 7;
let ready = null;
function tables(db) {
  return (ready ||= (async () => {
    await db.batch([
      db.prepare("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL)"),
      db.prepare("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, username TEXT NOT NULL, expires INTEGER NOT NULL)"),
    ]);
    // first start only: an account removed later stays removed
    if (!(await db.prepare("SELECT COUNT(*) AS n FROM users").first("n"))) {
      await db.batch(accounts.map((a) => db.prepare("INSERT OR IGNORE INTO users (username, salt, hash) VALUES (?, ?, ?)").bind(a.username, a.salt, a.hash)));
    }
  })().catch((e) => { ready = null; throw e; }));
}

const now = () => Math.floor(Date.now() / 1000);
const idOf = async (token) => [...await sha256(token)].map((b) => b.toString(16).padStart(2, "0")).join("");
const tokenOf = (request) => /(?:^|;\s*)vg_session=([0-9a-f]{64})(?:;|$)/.exec(request.headers.get("cookie") || "")?.[1];
const cookie = (request, value, age) => `${COOKIE}=${value}; Path=/api; HttpOnly; SameSite=Strict; Max-Age=${age}${new URL(request.url).protocol === "https:" ? "; Secure" : ""}`;
const json = (body, headers = {}) => new Response(JSON.stringify(body), { headers: { ...NO_STORE, "content-type": "application/json", ...headers } });
const guarded = (fn) => async (ctx) => {
  try { return await fn(ctx, settings(ctx.env)); }
  catch (e) { return (e instanceof Refusal ? e : new Refusal("not_configured")).response(); }  // e.g. database down: fail closed
};

/** Username of the session, or null. */
export async function sessionUser(request, env) {
  const token = tokenOf(request);
  if (!token) return null;
  await tables(env.DB);
  // the join: removing an account also ends its sessions
  return env.DB.prepare("SELECT u.username FROM sessions s JOIN users u ON u.username = s.username WHERE s.id = ? AND s.expires > ?").bind(await idOf(token), now()).first("username");
}
export async function checkLogin(request, env, cfg) {
  if (cfg.requireLogin && !(await sessionUser(request, env))) throw new Refusal("login_required");
}

/** Who is logged in; to them also what the chat can use and how many messages are left this hour. */
export const handleMe = guarded(async ({ request, env }, cfg) => {
  const username = await sessionUser(request, env);
  const more = username || !cfg.requireLogin ? { providers: cfg.providers.map(({ id, name, model }) => ({ id, name, model })), limit: cfg.ratePerHour,
    left: await messagesLeft(env, cfg, await checkCode(request, env, cfg, false)) } : {};
  return json({ required: cfg.requireLogin, username, ...more });
});

/** Origin, size and shape of a log in / sign up request; who is calling (salted IP hash). */
async function credentials(request, env, cfg) {
  checkOrigin(request, cfg);
  if (!(Number(request.headers.get("content-length")) <= 2000)) throw new Refusal("bad_request");
  const caller = await checkCode(request, env, cfg, false);
  let body;
  try { body = JSON.parse(await request.text()); } catch { throw new Refusal("bad_request"); }
  if (typeof body?.username !== "string" || typeof body?.password !== "string") throw new Refusal("bad_request");
  await tables(env.DB);
  return { ...caller, body };
}
/** A new session cookie for username; `more` runs in the same batch. */
async function startSession(request, env, username, more = []) {
  const token = randomHex(32);
  await env.DB.batch([
    ...more,
    env.DB.prepare("DELETE FROM sessions WHERE expires <= ?").bind(now()),
    env.DB.prepare("INSERT INTO sessions (id, username, expires) VALUES (?, ?, ?)").bind(await idOf(token), username, now() + DAYS * 86400),
  ]);
  return json({ username }, { "set-cookie": cookie(request, token, DAYS * 86400) });
}

export const USERNAME = /^[a-z0-9][a-z0-9._-]{2,31}$/, MIN_PASSWORD = 8;
export const handleRegister = guarded(async ({ request, env }, cfg) => {
  const { key, win, retry, body } = await credentials(request, env, cfg);
  const username = body.username.trim().toLowerCase();
  if (!USERNAME.test(username)) throw new Refusal("bad_username");
  if (body.password.length < MIN_PASSWORD || body.password.length > 200) throw new Refusal("weak_password");
  // counted before the insert, so sign-ups sent in parallel count too
  if ((await bump(env.DB, `register:${key}`, win)) > cfg.registersPerHour) throw new Refusal("too_many_registers", retry);
  const salt = randomHex(16), hash = await hashPassword(body.password, salt);
  const added = await env.DB.prepare("INSERT INTO users (username, salt, hash) VALUES (?, ?, ?) ON CONFLICT (username) DO NOTHING").bind(username, salt, hash).run();
  if (!added.meta.changes) throw new Refusal("username_taken");
  return startSession(request, env, username);
});

export const handleLogin = guarded(async ({ request, env }, cfg) => {
  const { key, win, retry, body } = await credentials(request, env, cfg);
  // counted before the check, so guesses sent in parallel count too; a right password gives its own try back
  if ((await bump(env.DB, `login:${key}`, win)) > cfg.badCodesPerHour) throw new Refusal("too_many_logins", retry);
  const username = body.username.trim().toLowerCase();
  const user = await env.DB.prepare("SELECT salt, hash FROM users WHERE username = ?").bind(username).first();
  const hash = await hashPassword(body.password, user?.salt ?? "00".repeat(16));  // same work for a name that does not exist
  if (!user || !(await sameSecret(hash, user.hash))) throw new Refusal("bad_login");
  return startSession(request, env, username, [env.DB.prepare("UPDATE rate SET n = n - 1 WHERE k = ? AND win = ?").bind(`login:${key}`, win)]);
});

export const handleLogout = guarded(async ({ request, env }, cfg) => {
  checkOrigin(request, cfg);
  const token = tokenOf(request);
  if (token) { await tables(env.DB); await env.DB.prepare("DELETE FROM sessions WHERE id = ?").bind(await idOf(token)).run(); }
  return json({ username: null }, { "set-cookie": cookie(request, "", 0) });
});
