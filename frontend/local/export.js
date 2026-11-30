// Masked document -> file, in the browser: txt, md, csv, xlsx, docx, pdf. Input is the original text plus the placeholder
// spans; everything written comes from the masked text, so no metadata, image or hidden part of the original survives.
// Word files keep their formatting: only the text and style parts are copied, with each value replaced in place, and the
// result is read back and compared before it is handed out.
import { clean } from "./pdf.js";
import { docxParts, flow, parseXml, Zip } from "./docs.js";

/** [{id, name}] the user can save as, best match for the original file first. */
export function formatsFor(filename) {
  const ext = filename.split(".").pop().toLowerCase();
  const all = { docx: "Word (.docx)", pdf: "PDF (.pdf)", txt: "Văn bản (.txt)", md: "Markdown (.md)" };
  if (["xlsx", "csv", "tsv"].includes(ext)) Object.assign(all, { xlsx: "Excel (.xlsx)", csv: "CSV (.csv)" });
  if (ext === "docx") all.docx = "Word (.docx), giữ định dạng gốc";
  const first = { tsv: "csv" }[ext] ?? (ext in all ? ext : "docx");
  return [first, ...Object.keys(all).filter((id) => id !== first)].map((id) => ({ id, name: all[id] }));
}

/** Text of each page with the spans [[start, end, placeholder]] applied (offsets in pages.join("\n\n")). */
export function maskPages(pages, spans) {
  const out = [];
  let pos = 0;
  for (const p of pages) { out.push(maskRange(p, pos, spans)); pos += p.length + 2; }
  return out;
}
/** A value crossing the end of the range is cut there: its placeholder stays with the part that has its first character. */
function maskRange(text, at, spans) {
  let out = "", i = 0;
  for (const [s, e, ph] of spans) {
    if (e <= at || s >= at + text.length) continue;
    const a = Math.max(s - at, 0), b = Math.min(e - at, text.length);
    out += text.slice(i, a) + (s >= at ? ph : "");
    i = b;
  }
  return out + text.slice(i);
}

/** -> {blob, kept}: kept = false when a Word file could not keep its formatting. doc: {file, pages, spans}; loadFont() -> bytes of the TTF used for PDF. */
export async function exportAs(format, doc, loadFont) {
  const pages = maskPages(doc.pages, [...doc.spans].sort((a, b) => a[0] - b[0]));
  const text = pages.join("\n\n");
  const name = doc.file.name.toLowerCase();
  switch (format) {
    case "txt": case "md": return { blob: new Blob([text], { type: "text/plain;charset=utf-8" }) };
    case "csv": return { blob: new Blob(["\ufeff", /\.csv$/.test(name) ? text : pages.map((p) => csv(rowsOf(p))).join("\r\n")], { type: "text/csv;charset=utf-8" }) };
    case "xlsx": return { blob: await makeXlsx(pages.map((p) => /\.csv$/.test(name) ? parseCsv(p) : rowsOf(p))) };
    case "docx": {
      const same = /\.docx$/.test(name), blob = same ? await keepDocx(doc, pages).catch(() => null) : null;
      return blob ? { blob, kept: true } : { blob: await makeDocx(pages), ...(same && { kept: false }) };
    }
    case "pdf": return { blob: await makePdf(pages, await loadFont()) };
    default: throw new Error(`định dạng lạ: ${format}`);
  }
}

// ------------------------------------------------------------------------------------------------ tables
const rowsOf = (page) => page.replace(/\n+$/, "").split("\n").map((l) => l.split("\t"));
const csv = (rows) => rows.map((r) => r.map((c) => /[",\r\n]/.test(c) ? `"${c.replaceAll('"', '""')}"` : c).join(",")).join("\r\n");
export function parseCsv(text) {
  const first = text.split("\n", 1)[0];
  const sep = [",", ";", "\t"].reduce((a, b) => first.split(b).length > first.split(a).length ? b : a);
  const rows = [[""]];
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i], row = rows[rows.length - 1];
    if (quoted) { if (c !== '"') row[row.length - 1] += c; else if (text[i + 1] === '"') { row[row.length - 1] += '"'; i++; } else quoted = false; }
    else if (c === '"' && !row[row.length - 1]) quoted = true;
    else if (c === sep) row.push("");
    else if (c === "\n") rows.push([""]);
    else row[row.length - 1] += c;
  }
  if (rows.length > 1 && rows[rows.length - 1].join("") === "") rows.pop();
  return rows;
}

// ------------------------------------------------------------------------------------------------ zip writer
const enc = new TextEncoder();
const CRC = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
const crc32 = (b) => { let c = ~0; for (const x of b) c = CRC[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
const squeeze = async (bytes, kind) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new CompressionStream(kind))).arrayBuffer());

