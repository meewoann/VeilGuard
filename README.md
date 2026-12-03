<div align="center">

# VeilGuard

**Mask sensitive data in your documents on your own device, before any AI sees them.**<br>
AI in the browser finds names, ID numbers, health records and salaries, swaps them for codes like `[Customer_1]`,
sends only the masked version, and puts the real values back into the answer.

![JavaScript](https://img.shields.io/badge/JavaScript-no%20build-F7DF1E?logo=javascript&logoColor=black)
![Transformers.js](https://img.shields.io/badge/Transformers.js-WebGPU%20%7C%20WASM-FFD21E?logo=huggingface&logoColor=black)
![Cloudflare Pages](https://img.shields.io/badge/Cloudflare-Pages%20%2B%20Functions-F38020?logo=cloudflare&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%20baseline-3776AB?logo=python&logoColor=white)
![Status](https://img.shields.io/badge/status-working%20demo-10B981)

<img src="docs/screenshots/review.png" alt="A loan contract held back for review: detected values highlighted on the left, the masked version the AI will get on the right" width="860">

**Live:** <https://veilguard.pages.dev> · **Guide:** [docs/user-guide.pdf](docs/user-guide.pdf)

</div>

> **Status:** working demo. Detection, review, masking, chat through the proxy and the anonymize-only page all run on
> <https://veilguard.pages.dev>. The chat needs an account from the team (there is no self sign-up); anonymizing a file does not.

## Features

- **Detection never leaves the device.** Three layers run in the browser: rules (ID, phone, email, tax code, bank account),
  a Vietnamese NER model (names, addresses) and a small LLM fine-tuned for this job (health, income, anything that needs context).
  Nothing is uploaded to be scanned.
- **You check before anything is sent.** The original is highlighted, the right side shows exactly what the AI will get.
  Click a value to unmask it, select text to mask more. Quick results show at once; the deep scan (LLM) adds to them when ready.
- **Reversible codes.** The same value always gets the same code (`[Customer_1]`) within a chat. The AI's answer comes back with codes,
  and **Show real data** fills the values back in, on the device. Click a masked word to ask about that exact person or number.
- **Fails closed.** Unreadable scans, password-protected or broken files, and any detection error block the file.
  Right before sending, every known real value is searched for in the outgoing message; one left means nothing is sent.
- **Most office files.** PDF (scans too, with OCR on the device), Word, Excel, PowerPoint, images, text, CSV, JSON; up to 20 MB.
  The masked version downloads as Word, PDF, Excel, CSV, text or Markdown.
- **Chat with a real AI, or your own.** Masked text goes through a Cloudflare proxy to free models (OpenRouter, Gemini, Groq, Cerebras),
  falling back from one to the next. Or bring your own API key: it is used once per message and never stored.
- **Installable, works offline** after the first visit (the models stay in the browser cache). Vietnamese and English interface.

## Screenshots

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/compare.png"><img src="docs/screenshots/compare.png" alt="Masked document next to the original; clicking a code puts it in the message box"></a></td>
    <td width="33%"><a href="docs/screenshots/reveal.png"><img src="docs/screenshots/reveal.png" alt="An answer with codes and the Show real data button"></a></td>
    <td width="33%"><a href="docs/screenshots/anonymize.png"><img src="docs/screenshots/anonymize.png" alt="Anonymize page with the masked document and the download button"></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Masked next to original, click to ask</sub></td>
    <td align="center"><sub>The AI only sees codes</sub></td>
    <td align="center"><sub>Anonymize only, then download</sub></td>
  </tr>
</table>

All documents in the screenshots are fake (`backend/fixtures/`).

## How it works

<img src="docs/figures/architecture.png" alt="System architecture: browser, Cloudflare, third parties" width="100%">

Everything that reads the document runs in the user's browser. Cloudflare serves the site and the model files, and its chat proxy
only ever receives masked text. The proxy checks the login and the per-IP quota, never logs message bodies, and passes the text on to the AI.

<img src="docs/figures/pipeline.png" alt="How a document is processed: read, detect with three layers, merge, review, mask, leak check" width="100%">

More figures, for slides: [training data](docs/figures/dataset.png) · [how the models were built](docs/figures/models.png) ·
[results](docs/figures/results.png) · [requirements and limits](docs/figures/requirements.png). Sources and how to re-render them: [docs/figures/](docs/figures/).

### The models

| Model | Download, once | Runs on | Finds |
| --- | --- | --- | --- |
| NER: `NlpHUST/ner-vietnamese-electra-base`, ONNX fp16 | 254 MB | GPU, or CPU (WASM) | names, addresses |
| LLM: Qwen3-0.6B fine-tuned by us, 4-bit ONNX | 360 MB (q4) · 324 MB (q4f16) | GPU (WebGPU) | health, income, context |

The LLM was distilled from Qwen3-4B on fake documents (5,699 written by the teacher, 6,000 generated forms), LoRA on one RTX 3060,
two runs averaged, then quantized with our own 4-bit quantizer. How: [docs/step-6](docs/step-6-formats-progress-small-llm.md),
[docs/step-8](docs/step-8-english-phoner.md), code in `backend/distill/`. The weights are not in git.

### Results

Measured in Chrome on an RTX 3060, against Qwen3-4B, the model the browser ran before.

| | Qwen3-4B | **Ours** |
| --- | --- | --- |
| Download | 3,779 MB | **360 MB** |
| Deep scan, 2-page contract | 28 s | **6.6 s** |
| GPU memory | 6.8 GB | **1.3 GB** |
| Recall / precision, own eval (23 docs) | 0.810 / 0.824 | **0.951 / 0.855** |
| Recall / precision, held-out test (10 docs) | 0.941 / 0.870 | **0.941 / 0.857** |

On [PhoNER_COVID19](https://github.com/VinAIResearch/PhoNER_COVID19) (150 news documents labeled by VinAI, never used for training)
it finds 95% of names and 72% of diseases. The eval sets are small and written by the team; PhoNER is the independent check.
Speed and memory were measured on v1, which has the same size as v2. Qwen3-4B quality was measured at 8-bit on the server.

## Quick start

**Use it:** open <https://veilguard.pages.dev>. The first visit downloads the models (~630 MB, a few minutes). A recent Chrome or Edge with a GPU runs the deep scan; without WebGPU you get the quick scan only.

**Run the browser version locally** (Linux; the system Node is too old, so Node 22 goes into `.tools/`):

```bash
make setup-web   # Node 22 + JS dev dependencies
make web-serve   # http://127.0.0.1:8080, served like Pages (CSP headers included)
```

`make web` needs the model files in `frontend/models/`: the NER is exported by `backend/scripts/export_ner_onnx.py`,
the LLM comes from `backend/distill/` (or a copy of `frontend/models/VeilGuard` from a deploy). For the chat, copy `.dev.vars.example` to `.dev.vars` and fill it in (see [Chat proxy](#chat-proxy)).

**Run the Python baseline** (same pipeline on a server, Qwen3-4B, for benchmarks; Linux, Python 3.10, NVIDIA GPU with ~9 GB):

```bash
make setup       # .venv and libraries (torch CUDA 13)
make setup-gguf  # optional: llama.cpp backend, deep scan ~2.8 s per 2 pages
make models      # download the models once
make dev         # http://127.0.0.1:8000/chat  (make serve: reachable on the network)
make stop        # stop it
```

The server and the in-browser LLM do not fit in 12 GB of VRAM together: stop one before starting the other.

## Requirements and limits

| | Quick scan (rules + NER) | Deep scan (+ LLM) |
| --- | --- | --- |
| Browser | any current browser | WebGPU: Chrome, Edge, Safari 26, Firefox 141 on Windows |
| Runs on | CPU, 4 threads | GPU; a built-in one is enough |
| GPU memory | none | ≥ 1.5 GB |
| RAM | ~2.5 GB used | ≥ 4 GB, 8 GB advised |
| Download, once | 254 MB | ~630 MB |

- Files: up to 20 MB, PDF up to 200 pages, 1 million characters. Old `.doc`/`.xls`/`.ppt`, password-protected files and unreadable scans are blocked.
- The deep scan stops after 15 minutes (about 250 chunks) and keeps the quick result. Without WebGPU, health and income are not found.
- Chat: 30 messages per hour per IP (120 with your own key), up to 24,000 characters sent and 2,048 tokens back.
- OCR reads print, not handwriting, and can get Vietnamese accents wrong; the review always shows the original next to it.
- An Excel cell that stores an ID as a number loses its leading zero, and the rule no longer recognizes it unless the cell is formatted `000…`.

A rough compute budget (FLOP per page, why NPU TOPS do not matter here): [docs/figures/requirements.png](docs/figures/requirements.png).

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
| `REQUIRE_LOGIN` | `1` | the chat needs an account |
| `REQUIRE_ACCESS_CODE` | `0` | also ask for `DEMO_ACCESS_CODE` (the `/dpo` stats page always does) |
| `RATE_LIMIT_PER_HOUR` · `OWN_LIMIT_PER_HOUR` | `30` · `120` | messages per IP per hour, shared provider · own key |
| `MAX_INPUT_CHARS` · `MAX_OUTPUT_TOKENS` | `24000` · `2048` | size limits |
| `BAD_CODES_PER_HOUR` · `PROVIDER_TIMEOUT_MS` | `30` · `15000` | wrong logins or codes per IP, wait for the first token |
| `GROQ_MODEL`, `GROQ_BASE_URL`, … | `proxy/config.js` | model and endpoint per provider (`OPENROUTER_`, `NEMOTRON_`, `CEREBRAS_`, `GEMINI_`) |

</details>

### Sign-in

The chat needs an account, checked on every message; the anonymize page does not. There is no self sign-up.

- Accounts live in the D1 `users` table, seeded on the first run from `proxy/accounts.json` (salts and hashes only, no passwords).
- Add an account or change a password: `node proxy/accounts.mjs <name> <password>` prints the `wrangler d1 execute …` command to run.
  Remove one: `DELETE FROM users WHERE username = '…'` (its sessions end at once).
- Sessions are HttpOnly cookies for 7 days; D1 keeps only a hash of the cookie. Chat history in the browser is kept per account.
- `make dev` uses the same accounts, with sessions in memory. `backend/scripts/login_check.py` tests the whole flow.

<details>
<summary>User settings</summary>

The settings button is on every page; the chat adds **AI**, **Privacy** and **Check** (`frontend/settings.js`).

- **My API:** the user's key travels with each message through the proxy (`proxy/own.js`), used once, never stored or logged. Only listed providers or a public https address; no redirects; an error is reported, never silently sent elsewhere.
- **Always mask these words:** masked in documents and messages whether a layer finds them or not.
- **Only send after a deep scan**, **forget history when the tab closes**, answer language and length.
- **Check:** tries each part without calling an AI.

</details>

<details>
<summary>3-minute demo</summary>

Sample files with fake data are in `backend/fixtures/` (`make fixtures` builds them).

1. **Held back and detected.** Drop `hop_dong_tin_dung.pdf` into the chat. The review opens: names and ID numbers are highlighted with the layer that found them.
   A few seconds later the LLM adds the **health record and income**, which no regex would catch.
2. **Why the AI layer.** Turn the LLM layer off: health and income turn red, marked as leaking, and the right side shows them in clear. Sending is locked until it is back on.
3. **The user stays in control.** Click a value to unmask it, or select text to mask more.
4. **Still useful.** Send the masked version and ask "Summarize the contract, any health risks for the borrower?". The AI only sees `[Customer_1]`, `[Health_1]`…; **Show real data** puts the values back on your device.
5. **Verify.** **View data sent** shows the exact JSON that left, with the check that no real value is in it. Ask again with a real name typed in: it is masked too.
   Try `scan_giay_xac_nhan.pdf` (a scan, read by OCR on the device) and `scan_khong_doc_duoc.pdf` (blocked: nothing readable).

</details>

## Testing

| Command | What it checks | Needs |
| --- | --- | --- |
| `make test-fast` | Python pipeline, masking, leak guard | nothing |
| `make test` | the same with the real models | GPU, dev server stopped |
| `make test-web` | the browser pipeline gives exactly the Python output | `make setup-web` |
| `make test-proxy` | proxy under `wrangler pages dev` with fake providers: streaming, fallback, quotas, no bodies in logs | `make setup-web` |
| `make test-leak` | real Chrome: no canary value ever reaches `/api/chat` | `make setup-web` |
| `backend/scripts/ui_smoke.py` | Chrome runs the whole demo end to end (`--no-gpu`, `--server`) | `make dev` running |

Merging follows [CONTRIBUTING.md](CONTRIBUTING.md): a branch per change, tests and evals green, `git merge --no-ff`.

## Project layout

```
frontend/                 plain HTML, CSS and JavaScript, no build step
  index.html, chat.html, anonymize.html, login.html, dpo.html   one file per page
  local/                  the in-browser engine
    gateway.js            plans the hardware, runs the pipeline, masks and restores, fails closed
    pipeline.js           rules, merge, propagation, LLM parsing: a 1:1 port of backend/app
    worker.js, ner.js     models in a Web Worker (Transformers.js)
    pdf.js, docs.js, ocr*.js, export.js   read PDF / Office / scans, write the masked file
  settings.js, prefs.js, en.js   settings, language (English strings live in en.js)
  sw.js, _headers         offline cache, CSP
proxy/                    chat proxy logic: providers, quotas, login, own key
functions/api/            Cloudflare Pages Functions that call proxy/
backend/
  app/                    FastAPI baseline: pdf, docs, ocr, rules, ai_ner, ai_llm, pii, mask, auth, main
  distill/                how the small LLM was made: generate, train, average, quantize, evaluate
  scripts/                benchmarks, evals, browser checks, ONNX export, the user guide
  fixtures/, tests/
docs/                     plan and daily steps (Vietnamese), figures, screenshots, user guide
PERF_REPORT.md            speed experiments on the server and why
wrangler.toml, Makefile, .env.example
```

## Security notes

- Real values stay in the browser: in a per-chat vault in memory, and in `localStorage` for the chat history unless
  **forget history when the tab closes** is on. Anyone with access to that browser profile can read them.
- The proxy and the AI only receive placeholders. If the user unmasks a value in the review, it is sent as is: that is their choice.
- The Python baseline also masks typed messages on the server and checks the payload once more before it leaves (HTTP 422 if a real value is left).
  Its `logs/audit.jsonl` records labels, counts, layers and times, never values.
- Models and runtime code come from the site itself and jsDelivr; no document data goes to either.

---

<sub>Plan, daily progress and measurements, in Vietnamese: [docs/README.md](docs/README.md) · [PERF_REPORT.md](PERF_REPORT.md)</sub>
