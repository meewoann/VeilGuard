// Any supported file -> NFC text per page/sheet/slide, in the browser. PDF goes to pdf.js; Word, Excel, PowerPoint and
// plain-text files are read here. Any problem throws PdfError so the caller blocks the file (fail closed).
// Port of backend/app/docs.py: same text for the same file (frontend/tests/docs.test.mjs).
import { MAX_EDGE, MAX_PIXELS } from "./ocr.js";
import { clean, extractText, PdfError, useOcr } from "./pdf.js";

const TEXT_EXT = new Set(["txt", "md", "csv", "tsv", "json", "log", "xml"]);
const MAX_CHARS = 1_000_000;
const MAX_UNZIPPED = 100 * 2 ** 20;  // bytes over all parts we read: a zip bomb is refused
export const SUPPORTED = "PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), ảnh (.png .jpg .webp), văn bản (.txt .md .csv .tsv .json .log .xml)";
const extOf = (name) => name.includes(".") ? name.split(".").pop().toLowerCase() : "";
const starts = (data, ...bytes) => bytes.every((b, i) => data[i] === b);

/** loadPdfjs() -> pdf.js, only called for a PDF; openOcr() -> ocrPool, only for pictures; onPage(done, total, layer) while pages are read. */
export async function extract(name, data, loadPdfjs, onPage = () => {}, openOcr = null) {
  const ext = extOf(name);
  if (starts(data, 0x25, 0x50, 0x44, 0x46, 0x2d) || ext === "pdf") return extractText(await loadPdfjs(), data, onPage, openOcr);
  if (starts(data, 0x89, 0x50, 0x4e, 0x47, 13, 10) || starts(data, 0xff, 0xd8, 0xff) ||
    (starts(data, 0x52, 0x49, 0x46, 0x46) && starts(data.subarray(8), 0x57, 0x45, 0x42, 0x50))) return picture(data, onPage, openOcr);
  let pages;
  if (starts(data, 0x50, 0x4b, 3, 4)) pages = await office(data);
  else if (starts(data, 0xd0, 0xcf, 0x11, 0xe0)) {
    throw new PdfError("File Office đời cũ (.doc, .xls, .ppt) hoặc có mật khẩu: hãy lưu lại thành .docx, .xlsx, .pptx không mật khẩu");
  } else if (TEXT_EXT.has(ext)) pages = [plain(data)];
  else throw new PdfError(`Chưa hỗ trợ loại file này. Hỗ trợ: ${SUPPORTED}`);
  pages = pages.map(clean);
  if (!pages.some((p) => p.trim())) throw new PdfError("Không đọc được chữ nào trong file (có thể chỉ chứa ảnh), nên bị chặn");
  if (pages.reduce((n, p) => n + p.length, 0) > MAX_CHARS) throw new PdfError(`Tài liệu quá dài (> ${MAX_CHARS} ký tự)`);
  return pages;
}

async function picture(data, onPage, openOcr) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(new Blob([data]));  // turned as its EXIF says
    if (bitmap.width * bitmap.height > MAX_PIXELS) throw new PdfError("Ảnh quá lớn");
    const k = MAX_EDGE / Math.max(bitmap.width, bitmap.height);
    if (k < 1) bitmap = await createImageBitmap(bitmap, { resizeWidth: Math.round(bitmap.width * k), resizeHeight: Math.round(bitmap.height * k), resizeQuality: "high" });
  } catch (e) {
    throw e instanceof PdfError ? e : new PdfError(`Không đọc được ảnh (${e?.name || "Error"})`);
  }
  const pool = openOcr();
  onPage(0, 1, "ocr");
  try { return useOcr([""], [[0, { ...await pool.read(bitmap), image: true }]]); }
  catch (e) {
    if (e instanceof PdfError || e?.name === "AbortError") throw e;
    throw new PdfError(`Lỗi khi đọc chữ trong ảnh (${e?.message || "Error"})`);
  } finally { pool.close(); }
}

function plain(data) {
  const enc = starts(data, 0xff, 0xfe) ? "utf-16le" : starts(data, 0xfe, 0xff) ? "utf-16be" : "utf-8";
  let text;
  try { text = new TextDecoder(enc, { fatal: true }).decode(data); }  // drops the BOM
  catch { throw new PdfError("File văn bản không phải UTF-8: hãy lưu lại với mã hóa UTF-8"); }
  if (text.includes("\0")) throw new PdfError("File không phải văn bản thuần");
  return text.replace(/\r\n?/g, "\n");
}

