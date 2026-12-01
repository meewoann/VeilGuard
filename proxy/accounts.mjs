// Accounts. Make one: node proxy/accounts.mjs <username> <password>   -> a line for accounts.json, and the SQL for a live database.
export const ITERATIONS = 10_000;  // ponytail: the free Workers plan gives 10 ms of CPU; 100k+ on a paid plan
const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
const bytes = (h) => Uint8Array.from(h.match(/../g), (x) => parseInt(x, 16));
export async function hashPassword(password, salt, iterations = ITERATIONS) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(salt), iterations }, key, 256));
}
export const randomHex = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));

if (globalThis.process?.argv?.[1]?.endsWith("proxy/accounts.mjs")) {
  const [username, password] = process.argv.slice(2), salt = randomHex(16), hash = await hashPassword(password, salt);
  console.log(JSON.stringify({ username, salt, hash }));
  console.error(`npx wrangler d1 execute veilguard-chat --remote --command "INSERT OR REPLACE INTO users (username, salt, hash) VALUES ('${username}', '${salt}', '${hash}')"`);
}