export async function makeZip(parts, type) {
  const out = [], dir = [];
  let at = 0;
  for (const [name, xml] of Object.entries(parts)) {
    const raw = enc.encode(xml), data = await squeeze(raw, "deflate-raw"), nm = enc.encode(name);
    const head = new Uint8Array(30), d = new DataView(head.buffer);
    d.setUint32(0, 0x04034b50, true); d.setUint16(4, 20, true); d.setUint16(6, 0x800, true); d.setUint16(8, 8, true);
    d.setUint16(12, 0x21, true); d.setUint32(14, crc32(raw), true); d.setUint32(18, data.length, true); d.setUint32(22, raw.length, true); d.setUint16(26, nm.length, true);
    const entry = new Uint8Array(46), c = new DataView(entry.buffer);
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); entry.set(head.subarray(4, 30), 6); c.setUint32(42, at, true);
    out.push(head, nm, data);
    dir.push(entry, nm);
    at += 30 + nm.length + data.length;
  }
  const size = dir.reduce((n, b) => n + b.length, 0), end = new Uint8Array(22), e = new DataView(end.buffer), n = Object.keys(parts).length;
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, n, true); e.setUint16(10, n, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
  return new Blob([...out, ...dir, end], { type });
}

// ------------------------------------------------------------------------------------------------ OOXML
const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const WNS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main", SNS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", OFF = "application/vnd.openxmlformats-officedocument.";
const DOCX = `${OFF}wordprocessingml.document`, XLSX = `${OFF}spreadsheetml.sheet`;
// characters XML 1.0 cannot hold (pdf text has some) are dropped
const escapeXml = (s) => s.replace(/[\0-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const rels = (items) => `${HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${items.map(([id, type, target]) => `<Relationship Id="${id}" Type="${REL}/${type}" Target="${target}"/>`).join("")}</Relationships>`;
const types = (items) => `${HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${items.map(([part, t]) => `<Override PartName="/${part}" ContentType="${OFF}${t}+xml"/>`).join("")}</Types>`;

function makeDocx(pages) {
  const run = (t) => t.split("\t").map((s) => `<w:t xml:space="preserve">${escapeXml(s)}</w:t>`).join("<w:tab/>");
  const para = (line) => `<w:p><w:r>${run(line)}</w:r></w:p>`;
  const body = pages.map((p) => p.replace(/\n+$/, "").split("\n").map(para).join("")).join('<w:p><w:r><w:br w:type="page"/></w:r></w:p>');
  const font = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="26"/>';
  return makeZip({
    "[Content_Types].xml": types([["word/document.xml", "wordprocessingml.document.main"], ["word/styles.xml", "wordprocessingml.styles"]]),
    "_rels/.rels": rels([["rId1", "officeDocument", "word/document.xml"]]),
    "word/_rels/document.xml.rels": rels([["rId1", "styles", "styles.xml"]]),
    "word/styles.xml": `${HEAD}<w:styles xmlns:w="${WNS}"><w:docDefaults><w:rPrDefault><w:rPr>${font}</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="80"/></w:pPr></w:pPrDefault></w:docDefaults></w:styles>`,
    "word/document.xml": `${HEAD}<w:document xmlns:w="${WNS}"><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1418"/></w:sectPr></w:body></w:document>`,
  }, DOCX);
}

function makeXlsx(sheets) {
  const cell = (t) => t ? `<c t="inlineStr"><is><t xml:space="preserve">${escapeXml(t)}</t></is></c>` : "<c/>";
  const ids = sheets.map((_, i) => i + 1);
  return makeZip({
    "[Content_Types].xml": types([["xl/workbook.xml", "spreadsheetml.sheet.main"], ...ids.map((i) => [`xl/worksheets/sheet${i}.xml`, "spreadsheetml.worksheet"])]),
    "_rels/.rels": rels([["rId1", "officeDocument", "xl/workbook.xml"]]),
    "xl/_rels/workbook.xml.rels": rels(ids.map((i) => [`rId${i}`, "worksheet", `worksheets/sheet${i}.xml`])),
    "xl/workbook.xml": `${HEAD}<workbook xmlns="${SNS}" xmlns:r="${REL}"><sheets>${ids.map((i) => `<sheet name="Trang ${i}" sheetId="${i}" r:id="rId${i}"/>`).join("")}</sheets></workbook>`,
    ...Object.fromEntries(sheets.map((rows, i) => [`xl/worksheets/sheet${i + 1}.xml`,
      `${HEAD}<worksheet xmlns="${SNS}"><cols><col min="1" max="50" width="22" customWidth="1"/></cols><sheetData>${rows.map((r) => `<row>${r.map(cell).join("")}</row>`).join("")}</sheetData></worksheet>`])),
  }, XLSX);
}

// ------------------------------------------------------------------------------------------------ Word, formatting kept
// Elements that can hold or point to something the reader of the text never saw: deleted text, field codes (mailto:…), pictures,
// embedded objects, comments, bookmarks (names), content-control settings, table alt text, authors of tracked changes.
const DROP = new Set(("del moveFrom instrText delText delInstrText drawing pict object AlternateContent commentReference commentRangeStart commentRangeEnd " +
  "bookmarkStart bookmarkEnd sdtPr rPrChange pPrChange tblPrChange tblPrExChange trPrChange tcPrChange sectPrChange tblGridChange numberingChange cellIns cellDel cellMerge " +
  "tblCaption tblDescription proofErr fldChar ruby customXmlPr smartTagPr altChunk subDoc permStart permEnd printerSettings control " +
  "moveFromRangeStart moveFromRangeEnd moveToRangeStart moveToRangeEnd").split(" "));
const KEEP_TEXT = new Set(["ins", "moveTo", "hyperlink", "smartTag", "customXml", "fldSimple"]);  // the tag goes (it names people or targets), its text stays
const COPY = { "word/styles.xml": "styles", "word/numbering.xml": "numbering", "word/theme/theme1.xml": null };

/** Rebuild one part's XML: text replaced, DROP gone. masked: Map(t element -> new text). */
function rewrite(xml, root, masked) {
  const open = (el) => xml.slice(el.a, el.ia);
  const go = (el) => {
    if (DROP.has(el.tag)) return "";
    if (el.tag === "t") return `<${el.name} xml:space="preserve">${escapeXml(masked.get(el) ?? "")}</${el.name}>`;
    const inner = el.children.map(go).join("");
    if (KEEP_TEXT.has(el.tag)) return inner;
    const head = open(el);
    return head.endsWith("/>") ? head : `${head}${inner}${el.ib < el.b ? `</${el.name}>` : ""}`;
  };
  return HEAD + go(root);
}

/** The same Word file with every value replaced in place, or null if it cannot be proven equal to the masked text. */
async function keepDocx({ file, pages, spans }, expected) {
  const z = new Zip(new Uint8Array(await file.arrayBuffer()));
  const parts = (await docxParts(z)).filter((p) => !/comments/.test(p.name));
  // same page order as docs.js: walk its non-empty pages next to the ones the scan saw
  const starts = [];
  let pos = 0;
  for (const p of pages) { starts.push(pos); pos += p.length + 2; }
  const order = [...spans].sort((a, b) => a[0] - b[0]);
  const out = {};
  let k = 0;
  for (const part of parts) {
    const masked = new Map();
    for (const pieces of part.pages) {
      const raw = pieces.map(([s]) => clean(s)).join("");
      if (!raw.trim()) continue;
      if (raw !== pages[k]) return null;
      let at = starts[k++];
      for (const [s, el] of pieces) {
        if (el) masked.set(el, maskRange(clean(s), at, order));
        at += clean(s).length;
      }
    }
    out[part.name] = part;
    part.masked = masked;
  }
  const kinds = { header: "header", footer: "footer", footnotes: "footnotes", endnotes: "endnotes" };
  const files = {}, relItems = [], typeItems = [["word/document.xml", "wordprocessingml.document.main"]];
  // keep the ids document.xml uses for its headers and footers
  const relXml = z.has("word/_rels/document.xml.rels") ? parseXml(await z.text("word/_rels/document.xml.rels")) : { children: [] };
  for (const r of relXml.children) {
    const get = (n) => new RegExp(`\\b${n}="([^"]*)"`).exec(r.rawAttrs)?.[1] ?? "";
    const name = `word/${get("Target").replace(/^\.?\//, "").replace(/^word\//, "")}`, kind = get("Type").split("/").pop();
    if (get("TargetMode") === "External" || !/^[\w.-]+$/.test(get("Id"))) continue;
    if ((kind in kinds && out[name]) || (name in COPY && z.has(name))) {
      relItems.push([get("Id"), kind, name.slice(5)]);
      if (name in COPY) {
        files[name] = await z.text(name);
        if (/\br:(id|embed|link|pict)=/.test(files[name])) { delete files[name]; relItems.pop(); continue; }  // points to a picture we do not copy
      }
      const t = name in COPY ? COPY[name] : kinds[kind];
      typeItems.push([name, t ? `wordprocessingml.${t}` : "theme"]);
    }
  }
  const linked = new Set(relItems.map(([id]) => id));
  for (const { name, xml, masked } of Object.values(out)) {
    if (name !== "word/document.xml" && !typeItems.some(([n]) => n === name)) return null;  // a part we could not link back
    files[name] = rewrite(xml, parseXmlKeeping(xml, masked), masked)
      .replace(/<(\w+:)?(headerReference|footerReference)\b[^>]*\/>/g, (m) => linked.has(/\bid="([^"]*)"/.exec(m)?.[1]) ? m : "");
  }
  const blob = await makeZip({
    "[Content_Types].xml": types(typeItems), "_rels/.rels": rels([["rId1", "officeDocument", "word/document.xml"]]),
    "word/_rels/document.xml.rels": rels(relItems), ...files,
  }, DOCX);
  // proof 1: read it back, the words are exactly those of the masked text (comments, read last, are left out of the file)
  const back = (await docxParts(new Zip(new Uint8Array(await blob.arrayBuffer())))).flatMap((p) => p.pages.map((x) => x.map(([s]) => s).join(""))).join("\n");
  const squash = (t) => clean(t).replace(/\s+/g, "");
  if (squash(back) !== squash(expected.slice(0, k).join(""))) return null;
  // proof 2: no replaced value anywhere in the XML, attributes included; no dangling reference
  const all = Object.values(files).join("\n"), text = pages.join("\n\n");
  if (order.some(([s, e]) => e - s > 3 && all.includes(escapeXml(text.slice(s, e))))) return null;
  for (const m of files["word/document.xml"].matchAll(/\br:(?:id|embed|link|pict)="([^"]*)"/g)) if (!linked.has(m[1])) return null;
  return blob;
}

/** parseXml again gives new elements: carry the replacements over by position in the source. */
function parseXmlKeeping(xml, masked) {
  const at = new Map([...masked].map(([el, s]) => [el.a, s])), root = parseXml(xml);
  for (const p of flow(root)) for (const [, el] of p) if (el && at.has(el.a)) masked.set(el, at.get(el.a));
  return root;
}

// ------------------------------------------------------------------------------------------------ PDF
/** Minimal TrueType reader: glyph of a character, advance widths (1/1000 em), vertical metrics. */
function readFont(bytes) {
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), tab = {};
  for (let i = 0, n = v.getUint16(4); i < n; i++) {
    const p = 12 + 16 * i;
    tab[String.fromCharCode(...bytes.subarray(p, p + 4))] = v.getUint32(p + 8);
  }
  const em = v.getUint16(tab.head + 18), scale = (x) => Math.round((x * 1000) / em), nh = v.getUint16(tab.hhea + 34);
  const bbox = [36, 38, 40, 42].map((o) => scale(v.getInt16(tab.head + o)));
  let sub = 0;
  for (let i = 0, n = v.getUint16(tab.cmap + 2); i < n; i++) {
    const at = tab.cmap + v.getUint32(tab.cmap + 8 + 8 * i);
    if (v.getUint16(at) === 4) sub = at;
  }
  const seg = v.getUint16(sub + 6);  // segCountX2
  const glyph = (c) => {
    for (let i = 0; i < seg; i += 2) {
      if (v.getUint16(sub + 14 + i) < c) continue;
      const from = v.getUint16(sub + 16 + seg + i), delta = v.getUint16(sub + 16 + 2 * seg + i), ro = sub + 16 + 3 * seg + i, off = v.getUint16(ro);
      if (from > c) return 0;
      const g = off ? v.getUint16(ro + off + 2 * (c - from)) : c;
      return g ? (g + delta) & 0xffff : 0;
    }
    return 0;
  };
  return { glyph, width: (g) => scale(v.getUint16(tab.hmtx + 4 * Math.min(g, nh - 1))), ascent: scale(v.getInt16(tab.hhea + 4)), descent: scale(v.getInt16(tab.hhea + 6)), bbox };
}

const SIZE = 10.5, LEAD = 15, LEFT = 56, TOP = 786, BOTTOM = 56, WIDTH = 595 - 2 * LEFT;

async function makePdf(pages, fontBytes) {
  const font = readFont(fontBytes), used = new Map();
  const shape = (s) => [...s].map((ch) => {
    const c = ch.codePointAt(0);
    let g = font.glyph(c);
    if (!g && /\s/.test(ch)) g = font.glyph(32);
    if (!g) { ch = "?"; g = font.glyph(63); }  // ponytail: one Latin/Vietnamese font; other scripts print as "?"
    used.set(g, ch);
    return [g, (font.width(g) * SIZE) / 1000];
  });
  const wide = (gs) => gs.reduce((n, [, w]) => n + w, 0);
  const wrap = (line) => {
    const lines = [];
    let cur = [], w = 0;
    for (const word of line.replace(/\t/g, "    ").match(/\s*\S+|\s+$/g) ?? []) {
      let gs = shape(word), ww = wide(gs);
      if (cur.length && w + ww > WIDTH) { lines.push(cur); cur = []; w = 0; gs = shape(word.trimStart()); ww = wide(gs); }
      for (const g of gs) {
        if (w + g[1] > WIDTH) { lines.push(cur); cur = []; w = 0; }  // a word wider than the page
        cur.push(g);
        w += g[1];
      }
    }
    lines.push(cur);
    return lines;
  };
  const sheets = [];
  for (const p of pages) {
    const lines = p.replace(/\n+$/, "").split("\n").flatMap(wrap), per = Math.floor((TOP - BOTTOM) / LEAD) + 1;
    for (let i = 0; i < lines.length; i += per) sheets.push(lines.slice(i, i + per));
  }
  const hex = (n) => n.toString(16).padStart(4, "0");
  const objs = [], add = (o) => objs.push(o);  // returns the object number
  const stream = async (dict, bytes) => { const z = await squeeze(bytes, "deflate"); return [`<< ${dict} /Length ${z.length} /Filter /FlateDecode >>\nstream\n`, z, "\nendstream"]; };
  add(["<< /Type /Catalog /Pages 2 0 R >>"]);
  add(null);  // 2: pages tree
  add(null);  // 3: font
  const kids = [];
  for (const lines of sheets) {
    const ops = `BT /F1 ${SIZE} Tf ${LEAD} TL ${LEFT} ${TOP} Td ${lines.map((l) => (l.length ? `<${l.map(([g]) => hex(g)).join("")}> Tj ` : "") + "T*").join("\n")} ET`;
    const content = add(await stream("", enc.encode(ops)));
    kids.push(add([`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents ${content} 0 R >>`]));
  }
  objs[1] = [`<< /Type /Pages /Count ${kids.length} /Kids [${kids.map((k) => `${k} 0 R`).join(" ")}] >>`];
  const ff = add(await stream(`/Length1 ${fontBytes.length}`, fontBytes));
  const desc = add([`<< /Type /FontDescriptor /FontName /BeVietnamPro-Regular /Flags 4 /FontBBox [${font.bbox.join(" ")}] /ItalicAngle 0 /Ascent ${font.ascent} /Descent ${font.descent} /CapHeight 700 /StemV 80 /FontFile2 ${ff} 0 R >>`]);
  const glyphs = [...used].sort((a, b) => a[0] - b[0]);
  const cid = add([`<< /Type /Font /Subtype /CIDFontType2 /BaseFont /BeVietnamPro-Regular /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor ${desc} 0 R /CIDToGIDMap /Identity /DW 500 /W [${glyphs.map(([g]) => `${g} [${font.width(g)}]`).join(" ")}] >>`]);
  const chunks = [];
  for (let i = 0; i < glyphs.length; i += 100) chunks.push(glyphs.slice(i, i + 100));
  const cmap = `/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /X def /CMapType 2 def 1 begincodespacerange <0000> <ffff> endcodespacerange\n` +
    chunks.map((c) => `${c.length} beginbfchar\n${c.map(([g, ch]) => `<${hex(g)}> <${[...ch].flatMap((x) => Array.from({ length: x.length }, (_, i) => hex(x.charCodeAt(i)))).join("")}>`).join("\n")}\nendbfchar`).join("\n") + "\nendcmap end end";
  const uni = add(await stream("", enc.encode(cmap)));
  objs[2] = [`<< /Type /Font /Subtype /Type0 /BaseFont /BeVietnamPro-Regular /Encoding /Identity-H /DescendantFonts [${cid} 0 R] /ToUnicode ${uni} 0 R >>`];

  const out = [], offsets = [];
  let at = 0;
  const put = (x) => { const b = typeof x === "string" ? enc.encode(x) : x; out.push(b); at += b.length; };
  put("%PDF-1.7\n%éé\n");
  objs.forEach((o, i) => { offsets.push(at); put(`${i + 1} 0 obj\n`); o.forEach(put); put("\nendobj\n"); });
  const xref = at;
  put(`xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offsets.map((n) => `${String(n).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`);
  return new Blob(out, { type: "application/pdf" });
}