// ------------------------------------------------------------------------------------------------ zip
/** Just enough of ZIP to read OOXML: central directory, stored or deflated parts. */
export class Zip {
  constructor(data) {
    this.data = data;
    this.view = new DataView(data.buffer, data.byteOffset, data.byteLength);
    this.parts = new Map();
    this.left = MAX_UNZIPPED;
    let end = data.length - 22;
    while (end >= 0 && this.view.getUint32(end, true) !== 0x06054b50) end--;
    if (end < 0) throw new PdfError("Không đọc được file (BadZipFile)");
    const n = this.view.getUint16(end + 10, true), dec = new TextDecoder();
    let p = this.view.getUint32(end + 16, true);
    for (let i = 0; i < n; i++) {
      if (this.view.getUint32(p, true) !== 0x02014b50) throw new PdfError("Không đọc được file (BadZipFile)");
      const [flags, method] = [this.view.getUint16(p + 8, true), this.view.getUint16(p + 10, true)];
      const [packed, size] = [this.view.getUint32(p + 20, true), this.view.getUint32(p + 24, true)];
      const [nl, xl, cl] = [28, 30, 32].map((o) => this.view.getUint16(p + o, true));
      this.parts.set(dec.decode(data.subarray(p + 46, p + 46 + nl)), { flags, method, packed, size, at: this.view.getUint32(p + 42, true) });
      p += 46 + nl + xl + cl;
    }
  }

  has(name) { return this.parts.has(name); }

  /** Parts matching rx, ordered by the number in their name. */
  list(rx) {
    return [...this.parts.keys()].map((n) => [n, rx.exec(n)]).filter(([, m]) => m)
      .map(([n, m]) => [Number(m[1] || 0), n]).sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1)).map(([, n]) => n);
  }

  async text(name) {
    const e = this.parts.get(name);
    if (!e) throw new Error("KeyError");
    if (e.flags & 1) throw new PdfError("File có mật khẩu, không thể kiểm tra nội dung");
    this.left -= e.size;
    if (this.left < 0) throw new PdfError("File giải nén ra quá lớn");
    const from = e.at + 30 + this.view.getUint16(e.at + 26, true) + this.view.getUint16(e.at + 28, true);
    const raw = this.data.subarray(from, from + e.packed);
    if (e.method !== 0 && e.method !== 8) throw new Error("NotImplementedError");
    const bytes = e.method === 0 ? raw : await inflate(raw, e.size);
    const xml = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    if (xml.includes("<!DOCTYPE")) throw new PdfError("File Office không hợp lệ");
    return xml;
  }
}

/** Never produces more than the declared size: a part that lies about it is refused. */
async function inflate(raw, size) {
  const reader = new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
  const out = new Uint8Array(size);
  let n = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    if (n + value.length > size) { reader.cancel().catch(() => {}); throw new PdfError("File Office không hợp lệ"); }
    out.set(value, n);
    n += value.length;
  }
  return out.subarray(0, n);
}

