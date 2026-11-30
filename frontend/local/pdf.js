// PDF -> NFC text per page, in the browser (pdf.js). Port of backend/app/pdf.py: any problem throws PdfError so
// the caller blocks the file (fail closed). pdfjs is passed in (CDN build in the page, npm build in Node tests).
export const MAX_PAGES = 200;
const MIN_CHARS_PER_PAGE = 20;  // below this on average => probably a scan with no text layer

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

export async function extractText(pdfjs, data, onPage = () => {}) {
  const head = new TextDecoder("latin1").decode(data.subarray(0, 5));
  if (head !== "%PDF-") throw new PdfError("Không phải file PDF");
  // text only: no fonts, no eval; verbosity 0 keeps pdf.js from logging anything about the document
  const task = pdfjs.getDocument({ data, isEvalSupported: false, disableFontFace: true, useSystemFonts: false, verbosity: 0 });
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
    const pages = [];
    try {
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i);
        pages.push(clean(pageText((await page.getTextContent()).items)));
        page.cleanup();
        onPage(i, doc.numPages);
      }
    } catch (e) {
      throw new PdfError(`Lỗi khi trích xuất text (${e?.name || "Error"})`);
    }
    if (pages.reduce((n, p) => n + p.trim().length, 0) < MIN_CHARS_PER_PAGE * pages.length) {
      throw new PdfError("PDF dạng ảnh scan (không có lớp text), chưa hỗ trợ OCR nên bị chặn");
    }
    return pages;
  } finally {
    task.destroy();
  }
}
