// PDF -> NFC text per page, in the browser (pdf.js). Port of backend/app/pdf.py: any problem throws PdfError so
// the caller blocks the file (fail closed). pdfjs is passed in (CDN build in the page, npm build in Node tests).
import { MAX_EDGE, MIN_CONF, notes, WARN_CONF } from "./ocr.js";

export const MAX_PAGES = 200;
const MIN_CHARS = 20;       // a page with less text is a picture: read it with OCR
const MIN_CHARS_IMG = 400;  // with an image on it, this little text may be a stamp or signature over a scan

/** NFC, every kind of space as a plain space, no invisible characters: they would hide a value from the detectors. */
export const clean = (text) => text.replace(/[\u00a0\u2007\u202f]/g, " ").replace(/[\u00ad\u200b-\u200d\u2060\ufeff]/g, "").normalize("NFC");

export class PdfError extends Error {}

/** PyMuPDF get_text("text") layout: one line per text line, every line ends with "\n". */
function pageText(items) {
  let out = "";
  for (const it of items) {
    if (it.str === undefined) continue;  // marked-content markers
    out += it.str;
    if (it.hasEOL) out += "\n";
  }
  return out && !out.endsWith("\n") ? out + "\n" : out;
}

/** Put OCR results (Map page -> {text, conf, image}) in place of the text layer where they say more. Nothing readable: blocked. */
export function useOcr(pages, got) {
  const read = [], weak = [], lost = [];
  for (const [i, { text: raw, conf, image }] of got) {
    const text = clean(raw);
    if (!text.trim() || conf < MIN_CONF) { if (image || text.trim()) lost.push(i + 1); }
    else if (text.trim().length > 2 * pages[i].trim().length) {
      pages[i] = text;
      read.push(i + 1);
      if (conf < WARN_CONF) weak.push(i + 1);
    }
  }
  if (!pages.some((p) => p.trim())) {
    throw new PdfError("Ảnh hoặc PDF scan không đọc được chữ (mờ, chữ viết tay hoặc không có chữ) nên bị chặn. Hãy scan lại rõ hơn");
  }
  pages.notes = notes(read, weak, lost);
  return pages;
}

/** A page as a picture, drawn off screen. */
async function draw(page) {
  const { width, height } = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({ scale: Math.min(MAX_EDGE / Math.max(width, height), 400 / 72) });
  const canvas = new OffscreenCanvas(Math.ceil(viewport.width), Math.ceil(viewport.height));
  const canvasContext = canvas.getContext("2d", { willReadFrequently: true });  // in memory: the GPU may be busy or out of memory with the LLM
  await page.render({ canvas: null, canvasContext, viewport, background: "#fff" }).promise;
  return canvasContext.getImageData(0, 0, canvas.width, canvas.height);
}

const IMAGE_OPS = ["paintImageXObject", "paintInlineImageXObject", "paintImageMaskXObject", "paintImageXObjectRepeat",
  "paintImageMaskXObjectGroup", "paintImageMaskXObjectRepeat", "paintInlineImageXObjectGroup", "paintSolidColorImageMask"];

/** onPage(done, total, layer) while pages are read. openOcr() -> ocrPool, called when a page is a picture. */
export async function extractText(pdfjs, data, onPage = () => {}, openOcr = null) {
  const head = new TextDecoder("latin1").decode(data.subarray(0, 5));
  if (head !== "%PDF-") throw new PdfError("Không phải file PDF");
  // text only: no fonts, no eval; verbosity 0 keeps pdf.js from logging anything about the document
  const task = pdfjs.getDocument({ data, isEvalSupported: false, isOffscreenCanvasSupported: false, isImageDecoderSupported: false, wasmUrl: pdfjs.wasmUrl, disableFontFace: true, useSystemFonts: false, verbosity: 0 });
  let doc;
  try {
    doc = await task.promise;
  } catch (e) {
    if (e?.name === "PasswordException") throw new PdfError("PDF có mật khẩu, không thể kiểm tra nội dung");
    throw new PdfError(`Không đọc được PDF (${e?.name || "Error"})`);
  }
  try {
    if (doc.numPages === 0) throw new PdfError("PDF không có trang nào");
    if (doc.numPages > MAX_PAGES) throw new PdfError(`PDF quá dài (> ${MAX_PAGES} trang)`);
    const pages = [], todo = [];  // todo: [page index, has an image]
    const imageOps = new Set(IMAGE_OPS.map((n) => pdfjs.OPS[n]));
    try {
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i);
        pages.push(clean(pageText((await page.getTextContent()).items)));
        const n = pages[i - 1].trim().length;
        if (n < MIN_CHARS_IMG) {
          const image = (await page.getOperatorList()).fnArray.some((f) => imageOps.has(f));
          if (image || n < MIN_CHARS) todo.push([i - 1, image]);
        }
        page.cleanup();
        onPage(i, doc.numPages);
      }
    } catch (e) {
      throw new PdfError(`Lỗi khi trích xuất text (${e?.name || "Error"})`);
    }
    return useOcr(pages, todo.length && openOcr ? await readPages(doc, todo, onPage, openOcr) : todo.map(([i, image]) => [i, { text: "", conf: 0, image }]));
  } finally {
    task.destroy();
  }
}

async function readPages(doc, todo, onPage, openOcr) {
  const pool = openOcr(), got = new Array(todo.length);
  let next = 0, done = 0;
  onPage(0, todo.length, "ocr");
  try {
    await Promise.all(Array.from({ length: pool.size }, async () => {  // one page drawn ahead per worker, not the whole document
      while (next < todo.length) {
        const k = next++, [i, image] = todo[k], page = await doc.getPage(i + 1);
        const picture = await draw(page);
        page.cleanup();
        got[k] = [i, { ...await pool.read(picture), image }];
        onPage(++done, todo.length, "ocr");
      }
    }));
  } catch (e) {
    if (e?.name === "AbortError") throw e;
    throw new PdfError(`Lỗi khi đọc chữ trong ảnh (${e?.message || "Error"})`);
  } finally { pool.close(); }
  return got;
}
