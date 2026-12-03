<div align="center">

# VeilGuard

**Mask sensitive data in your documents on your own device, before any AI sees them.**<br>
Names, ID numbers, health records and salaries become codes like `[Customer_1]`; the AI only gets the masked version,
and the real values come back in its answer.

![JavaScript](https://img.shields.io/badge/JavaScript-no%20build-F7DF1E?logo=javascript&logoColor=black)
![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Cloudflare Pages](https://img.shields.io/badge/Cloudflare-Pages%20%2B%20D1-F38020?logo=cloudflare&logoColor=white)
![Status](https://img.shields.io/badge/status-working%20demo-10B981)<br>
![PyTorch](https://img.shields.io/badge/PyTorch-2.14-EE4C2C?logo=pytorch&logoColor=white)
![Transformers](https://img.shields.io/badge/%F0%9F%A4%97%20Transformers-Python%20%2B%20JS-FFD21E)
![PEFT](https://img.shields.io/badge/PEFT-LoRA-FFD21E?logo=huggingface&logoColor=black)
![ONNX Runtime](https://img.shields.io/badge/ONNX%20Runtime-WebGPU%20%7C%20WASM-005CED?logo=onnx&logoColor=white)
![llama.cpp](https://img.shields.io/badge/llama.cpp-GGUF-555555)
![Tesseract](https://img.shields.io/badge/Tesseract-OCR-3C8DBC)

<img src="docs/screenshots/review.png" alt="A loan contract held back for review: detected values highlighted on the left, the masked version the AI will get on the right" width="860">

**Try it:** <https://veilguard.pages.dev> · **One-page guide:** [docs/user-guide.pdf](docs/user-guide.pdf)

</div>

## Features

- **AI runs in your browser.** It finds the sensitive data on your device; the document is never uploaded to be scanned.
- **You check before sending.** Click a value to unmask it, select text to mask more. The right side is exactly what the AI gets.
- **Real values come back.** The AI answers with codes; **Show real data** fills the values back in, on your device.
- **Blocked when unsure.** Unreadable scans, password-protected files or any error: nothing is sent.
- **Most office files.** PDF (scans too), Word, Excel, PowerPoint, images, text, CSV; up to 20 MB.
- **Any AI you like.** Free models through our proxy, or your own API key (used once, never stored). Or just download the masked file.

## How to use

1. **Open** <https://veilguard.pages.dev> and log in with the account you were given (no account: *Request access*).
   The first visit downloads the AI to your browser (~630 MB, a few minutes); after that it opens in seconds, even offline.
2. **Attach a file** in *Anonymize with a chatbot*: click the paperclip or drop it in.
3. **Review.** Highlighted words will be masked. Click one to unmask it, or select text and click **Mask** to hide more.
   Then **Send the anonymized version**.
4. **Ask the AI.** It only sees codes like `[Customer_1]`. Click a masked word in the document to put its code in your question.
   **View data sent** shows exactly what left your device.
5. **See the real data.** **Show real data** under an answer puts the values back, on your device only.

No chat needed? On the home page choose **Anonymize a document**, review, then **Download** it as PDF, Word, Excel, CSV or text.
To use your own AI, open settings → **AI** → **My API**, enter the provider, key and model, and click **Test connection**.

<table>
  <tr>
    <td width="33%"><a href="docs/screenshots/compare.png"><img src="docs/screenshots/compare.png" alt="Masked document next to the original; clicking a code puts it in the message box"></a></td>
    <td width="33%"><a href="docs/screenshots/reveal.png"><img src="docs/screenshots/reveal.png" alt="An answer with codes and the Show real data button"></a></td>
    <td width="33%"><a href="docs/screenshots/anonymize.png"><img src="docs/screenshots/anonymize.png" alt="Anonymize page with the masked document and the download button"></a></td>
  </tr>
  <tr>
    <td align="center"><sub>Click a masked word to ask about it</sub></td>
    <td align="center"><sub>The AI only sees codes</sub></td>
    <td align="center"><sub>Anonymize only, then download</sub></td>
  </tr>
</table>

Sample files with fake data to try: `backend/fixtures/` (`make fixtures` builds them).

## What you need

- **Chrome or Edge, recent**, on a device with a GPU (a built-in one is enough, ≥ 1.5 GB of GPU memory, 4 GB of RAM) for the full scan.
- Without WebGPU (other browsers, Chrome on Linux by default) it still works with the quick scan, but health records and income are not found.
- Old `.doc`/`.xls`/`.ppt` files must be saved as `.docx`/`.xlsx`/`.pptx` first. OCR reads print, not handwriting.

## Run it yourself

```bash
make setup-web   # Node 22 into .tools/ (once)
make web-serve   # the browser version: http://127.0.0.1:8080
```

The model files go in `frontend/models/` (not in git; see `make web`). The Python version of the same pipeline, used for benchmarks:
`make setup && make models && make dev` (NVIDIA GPU, ~9 GB). Chat proxy, accounts, deploy and tests: [docs/deploy.md](docs/deploy.md).

---

<sub>All screenshots use fake data. Plan and progress (Vietnamese): [docs/README.md](docs/README.md) · Figures for slides: [docs/figures/](docs/figures/)</sub>