// ------------------------------------------------------------------------------------------------ XML
const TOKEN = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<!\[CDATA\[([\s\S]*?)\]\]>|<(\/?)([^\s<>\/!?"']+)((?:[^<>"']|"[^"]*"|'[^']*')*?)(\/?)>|([^<]+)/y;
const ENT = { lt: "<", gt: ">", amp: "&", quot: '"', apos: "'" };
export const unescapeXml = (s) => s.replace(/&(?:#x([0-9a-fA-F]+)|#(\d+)|(\w+));/g, (m, h, d, n) => {
  if (n) { if (!(n in ENT)) throw new Error("ParseError"); return ENT[n]; }
  return String.fromCodePoint(h ? parseInt(h, 16) : Number(d));
});
const local = (name) => name.slice(name.indexOf(":") + 1);

/** Small strict XML tree (OOXML has no DTD): {tag, name, attrs, children, text, a, ia, ib, b}. a..b is the element in the
 * source, ia..ib its content; text is what precedes the first child (like ElementTree). */
export function parseXml(src) {
  const root = { tag: "", children: [], text: "" };
  const stack = [root];
  TOKEN.lastIndex = src.charCodeAt(0) === 0xfeff ? 1 : 0;
  while (TOKEN.lastIndex < src.length) {
    const at = TOKEN.lastIndex, m = TOKEN.exec(src);
    if (!m) throw new Error("ParseError");
    const top = stack[stack.length - 1];
    if (m[6] !== undefined || m[1] !== undefined) { if (!top.children.length) top.text += m[6] !== undefined ? unescapeXml(m[6].replace(/\r\n?/g, "\n")) : m[1]; }
    else if (m[3] === undefined) continue;
    else if (m[2]) {
      if (top.name !== m[3]) throw new Error("ParseError");
      top.ib = at;
      top.b = TOKEN.lastIndex;
      stack.pop();
    } else {
      const el = { tag: local(m[3]), name: m[3], rawAttrs: m[4], children: [], text: "", a: at, ia: TOKEN.lastIndex, ib: TOKEN.lastIndex, b: TOKEN.lastIndex };
      top.children.push(el);
      if (!m[5]) stack.push(el);
    }
  }
  if (stack.length !== 1 || root.children.length !== 1) throw new Error("ParseError");
  return root.children[0];
}
export function attr(el, name, fallback = undefined) {
  for (const m of el.rawAttrs.matchAll(/([^\s=]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) if (local(m[1]) === name) return unescapeXml(m[2] ?? m[3]);
  return fallback;
}
function* iter(el) { yield el; for (const c of el.children) yield* iter(c); }

// ------------------------------------------------------------------------------------------------ OOXML
async function office(data) {
  try {
    const z = new Zip(data);
    if (z.has("word/document.xml")) return dropEmpty((await docxParts(z)).flatMap((p) => p.pages.map(flat)));
    if (z.has("xl/workbook.xml")) return await xlsx(z);
    if (z.has("ppt/presentation.xml")) return await pptx(z);
  } catch (e) {
    if (e instanceof PdfError) throw e;
    throw new PdfError(`Không đọc được file (${e.message === "ParseError" ? "ParseError" : e.name})`);
  }
  throw new PdfError(`Chưa hỗ trợ loại file này. Hỗ trợ: ${SUPPORTED}`);
}

// text that is not part of what the reader sees, or appears twice
const SKIP = new Set(["moveFrom", "delText", "instrText", "delInstrText", "Fallback", "rPh", "pPr", "rPr", "tblPr", "sdtPr"]);

/** Text of a Word/PowerPoint part, split at page breaks: one line per paragraph, table rows as tab-separated cells.
 * Pages are arrays of [string, t-element or null], so the export can put masked text back where it came from. */
export function flow(root) {
  const out = [];
  const trim = (ch) => {
    while (out.length) {
      const last = out[out.length - 1];
      let e = last[0].length;
      while (e > 0 && last[0][e - 1] === ch) e--;
      if (e === last[0].length) return;
      if (e) { last[0] = last[0].slice(0, e); return; }
      out.pop();
    }
  };
  (function walk(el, cell) {
    const { tag } = el;
    if (SKIP.has(tag)) return;
    if (tag === "t") out.push([el.text, el]);
    else if (tag === "tab") out.push(["\t", null]);
    else if (tag === "noBreakHyphen") out.push(["-", null]);
    else if (tag === "lastRenderedPageBreak" || (tag === "br" && attr(el, "type") === "page")) out.push([cell ? " " : "\f", null]);
    else if (tag === "br" || tag === "cr") out.push([cell ? " " : "\n", null]);
    else for (const c of el.children) walk(c, cell || tag === "tc");
    if (tag === "p") out.push([cell ? " " : "\n", null]);
    else if (tag === "tc") { trim(" "); out.push(["\t", null]); }
    else if (tag === "tr") { trim("\t"); out.push(["\n", null]); }
  })(root, false);
  const pages = [[]];
  for (const piece of out) piece[0] === "\f" ? pages.push([]) : pages[pages.length - 1].push(piece);
  return pages;
}
const flat = (pieces) => pieces.map(([s]) => s).join("");
const dropEmpty = (pages) => pages.filter((p) => p.trim());

/** [{name, xml, pages}] of a Word file in reading order: body (split into pages), headers, footers, notes, comments. */
export async function docxParts(z) {
  const out = [];
  const names = ["word/document.xml", ...[/^word\/header(\d*)\.xml$/, /^word\/footer(\d*)\.xml$/, /^word\/footnotes(\d*)\.xml$/,
    /^word\/endnotes(\d*)\.xml$/, /^word\/comments(\d*)\.xml$/].flatMap((rx) => z.list(rx))];
  for (const name of names) {
    const xml = await z.text(name), pages = flow(parseXml(xml));
    out.push({ name, xml, pages: name === names[0] ? pages : [pages.flat()] });
  }
  return out;
}

async function pptx(z) {
  const pages = [];
  for (const rx of [/^ppt\/slides\/slide(\d+)\.xml$/, /^ppt\/notesSlides\/notesSlide(\d+)\.xml$/]) {
    for (const n of z.list(rx)) pages.push(flow(parseXml(await z.text(n))).map(flat).join(""));
  }
  return dropEmpty(pages);
}

const DATE_IDS = new Set([14, 15, 16, 17, 22, 27, 30, 36, 50, 57]);

async function xlsx(z) {
  const shared = z.has("xl/sharedStrings.xml") ? parseXml(await z.text("xl/sharedStrings.xml")).children.filter((e) => e.tag === "si").map(string) : [];
  const formats = z.has("xl/styles.xml") ? numberFormats(parseXml(await z.text("xl/styles.xml"))) : [];
  const wb = parseXml(await z.text("xl/workbook.xml"));
  const epoch = [...iter(wb)].some((e) => e.tag === "workbookPr" && ["1", "true"].includes(attr(e, "date1904"))) ? 1904 : 1900;
  const pages = [];
  for (const n of z.list(/^xl\/worksheets\/sheet(\d+)\.xml$/)) pages.push(sheet(parseXml(await z.text(n)), shared, formats, epoch));
  return dropEmpty(pages);
}

/** Rich text: every <t> except the phonetic hints (<rPh>). */
const string = (el) => el.tag === "t" ? el.text : el.children.filter((c) => !SKIP.has(c.tag)).map(string).join("");

/** Per cell style: "date", "000…" (a zero-padded number) or "". */
function numberFormats(root) {
  const codes = new Map([...iter(root)].filter((e) => e.tag === "numFmt").map((e) => [Number(attr(e, "numFmtId")), attr(e, "formatCode", "")]));
  return root.children.filter((e) => e.tag === "cellXfs").flatMap((e) => e.children).map((xf) => {
    const i = Number(attr(xf, "numFmtId", "0"));
    const code = (codes.get(i) ?? "").replace(/"[^"]*"|\[[^\]]*\]|\\./g, "").toLowerCase();
    return DATE_IDS.has(i) || /[dy]/.test(code) ? "date" : /^0{2,}$/.test(code) ? code : "";
  });
}

function sheet(root, shared, formats, epoch) {
  const rows = [];
  for (const row of iter(root)) {
    if (row.tag !== "row") continue;
    const cells = [];
    let col = 0;
    for (const c of row.children) {
      if (c.tag !== "c") continue;
      const ref = /^[A-Z]+/.exec(attr(c, "r", ""));
      const at = ref ? [...ref[0]].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1 : col;
      for (let k = Math.min(at - cells.length, 16384); k > 0; k--) cells.push("");
      cells.push(cellText(c, shared, formats, epoch));
      col = at + 1;
    }
    rows.push(cells.join("\t").replace(/\t+$/, ""));
  }
  return rows.join("\n").replace(/\n+$/, "") + "\n";
}

function cellText(c, shared, formats, epoch) {
  const kind = attr(c, "t", "n");
  let text;
  if (kind === "inlineStr") text = c.children.filter((e) => e.tag === "is").map(string).join("");
  else {
    text = c.children.find((e) => e.tag === "v")?.text ?? "";
    if (kind === "s" && text) {
      text = shared[Number(text)];
      if (text === undefined) throw new Error("IndexError");
    } else if (kind === "b") text = text === "1" ? "TRUE" : "FALSE";
    else if (kind === "n" && text) text = number(text, formats[Number(attr(c, "s", "0"))] ?? "", epoch);
  }
  return text.replace(/[\t\r\n]+/g, " ");
}

/** Dates as dd/mm/yyyy and zero-padded numbers as displayed: otherwise no detector could recognise them. */
function number(raw, fmt, epoch) {
  if (fmt === "date" && /^\d+(\.\d+)?$/.test(raw) && Number(raw) >= 1 && Number(raw) < 2958466) {
    const d = new Date((epoch === 1904 ? Date.UTC(1904, 0, 1) : Date.UTC(1899, 11, 30)) + Math.floor(Number(raw)) * 86_400_000);
    return `${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}/${d.getUTCFullYear()}`;
  }
  if (fmt && fmt !== "date" && /^\d+$/.test(raw)) return raw.padStart(fmt.length, "0");
  if (/^-?\d+(\.\d+)?[eE][+-]?\d+$/.test(raw) && Number.isInteger(Number(raw))) return BigInt(Number(raw)).toString();
  return raw;
}
