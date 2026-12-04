# Deploying and running VeilGuard

Operator notes moved out of the README: the chat proxy, accounts, user settings and tests.

## Chat proxy

The chat goes through Cloudflare Pages Functions (`functions/api/`, logic in `proxy/`). Providers are tried in the order of `CHAT_PROVIDERS`;
one without a key is skipped, and one that fails, rate limits or times out hands over to the next.

> [!WARNING]
> **Nemotron** (NVIDIA's free model on OpenRouter) may use prompts for training, and **Gemini's free tier** lets Google use and review what is sent.
> Use fake data for demos, or remove them from `CHAT_PROVIDERS`. The `openrouter` entry (Gemma) only goes to providers that do not collect data.

<details>
<summary>Set it up once</summary>

1. Create at least one key: [OpenRouter](https://openrouter.ai/settings/keys) (free models: 50 requests a day, 1,000 after a 10 USD top-up),
   [Groq](https://console.groq.com/keys), [Cerebras](https://cloud.cerebras.ai) (a 30-day 5 USD trial as of 2026-11-30), [Gemini](https://aistudio.google.com/apikey).
2. Create the database for accounts and counters, then put the printed `database_id` into `wrangler.toml`:
   ```bash
   export PATH=$PWD/.tools/node/bin:$PATH
   npx wrangler d1 create veilguard-chat
   ```
3. Set the secrets (each command asks for the value), then deploy:
   ```bash
   npx wrangler pages secret put OPENROUTER_API_KEY --project-name veilguard   # and GROQ_, CEREBRAS_, GEMINI_API_KEY
   npx wrangler pages secret put DEMO_ACCESS_CODE   --project-name veilguard   # 12+ characters, hard to guess
   make deploy
   ```

Locally: `cp .dev.vars.example .dev.vars`, fill in the keys, the code and `ALLOW_LOCALHOST=1`, then `make web-serve`. `.dev.vars` is not in git.

</details>

<details>
<summary>Settings (<code>wrangler.toml</code> <code>[vars]</code>, then <code>make deploy</code>)</summary>

| Variable | Default | Purpose |
| --- | --- | --- |
| `CHAT_PROVIDERS` | `openrouter,gemini,nemotron,groq,cerebras` | order, or leave some out |
| `REQUIRE_LOGIN` | `1` | the chat needs an account (anyone can sign up); `0`: open to anyone |
| `REQUIRE_ACCESS_CODE` | `0` | also ask for `DEMO_ACCESS_CODE` (the `/dpo` stats page always does) |
| `RATE_LIMIT_PER_HOUR` · `OWN_LIMIT_PER_HOUR` | `30` · `120` | messages per IP per hour, shared provider · own key |
| `MAX_INPUT_CHARS` · `MAX_OUTPUT_TOKENS` | `24000` · `2048` | size limits |
| `BAD_CODES_PER_HOUR` · `PROVIDER_TIMEOUT_MS` | `30` · `15000` | wrong logins or codes per IP, wait for the first token |
| `REGISTERS_PER_HOUR` | `5` | new accounts per IP |
| `GROQ_MODEL`, `GROQ_BASE_URL`, … | `proxy/config.js` | model and endpoint per provider (`OPENROUTER_`, `NEMOTRON_`, `CEREBRAS_`, `GEMINI_`) |

</details>

## Sign-in

The chat needs an account, checked on every message; the anonymize page does not. Anyone can sign up on `/login#register`
(the landing page's *Register* link): username 3 to 32 characters (`a-z 0-9 . _ -`, stored lowercase), password at least 8 characters,
`REGISTERS_PER_HOUR` new accounts per IP. A taken name (team accounts included) is refused, never overwritten.

- Accounts live in the D1 `users` table, seeded on the first run from `proxy/accounts.json` (salts and hashes only, no passwords).
- Add an account or change a password: `node proxy/accounts.mjs <name> <password>` prints the `wrangler d1 execute …` command to run.
  Remove one: `DELETE FROM users WHERE username = '…'` (its sessions end at once).
- Sessions are HttpOnly cookies for 7 days; D1 keeps only a hash of the cookie. Chat history in the browser is kept per account.
- `make dev` uses the same accounts and rules; sessions and new accounts live in memory until it stops. `backend/scripts/login_check.py` tests the whole flow.

## User settings

The settings button is on every page; the chat adds **AI**, **Privacy** and **Check** (`frontend/settings.js`).

- **My API:** the user's key travels with each message through the proxy (`proxy/own.js`), used once, never stored or logged. Only listed providers or a public https address; no redirects; an error is reported, never silently sent elsewhere.
- **Always mask these words:** masked in documents and messages whether a layer finds them or not.
- **Only send after a deep scan**, **forget history when the tab closes**, answer language and length.
- **Check:** tries each part without calling an AI.


## Testing

| Command | What it checks | Needs |
| --- | --- | --- |
| `make test-fast` | Python pipeline, masking, leak guard | nothing |
| `make test` | the same with the real models | GPU, dev server stopped |
| `make test-web` | the browser pipeline gives exactly the Python output | `make setup-web` |
| `make test-proxy` | proxy under `wrangler pages dev` with fake providers: streaming, fallback, quotas, no bodies in logs | `make setup-web` |
| `make test-leak` | real Chrome: no canary value ever reaches `/api/chat` | `make setup-web` |
| `backend/scripts/ui_smoke.py` | Chrome runs the whole demo end to end (`--no-gpu`, `--server`) | `make dev` running |

Merging follows [CONTRIBUTING.md](../CONTRIBUTING.md): a branch per change, tests and evals green, `git merge --no-ff`.

